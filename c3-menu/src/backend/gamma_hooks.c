/* GPL-3.0 derivative of Kevin2651486613/a7r3-ram-extension-menu, commit 8f75bc120140f178d30312e22bb16bdc159db542. Gamma-only pilot, 2026-12-10. */
#include <stdint.h>
#include "a7r3_fl4_abi.h"
#include "a7r3_fl4_data.h"
extern volatile uint32_t a7r3_last_sampled[A7R3_HOOK_COUNT];
extern volatile uint32_t a7r3_obs_preview_seg[9],a7r3_obs_photo_seg[9];
extern volatile uint32_t a7r3_obs_preview_ok,a7r3_obs_photo_ok,a7r3_pp_active;
extern volatile uint32_t a7r3_gamma_applied[2],a7r3_gamma_bypassed[2];
extern volatile uint32_t a7r3_obs_preview_native[96],a7r3_obs_preview_nat_ok;
extern void a7r3_read_snapshot(A7r3LiveSnapshot *);
static void record_seg(volatile uint32_t dst[9], volatile uint32_t *flag, const uint32_t *seg)
{
    unsigned i;
    if (!seg)
        return;
    for (i = 0u; i < 9u; i++)
        dst[i] = seg[i];
    *flag = 1u;
}

static void record_native_gamma(const uint32_t *native)
{
    unsigned i;
    if (!native || a7r3_obs_preview_nat_ok)
        return;
    for (i = 0u; i < 96u; i++)
        a7r3_obs_preview_native[i] = native[i];
    a7r3_obs_preview_nat_ok = 1u;
}

static int known_segments(const uint32_t *segment)
{
    unsigned r, i;
    unsigned n_segs = (unsigned)(sizeof(A7R3_KNOWN_SEGS) / sizeof(A7R3_KNOWN_SEGS[0]));
    if (!segment)
        return 0;
    for (r = 0u; r < n_segs; r++) {
        int match = 1;
        for (i = 0u; i < 9u; i++) {
            if (segment[i] != A7R3_KNOWN_SEGS[r][i]) {
                match = 0;
                break;
            }
        }
        if (match)
            return 1;
    }
    return 0;
}

static const uint32_t *gamma_source(A7r3LiveSnapshot *live, const uint32_t *native,
                                    const uint32_t *segment, int is_photo)
{
    int known = segment ? known_segments(segment) : 0;

    if (segment)
        a7r3_pp_active = known ? 0u : 1u;
    if (known && !is_photo && native)
        record_native_gamma(native);

    if (!live->sel || !(live->mask & 4u))
        return native;
    if (known) {
        a7r3_gamma_applied[is_photo ? 1u : 0u]++;
        return live->gamma;
    }
    a7r3_gamma_bypassed[is_photo ? 1u : 0u]++;
    return native;
}

void photo_gamma_submit(const uint32_t *ordinates, const uint32_t *segment,
                        void *context, uint32_t arg)
{
    A7r3LiveSnapshot live;
    record_seg(a7r3_obs_photo_seg, &a7r3_obs_photo_ok, segment);
    a7r3_read_snapshot(&live);
    a7r3_last_sampled[A7R3_HOOK_PHOTO_GAMMA] = live.generation;
    ordinates = gamma_source(&live, ordinates, segment, 1);
    ((void (*)(const uint32_t *, const uint32_t *, void *, uint32_t))(uintptr_t)0x63bcf6cdu)(
        ordinates, segment, context, arg);
}

__attribute__((naked, noinline)) void photo_gamma_entry(void)
{
    __asm__ volatile(
        "push {r0, r1, r2, r3, r4, lr}\n"
        "bl photo_gamma_submit\n"
        "pop {r0, r1, r2, r3, r4, lr}\n"
        "bx lr\n"
    );
}

void preview_gamma_copy(uint32_t *dest, const uint32_t *native)
{
    A7r3LiveSnapshot live;
    const uint32_t *seg = native ? (native + 96) : 0;
    const uint32_t *src;
    unsigned i;

    record_seg(a7r3_obs_preview_seg, &a7r3_obs_preview_ok, seg);
    a7r3_read_snapshot(&live);
    a7r3_last_sampled[A7R3_HOOK_PREVIEW_GAMMA] = live.generation;
    src = gamma_source(&live, native, seg, 0);
    if (src) {
        for (i = 0u; i < 96u; i++)
            dest[i] = src[i];
    }
}

__attribute__((naked, noinline)) void preview_gamma_entry(void)
{
    __asm__ volatile(
        "str r0, [r7, #0x420]\n"
        "push {r0, r1, r2, r3, r12, lr}\n"
        "add r0, r7, #0x278\n"
        "mov r1, r4\n"
        "bl preview_gamma_copy\n"
        "pop {r0, r1, r2, r3, r12, lr}\n"
        "ldr r12, =0x63da8ddf\n"    /* 0x7e2dde | 1 */
        "bx r12\n"
    );
}

volatile uint32_t a7r3_mat_mul_hits,a7r3_mat_restore_hits;
typedef struct {
    uint32_t b3;
    uint8_t  valid;
    int16_t  stock[9];
    int16_t  post[9];
} MatCacheEntry;

static MatCacheEntry mat_cache[8];


static inline int16_t rd16(uint32_t a)
{
    return (int16_t)*(const volatile uint16_t *)(uintptr_t)a;
}

static inline void st16(uint32_t a, uint16_t v)
{
    *(volatile uint16_t *)(uintptr_t)a = v;
}

static void copy_out(uint32_t dst, const int16_t *src, int n)
{
    int i;
    for (i = 0; i < n; i++)
        st16(dst + (uint32_t)(2 * i), (uint16_t)src[i]);
}

static void write_mat_pair(uint32_t b3, uint32_t B, const int16_t mat[9])
{
    static const uint8_t tidx[9] = { 0, 3, 6, 1, 4, 7, 2, 5, 8 };
    uint32_t b0, t;
    int i;

    copy_out(b3 + 0x50u, mat, 9);
    b0 = *(volatile uint32_t *)(uintptr_t)B;
    t = b0 ? *(volatile uint32_t *)(uintptr_t)b0 : 0u;
    if (t != 0u) {
        for (i = 0; i < 9; i++)
            st16(t + 0xaeu + (uint32_t)(2 * i), (uint16_t)mat[tidx[i]]);
    }
}

static int mat_eq9(const int16_t a[9], const int16_t b[9])
{
    int i;
    for (i = 0; i < 9; i++) {
        if (a[i] != b[i])
            return 0;
    }
    return 1;
}

static MatCacheEntry *find_mat_cache(uint32_t b3, int create)
{
    MatCacheEntry *empty = 0;
    unsigned i;
    for (i = 0u; i < 8u; i++) {
        if (mat_cache[i].valid && mat_cache[i].b3 == b3)
            return &mat_cache[i];
        if (!mat_cache[i].valid && !empty)
            empty = &mat_cache[i];
    }
    if (!create)
        return 0;
    if (empty)
        return empty;
    return &mat_cache[(b3 >> 4) & 7u];
}


static void stub_coord_impl(uint32_t C, uint32_t B)
{
    A7r3LiveSnapshot live;
    uint32_t mask, b3, b2;
    MatCacheEntry *mc;
    int16_t cur[9];
    int16_t final_mat[9];
    int i;

    (void)C;
    if (!B)
        return;
    a7r3_read_snapshot(&live);
    a7r3_last_sampled[A7R3_HOOK_COORD] = live.generation;
    mask = live.mask;
    b3 = *(volatile uint32_t *)(uintptr_t)(B + 0x0cu);
    if (b3 == 0u)
        return;

    if (!live.sel || a7r3_pp_active || !(mask & 1u)) {
        mc = find_mat_cache(b3, 0);
        if (mc && mc->valid == 2u) {
            for (i = 0; i < 9; i++)
                cur[i] = rd16(b3 + 0x50u + (uint32_t)(2 * i));
            if (mat_eq9(cur, mc->post)) {
                write_mat_pair(b3, B, mc->stock);
                a7r3_mat_restore_hits++;
            }
            mc->valid = 0u;
        }
        if (!live.sel || a7r3_pp_active)
            return;
    } else {
        if (live.flags & A7R3_LUT_FLAG_MATRIX_MUL) {
            const int16_t *stock;
            int r, c, k;
            for (i = 0; i < 9; i++)
                cur[i] = rd16(b3 + 0x50u + (uint32_t)(2 * i));
            mc = find_mat_cache(b3, 1);
            if (mc->valid == 2u && mc->b3 == b3 && mat_eq9(cur, mc->post)) {
                stock = mc->stock;
            } else {
                mc->b3 = b3;
                for (i = 0; i < 9; i++)
                    mc->stock[i] = cur[i];
                stock = mc->stock;
            }
            for (r = 0; r < 3; r++) {
                for (c = 0; c < 3; c++) {
                    int32_t sum = 0;
                    for (k = 0; k < 3; k++)
                        sum += (int32_t)live.matrix[r * 3 + k] * (int32_t)stock[k * 3 + c];
                    sum = (sum + 512) >> 10;
                    if (sum > 32767) sum = 32767;
                    else if (sum < -32768) sum = -32768;
                    final_mat[r * 3 + c] = (int16_t)sum;
                }
            }
            write_mat_pair(b3, B, final_mat);
            for (i = 0; i < 9; i++)
                mc->post[i] = final_mat[i];
            mc->valid = 2u;
            a7r3_mat_mul_hits++;
        } else {
            /* Absolute recipes also retain the original pair for OFF. */
            for(i=0;i<9;i++)cur[i]=rd16(b3+0x50u+(uint32_t)(2*i));
            mc=find_mat_cache(b3,1);
            if(mc->valid!=2u || mc->b3!=b3 || !mat_eq9(cur,mc->post)) {
                mc->b3=b3;
                for(i=0;i<9;i++)mc->stock[i]=cur[i];
            }
            write_mat_pair(b3,B,live.matrix);
            for(i=0;i<9;i++)mc->post[i]=live.matrix[i];
            mc->valid=2u;
        }
    }

    if (mask & 2u) {
        copy_out(b3 + 0x36u, live.coef, 8);
        b2 = *(volatile uint32_t *)(uintptr_t)(B + 0x08u);
        if (b2 != 0u)
            copy_out(b2 + 0x6au, live.coef, 8);
    }
}

void stub_coord_c(uint32_t C, uint32_t B)
{
    stub_coord_impl(C, B);
}

__attribute__((naked, noinline)) void stub_entry(void)
{
    __asm__ volatile(
        "push {r0-r3,r12,lr}\n"
        "ldr  r12, =0x63ac87b9\n"   /* 0x5027b8 | 1: matrix/coef tail callee */
        "blx  r12\n"
        "ldr  r0, [sp, #0]\n"
        "ldr  r1, [sp, #4]\n"
        "bl   stub_coord_c\n"
        "pop  {r0-r3,r12,lr}\n"
        "mov  r0, r5\n"
        "mov  r1, r4\n"
        "ldmia sp!, {r4,r5,r6,lr}\n"
        "ldr  r12, =0x63d7df39\n"   /* 0x7b7f38 | 1: tail publish block */
        "bx   r12\n"
    );
}

void grid_adapter_entry(uint8_t *dest, const uint8_t *compact)
{
    A7r3LiveSnapshot live;
    uint32_t native_ptr, pointer;
    uint8_t enabled;
    unsigned i;

    if (!dest || !compact)
        return;
    for (i = 0u; i < 18u; i++)
        dest[i] = compact[0x99u + i];

    a7r3_read_snapshot(&live);
    a7r3_last_sampled[A7R3_HOOK_GRID] = live.generation;
    native_ptr = (uint32_t)compact[0xacu] |
                 ((uint32_t)compact[0xadu] << 8) |
                 ((uint32_t)compact[0xaeu] << 16) |
                 ((uint32_t)compact[0xafu] << 24);
    pointer = native_ptr;
    enabled = compact[0xb0u];
    if (live.sel && (live.mask & 8u) && !a7r3_pp_active) {
        pointer = (uint32_t)(uintptr_t)live.grid;
        enabled = 1u;
    } else if (live.restore_grid) {
        pointer = native_ptr ? native_ptr : (uint32_t)(uintptr_t)A7R3_ZERO_GRID_1620;
        enabled = 1u;
    }
    *(volatile uint32_t *)(dest + 0x14u) = pointer;
    dest[0x18u] = enabled;
}

