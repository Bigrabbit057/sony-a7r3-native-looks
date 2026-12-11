.syntax unified
.arm
.global _start
.type _start,%function
_start:
 mov r0,sp
 bl run
 mov r0,#78
 mov r7,#1
 svc 0
