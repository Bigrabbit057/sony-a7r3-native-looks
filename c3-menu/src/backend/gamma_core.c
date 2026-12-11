/* GPL-3.0 derivative of Kevin2651486613/a7r3-ram-extension-menu, commit 8f75bc120140f178d30312e22bb16bdc159db542. Five-look pilot, 2026-12-11. */
#include <stdint.h>
#include "a7r3_fl4_abi.h"
#include "a7r3_fl4_data.h"
#define COORD_VA 0x63d7dd12u
#define GRID_VA 0x63d80826u
#define PGAMMA_VA 0x63da8dccu
#define GAMMA_SITE_VA 0x63db22d8u
#define GAMMA_CAVE_VA 0x63db7984u
#define NR_WRITE 4u
#define FD_GAMMA 0x7e64u
static uint32_t bank_grids[2][405];
static A7r3BankPacket bank_rx;
static volatile A7r3LiveSnapshot snapshots[2];
static volatile uint32_t generation,load_busy;
volatile uint32_t a7r3_last_sampled[A7R3_HOOK_COUNT];
volatile uint32_t a7r3_obs_preview_seg[9],a7r3_obs_photo_seg[9];
volatile uint32_t a7r3_obs_preview_ok,a7r3_obs_photo_ok,a7r3_pp_active;
volatile uint32_t a7r3_gamma_applied[2],a7r3_gamma_bypassed[2];
volatile uint32_t a7r3_obs_preview_native[96],a7r3_obs_preview_nat_ok;
static unsigned long (*fn_copy_from_user)(void *,const void *,unsigned long);
static int (*fn_capable)(int);
extern unsigned long kallsyms_lookup_name(const char *);
extern int printk(const char *,...);
extern int stop_machine(int (*)(void *),void *,const void *);
extern void on_each_cpu(void (*)(void *),void *,int);
extern void photo_gamma_entry(void),preview_gamma_entry(void);
static uint32_t *syscall_table,orig_write;
extern void stub_entry(void),grid_adapter_entry(void);
static unsigned char coord_patch[12],grid_patch[12];
static const unsigned char coord_orig[12] = {
    0x4a, 0xf5, 0x51, 0xfd, 0x28, 0x46, 0x21, 0x46, 0xbd, 0xe8, 0x70, 0x40
};
static const unsigned char grid_orig[12] = {
    0x38, 0xb5, 0x0c, 0x46, 0x05, 0x46, 0x50, 0xb1, 0x01, 0xf1, 0x99, 0x01
};
static unsigned char cave_patch[12],pgamma_patch[14];
static const unsigned char cave_orig[12]={0};
static const unsigned char pgamma_orig[14]={0x21,0x46,0x4f,0xf4,0xc0,0x72,0xc7,0xf8,0x20,0x04,0x07,0xf5,0x1e,0x70};
static const uint32_t gamma_site_orig=0xb9f8f61du,gamma_site_patch=0xbb54f005u;
typedef struct {uintptr_t address;const unsigned char *original,*patch;unsigned int length;} PatchSite;
static inline void data_barrier(void)
{
    __asm__ volatile(".inst 0xf57ff05b" ::: "memory"); /* dmb ish */
}

static int try_lock_writer(void)
{
    uint32_t old, failed;
    do {
        __asm__ volatile(
            ".arch armv7-a\n"
            "ldrex %0, [%2]\n"
            "cmp %0, #0\n"
            "bne 1f\n"
            "strex %1, %3, [%2]\n"
            "b 2f\n"
            "1: clrex\n"
            "2:\n"
            ".arch armv5te\n"
            : "=&r"(old), "=&r"(failed)
            : "r"(&load_busy), "r"(1u)
            : "cc", "memory");
        if (old)
            return 0;
    } while (failed);
    data_barrier();
    return 1;
}

void a7r3_read_snapshot(A7r3LiveSnapshot *snapshot)
{
    uint32_t observed;
    uint8_t *dest = (uint8_t *)snapshot;
    do {
        const volatile uint8_t *source;
        unsigned int i;
        observed = generation;
        data_barrier();
        source = (const volatile uint8_t *)&snapshots[observed & 1u];
        for (i = 0; i < sizeof(*snapshot); i++)
            dest[i] = source[i];
        data_barrier();
    } while (observed != generation);
    {
        const volatile uint32_t *p=(const volatile uint32_t *)0x645f7ff0u;
        if(p[0x134/4]>3 || p[0x138/4] || p[0x190/4] || p[0x194/4] ||
           p[0x6ec/4] || p[0x6dc/4]) snapshot->sel=0;
    }
}

static void publish_off(uint32_t mask)
{
    uint32_t next = generation + 1u;
    volatile A7r3LiveSnapshot *out = &snapshots[next & 1u];
    unsigned int i;

    out->generation = next;
    out->sel = 0u;
    out->mask = mask & 15u;
    out->flags = 0u;
    out->tone_low = 0;
    out->tone_high = 0;
    out->fade_floor = 0u;
    out->strength10 = 10u;
    out->restore_grid = snapshots[generation & 1u].restore_grid;
    for (i = 0u; i < 9u; i++)
        out->matrix[i] = ((i & 3u) == 0u) ? 1024 : 0;
    for (i = 0u; i < 8u; i++)
        out->coef[i] = (i < 4u) ? 0 : 128;
    for (i = 0u; i < 96u; i++)
        out->gamma[i] = A7R3_STOCK_GAMMA[i];
    out->grid = A7R3_ZERO_GRID_1620;
    data_barrier();
    generation = next;
}

static void publish_bank(const A7r3BankPacket *pkt)
{
    uint32_t next = generation + 1u;
    uint32_t slot = next & 1u;
    volatile A7r3LiveSnapshot *out = &snapshots[slot];
    unsigned int i;

    out->generation = next;
    out->sel = pkt->sel;
    out->mask = pkt->mask & 15u;
    out->flags = pkt->flags;
    out->tone_low = 0;
    out->tone_high = 0;
    out->fade_floor = 0u;
    out->strength10 = 10u;
    out->restore_grid = snapshots[generation & 1u].restore_grid;
    if (pkt->sel && (out->mask & 8u))
        out->restore_grid = next ? next : 1u;

    for (i = 0u; i < 9u; i++)
        out->matrix[i] = pkt->matrix[i];
    for (i = 0u; i < 8u; i++)
        out->coef[i] = pkt->coef[i];
    for (i = 0u; i < 96u; i++)
        out->gamma[i] = pkt->gamma96[i];

    if (pkt->grid_enabled) {
        for (i = 0u; i < 405u; i++)
            bank_grids[slot][i] = pkt->grid1620[i] & 0x007F7F7Fu;
        out->grid = bank_grids[slot];
    } else {
        out->grid = A7R3_ZERO_GRID_1620;
    }

    data_barrier();
    generation = next;
}

static long write_bank_packet(const void *buf, unsigned long count)
{
    unsigned int i;

    if (!buf && count == 0UL)
        return 0; /* ABI v2 probe */
    if (!fn_capable(21)) /* CAP_SYS_ADMIN */
        return -1;
    if (!buf && count == 1UL) {
        if (generation == UINT32_MAX)
            return -75;
        publish_off(snapshots[generation & 1u].mask);
        return 0;
    }
    if (!buf || count != sizeof(bank_rx))
        return -22;
    if (generation == UINT32_MAX)
        return -75;
    if ((uintptr_t)buf > UINTPTR_MAX - sizeof(bank_rx) ||
        fn_copy_from_user(&bank_rx, buf, sizeof(bank_rx)))
        return -14;

    if (bank_rx.sel > 5u || bank_rx.mask != 13u || bank_rx.flags != 0u ||
        bank_rx.grid_enabled != 1u || bank_rx.pad0 != 0u)
        return -22;
    for (i = 0u; i < 9u; i++)
        if (bank_rx.matrix[i] < -4096 || bank_rx.matrix[i] > 4096)
            return -22;
    for (i = 0u; i < 8u; i++)
        if (bank_rx.coef[i] < (i < 4u ? -256 : 0) || bank_rx.coef[i] > 255)
            return -22;
    for (i = 0u; i < 96u; i++)
        if (bank_rx.gamma96[i] > 1023u || (i && bank_rx.gamma96[i] < bank_rx.gamma96[i - 1u]))
            return -22;

    for (i=0;i<405u;i++) if(bank_rx.grid1620[i] & ~0x007f7f7fu) return -22;
    if (!bank_rx.sel)
        publish_off(bank_rx.mask);
    else
        publish_bank(&bank_rx);
    return 0;
}

static int bytes_equal(const unsigned char *a, const unsigned char *b, unsigned int n)
{
    unsigned int i;
    for (i = 0; i < n; i++)
        if (a[i] != b[i])
            return 0;
    return 1;
}

static void build_movwt_jump(unsigned char out[12], uint32_t target, int use_blx)
{
    uint16_t lo = (uint16_t)target;
    uint16_t hi = (uint16_t)(target >> 16);
    unsigned imm4, i, imm3, imm8;
    uint16_t mw1, mw2, mt1, mt2, jmp, nop;

    imm4 = (lo >> 12) & 0xfu; i = (lo >> 11) & 1u; imm3 = (lo >> 8) & 7u; imm8 = lo & 0xffu;
    mw1 = (uint16_t)(0xf240u | (i << 10) | imm4);
    mw2 = (uint16_t)((imm3 << 12) | (12u << 8) | imm8);
    imm4 = (hi >> 12) & 0xfu; i = (hi >> 11) & 1u; imm3 = (hi >> 8) & 7u; imm8 = hi & 0xffu;
    mt1 = (uint16_t)(0xf2c0u | (i << 10) | imm4);
    mt2 = (uint16_t)((imm3 << 12) | (12u << 8) | imm8);
    jmp = use_blx ? 0x47e0u : 0x4760u;
    nop = 0xbf00u;

    out[0]  = (unsigned char)mw1; out[1]  = (unsigned char)(mw1 >> 8);
    out[2]  = (unsigned char)mw2; out[3]  = (unsigned char)(mw2 >> 8);
    out[4]  = (unsigned char)mt1; out[5]  = (unsigned char)(mt1 >> 8);
    out[6]  = (unsigned char)mt2; out[7]  = (unsigned char)(mt2 >> 8);
    out[8]  = (unsigned char)jmp; out[9]  = (unsigned char)(jmp >> 8);
    out[10] = (unsigned char)nop; out[11] = (unsigned char)(nop >> 8);
}

static void build_all_patches(void)
{
    uint32_t pe = (uint32_t)(uintptr_t)&photo_gamma_entry;
    build_movwt_jump(coord_patch,  (uint32_t)(uintptr_t)&stub_entry, 1);
    build_movwt_jump(grid_patch,   (uint32_t)(uintptr_t)&grid_adapter_entry, 0);
    build_movwt_jump(pgamma_patch, (uint32_t)(uintptr_t)&preview_gamma_entry, 0);
    pgamma_patch[12] = 0x00;
    pgamma_patch[13] = 0xbf;
    /* cave at GAMMA_CAVE_VA: ldr.w r12, [pc, #4]; bx r12; nop; .word photo_gamma_entry */
    cave_patch[0]  = 0xdf; cave_patch[1]  = 0xf8; cave_patch[2]  = 0x04; cave_patch[3]  = 0xc0;
    cave_patch[4]  = 0x60; cave_patch[5]  = 0x47; cave_patch[6]  = 0x00; cave_patch[7]  = 0xbf;
    cave_patch[8]  = (unsigned char)(pe);
    cave_patch[9]  = (unsigned char)(pe >> 8);
    cave_patch[10] = (unsigned char)(pe >> 16);
    cave_patch[11] = (unsigned char)(pe >> 24);
}

static void flush_line(unsigned long addr)
{
    __asm__ volatile("mcr p15, 0, %0, c7, c10, 1" :: "r"(addr) : "memory");
}

static void flush_patch_data(void)
{
    flush_line(COORD_VA);
    flush_line(COORD_VA + 11u);
    flush_line(GRID_VA);
    flush_line(GRID_VA + 11u);
    flush_line(GAMMA_CAVE_VA);
    flush_line(GAMMA_CAVE_VA + 11u);
    flush_line(GAMMA_SITE_VA);
    flush_line(PGAMMA_VA);
    flush_line(PGAMMA_VA + 13u);
    __asm__ volatile(".inst 0xf57ff04f" ::: "memory");
    __asm__ volatile("mcr p15, 0, %0, c7, c1, 0" :: "r"(0) : "memory");
    __asm__ volatile(".inst 0xf57ff04f\n\t.inst 0xf57ff06f" ::: "memory");
}

static void write_site(const PatchSite *site, const unsigned char *data)
{
    volatile unsigned char *dest = (volatile unsigned char *)site->address;
    unsigned int i;
    if (site->address == GAMMA_SITE_VA) {
        *(volatile uint32_t *)dest = *(const uint32_t *)data;
        return;
    }
    for (i = 0; i < site->length; i++)
        dest[i] = data[i];
}

static int do_patch_all(void *arg)
{
    static const PatchSite sites[5] = {
        { GAMMA_CAVE_VA, cave_orig, cave_patch, (unsigned int)sizeof(cave_orig) },
        { COORD_VA,      coord_orig, coord_patch, (unsigned int)sizeof(coord_orig) },
        { GRID_VA,       grid_orig, grid_patch, (unsigned int)sizeof(grid_orig) },
        { PGAMMA_VA,     pgamma_orig, pgamma_patch, (unsigned int)sizeof(pgamma_orig) },
        { GAMMA_SITE_VA, (const unsigned char *)&gamma_site_orig,
          (const unsigned char *)&gamma_site_patch, (unsigned int)sizeof(gamma_site_orig) },
    };
    const unsigned int count = 5u;
    unsigned int i, j;

    (void)arg;
    for (i = 0; i < count; i++) {
        if (!bytes_equal((const unsigned char *)sites[i].address, sites[i].original, sites[i].length))
            return -22;
    }

    for (i = 0; i < count; i++) {
        write_site(&sites[i], sites[i].patch);
        if (bytes_equal((const unsigned char *)sites[i].address, sites[i].patch, sites[i].length))
            continue;
        do {
            write_site(&sites[i], sites[i].original);
        } while (i-- != 0u);
        flush_patch_data();
        for (j = 0; j < count; j++) {
            if (!bytes_equal((const unsigned char *)sites[j].address, sites[j].original, sites[j].length))
                return 1;
        }
        return -5;
    }
    flush_patch_data();
    return 0;
}

static void invalidate_instructions(void *arg)
{
    (void)arg;
    __asm__ volatile("mcr p15, 0, %0, c7, c5, 0" :: "r"(0) : "memory");
    __asm__ volatile(".inst 0xf57ff04f\n\t.inst 0xf57ff06f" ::: "memory");
}

long a7r3_write_hook(unsigned int fd,const void *buf,unsigned long count)
{
    long rc;
    if(fd!=FD_GAMMA)return ((long (*)(unsigned int,const void *,unsigned long))(uintptr_t)orig_write)(fd,buf,count);
    if(!buf && !count)return 0x4c35; /* distinguish absent/other modules */
    if(!buf && count==2)return snapshots[generation&1u].sel;
    if(!buf && count==3)return generation;
    if(!buf && count==4)return a7r3_gamma_applied[0]&0x7fffffffu;
    if(!buf && count==5)return a7r3_gamma_applied[1]&0x7fffffffu;
    if(!buf && count==6)return (a7r3_gamma_bypassed[0]+a7r3_gamma_bypassed[1])&0x7fffffffu;
    if(!try_lock_writer())return -16;
    rc=write_bank_packet(buf,count);
    data_barrier();load_busy=0;return rc;
}
int init_module(void)
{
    int ret;
    fn_copy_from_user=(void *)kallsyms_lookup_name("arm_copy_from_user");
    if(!fn_copy_from_user)fn_copy_from_user=(void *)kallsyms_lookup_name("__copy_from_user");
    fn_capable=(void *)kallsyms_lookup_name("capable");
    syscall_table=(uint32_t *)kallsyms_lookup_name("sys_call_table");
    if(!fn_capable || !fn_copy_from_user || !syscall_table || !syscall_table[4])return -38;
    orig_write=syscall_table[4];publish_off(13);build_all_patches();
    ret=stop_machine(do_patch_all,0,0);on_each_cpu(invalidate_instructions,0,1);
    if(ret){printk("r3_five_mvp: patch/rollback error %d\n",ret);return ret<0?ret:0;}
    data_barrier();syscall_table[4]=(uint32_t)(uintptr_t)&a7r3_write_hook;
    flush_line((unsigned long)&syscall_table[4]);data_barrier();
    printk("r3_five_mvp: five looks, initially OFF\n");return 0;
}
