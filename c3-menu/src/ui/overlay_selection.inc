/* Included by overlay_module.c. UI owns selection and native calls; the input
 * callback only owns short gesture bookkeeping and a bounded event queue.
 * Scope: photo P/A/S/M, PP off, exact installed CC/RVP slot identities.
 */
static input_callback_fn original_navigation;
static volatile u32 *navigation_cell;
static volatile u32 *direction_cell;
static u32 direction_id;
static u32 view_base;
static int (*backup_read)(u32, void *);
static int (*native_select)(void *, int, int, int, int, int);
static volatile u32 input_visible, navigation_lock, navigation_fault;
static volatile u32 dismiss_seq;
static u32 handled_dismiss_seq;
static u32 navigation_down[6], navigation_owned[6];
static u32 navigation_queue[16], navigation_epoch[16];
static volatile u32 navigation_write, navigation_read;
static volatile u32 selection_epoch;
static u32 selection_cursor, selection_pending, selection_started;
static u32 selection_poll;
static u32 selection_mode, pending_mode, mode_poll;
__attribute__((visibility("default")))
volatile u32 r3_ui_modes_v1[16];
/* magic/version, native scene/movie/aux, read failures, mode changes, rejected
 * scenes, submitted[P,A,S,M], settings-matched[P,A,S,M]. No physical writes. */
__attribute__((visibility("default")))
volatile u32 r3_ui_selection_v1[24];
/* magic/version, cursor, epoch, requested, submitted, settings matched, pending,
 * target, read failures, rejected, navigation calls, consumed, dismissals,
 * queue fault, native nav callback/cell, current style/slot/PP/mode,
 * last nav event/status, timeout count. Matching settings is not ISP evidence. */


/* Five-look prototype. GPL-3.0. Submit only on this UI thread, after native
 * settings confirmation. Users must wait for capture/buffer/card completion. */
__attribute__((visibility("default"))) volatile u32 r3_ui_gamma_v1[8];
/* magic, version, selected slot, successful applies, failures, last result,
 * module present, successful OFF requests. */
static u32 gamma_packet[514];
static int gamma_probe(void)
{
    int ready=life_sys(4,0x7e64,0,0)==0x4c35;
    r3_ui_gamma_v1[0]=0x47335233;r3_ui_gamma_v1[1]=1;
    r3_ui_gamma_v1[6]=ready;return ready;
}
static int gamma_off(void)
{
    int rc;
    if(!gamma_probe())return 1; /* OFF is harmless if the backend is absent */
    rc=life_sys(4,0x7e64,0,1);r3_ui_gamma_v1[5]=(u32)rc;
    if(rc){r3_ui_gamma_v1[4]++;return 0;}
    r3_ui_gamma_v1[2]=0;r3_ui_gamma_v1[7]++;return 1;
}
static int gamma_apply(u32 slot)
{
    int fd,got,rc;u32 *p=(u32 *)gamma_packet;
    if(!slot)return gamma_off();
    if(slot>7 || !gamma_probe())goto failed;
    fd=life_sys(5,(u32)"/tmp_bt/r3-five-looks.bin",0,0);
    if(fd<0)goto failed;
    got=-1;
    if(life_sys(19,fd,slot*2056,0)==(int)(slot*2056))
        got=life_sys(3,fd,(u32)gamma_packet,sizeof(gamma_packet));
    rc=life_sys(6,fd,0,0);
    if(rc || got!=sizeof(gamma_packet) || p[0]!=slot || p[1]!=13 || p[2] || p[3]!=1)goto failed;
    rc=life_sys(4,0x7e64,(u32)gamma_packet,sizeof(gamma_packet));
    r3_ui_gamma_v1[5]=(u32)rc;
    if(rc)goto failed;
    r3_ui_gamma_v1[2]=slot;r3_ui_gamma_v1[3]++;return 1;
failed:
    r3_ui_gamma_v1[4]++;gamma_off();return 0;
}

static void selection_render(const char *title)
{
    static const char *const text[8][2] = {
        {"  Standard", "> Standard"},
        {"  CC   Classic Chrome", "> CC   Classic Chrome"},
        {"  RVP  Velvia", "> RVP  Velvia"},
        {"  NC   Classic Neg.", "> NC   Classic Neg."},
        {"  GR Positive Film", "> GR Positive Film"},
        {"  GR Vivid", "> GR Vivid"},
        {"  USER COLOR", "> USER COLOR"},
        {"  GOLD 200", "> GOLD 200"}};
    u32 i,start=selection_cursor<4?0:selection_cursor-3;
    if (!r3_ui_text_v1[2]) return;
    set_text(labels[0], title);
    for (i=0;i<4;i++) set_text(labels[i+1],text[start+i][start+i==selection_cursor]);
    r3_ui_selection_v1[2]=selection_cursor;
}

static int read_byte(u32 property, u32 *value)
{
    u32 raw=0xa5a5a5a5u;
    if (backup_read(property,&raw)!=0 || raw==0xa5a5a5a5u || (raw&0xffffff00u)!=0xa5a5a500u) {
        r3_ui_selection_v1[9]++;return 0;
    }
    *value=raw&255u;return 1;
}

static int read_scene(u32 *mode)
{
    u32 first[3],second[3],i;int fd,ok=1;
    r3_ui_modes_v1[0]=0x4d583352u;r3_ui_modes_v1[1]=1;
    /* Proven native receiver source: scene+movie+aux. 0x01070019 is WHITE
     * BALANCE, not exposure mode. Never gate PASM using that backup property.
     * This source is also used by the existing color boot-rebuild worker. */
    fd=life_sys(5,(u32)"/dev/mem",4096,0); /* O_RDONLY | O_SYNC */
    if(fd<0)ok=0;
    else {
        if(life_sys(19,fd,0x045f8124,0)!=0x045f8124 ||
           life_sys(3,fd,(u32)first,12)!=12 ||
           life_sys(19,fd,0x045f8124,0)!=0x045f8124 ||
           life_sys(3,fd,(u32)second,12)!=12)ok=0;
        if(life_sys(6,fd,0,0))ok=0;
    }
    if(ok)for(i=0;i<3;i++)if(first[i]!=second[i])ok=0;
    if(!ok){r3_ui_modes_v1[5]++;return 0;}
    for(i=0;i<3;i++)r3_ui_modes_v1[2+i]=first[i];
    if(first[0]>3 || first[1]){r3_ui_modes_v1[7]++;return 0;}
    *mode=first[0];return 1;
}

static int selection_guard(void)
{
    u32 pp,mode,style,slot,locked;
    if (!read_scene(&mode) || !read_byte(0x0107031c,&pp) ||
        !read_byte(0x01070175,&style) || !read_byte(0x01070762,&slot) ||
        !read_byte(0x01070861,&locked)) return 0;
    r3_ui_selection_v1[17]=style;r3_ui_selection_v1[18]=slot;
    r3_ui_selection_v1[19]=pp;r3_ui_selection_v1[20]=mode;
    return !pp && !locked;
}

static void selection_begin(void)
{
    u32 slot;
    input_visible=0;barrier();
    selection_epoch++;r3_ui_selection_v1[3]=selection_epoch;
    if (!selection_guard()) {
        selection_render("PHOTO P/A/S/M; PP OFF");return;
    }
    selection_mode=r3_ui_selection_v1[20];mode_poll=0;
    slot=gamma_probe()?(u32)life_sys(4,0x7e64,0,2):0;
    selection_cursor=slot<=7?slot:0;
    selection_render("R3 LOOKS  C3:CLOSE");
    barrier();input_visible=1;
}

static void navigation_callback(int id,const u32 *event)
{
    u32 channel,mask,previous,owned,pressed,w,r,consume=0,action=0;
    input_callback_fn forward=(u32)id==direction_id?original_callback:original_navigation;
    __sync_fetch_and_add(&r3_ui_selection_v1[11],1);
    if (((u32)id!=navigation_id && (u32)id!=direction_id) || !aligned(event)) {forward(id,event);return;}
    if ((u32)id==direction_id && event[2]<=1 && event[0]>=0x15010070u && event[0]<=0x150100a0u && !(event[0]&15u)) {
        channel=2+(event[0]-0x15010070u)/16u;
        mask=event[2]?(1u<<(channel-2)):0;
    } else if ((u32)id==navigation_id && event[0]==0x15070020u && !(event[2]&~0x1f1fu)) {
        channel=0;mask=event[2]&31u;
        if(!mask)mask=(event[2]>>8)&31u;
    } else if ((u32)id==navigation_id && event[0]==0x15010060u && event[2]<=1u) {
        channel=1;mask=event[2]?16:0;
    } else {forward(id,event);return;}
    if (!__sync_bool_compare_and_swap(&navigation_lock,0,1)) {
        navigation_fault=1;r3_ui_selection_v1[14]++;
        /* Never let contention cause a confirm request or a native key press
         * while our menu owns input. The UI will close on the next tick. */
        if (!input_visible) forward(id,event);
        return;
    }
    r3_ui_selection_v1[21]=event[0];r3_ui_selection_v1[22]=event[2];
    previous=navigation_down[channel];owned=navigation_owned[channel];
    navigation_down[channel]=mask;
    if (owned) consume=1;
    else if (!previous && mask && input_visible && !r3_ui_control_v1.stopped) {
        consume=1;navigation_owned[channel]=1;
    }
    if (consume) {
        r3_ui_selection_v1[12]++;
        pressed=mask&~previous;
        if (!mask) navigation_owned[channel]=0;
        if (input_visible && !r3_ui_control_v1.stopped) {
            /* Only unambiguous single presses navigate/confirm. Left/right,
             * diagonals, and hold-repeat events are consumed without action. */
            if (pressed && mask==1) action=1;
            else if (pressed && mask==2) action=2;
            else if (pressed && mask==16) action=3;
            if (action) {
                w=navigation_write;r=navigation_read;barrier();
                if (w-r>=16) {navigation_fault=1;r3_ui_selection_v1[14]++;}
                else {
                    navigation_queue[w&15u]=action;
                    navigation_epoch[w&15u]=selection_epoch;
                    barrier();navigation_write=w+1;
                }
            }
        }
    }
    __sync_lock_release(&navigation_lock);
    if (!consume) forward(id,event);
}


/* Five dynamic records do not require the old NC carrier. */

static void selection_apply(u32 now)
{
    static const u32 css_props[3]={0x01070735,0x01070742,0x0107074f};
    int css[3];u32 i,value,mode;
    if (selection_pending) return;
    r3_ui_selection_v1[4]++;
    if (!selection_guard() || r3_ui_selection_v1[20]!=selection_mode) goto reject;
    for (i=0;i<3;i++) {
        if(!read_byte(css_props[i],&value))goto reject;
        css[i]=(int)(signed char)value;
        if(css[i]!=0)goto reject; /* calibrated Standard base */
    }
    if(!gamma_probe() || !gamma_off())goto reject;
    if(!read_scene(&mode) || mode!=selection_mode)goto reject;
    /* This original handler's entry overwrites incoming r0 before using it.
     * It preserves slot bookkeeping, patched color mapping, and async request.
     * Return 1 means submitted, never that a frame/JPEG has changed. */
    if (native_select(0,0,0,
                      css[0],css[1],css[2])!=1) goto reject;
    r3_ui_selection_v1[5]++;
    pending_mode=mode;r3_ui_modes_v1[8+mode]++;
    selection_pending=1;selection_started=now;selection_poll=now;
    r3_ui_selection_v1[7]=1;r3_ui_selection_v1[8]=selection_cursor;
    selection_render("REQUEST SENT...");return;
reject:
    r3_ui_selection_v1[10]++;
    selection_render("NOT READY / NO CHANGE");
}

static void selection_tick(u32 now)
{
    static const char *const names[8]={"STANDARD SELECTED","CC SELECTED","RVP SELECTED","NC SELECTED","GR POSITIVE SELECTED","GR VIVID SELECTED","USER COLOR SELECTED","GOLD 200 SELECTED"};
    u32 r,w,action,epoch,style,slot,desired,mode,rc;
    if((input_visible || selection_pending) &&
       (now-mode_poll>=100u || navigation_read!=navigation_write)) {
        mode_poll=now;
        if(!read_scene(&mode) || mode!=selection_mode) {
            input_visible=0;selection_pending=0;r3_ui_selection_v1[7]=0;
            selection_epoch++;r3_ui_selection_v1[3]=selection_epoch;
            navigation_read=navigation_write;r3_ui_modes_v1[6]++;
            rc=r3_overlay_step(&state,&api,R3_CLOSE,state.session_cookie,now);
            if(rc)r3_ui_control_v1.stopped=1;
            return;
        }
    }
    if (selection_pending && now-selection_poll>=100u) {
        selection_poll=now;desired=r3_ui_selection_v1[8];
        if(read_byte(0x01070175,&style) && read_byte(0x01070762,&slot) &&
           style==1 && slot==255) {
            if(selection_pending==1 && desired) {
                if(!gamma_apply(desired) || native_select(0,0,0,0,0,0)!=1) {
                    gamma_off();native_select(0,0,0,0,0,0);
                    selection_pending=0;r3_ui_selection_v1[7]=0;
                    selection_render("UNCONFIRMED - CHECK");return;
                }
                selection_pending=2;selection_started=now;return;
            }
            selection_pending=0;r3_ui_selection_v1[7]=0;
            r3_ui_selection_v1[6]++;r3_ui_selection_v1[17]=style;r3_ui_selection_v1[18]=slot;
            r3_ui_modes_v1[12+pending_mode]++;
            selection_cursor=desired;
            if(state.phase==R3_VISIBLE)selection_render(names[desired]);
        } else if(now-selection_started>=3000u) {
            gamma_off();native_select(0,0,0,0,0,0);
            selection_pending=0;r3_ui_selection_v1[7]=0;r3_ui_selection_v1[23]++;
            if(state.phase==R3_VISIBLE)selection_render("UNCONFIRMED - CHECK");
        }
    }
    r=navigation_read;w=navigation_write;barrier();
    while(r!=w) {
        action=navigation_queue[r&15u];epoch=navigation_epoch[r&15u];
        r++;barrier();navigation_read=r;
        if (state.phase!=R3_VISIBLE || !input_visible || epoch!=selection_epoch || selection_pending)continue;
        if(action==1)selection_cursor=(selection_cursor+7)%8;
        else if(action==2)selection_cursor=(selection_cursor+1)%8;
        if(action==3)selection_apply(now);
        else selection_render("R3 LOOKS  C3:CLOSE");
        state.shown_at_ms=now;
    }
}
