OUTPUT_ARCH(riscv)
ENTRY(_start)
SECTIONS {
    .boot   0x00000000 : { KEEP(*(.boot)) }
    .probe  0x80001000 : { KEEP(*(.probe)) }
    .finish 0x80002000 : { KEEP(*(.finish)) }
    .pages  0x80010000 : { KEEP(*(.pages)) }
    .nearby 0x80024fdc : { KEEP(*(.nearby)) }
    .input  0x80024ff4 : { KEEP(*(.input)) }
    .upper  0x80037000 : { KEEP(*(.upper)) }
    .result 0x80038000 : { KEEP(*(.result)) }
    ASSERT(!DEFINED(loop) || SIZEOF(.probe) == 28, "loop needs seven 32-bit instructions")
    ASSERT(SIZEOF(.pages) == 12288, "three complete page tables required")
}
