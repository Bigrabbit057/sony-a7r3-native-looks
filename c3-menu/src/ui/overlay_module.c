/* R3 experimental selection adapter; native menu requests on explicit confirm.
 * Exact libObj SHA and current process/thread identity are host prerequisites.
 * No unload: Sony retains widget and callback references until process exit.
 */
#include "overlay_core.h"

typedef uint32_t u32;
typedef void (*ctor_fn)(void *);
typedef void (*layer_fn)(void *, const u32 *);
typedef void (*unary_fn)(void *);
typedef void *(*instance_fn)(void);
typedef u32 (*id_fn)(const char *);

/* Host writes command/delay/visible first, request_seq LAST. Only one request
 * may be outstanding. All fields are aligned 32-bit words. UI owns outputs. */
struct r3_ui_control {
    u32 magic, version, cookie, tid;
    volatile u32 request_seq, command, delay_ms, visible_ms;
    volatile u32 accepted_seq, completed_seq, result, phase;
    volatile u32 ticks, now_ms, init_stage, stopped;
    volatile u32 layer, panel, ticker, ticker_layer;
};
__attribute__((visibility("default")))
struct r3_ui_control r3_ui_control_v1;

static struct r3_overlay_api api;
static struct r3_overlay_state state;
static u32 ticker_vtable[42];
static void *ticker, *ticker_layer;
static u32 ticker_id, arm_time, pending_command, pending_delay, last_tick;
static u32 attached;
static unary_fn move_last;
typedef void (*input_callback_fn)(int, const u32 *);
static input_callback_fn original_callback;
static void *keys;
static u32 native_base, last_key_poll;
static volatile u32 toggle_seq, c3_down;
static u32 handled_toggle_seq;
static volatile u32 *callback_cell;
static volatile u32 lifecycle_waiting;
static u32 input_id=2, navigation_id=4;
/* v1 counts visible UI checks in field 2 from this version onward. */
/* Status/sequence fields are written by the input callback. UI counters and
 * lifecycle remain UI-thread-owned; native event forwarding is unchanged. */
__attribute__((visibility("default")))
volatile u32 r3_ui_input_v1[6]; /* event, status, polls, closes, errors, instance */
__attribute__((visibility("default")))
volatile u32 r3_ui_events_v1[12];
/* magic, version, installed, calls, C3 events, rising edges, close ms, show ms,
 * max UI tick gap, original callback, callback cell, last raw C3 status */
typedef void (*text_fn)(void *, const char *);
typedef void (*font_fn)(void *, u32);
static ctor_fn label_ctor;
static text_fn set_text;
static font_fn set_font;
static void (*label_size)(void *, float, float);
static void (*set_scale)(void *, const struct r3_vector2 *);
static void *labels[5];
__attribute__((visibility("default")))
volatile u32 r3_ui_text_v1[9]; /* magic, version, ready, error, five labels */

static u32 gettid(void)
{
    register u32 r0 __asm__("r0");
    register u32 r7 __asm__("r7") = 224;
    __asm__ volatile("svc #0" : "=r"(r0) : "r"(r7) : "memory", "cc");
    return r0;
}

static int clock_ms(u32 *value)
{
    u32 ts[2] = {0, 0};
    register u32 r0 __asm__("r0") = 1;
    register u32 r1 __asm__("r1") = (u32)ts;
    register u32 r7 __asm__("r7") = 263;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r7) : "memory", "cc");
    if (r0 || ts[1] >= 1000000000u) return 0;
    *value = ts[0] * 1000u + ts[1] / 1000000u;
    return 1;
}

static void barrier(void) { __asm__ volatile("dmb ish" ::: "memory"); }
static u32 word(const void *p, u32 off) { return *(const u32 *)((const char *)p + off); }
static int aligned(const void *p) { return (u32)p >= 0x10000u && !((u32)p & 3u); }
static int life_sys(u32 n,u32 a,u32 b,u32 c);

#include "overlay_selection.inc"

static void input_callback(int id, const u32 *event)
{
    u32 was_down;
    __sync_fetch_and_add(&r3_ui_events_v1[3],1);
    if ((u32)id==input_id && aligned(event) && event[0]==0x150103e0u && event[2]<=1u) {
        __sync_fetch_and_add(&r3_ui_events_v1[4],1);
        r3_ui_events_v1[11]=event[2];
        r3_ui_input_v1[1]=event[2];
        was_down=__sync_lock_test_and_set(&c3_down,event[2]);
        if (event[2] && !was_down && !r3_ui_control_v1.stopped && !lifecycle_waiting) {
            __sync_fetch_and_add(&toggle_seq,1);
            __sync_fetch_and_add(&r3_ui_events_v1[5],1);
        }
    }
    if ((u32)id==input_id && aligned(event) && event[2]==1 &&
        (event[0]==0x15010110u || event[0]==0x15010020u ||
         event[0]==0x15010250u || event[0]==0x150102b0u ||
         event[0]==0x15010030u)) {
        input_visible=0;barrier();__sync_fetch_and_add(&dismiss_seq,1);
    }
    /* Every event, including unrelated keys, reaches the original exactly
     * once with unchanged arguments. No UI calls or timing syscalls here. */
    original_callback(id,event);
}

static u32 prepare_text(void)
{
    /* First five entries sampled from a live R3 GEN_Label. The final entry
     * was a view-specific override; leave it absent, as in a new label.
     * R3's adjacent embedded GEN_Label members have a 0x370-byte stride. */
    static const u32 attributes[6] = {0x02076000,0x0207a012,0x0207a000,
                                     0x02066027,0x02076002,0xffffffff};
    static const char *const texts[5] = {"R3 LOOKS  C3:CLOSE", "  Standard",
                                        "  CC   Classic Chrome", "  RVP  Velvia", "  NC   Classic Neg."};
    static const struct r3_vector2 positions[5] = {
        {48.0f,40.0f},{48.0f,88.0f},{48.0f,136.0f},{48.0f,184.0f},{48.0f,232.0f}};
    static const struct r3_vector2 scale = {1.5f,1.5f};
    static const uint8_t background[4] = {24,24,24,255};
    u32 i,j,rc=R3_OK;
    if (r3_ui_text_v1[2]) return R3_OK;
    r3_ui_text_v1[0]=0x54583352u;r3_ui_text_v1[1]=1;
    api.set_active(state.layer,0);
    api.set_size(state.panel,520.0f,272.0f);
    api.set_color(state.panel,background);
    for (i=0;i<5;i++) {
        labels[i]=api.allocate(0x370);
        if (!aligned(labels[i])) {rc=R3_ALLOC_FAILED;break;}
        for (j=0;j<0x370/4;j++) ((u32 *)labels[i])[j]=0;
        label_ctor(labels[i]);
        if (word(labels[i],0)!=native_base+0x11eab90) {rc=R3_BAD_OBJECT;break;}
        for (j=0;j<6;j++) *(u32 *)((char *)labels[i]+0x2b4+j*4)=attributes[j];
        set_font(labels[i],attributes[0]);
        if (!word(labels[i],0x1f4)) {rc=R3_BAD_OBJECT;break;}
        api.set_animate(labels[i],0);
        api.set_layer(labels[i],&state.layer_id);
        api.set_position(labels[i],&positions[i]);
        set_scale(labels[i],&scale);
        label_size(labels[i],328.0f,30.0f);
        set_text(labels[i],texts[i]);
        r3_ui_text_v1[4+i]=(u32)labels[i];
    }
    r3_ui_text_v1[3]=rc;
    if (rc) {
        r3_overlay_step(&state,&api,R3_CLOSE,state.session_cookie,0);
        return rc;
    }
    r3_ui_text_v1[2]=1;
    api.set_active(state.layer,1);
    return R3_OK;
}

static void publish(u32 result)
{
    r3_ui_control_v1.result = result;
    r3_ui_control_v1.phase = state.phase;
    r3_ui_control_v1.layer = (u32)state.layer;
    r3_ui_control_v1.panel = (u32)state.panel;
    if(state.phase!=R3_VISIBLE)input_visible=0;
    barrier();
}

#include "overlay_lifecycle.inc"

static void tick(void *self)
{
    u32 now = 0, seq, command, delay, visible, rc;
    if (!attached || r3_ui_control_v1.stopped) return;
    if (self != ticker || gettid() != state.ui_tid) {
        input_visible=0;
        r3_ui_control_v1.result = R3_WRONG_CONTEXT;
        r3_ui_control_v1.stopped = 1;
        return; /* No native calls from an unexpected thread. */
    }
    if (!clock_ms(&now)) {
        publish(r3_overlay_step(&state, &api, R3_CLOSE, state.session_cookie, 0));
        r3_ui_control_v1.stopped = 1;
        return;
    }
    if ((u32)(now - last_tick) < 16u) return;
    if (last_tick && now-last_tick>r3_ui_events_v1[8]) r3_ui_events_v1[8]=now-last_tick;
    last_tick = now;
    r3_ui_control_v1.ticks++;
    r3_ui_control_v1.now_ms = now;
    if (navigation_fault) {
        r3_ui_input_v1[4]++;
        publish(r3_overlay_step(&state,&api,R3_CLOSE,state.session_cookie,now));
        r3_ui_control_v1.stopped=1;return;
    }
    if (!lifecycle_tick(now)) return;
    r3_ui_input_v1[2]++;
    seq=dismiss_seq;barrier();
    if(seq!=handled_dismiss_seq) {
        handled_dismiss_seq=seq;handled_toggle_seq=toggle_seq;
        pending_command=0;r3_ui_selection_v1[13]++;
        r3_ui_control_v1.completed_seq=r3_ui_control_v1.accepted_seq;
        publish(r3_overlay_step(&state,&api,R3_CLOSE,state.session_cookie,now));
        return;
    }
    seq=toggle_seq;barrier();
    if(seq!=handled_toggle_seq) {
        u32 changes=seq-handled_toggle_seq;
        handled_toggle_seq=seq;
        pending_command=0;
        r3_ui_control_v1.completed_seq=r3_ui_control_v1.accepted_seq;
        if(changes&1u) {
            if(state.phase==R3_VISIBLE) {
                r3_ui_input_v1[3]++;last_key_poll=now;r3_ui_events_v1[6]=now;
                rc=r3_overlay_step(&state,&api,R3_CLOSE,state.session_cookie,now);
            } else {
                state.lifetime_ms=10000;
                rc=r3_overlay_step(&state,&api,R3_SHOW,state.session_cookie,now);
                if(!rc)rc=prepare_text();
                if(!rc)move_last(state.layer);
                if(!rc)selection_begin();
                r3_ui_events_v1[7]=now;r3_ui_events_v1[6]=0;
            }
            publish(rc);if(rc)r3_ui_control_v1.stopped=1;return;
        }
    }
    rc = r3_overlay_step(&state, &api, R3_TICK, state.session_cookie, now);
    if (rc) { publish(rc); r3_ui_control_v1.stopped = 1; return; }
    if(state.phase!=R3_VISIBLE)input_visible=0;
    selection_tick(now);

    seq = r3_ui_control_v1.request_seq;
    barrier();
    if (seq != r3_ui_control_v1.accepted_seq) {
        command = r3_ui_control_v1.command;
        delay = r3_ui_control_v1.delay_ms;
        visible = r3_ui_control_v1.visible_ms;
        barrier();
        if (seq != r3_ui_control_v1.request_seq) return;
        pending_command = 0;
        if ((command != R3_SHOW && command != R3_CLOSE) || delay > 120000u ||
            visible < 100u || visible > 10000u || (command == R3_CLOSE && delay)) {
            publish(R3_BAD_ARGUMENT);
            r3_ui_control_v1.accepted_seq = r3_ui_control_v1.completed_seq = seq;
            return;
        }
        state.lifetime_ms = visible;
        pending_command = command;
        pending_delay = delay;
        arm_time = now;
        r3_ui_control_v1.accepted_seq = seq;
    }
    if (pending_command && (u32)(now - arm_time) >= pending_delay) {
        u32 was_visible=state.phase==R3_VISIBLE;
        rc = r3_overlay_step(&state, &api, pending_command, state.session_cookie, now);
        if (!rc && pending_command == R3_SHOW) rc = prepare_text();
        if (!rc && pending_command == R3_SHOW) move_last(state.layer);
        if (!rc && pending_command == R3_SHOW && !was_visible) selection_begin();
        if (!rc && pending_command==R3_SHOW && !was_visible) {
            r3_ui_events_v1[7]=now;r3_ui_events_v1[6]=0;
        }
        pending_command = 0;
        publish(rc);
        r3_ui_control_v1.completed_seq = r3_ui_control_v1.accepted_seq;
        if (rc) r3_ui_control_v1.stopped = 1;
    } else publish(R3_OK);
}

/* Must be called once on the verified Appframework thread. Native offsets
 * below refer only to the pinned R3 3.10 libObj image, not A7C/A6400 offsets. */
__attribute__((visibility("default")))
int r3_ui_attach_v1(u32 base, u32 tid, u32 cookie, u32 expected_callback)
{
    u32 i, *original;
    void *graphics;
    ctor_fn widget_ctor;
    layer_fn set_layer;
    id_fn make_id;
    if (attached || r3_ui_control_v1.init_stage || !cookie || gettid() != tid ||
        base < 0x10000u || (base & 4095u) || base > 0x60000000u) return -1;
    view_base=expected_callback-0x287e85;
    if(view_base<0x10000u || (view_base&4095u) || view_base>0x60000000u)return -9;
    keys = (void *)word((void *)base, 0x12d4ee8);
    if (!aligned(keys) || word(keys, 0) != base + 0x12058a0) return -8;
    {
        void *node=(void *)word(keys,0x9c);
        for(i=0;i<64 && aligned(node);i++,node=(void *)word(node,0)) {
            if(word(node,0x14)==2) {
                if(word(node,4)!=(u32)keys || word(node,0x1c)!=expected_callback)return -9;
                callback_cell=(volatile u32 *)((char *)node+0x1c);
            }
            if(word(node,0x14)==4) {
                if(word(node,4)!=(u32)keys || word(node,0x1c)!=view_base+0x287cc5)return -9;
                navigation_cell=(volatile u32 *)((char *)node+0x1c);
            }
            if(word(node,0x1c)==expected_callback && word(node,0x28)==4) {
                const u32 *entries=(const u32 *)word(node,0x2c);
                static const u32 keycodes[4]={3,0x30,0x1af,0x15};
                u32 j;
                if(!aligned(entries) || word(node,4)!=(u32)keys)return -9;
                for(j=0;j<4;j++) {
                    if(entries[j*17]!=keycodes[j] || entries[j*17+1]!=0x15010070u+j*16 ||
                       entries[j*17+3]!=0x15010070u+j*16 || entries[j*17+5])return -9;
                }
                if(direction_cell || word(node,0x14)==2 || word(node,0x14)==4)return -9;
                direction_cell=(volatile u32 *)((char *)node+0x1c);direction_id=word(node,0x14);
            }
            if(callback_cell && navigation_cell && direction_cell)break;
        }
        if(!callback_cell || !navigation_cell || !direction_cell)return -9;
    }
    original_callback=(input_callback_fn)expected_callback;
    original_navigation=(input_callback_fn)(view_base+0x287cc5);
    backup_read=(__typeof__(backup_read))(base+0x4062d1);
    native_select=(__typeof__(native_select))(view_base+0x411139);
    r3_ui_selection_v1[0]=0x53563352u;r3_ui_selection_v1[1]=2;
    r3_ui_modes_v1[0]=0x4d583352u;r3_ui_modes_v1[1]=1;
    r3_ui_modes_v1[2]=r3_ui_modes_v1[3]=r3_ui_modes_v1[4]=0xffffffffu;
    r3_ui_selection_v1[15]=(u32)original_navigation;
    r3_ui_selection_v1[16]=(u32)navigation_cell;
    native_base = base;
    set_scale = (__typeof__(set_scale))(base + 0x5c9039);
    label_ctor = (ctor_fn)(base + 0x3b9add);
    set_font = (font_fn)(base + 0x3b97f9);
    set_text = (text_fn)(base + 0x3b9717);
    label_size = (__typeof__(label_size))(base + 0x3ba129);
    r3_ui_input_v1[0] = 0x150103e0;
    r3_ui_input_v1[5] = (u32)keys;
    r3_ui_control_v1.magic = 0x49553352u;
    r3_ui_control_v1.version = 1;
    r3_ui_control_v1.cookie = cookie;
    r3_ui_control_v1.tid = tid;
    r3_ui_control_v1.init_stage = 1;
    api.abi = R3_OVERLAY_ABI;
    api.current_tid = gettid;
#define BIND(field, offset) api.field = (__typeof__(api.field))(base + (offset))
    BIND(find_layer_any, 0x5ce589);
    BIND(find_screen_any, 0x5c8551);
    BIND(create_layer, 0x5ccad1);
    BIND(allocate, 0xfe674); /* ARM malloc PLT, no Thumb bit. */
    BIND(panel_ctor, 0x4029dd);
    BIND(set_active, 0x5cacb7);
    BIND(set_clear, 0x5cace1);
    BIND(set_animate, 0x5e24d9);
    BIND(set_layer, 0x5c9095);
    BIND(set_position, 0x5c8fe5);
    BIND(set_size, 0x402e1f);
    BIND(set_color, 0x402915);
#undef BIND
    api.widget_system = ((instance_fn)(base + 0x5cc8b9))();
    graphics = ((instance_fn)(base + 0x5c7b71))();
    if (!aligned(api.widget_system) || !aligned(graphics)) return -2;
    api.screen_map = (char *)graphics + 0x3c;
    if (!word(api.screen_map, 0x24)) return -3;
    api.layer_vptr = base + 0x11fa350;
    api.root_vptr = base + 0x11fa1f0;
    api.screen_vptr = base + 0x11fa390;
    api.panel_vptr = base + 0x11f0690;
    make_id = (id_fn)(base + 0x61a4cd);
    move_last = (unary_fn)(base + 0x5dceb9);
    widget_ctor = (ctor_fn)(base + 0x5c9135);
    set_layer = (layer_fn)(base + 0x5c9095);
    state.abi = R3_OVERLAY_ABI;
    state.ui_tid = tid;
    state.session_cookie = cookie;
    state.lifetime_ms = 5000;
    state.layer_id = make_id("R3_UI_TRIAL_PANEL_20261204");
    ticker_id = make_id("R3_UI_TRIAL_TICK_20261204");
    if (!state.layer_id || !ticker_id || state.layer_id == ticker_id ||
        api.find_layer_any(api.widget_system, &state.layer_id) ||
        api.find_layer_any(api.widget_system, &ticker_id) ||
        api.find_screen_any(api.screen_map, state.layer_id) ||
        api.find_screen_any(api.screen_map, ticker_id)) return -4;
    r3_ui_control_v1.init_stage = 2;
    ticker = api.allocate(0x13c);
    if (!aligned(ticker)) return -5;
    for (i = 0; i < 0x13c / 4; i++) ((u32 *)ticker)[i] = 0;
    widget_ctor(ticker);
    original = *(u32 **)ticker;
    if ((u32)original != api.root_vptr || original[32] != base + 0x5e217b) return -6;
    for (i = 0; i < 42; i++) ticker_vtable[i] = original[(int)i - 2];
    ticker_vtable[34] = (u32)tick;
    *(u32 **)ticker = ticker_vtable + 2;
    ticker_layer = api.create_layer(api.widget_system, &ticker_id);
    if (!aligned(ticker_layer) || word(ticker_layer, 0) != api.layer_vptr ||
        word(ticker_layer, 4) != ticker_id) return -7;
    api.set_active(ticker_layer, 0);
    api.set_clear(ticker_layer, 0);
    set_layer(ticker, &ticker_id);
    r3_ui_control_v1.ticker = (u32)ticker;
    r3_ui_control_v1.ticker_layer = (u32)ticker_layer;
    r3_ui_control_v1.visible_ms = state.lifetime_ms;
    r3_ui_control_v1.init_stage = 3;
    r3_ui_events_v1[0]=0x45563352u;r3_ui_events_v1[1]=1;
    r3_ui_events_v1[9]=expected_callback;r3_ui_events_v1[10]=(u32)callback_cell;
    barrier();
    if(!__sync_bool_compare_and_swap(callback_cell,expected_callback,(u32)input_callback)) {
        r3_ui_control_v1.stopped=1;return -9;
    }
    if(!__sync_bool_compare_and_swap(navigation_cell,(u32)original_navigation,(u32)navigation_callback)) {
        __sync_bool_compare_and_swap(callback_cell,(u32)input_callback,expected_callback);
        r3_ui_control_v1.stopped=1;return -9;
    }
    if(!__sync_bool_compare_and_swap(direction_cell,expected_callback,(u32)navigation_callback)) {
        __sync_bool_compare_and_swap(navigation_cell,(u32)navigation_callback,(u32)original_navigation);
        __sync_bool_compare_and_swap(callback_cell,(u32)input_callback,expected_callback);
        r3_ui_control_v1.stopped=1;return -9;
    }
    r3_ui_events_v1[2]=1;
    attached = 1;
    api.set_active(ticker_layer, 1);
    api.set_animate(ticker, 1);
    r3_ui_control_v1.init_stage = 4;
    return 0;
}
