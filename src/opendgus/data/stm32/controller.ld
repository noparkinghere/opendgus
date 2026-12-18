ENTRY(service)
SECTIONS {
  .text 0x08000000 : { *(.entry) *(.text*) *(.rodata*) }
  /DISCARD/ : { *(.ARM.exidx*) }
}
