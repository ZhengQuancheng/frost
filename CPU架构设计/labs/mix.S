.text
.option rvc
c.addi x10,4
.option norvc
addi x6,x6,17
lw x5,0(x10)
.option rvc
c.add x12,x5
.option norvc
beq x5,x0,exit
.option rvc
c.addi x12,-1
exit:
c.jr x1
c.jalr x1
c.nop
