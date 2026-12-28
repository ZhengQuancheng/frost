/* 《CPU架构设计》全书算例。CASE=0 遇零，1 缺页，2 缺页后补页。 */
#if CASE < 0 || CASE > 2
#error Bad CASE
#endif
/* NEAR 将输出页的末级页表项移至输入页表项所在的 32 B 段。 */
#ifdef NEAR
#define OUTPUT_VA 0x6000
#else
#define OUTPUT_VA 0x8000
#endif
    .option norvc
    .option norelax
    .section .boot,"ax",@progbits
    .globl _start
_start:
    la      t0, trap
    csrw    mtvec, t0
    csrw    medeleg, zero
    li      t0, 0x8000000000080010
    csrw    satp, t0
    sfence.vma zero, zero
    li      t0, 0x1800
    csrc    mstatus, t0
    li      t0, 0x800
    csrs    mstatus, t0
    li      t0, 0x1000
    csrw    mepc, t0
    li      ra, 0x2000
    li      a0, 0x4ff4
    li      a1, OUTPUT_VA
    li      a2, 0
    li      s0, 0              /* 已处理的缺页次数 */
    mret

    .balign 4
trap:
    csrr    t1, mcause
    csrr    t2, mepc
    csrr    t3, mtval
    li      t4, 0x80038000
    ld      t5, 0(t4)          /* 从 M 模式用物理地址读回输出字 */
    li      t6, OUTPUT_VA
    bne     a1, t6, fail
    li      t6, 0x2000
    bne     ra, t6, fail
#if CASE != 0
    bnez    s0, completed
    li      t6, 13
    bne     t1, t6, fail
    li      t6, 0x1000
    bne     t2, t6, fail
    li      t6, 0x5000
    bne     t3, t6, fail
    bne     a0, t6, fail
    li      t6, 3
    bne     t0, t6, fail
    li      t6, 8
    bne     a2, t6, fail
    li      t6, -1
    bne     t5, t6, fail
#if CASE == 1
    j       pass
#else
    li      t4, 0x80012028
    li      t5, 0x20009443     /* PPN=0x80025，S 模式只读，A=1 */
    sd      t5, 0(t4)
    sfence.vma a0, zero
    li      s0, 1
    mret                       /* mepc 保持为 0x1000 */
#endif
#endif
completed:
#if CASE == 1
    j       fail
#else
    li      t6, 9              /* S 模式的 ecall */
    bne     t1, t6, fail
    bne     t2, ra, fail
    bnez    t0, fail
#if CASE == 2
    li      t6, 1
    bne     s0, t6, fail
    li      t6, 0x5004
    bne     a0, t6, fail
    li      t6, 8
#else
    li      t6, 0x5000
    bne     a0, t6, fail
    li      t6, 5
#endif
    bne     a2, t6, fail
    bne     t5, t6, fail
#endif
pass:
    la      t1, ok
    j       put
fail:
    la      t1, bad
put:
    li      t2, 0x40000000
1:  lbu     t3, 0(t1)
    beqz    t3, stop
    sb      t3, 0(t2)
    addi    t1, t1, 1
    j       1b
stop:
    j       stop
ok:  .asciz "<<PASS>>\n"
bad: .asciz "<<FAIL>>\n"
    .balign 4

    .section .probe,"ax",@progbits
    .globl loop
loop:
    lw      t0, 0(a0)          /* A */
    addi    a0, a0, 4          /* B */
    beq     t0, zero, done     /* C */
    add     a2, a2, t0         /* D */
    jal     zero, loop         /* E */
done:
    sd      a2, 0(a1)          /* F */
    jalr    zero, 0(ra)        /* G */

    .section .finish,"ax",@progbits
    ecall

    .section .pages,"aw",@progbits
    .quad   ((0x80011 << 10) | 1)
    .zero   4088
    .quad   ((0x80012 << 10) | 1)
    .zero   4088
    .quad   0
    .quad   ((0x80001 << 10) | 0x4b)
    .quad   ((0x80002 << 10) | 0x4b)
    .quad   0
    .quad   ((0x80024 << 10) | 0x43)
#ifdef NEAR
    .quad   0
    .quad   ((0x80038 << 10) | 0xc7)
    .quad   0, 0
#else
    .quad   0, 0, 0
    .quad   ((0x80038 << 10) | 0xc7)
#endif
    .zero   4024

    .section .input,"a",@progbits
#if CASE == 0
    .word   7, -2, 0, 0
#else
    .word   7, -2, 3, 0
#endif
    .section .result,"aw",@progbits
    .quad   -1
