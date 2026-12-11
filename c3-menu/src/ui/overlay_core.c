#include "overlay_core.h"

typedef char require_arm32_pointer[(sizeof(void *) == 4) ? 1 : -1];

static uint32_t word(const void *p, uint32_t offset)
{
    return *(const uint32_t *)((const uint8_t *)p + offset);
}

static int aligned(const void *p)
{
    return (uint32_t)p >= 0x10000u && (((uint32_t)p & 3u) == 0);
}

static int api_valid(const struct r3_overlay_api *a)
{
    return a && a->abi == R3_OVERLAY_ABI && a->current_tid &&
        a->find_layer_any && a->find_screen_any && a->create_layer &&
        a->allocate && a->panel_ctor && a->set_active && a->set_clear &&
        a->set_animate && a->set_layer && a->set_position && a->set_size &&
        a->set_color && aligned(a->widget_system) && aligned(a->screen_map) &&
        a->layer_vptr && a->root_vptr && a->screen_vptr && a->panel_vptr;
}

/* The caller must have validated that all these ranges belong to live objects
 * in this process. Numeric alignment and vptr checks do not make arbitrary
 * memory safe to dereference, and cannot replace the runtime preflight. */
static int layer_valid(struct r3_overlay_state *s, const struct r3_overlay_api *a)
{
    void *root, *screen;
    if (!aligned(s->layer) || word(s->layer, 0) != a->layer_vptr ||
        word(s->layer, 4) != s->layer_id) return 0;
    screen = (void *)word(s->layer, 0x34);
    root = (void *)word(s->layer, 0x38);
    if (!aligned(screen) || !aligned(root) ||
        word(screen, 0) != a->screen_vptr || word(root, 0) != a->root_vptr ||
        word(root, 0x28) != s->layer_id) return 0;
    if ((s->root && s->root != root) || (s->screen && s->screen != screen)) return 0;
    s->root = root;
    s->screen = screen;
    return 1;
}

static uint32_t hide(struct r3_overlay_state *s, const struct r3_overlay_api *a)
{
    if (s->phase != R3_VISIBLE) return R3_OK;
    if (!layer_valid(s, a) || !aligned(s->panel) ||
        word(s->panel, 0) != a->panel_vptr) {
        s->phase = R3_FAILED;
        return R3_BAD_OBJECT;
    }
    a->set_animate(s->panel, 0);
    a->set_active(s->layer, 0);
    s->phase = R3_HIDDEN;
    return R3_OK;
}

uint32_t r3_overlay_step(struct r3_overlay_state *s, const struct r3_overlay_api *a,
                         uint32_t command, uint32_t session_cookie, uint32_t now_ms)
{
    static const uint8_t white[4] = {255, 255, 255, 255};
    static const struct r3_vector2 position = {32.0f, 24.0f};
    if (!s || !api_valid(a) || s->abi != R3_OVERLAY_ABI ||
        s->phase > R3_FAILED || s->ui_tid < 2 || s->ui_tid >= 65536 ||
        !s->session_cookie || !s->layer_id ||
        s->lifetime_ms < 100 || s->lifetime_ms > 10000 ||
        command < R3_SHOW || command > R3_TICK) return R3_BAD_ARGUMENT;
    if (session_cookie != s->session_cookie || a->current_tid() != s->ui_tid)
        return R3_WRONG_CONTEXT;
    if (s->phase == R3_FAILED) return R3_RETIRED;
    if (command == R3_CLOSE) return hide(s, a);
    if (command == R3_TICK) {
        if (s->phase == R3_VISIBLE && (uint32_t)(now_ms - s->shown_at_ms) >= s->lifetime_ms)
            return hide(s, a);
        return R3_OK;
    }
    /* A repeated SHOW does not postpone expiry or create duplicate objects. */
    if (s->phase == R3_VISIBLE) return R3_OK;
    if (s->phase == R3_EMPTY) {
        if (s->layer || s->root || s->screen || s->panel) return R3_BAD_ARGUMENT;
        if (a->find_layer_any(a->widget_system, &s->layer_id) ||
            a->find_screen_any(a->screen_map, s->layer_id)) return R3_ID_BUSY;
        /* Native createLayer is NOT failure-atomic. Its inner error handlers
         * or null-root fault may never return here (lifecycle proof.json).
         * This prototype does not promise recovery from those native faults. */
        s->layer = a->create_layer(a->widget_system, &s->layer_id);
        if (!s->layer) { s->phase = R3_FAILED; return R3_CREATE_FAILED; }
        if (!layer_valid(s, a)) { s->phase = R3_FAILED; return R3_BAD_OBJECT; }
        a->set_active(s->layer, 0);
        a->set_clear(s->layer, 0);
        s->panel = a->allocate(0x1fc);
        if (!s->panel) { s->phase = R3_FAILED; return R3_ALLOC_FAILED; }
        if (!aligned(s->panel)) { s->phase = R3_FAILED; return R3_BAD_OBJECT; }
        a->panel_ctor(s->panel);
        if (word(s->panel, 0) != a->panel_vptr) {
            s->phase = R3_FAILED;
            return R3_BAD_OBJECT;
        }
        a->set_animate(s->panel, 0);
        a->set_layer(s->panel, &s->layer_id);
        a->set_position(s->panel, &position);
        a->set_size(s->panel, 160.0f, 64.0f);
        a->set_color(s->panel, white);
    } else {
        if (!layer_valid(s, a) || !aligned(s->panel) ||
            word(s->panel, 0) != a->panel_vptr) {
            s->phase = R3_FAILED;
            return R3_BAD_OBJECT;
        }
    }
    a->set_active(s->layer, 1);
    s->shown_at_ms = now_ms;
    s->phase = R3_VISIBLE;
    return R3_OK;
}
