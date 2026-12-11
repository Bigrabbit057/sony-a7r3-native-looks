#ifndef R3_OVERLAY_CORE_H
#define R3_OVERLAY_CORE_H

#include <stdint.h>

/* Prototype only: no loader, USB transport, memory writer, startup hook or
 * camera address binding. All functions must be invoked on the verified UI
 * thread by a separately validated dispatcher. This ABI is ARM32 soft-float. */
#define R3_OVERLAY_ABI 0x52335532u

enum r3_overlay_phase { R3_EMPTY, R3_VISIBLE, R3_HIDDEN, R3_FAILED };
enum r3_overlay_command { R3_SHOW = 1, R3_CLOSE = 2, R3_TICK = 3 };
enum r3_overlay_result {
    R3_OK, R3_BAD_ARGUMENT, R3_WRONG_CONTEXT, R3_ID_BUSY,
    R3_CREATE_FAILED, R3_BAD_OBJECT, R3_ALLOC_FAILED, R3_RETIRED
};

struct r3_vector2 { float x, y; };

struct r3_overlay_api {
    uint32_t abi;
    uint32_t (*current_tid)(void);
    /* Both lookups return an untyped object for ANY matching ID. Typed
     * WidgetSystem::getLayer alone is insufficient (see lifecycle audit). */
    void *(*find_layer_any)(void *, const uint32_t *);
    void *(*find_screen_any)(void *, uint32_t);
    void *(*create_layer)(void *, const uint32_t *);
    void *(*allocate)(uint32_t);
    void (*panel_ctor)(void *);
    void (*set_active)(void *, uint32_t);
    void (*set_clear)(void *, uint32_t);
    void (*set_animate)(void *, uint32_t);
    /* The Layer's dummy root Widget has a detached graphics node. Attach to
     * the Layer ID so native code also joins the Screen's graphics tree. */
    void (*set_layer)(void *, const uint32_t *);
    void (*set_position)(void *, const struct r3_vector2 *);
    void (*set_size)(void *, float, float);
    void (*set_color)(void *, const uint8_t *);
    void *widget_system;
    void *screen_map;
    uint32_t layer_vptr, root_vptr, screen_vptr, panel_vptr;
};

struct r3_overlay_state {
    uint32_t abi, phase, ui_tid, session_cookie, layer_id;
    uint32_t shown_at_ms, lifetime_ms;
    void *layer, *root, *screen, *panel;
};

/* Caller must zero the state, then supply the verified UI TID, a fresh
 * session cookie and an ID absent in both namespaces. The memory behind
 * state/API/objects remains alive until process exit. No callback is installed.
 * session_cookie is a caller consistency token, not device identity proof.
 * now_ms is a monotonic uint32 clock; dispatch at least once per lifetime_ms.
 */
uint32_t r3_overlay_step(struct r3_overlay_state *, const struct r3_overlay_api *,
                         uint32_t command, uint32_t session_cookie, uint32_t now_ms);
#endif
