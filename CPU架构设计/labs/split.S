/* 《CPU架构设计》第 11 章。4 个算例每次只执行一条非对齐访存指令。
 * 0、1 检验跨页的 LW、SW，处理异常后重试。2、3 在同一页内对照。
 */
#if CASE < 0 || CASE > 3
#error Bad CASE
#endif
#if CASE == 2
#define START_VA 0x4ff6
#elif CASE == 3
#define START_VA 0x4fde
#else
#define START_VA 0x4ffe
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
    li      a0, START_VA
    li      s0, 0               /* 修页次数 */
    li      s1, 0               /* 紧随访存的指令执行次数，以架构结果为准 */
    li      t0, 0x88776655
    mret

    .balign 4
trap:
    csrr    t1, mcause
    csrr    t2, mepc
    csrr    t3, mtval
    li      t6, START_VA
    bne     a0, t6, fail
    li      t4, 0x80024ffc
    lwu     t4, 0(t4)           /* 先在 M 模式读回两端的物理字 */
    li      t5, 0x80037000
    lwu     t5, 0(t5)
#if CASE == 0 || CASE == 1
    bnez    s0, completed
#if CASE == 0
    li      t6, 13
#else
    li      t6, 15
#endif
    bne     t1, t6, fail
    li      t6, 0x1000
    bne     t2, t6, fail
    li      t6, 0x5000
    bne     t3, t6, fail
    bnez    s1, fail
    li      t6, 0x88776655
    bne     t0, t6, fail
    li      t6, 0x2211bbaa
    bne     t4, t6, fail
    li      t6, 0xddcc8433
    bne     t5, t6, fail
    li      t4, 0x80012028
    li      t5, 0x2000dcc7      /* PPN=0x80037，V、R、W、A、D 置位 */
    sd      t5, 0(t4)
    sfence.vma t3, zero         /* t3 为 0x5000，不能用 a0 代替 */
    li      s0, 1
    mret                        /* 仍从 0x1000 执行这条指令 */
#endif

completed:
    li      t6, 9
    bne     t1, t6, fail
    li      t6, 0x2000
    bne     t2, t6, fail
    li      t6, 1
    bne     s1, t6, fail
#if CASE == 0 || CASE == 1
    bne     s0, t6, fail
#else
    bnez    s0, fail
#endif
#if CASE == 1
    li      t6, 0x88776655
    bne     t0, t6, fail
    li      t6, 0x6655bbaa
    bne     t4, t6, fail
    li      t6, 0xddcc8877
    bne     t5, t6, fail
#else
#if CASE == 2
    li      t6, -131072
#else
    li      t6, 0xffffffff84332211
#endif
    bne     t0, t6, fail
    li      t6, 0x2211bbaa
    bne     t4, t6, fail
    li      t6, 0xddcc8433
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
#if CASE == 1
    sw      t0, 0(a0)
#else
    lw      t0, 0(a0)
#endif
    addi    s1, s1, 1
    jalr    zero, 0(ra)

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
    .quad   ((0x80024 << 10) | 0xc7)
#if CASE == 1
    .quad   ((0x80037 << 10) | 0x43)  /* 可读，不允许写 */
#else
    .quad   0
#endif
    .zero   4048

    .section .nearby,"a",@progbits
    .word   0x2211bbaa, 0xddcc8433
    .section .input,"aw",@progbits
    .word   7, -2, 0x2211bbaa
    .section .upper,"aw",@progbits
    .word   0xddcc8433
