ENTRY(_start)
PHDRS { text PT_LOAD FILEHDR PHDRS FLAGS(5); }
SECTIONS { . = 0x10000 + SIZEOF_HEADERS; .text : { *(.text*) *(.rodata*) } :text .data : { *(.data*) } :text .bss : { *(.bss*) *(COMMON) } :text ASSERT(SIZEOF(.data)==0, "launcher must not have writable globals") ASSERT(SIZEOF(.bss)==0, "launcher must not have writable globals") /DISCARD/ : { *(.comment) *(.ARM.attributes) *(.ARM.exidx*) *(.ARM.extab*) } }
