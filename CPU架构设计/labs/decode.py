"""第 5、6、11 章。只辨认例 1.1 的七种 RV64 指令，并沿正常路径逐条解释执行。"""
from dataclasses import dataclass
from pathlib import Path
import argparse

MASK = (1 << 64) - 1
WORDS = [0x00052283, 0x00450513, 0x00028663, 0x00560633,
         0xff1ff06f, 0x00c5b023, 0x00008067]


def sx(x, bits):
    top = 1 << (bits - 1)
    return ((x & (2 * top - 1)) ^ top) - top


@dataclass(frozen=True)
class Decoded:
    op: str
    fmt: str
    dest: int | None
    src1: int | None
    src2: int | None
    imm: int | None


def decode(w):
    def bits(i, j):
        return (w >> j) & ((1 << (i - j + 1)) - 1)
    code, f3 = bits(6,0), bits(14,12)
    d, a, b = bits(11,7), bits(19,15), bits(24,20)
    if (code,f3) in {(3,2),(0x13,0),(0x67,0)}:
        return Decoded({3:"lw",0x13:"addi",0x67:"jalr"}[code], "I", d, a, None, sx(w>>20,12))
    if (code,f3) == (0x23,3):
        return Decoded("sd","S",None,a,b,sx(bits(31,25)<<5 | d,12))
    if (code,f3) == (0x63,0):
        disp = bits(31,31)<<12 | bits(7,7)<<11 | bits(30,25)<<5 | bits(11,8)<<1
        return Decoded("beq","B",None,a,b,sx(disp,13))
    if code == 0x6f:
        disp = bits(31,31)<<20 | bits(19,12)<<12 | bits(20,20)<<11 | bits(30,21)<<1
        return Decoded("jal","J",d,None,None,sx(disp,21))
    if (code,f3,bits(31,25)) == (0x33,0,0):
        return Decoded("add","R",d,a,b,None)
    raise ValueError(f"本例没有实现 {w:08x} 的译码")


def image_words(filename):
    from sv39 import read_words
    mem = read_words(filename)
    try:
        return [mem[i] for i in range(0x400,0x407)]
    except KeyError as exc:
        raise ValueError("没有读到全部七条指令") from exc


def run(case, words=WORDS):
    """返回每步 PC、整数写回和最终状态。缺页时记下快照，CASE 2 修复后重试。"""
    regs = [0]*32
    regs[1],regs[10],regs[11] = 0x2000,0x4ff4,0x8000
    data = {0x4ff4:7,0x4ff8:0xfffffffe,0x4ffc:0 if case == 0 else 3}
    pc, result, trace, faults = 0x1000, MASK, [], []
    while pc!=0x2000:
        if pc%4 or pc<0x1000 or pc>=0x101c or len(trace)>100:
            raise RuntimeError("PC 或步数超出算例范围")
        insn = decode(words[(pc-0x1000)//4])
        op, rd, a, b, imm = insn.op, insn.dest, insn.src1, insn.src2, insn.imm
        v = None
        nxt = pc+4
        if op=="lw":
            addr=(regs[a]+imm)&MASK
            if addr not in data:
                faults.append((pc,addr,regs.copy(),result))
                if case==2 and addr==0x5000 and len(faults)==1:
                    data[addr]=0
                    continue
                break
            v = sx(data[addr],32)
        elif op=="addi":
            v=regs[a]+imm
        elif op=="add":
            v=regs[a]+regs[b]
        elif op=="beq":
            if regs[a]==regs[b]:
                nxt=pc+imm
        elif op=="jal":
            v,nxt=pc+4,pc+imm
        elif op=="jalr":
            v,nxt=pc+4,(regs[a]+imm)&~1
        elif op=="sd":
            if regs[a]+imm!=0x8000:
                raise ValueError("写地址错误")
            result=regs[b]
        if rd:
            regs[rd]=v&MASK
        trace.append((pc,rd or None,regs[rd] if rd else None))
        pc=nxt&MASK
    return trace,regs,result,faults


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ddr",type=Path)
    ap.add_argument("--case",type=int,choices=[0,1,2],default=0)
    args=ap.parse_args()
    words = image_words(args.ddr) if args.ddr else WORDS
    for i,w in enumerate(words):
        print(f"{0x1000+4*i:04x}  {w:08x}  {w.to_bytes(4,'little').hex(' ')}  {decode(w)}")
    trace,r,out,faults=run(args.case,words)
    print("".join("ABCDEFG"[(pc-0x1000)//4] for pc,_,_ in trace))
    print(f"提交 {len(trace)} 条，缺页 {len(faults)} 次，a0={r[10]:#x}，a2={r[12]}，输出 {out:#x}")
