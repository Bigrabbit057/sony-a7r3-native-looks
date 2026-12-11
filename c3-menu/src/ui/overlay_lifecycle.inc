/* UI-thread-only warm-resume recovery. Read potentially retired registrations
 * through procfs, never dereference an old list node. No DSO reload or widget
 * allocation here. Foreign callbacks and incomplete tables are never replaced.
 */
__attribute__((visibility("default")))
volatile u32 r3_ui_lifecycle_v1[12];
/* magic, version, waiting, interruptions, rebinds, scans, invalid snapshots,
 * CAS races, last recovery ms, current direction id/cell, graph failures. */
struct input_binding {u32 instance, cell[3], value[3], direction, input, navigation;};
static struct input_binding candidate_binding;
static u32 candidate_since, resume_scan_time, candidate_valid;

static int life_sys(u32 n,u32 a,u32 b,u32 c)
{
    register u32 r0 __asm__("r0")=a;
    register u32 r1 __asm__("r1")=b;
    register u32 r2 __asm__("r2")=c;
    register u32 r7 __asm__("r7")=n;
    __asm__ volatile("svc #0":"+r"(r0):"r"(r1),"r"(r2),"r"(r7):"memory","cc");
    return (int)r0;
}
static int life_read(int fd,u32 address,void *out,u32 size)
{
    if(fd<0 || address<0x10000 || (address&3) || size>0x100 ||
       address>=0x70000000u-size)return 0;
    return life_sys(19,fd,address,0)==(int)address &&
           life_sys(3,fd,(u32)out,size)==(int)size;
}
static int life_word(int fd,u32 address,u32 value)
{u32 got=0;return life_read(fd,address,&got,4) && got==value;}
static int life_open(void)
{return life_sys(5,(u32)"/proc/self/mem",0,0);}
static int binding_equal(const struct input_binding *a,const struct input_binding *b)
{
    u32 i;const u32 *x=(const u32 *)a,*y=(const u32 *)b;
    for(i=0;i<sizeof(*a)/4;i++)if(x[i]!=y[i])return 0;
    return 1;
}
static int life_event(int fd,u32 entries,u32 index,u32 key,u32 event)
{
    u32 v[6];
    return index<256 && entries<0x70000000u-index*68 &&
        life_read(fd,entries+index*68,v,sizeof(v)) &&
        v[0]==key && v[1]==event && v[3]==event && v[5]==0;
}
static int life_scan(int fd,struct input_binding *b)
{
    u32 node,v[12],seen[64],i,j,found=0,head;
    for(i=0;i<sizeof(*b)/4;i++)((u32 *)b)[i]=0;
    if(!life_read(fd,native_base+0x12d4ee8,&b->instance,4) ||
       !life_word(fd,b->instance,native_base+0x12058a0) ||
       !life_read(fd,b->instance+0x9c,&head,4))return 0;
    node=head;
    for(i=0;node && i<64;i++) {
        for(j=0;j<i;j++)if(seen[j]==node)return 0;
        seen[i]=node;
        if(!life_read(fd,node,v,sizeof(v)) || v[1]!=b->instance)return 0;
        if(v[10]>192 && v[10]<=256 &&
           (v[7]==(u32)original_callback || v[7]==(u32)input_callback)) {
            if((found&1) || v[10]<=192 || v[10]>256 ||
               (v[7]!=(u32)original_callback && v[7]!=(u32)input_callback) ||
               !life_event(fd,v[11],192,0x70ec,0x150103e0))return 0;
            b->cell[0]=node+0x1c;b->value[0]=v[7];b->input=v[5];found|=1;
        } else if(v[10]==6 &&
                  (v[7]==(u32)original_navigation || v[7]==(u32)navigation_callback)) {
            if((found&2) || v[10]!=6 ||
               (v[7]!=(u32)original_navigation && v[7]!=(u32)navigation_callback) ||
               !life_event(fd,v[11],1,0x1ac,0x15010060))return 0;
            b->cell[1]=node+0x1c;b->value[1]=v[7];b->navigation=v[5];found|=2;
        } else if(v[10]==4 && (v[7]==(u32)original_callback || v[7]==(u32)navigation_callback)) {
            static const u32 kc[4]={3,0x30,0x1af,0x15};
            if(found&4)return 0;
            for(j=0;j<4;j++)if(!life_event(fd,v[11],j,kc[j],0x15010070+j*16))return 0;
            b->cell[2]=node+0x1c;b->value[2]=v[7];b->direction=v[5];found|=4;
        }
        node=v[0];
    }
    return !node && found==7 && b->input!=b->navigation &&
        b->input!=b->direction && b->navigation!=b->direction &&
        life_word(fd,native_base+0x12d4ee8,b->instance) &&
        life_word(fd,b->instance+0x9c,head);
}
static int life_graph(int fd)
{
    u32 a[15],p;
    if(((instance_fn)(native_base+0x5cc8b9))()!=api.widget_system ||
       api.find_layer_any(api.widget_system,&ticker_id)!=ticker_layer ||
       !life_word(fd,(u32)ticker,(u32)(ticker_vtable+2)) ||
       !life_word(fd,(u32)ticker_layer,api.layer_vptr))return 0;
    if(state.phase==R3_EMPTY)return 1;
    if(api.find_layer_any(api.widget_system,&state.layer_id)!=state.layer ||
       !life_read(fd,(u32)state.layer,a,sizeof(a)) ||
       a[0]!=api.layer_vptr || a[1]!=state.layer_id ||
       a[13]!=(u32)state.screen || a[14]!=(u32)state.root ||
       !life_word(fd,a[13],api.screen_vptr) ||
       !life_word(fd,a[14],api.root_vptr) ||
       !life_word(fd,a[14]+0x28,state.layer_id) ||
       !life_word(fd,(u32)state.panel,api.panel_vptr))return 0;
    for(p=0;p<4 && r3_ui_text_v1[2];p++)
        if(!life_word(fd,(u32)labels[p],native_base+0x11eab90))return 0;
    return 1;
}
static int life_install(int fd,const struct input_binding *b)
{
    u32 i,j,desired[3]={(u32)input_callback,(u32)navigation_callback,(u32)navigation_callback};
    struct input_binding again;
    /* Revalidate live list membership immediately before the CAS transaction.
     * Rollback only a cell still reachable in the current list with our value. */
    if(!life_scan(fd,&again) || !binding_equal(b,&again))return 0;
    for(i=0;i<3;i++) {
        if(!__sync_bool_compare_and_swap((volatile u32 *)b->cell[i],b->value[i],desired[i])) {
            r3_ui_lifecycle_v1[7]++;
            if(life_scan(fd,&again))for(j=0;j<i;j++)
                if(again.cell[j]==b->cell[j] && again.value[j]==desired[j])
                    __sync_bool_compare_and_swap((volatile u32 *)b->cell[j],desired[j],b->value[j]);
            return 0;
        }
    }
    keys=(void *)b->instance;callback_cell=(volatile u32 *)b->cell[0];
    navigation_cell=(volatile u32 *)b->cell[1];direction_cell=(volatile u32 *)b->cell[2];
    direction_id=b->direction;input_id=b->input;navigation_id=b->navigation;
    r3_ui_input_v1[5]=b->instance;r3_ui_events_v1[10]=b->cell[0];
    r3_ui_selection_v1[16]=b->cell[1];
    r3_ui_lifecycle_v1[9]=b->direction;r3_ui_lifecycle_v1[10]=b->cell[2];
    return 1;
}
static int lifecycle_tick(u32 now)
{
    int fd=life_open(),ok;
    struct input_binding current;
    u32 j;
    r3_ui_lifecycle_v1[0]=0x4c583352;r3_ui_lifecycle_v1[1]=1;
    ok=life_word(fd,native_base+0x12d4ee8,(u32)keys) &&
       life_word(fd,(u32)keys,native_base+0x12058a0) &&
       life_word(fd,(u32)callback_cell,(u32)input_callback) &&
       life_word(fd,(u32)navigation_cell,(u32)navigation_callback) &&
       life_word(fd,(u32)direction_cell,(u32)navigation_callback);
    if(ok && !lifecycle_waiting) {life_sys(6,fd,0,0);return 1;}
    if(!lifecycle_waiting) {
        lifecycle_waiting=1;input_visible=0;barrier();
        r3_ui_lifecycle_v1[2]=1;r3_ui_lifecycle_v1[3]++;
        if(!life_graph(fd)) {
            r3_ui_lifecycle_v1[11]++;r3_ui_control_v1.stopped=1;
            r3_ui_control_v1.result=R3_BAD_OBJECT;goto done;
        }
        publish(r3_overlay_step(&state,&api,R3_CLOSE,state.session_cookie,now));
        pending_command=0;selection_pending=0;r3_ui_selection_v1[7]=0;
        r3_ui_control_v1.completed_seq=r3_ui_control_v1.accepted_seq;
        candidate_valid=0;resume_scan_time=now-250;
    }
    if(now-resume_scan_time<250)goto done;
    resume_scan_time=now;r3_ui_lifecycle_v1[5]++;
    if(!life_scan(fd,&current)) {
        candidate_valid=0;r3_ui_lifecycle_v1[6]++;goto done;
    }
    if(!candidate_valid || !binding_equal(&candidate_binding,&current)) {
        candidate_binding=current;candidate_since=now;candidate_valid=1;goto done;
    }
    if(now-candidate_since<1000)goto done;
    if(!life_graph(fd)) {
        r3_ui_lifecycle_v1[11]++;r3_ui_control_v1.stopped=1;
        r3_ui_control_v1.result=R3_BAD_OBJECT;goto done;
    }
    if(!__sync_bool_compare_and_swap(&navigation_lock,0,1))goto done;
    if(life_install(fd,&current)) {
        for(j=0;j<6;j++)navigation_down[j]=navigation_owned[j]=0;
        navigation_read=navigation_write;selection_epoch++;
        r3_ui_selection_v1[3]=selection_epoch;
        c3_down=0;handled_toggle_seq=toggle_seq;handled_dismiss_seq=dismiss_seq;
        r3_ui_control_v1.accepted_seq=r3_ui_control_v1.completed_seq=r3_ui_control_v1.request_seq;
        r3_ui_lifecycle_v1[4]++;r3_ui_lifecycle_v1[8]=now;
        barrier();lifecycle_waiting=0;r3_ui_lifecycle_v1[2]=0;
    } else candidate_valid=0;
    __sync_lock_release(&navigation_lock);
done:
    if(fd>=0)life_sys(6,fd,0,0);
    return 0; /* Recovered frame stays hidden and cannot apply a queued key. */
}
