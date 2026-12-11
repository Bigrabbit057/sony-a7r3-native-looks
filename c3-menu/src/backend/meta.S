.section .modinfo,"a",%progbits
.asciz "license=GPL"
.asciz "depends="
.asciz "vermagic=3.0.27_nl-rt106+ SMP preempt mod_unload ARMv7 "
.section .gnu.linkonce.this_module,"aw",%progbits
.balign 4
.global __this_module
.type __this_module, %object
__this_module:
.space 0x0c
.asciz "r3_five_mvp"
.org 0xbc
.word init_module
.org 0x134
.word 0
.org 0x13c
.size __this_module,0x13c
.section .note.GNU-stack,"",%progbits
