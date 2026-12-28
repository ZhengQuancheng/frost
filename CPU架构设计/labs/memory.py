"""第 9 章。按物理字节从年长 Store 转发，以及两个四事件次序题。

只覆盖正文中的普通内存、固定宽度访问和两个极小程序。orders() 不是通用
RVWMO 模拟器，不能直接用于混合宽度、多次写同址、依赖或设备访问。
"""
from dataclasses import dataclass
from itertools import permutations


@dataclass(frozen=True)
class Store:
    name: str
    addr: int | None
    size: int
    value: int | None


def forward(addr, n, older, memory, speculate=False):
    """older 按从老到新。返回低地址在前的 (来源, 字节或 None) 和越过的未定项。"""
    out, skipped = [], set()
    for a in range(addr,addr+n):
        for st in reversed(older):
            if st.addr is None:
                if speculate:
                    skipped.add(st.name)
                    continue
                out.append((st.name+" 地址未定",None))
                break
            if st.addr<=a<st.addr+st.size:
                v = None if st.value is None else st.value >> (8*(a-st.addr)) & 255
                out.append((st.name,v))
                break
        else:
            out.append(("Cache",memory[a]))
    return out,skipped


def combine(parts):
    if any(b is None for _,b in parts):
        return None
    return int.from_bytes(bytes(b for _,b in parts),"little")


def orders(pattern, left=False, right=False):
    """MP 或 SB。left/right 只表示是否给对应核的两次访问增加正文指定的次序边。"""
    if pattern not in ("MP","SB"):
        raise ValueError("本例只讨论 MP、SB")
    result = {}
    for p in permutations("abcd"):
        a,b,c,d = map(p.index,"abcd")
        if (left and a>b) or (right and c>d):
            continue
        # MP: a 写数据, b 写旗, c 读旗, d 读数据。各址只有一个非初始写者。
        # SB: a 写 X, b 读 Y, c 写 Y, d 读 X。没有从本核同址 Store 读出的情形。
        pair = (int(b<c),int(a<d)) if pattern=="MP" else (int(c<b),int(a<d))
        result.setdefault(pair,[]).append("".join(p))
    return result


BASE = 0x8000
MEM = {BASE+k:0x10+k for k in range(8)}
WRITES = [Store("S0",BASE,4,0x44332211),
          Store("S1",BASE+2,2,0xaabb),
          Store("S2",BASE+3,1,0xcc)]


if __name__ == "__main__":
    parts,uncertain = forward(BASE,8,WRITES,MEM)
    for i,(src,b) in enumerate(parts):
        print(f"+{i}  {src:6}  {b:02x}")
    print(f"合并 0x{combine(parts):016x}")
    for k,target in (("MP",(1,0)),("SB",(0,0))):
        for left in (False,True):
            for right in (False,True):
                subset = orders(k,left,right)
                print(k,int(left),int(right),sum(map(len,subset.values())),
                      "符合目标的排列",subset.get(target,[]))
