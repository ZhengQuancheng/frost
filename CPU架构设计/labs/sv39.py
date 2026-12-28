"""第 3 章的 Sv39 检查器。单阶段，基础 PTE 格式，A、D 缺失按 Svade 报错。"""
import argparse
from pathlib import Path

ROOT = 0x80010000
NEW_PTE = 0x20009443
MASK44 = (1 << 44) - 1
SAMPLE = {
    ROOT: 0x20004401, 0x80011000: 0x20004801,
    0x80012008: 0x2000044B, 0x80012010: 0x2000084B,
    0x80012020: 0x20009043, 0x80012028: 0,
    0x80012040: 0x2000E0C7,
}


class PageFault(ValueError):
    pass


class AccessFault(ValueError):
    pass


def read_words(file):
    """按字索引读取 FROST 的 sw_ddr.mem，保留结尾的单独一个字。"""
    words = {}
    n = None
    for literal in Path(file).read_text().split():
        if literal.startswith("@"):
            n = int(literal[1:], 16)
        else:
            if n is None or len(literal) != 8:
                raise ValueError("镜像应以 @字地址 开始，每项为 32 位")
            words[n] = int(literal, 16)
            n += 1
    return words


def read_ddr(file):
    """把相邻的 32 位字拼成对齐的 64 位数组。"""
    words = read_words(file)
    return {0x80000000 + i * 4: words[i] | (words[i + 1] << 32)
            for i in words if i % 2 == 0 and i + 1 in words}


def walk(memory, va, op="r", mode="S", *, root=ROOT, mxr=False, sum_enabled=False,
         log=None):
    """模拟硬件查表，成功时返回 PA。只校验地址转换及 PTE 权限。"""
    if op not in ("r","w","x") or mode not in ("S","U"):
        raise ValueError("op 应为 r、w 或 x，mode 应为 S 或 U")
    if not 0 <= va < (1 << 64) or root & 4095:
        raise ValueError("请输入无符号 64 位地址，根页表需对齐")
    if va >> 38 not in (0,(1 << 26) - 1):
        raise PageFault("地址的第 63～39 位未复制第 38 位")
    base = root
    for i in (2,1,0):
        part = (va >> (12 + 9*i)) & 511
        slot = base + 8*part
        if slot not in memory:
            raise AccessFault(f"模型在 {slot:#x} 没有可读的页表项")
        pte = memory[slot]
        if log is not None:
            log.append((i, part, slot, pte))
        if not (pte & 1):
            raise PageFault("V 为 0")
        if pte >> 54 or (pte & 6) == 4:
            raise PageFault("使用了本模型中的保留编码")
        base = ((pte >> 10) & MASK44) << 12
        if not (pte & 10):
            if pte & 0xd0:
                raise PageFault("非叶表项设置了 U、A 或 D")
            continue
        low = (1 << (12 + 9*i)) - 1
        if base & low:
            raise PageFault("超级页的物理起点没有对齐")
        user = bool(pte & 16)
        if mode=="U" and not user:
            raise PageFault("U 模式无权访问 S 页")
        if mode=="S" and user and (op=="x" or not sum_enabled):
            raise PageFault("S 模式不能执行 U 页或未开放数据访问")
        permitted = {"r": pte & 2 or (mxr and pte & 8), "w": pte & 4, "x": pte & 8}
        if not permitted[op]:
            raise PageFault("R/W/X 不允许")
        if not pte & 64 or (op=="w" and not pte & 128):
            raise PageFault("按 Svade 的规则需要软件处理 A 或 D")
        return base | (va & low)
    raise PageFault("到最后一级仍未找到叶项")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("va", nargs="?", type=lambda v: int(v,0), default=0x4ff4)
    ap.add_argument("--op", choices="rwx", default="r")
    ap.add_argument("--ddr", type=Path, help="由 run.py 生成的 sw_ddr.mem")
    ap.add_argument("--repair", action="store_true", help="用实验里的 PTE 补上第 5 页")
    args = ap.parse_args()
    mem = read_ddr(args.ddr) if args.ddr else SAMPLE.copy()
    if not args.ddr:
        for a in range(ROOT, ROOT+3*4096, 8):
            mem.setdefault(a, 0)
    if args.repair:
        mem[0x80012028] = NEW_PTE
    log = []
    try:
        res = f"PA = {walk(mem,args.va,args.op,log=log):#x}"
    except PageFault as e:
        res = f"页故障，{e}"
    except AccessFault as e:
        res = f"访问故障，{e}"
    for level, index, addr, value in log:
        print(f"级 {level}  索引 {index:3}  PTE 地址 {addr:#x}  内容 {value:#018x}")
    print(res)


if __name__ == "__main__":
    main()
