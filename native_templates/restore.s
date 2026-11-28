@ Fixed PASM native helper source. All captured guard bytes and step before/after words removed.
@ steps tuples: address, flat offset, BEFORE_PLACEHOLDER=0, AFTER_PLACEHOLDER=0, step index.
@ expected is a 10516-byte placeholder. Build origin 0x10100; ELF code begins at file offset256.
@ This unfilled template is not a deployable camera program.

    ldr r0,[sp]
    cmp r0,#1
    moveq r4,#0
    moveq r6,#255
    beq args_ok
    cmp r0,#2
    bne bad_args
    ldr r0,[sp,#8]
    ldr r1,arm_ptr
arg_loop:
    ldrb r3,[r1],#1
    cmp r3,#0
    beq arg_mode
    ldrb r2,[r0],#1
    cmp r2,r3
    bne bad_args
    b arg_loop
arg_mode:
    ldrb r2,[r0],#1
    mov r6,#255
    cmp r2,#80
    moveq r6,#0
    cmp r2,#65
    moveq r6,#1
    cmp r2,#83
    moveq r6,#2
    cmp r2,#77
    moveq r6,#3
    cmp r6,#3
    bhi bad_args
    ldrb r2,[r0]
    cmp r2,#0
    bne bad_args
    mov r4,#1
args_ok:
    ldr r0,work_size
    sub sp,sp,r0
    mov r9,sp
    mov r1,sp
    mov r2,#0
clear_loop:
    str r2,[r1],#4
    subs r0,r0,#4
    bne clear_loop
    ldr r0,total_size
    str r6,[r9,r0]
    ldr r0,magic_ptr
    ldr r1,[r0]
    str r1,[r9]
    ldr r1,[r0,#4]
    str r1,[r9,#4]
    mov r0,#1
    str r0,[r9,#8]
    ldr r0,total_size
    str r0,[r9,#12]
    mov r0,#2
    str r0,[r9,#16]
    str r4,[r9,#20]
    mvn r0,#0
    str r0,[r9,#44]
    str r0,[r9,#60]
    mov r0,#0x80000000
    str r0,[r9,#48]
    str r0,[r9,#56]
    ldr r10,expected_offset
    add r10,r9,r10
    mov r0,r10
    ldr r1,expected_ptr
    ldr r2,guard_size
copy_expected:
    ldr r3,[r1],#4
    str r3,[r0],#4
    subs r2,r2,#4
    bne copy_expected
    ldr r0,path_ptr
    mov r1,#4096
    cmp r4,#1
    orreq r1,r1,#2
    mov r2,#0
    mov r7,#5
    svc #0
    cmp r0,#0
    blt open_failed
    mov r8,r0
    cmp r8,#3
    blt fd_failed
    add r0,r9,#64
    bl capture
    cmp r0,#0
    bne finish
    mov r0,#1
    str r0,[r9,#28]
    add r0,r9,#64
    bl verify_image
    cmp r0,#0
    bne finish
    bl read_verify_final
    cmp r0,#0
    bne finish
    ldr r0,[r9,#20]
    cmp r0,#0
    beq finish
    ldr r11,steps_ptr
    mov r4,#0
step_loop:
    bl read_verify_final
    cmp r0,#0
    bne finish
    ldr r0,[r11,#16]
    str r0,[r9,#44]
    ldr r1,[r11]
    mov r0,r8
    mov r2,#0
    mov r7,#19
    svc #0
    cmp r0,r1
    bne write_seek_failed
    ldr r0,[r9,#36]
    add r0,r0,#1
    str r0,[r9,#36]
    mov r0,#0
    str r0,[r9,#32]
    mov r0,r8
    add r1,r11,#12
    mov r2,#4
    mov r7,#4
    svc #0
    str r0,[r9,#48]
    cmp r0,#4
    bne write_failed
    ldr r0,[r11,#12]
    ldr r1,[r11,#4]
    str r0,[r10,r1]
    bl read_verify_final
    cmp r0,#0
    bne finish
    ldr r0,[r9,#40]
    add r0,r0,#1
    str r0,[r9,#40]
    add r11,r11,#20
    add r4,r4,#1
    cmp r4,#31
    bne step_loop
    b finish
write_seek_failed:
    mov r1,r0
    mov r0,#23
    bl set_error
    b diagnostic_capture
write_failed:
    mov r1,r0
    mov r0,#24
    bl set_error
diagnostic_capture:
    mov r0,#0
    str r0,[r9,#32]
    ldr r0,final_offset
    add r0,r9,r0
    bl capture
    cmp r0,#0
    moveq r0,#1
    streq r0,[r9,#32]
    b finish
open_failed:
    mov r1,r0
    mov r0,#11
    bl set_error
    b output
fd_failed:
    mov r0,#12
    mov r1,r8
    bl set_error
finish:
    mov r0,r8
    mov r7,#6
    svc #0
    str r0,[r9,#56]
    cmp r0,#0
    beq output
    mov r1,r0
    mov r0,#26
    bl set_error
output:
    mov r4,r9
    ldr r5,total_size
    mov r6,#16
output_loop:
    mov r0,#1
    mov r1,r4
    mov r2,r5
    mov r7,#4
    svc #0
    cmp r0,#0
    ble output_failed
    cmp r0,r5
    bhi output_failed
    add r4,r4,r0
    subs r5,r5,r0
    beq output_done
    subs r6,r6,#1
    bne output_loop
output_failed:
    mov r0,#27
    b exit
output_done:
    ldr r0,[r9,#24]
    b exit
bad_args:
    mov r0,#10
exit:
    mov r7,#1
    svc #0
    b exit
set_error:
    ldr r2,[r9,#24]
    cmp r2,#0
    streq r0,[r9,#24]
    str r1,[r9,#52]
    bx lr
read_verify_final:
    push {r4,lr}
    mov r0,#0
    str r0,[r9,#32]
    ldr r0,final_offset
    add r0,r9,r0
    mov r4,r0
    bl capture
    cmp r0,#0
    bne final_done
    mov r0,#1
    str r0,[r9,#32]
    mov r0,r4
    bl verify_image
final_done:
    pop {r4,pc}
verify_image:
    push {r4-r6,lr}
    mov r4,r0
    mov r1,r10
    ldr r2,guard_size
verify_loop:
    ldr r3,[r0],#4
    ldr r5,[r1],#4
    cmp r3,r5
    bne image_failed
    subs r2,r2,#4
    bne verify_loop
    ldr r0,guard_size
    add r4,r4,r0
    ldr r0,[r4]
    cmp r0,#3
    bhi source_failed
    ldr r5,total_size
    ldr r5,[r9,r5]
    cmp r5,#255
    cmpne r0,r5
    bne source_failed
    ldr r5,guard_size
    add r5,r9,r5
    add r5,r5,#64
    ldr r5,[r5]
    cmp r0,r5
    bne source_failed
    ldr r0,[r4,#4]
    cmp r0,#0
    bne source_failed
    ldr r0,[r4,#12]
    cmp r0,#0
    cmpne r0,#1
    cmpne r0,#4
    cmpne r0,#12
    cmpne r0,#14
    bne source_failed
    ldr r5,guard_size
    add r5,r9,r5
    add r5,r5,#64
    ldr r5,[r5,#12]
    cmp r0,r5
    bne source_failed
    ldr r0,[r4,#16]
    cmp r0,#0
    bne source_failed
    ldrb r0,[r4,#20]
    cmp r0,#0
    bne source_failed
    ldr r0,[r4,#28]
    cmp r0,#0
    bne source_failed
    mov r0,#0
    pop {r4-r6,pc}
image_failed:
    mov r0,#20
    b verify_failed
source_failed:
    mov r0,#21
verify_failed:
    mov r1,#0
    bl set_error
    pop {r4-r6,pc}
capture:
    push {r4-r7,r10-r12,lr}
    mov r12,r0
    ldr r10,regions_ptr
    mov r11,#21
capture_region:
    ldr r1,[r10],#4
    ldr r5,[r10],#4
    mov r4,r12
    add r12,r12,r5
    mov r0,r8
    mov r2,#0
    mov r7,#19
    svc #0
    cmp r0,r1
    bne capture_seek_failed
    mov r6,#16
capture_read:
    mov r0,r8
    mov r1,r4
    mov r2,r5
    mov r7,#3
    svc #0
    cmp r0,#0
    ble capture_read_failed
    cmp r0,r5
    bhi capture_read_failed
    add r4,r4,r0
    subs r5,r5,r0
    beq capture_next
    subs r6,r6,#1
    bne capture_read
    b capture_read_failed
capture_next:
    subs r11,r11,#1
    bne capture_region
    mov r0,#0
    pop {r4-r7,r10-r12,pc}
capture_seek_failed:
    mov r1,r0
    mov r0,#13
    b capture_failed
capture_read_failed:
    mov r1,r0
    mov r0,#14
capture_failed:
    rsb r2,r11,#21
    str r2,[r9,#60]
    bl set_error
    pop {r4-r7,r10-r12,pc}
.balign 4
work_size: .word 31744
total_size: .word 21208
guard_size: .word 10516
expected_offset: .word 21216
final_offset: .word 10636
path_ptr: .word path
magic_ptr: .word magic
arm_ptr: .word arm
expected_ptr: .word expected
regions_ptr: .word regions
steps_ptr: .word steps
magic: .byte 82,51,78,80,82,79,66,49
path: .asciz "/dev/mem"
arm: .asciz "--execute-fixed-native-probe-"
.balign 4
regions: .word 73550236,4612,73783980,1220,73785312,1220,73787008,1220,74639816,4,66514624,8,74645700,4,66514576,32,61647160,76,61650180,188,61652516,92,61652396,56,2709928,300,2710228,272,2709912,16,1146912,60,1175892,172,2451524,924,3899804,40,73367844,12,73369292,44
steps: .word 61652420,8700,0,0,105,61652416,8696,0,0,104,61652408,8688,0,0,103,61652404,8684,0,0,102,61652604,8672,0,0,101,61652600,8668,0,0,100,61652596,8664,0,0,99,61652592,8660,0,0,98,61652588,8656,0,0,97,61652584,8652,0,0,96,61652580,8648,0,0,95,61652576,8644,0,0,94,61652572,8640,0,0,93,61652568,8636,0,0,92,61652564,8632,0,0,91,61652560,8628,0,0,90,61652556,8624,0,0,89,61652552,8620,0,0,88,61652548,8616,0,0,87,61652544,8612,0,0,86,61652540,8608,0,0,85,61652536,8604,0,0,84,61652532,8600,0,0,83,61652528,8596,0,0,82,61652524,8592,0,0,81,61652520,8588,0,0,80,61652516,8584,0,0,79,61650228,8444,0,0,78,61650232,8448,0,0,77,61650224,8440,0,0,76,61650220,8436,0,0,75
expected: .zero 10516
