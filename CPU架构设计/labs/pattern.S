/* 《CPU架构设计》分支实验。S 模式下 0x1008 每三次跳转一次。
 * 最后在 M 模式核验总次数和落入 0x100c 的次数。 */
    .option norvc
    .option norelax
    .section .boot,"ax",@progbits
    .globl _start
_start:
    la      a4, trap
    csrw    mtvec, a4
    csrw    medeleg, zero
    li      a4, 0x8000000000080010
    csrw    satp, a4
    sfence.vma zero,zero
    li      a4, 0x1800
    csrc    mstatus, a4
    li      a4, 0x800
    csrs    mstatus, a4
    li      a4, 0x1000
    csrw    mepc, a4
    li      ra, 0x2000
    li      t0, 3
    li      t2, 96
    li      a2, 0
    li      a3, 0
    mret
trap:
    csrr    t3, mcause
    li      t4, 9
    bne     t3, t4, fail
    csrr    t3, mepc
    bne     t3, ra, fail
    li      t4, 96
    bne     a3, t4, fail
    li      t4, 64
    bne     a2, t4, fail
    li      t4, 3
    bne     t0, t4, fail
    bnez    t2, fail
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
period:
    addi    t0,t0,-1
    addi    a3,a3,1
    beq     t0,zero,hit
    addi    a2,a2,1
    jal     zero,more
hit:
    addi    t0,zero,3
more:
    addi    t2,t2,-1
    bne     t2,zero,period
    jalr    zero,0(ra)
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
    .zero   4072
