
    push.w {r0-r7,r12,lr}
    movs r7,#224
    svc #0
    movw r1,#392
    cmp r0,r1
    bne done
    ldr r6,slot
    ldr r1,self_pointer
    ldr r2,original_poll
    movs r4,#4
retry:
    ldrex r3,[r6]
    cmp r3,r1
    bne abandon
    strex r3,r2,[r6]
    cmp r3,#0
    beq claimed
    subs r4,#1
    bne retry
abandon:
    clrex
    b done
claimed:
    dmb ish
    adr r0,module_path
    movs r1,#2
    ldr r4,dlopen_pointer
    blx r4
    cmp r0,#0
    beq done
    adr r1,symbol_name
    ldr r4,dlsym_pointer
    blx r4
    cmp r0,#0
    beq done
    mov r4,r0
    ldr r0,module_base
    movw r1,#392
    ldr r2,cookie
    ldr r3,callback_pointer
    blx r4
done:
    pop.w {r0-r7,r12,lr}
    ldr.w pc,original_poll
.balign 4
slot: .word 115965676
self_pointer: .word 115482329
original_poll: .word 70589161
dlopen_pointer: .word 68058057
dlsym_pointer: .word 68058209
module_base: .word 96980992
cookie: .word 638321672
callback_pointer: .word 356900485
module_path: .asciz "/tmp_bt/r3ui-five-boot/ui.so"
.balign 4
symbol_name: .asciz "r3_ui_attach_v1"
.balign 4
