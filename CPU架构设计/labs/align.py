"""第 6 章的两条指令对齐器。演示 16/32 位分界、按前缀接收和冲刷。

以半字表示取指队列。各响应已经排回当前路径的顺序，页故障用 None 表示。
不支持更长指令、地址回绕或中间出现的取指洞。只标记长度，不判断编码合法性。
"""
from collections import deque
from dataclasses import dataclass

BLOCKS = [(0x1ff8,(0x0511,0x0313,0x0113,0x2283)),
          (0x2000,(0x0005,0x9616,0x8363,0x0002)),
          (0x2008,(0x167d,0x8082,0x9082,0x0001))]


@dataclass(frozen=True)
class Word:
    pc: int
    raw: int | None
    parcels: int
    fault: int | None = None


class Aligner:
    def __init__(self, pc, capacity=12):
        self.capacity = capacity
        self.epoch = -1
        self.redirect(pc)

    def redirect(self, pc):
        if pc & 1:
            raise ValueError("入口须按半字对齐")
        self.pc = pc
        self.q = deque()
        self.epoch += 1
        self.closed = False

    def feed(self, epoch, addr, parcels):
        """整批接收或一概等待。重定向以前已发出的响应只作废弃。"""
        if epoch != self.epoch:
            return "丢弃旧响应"
        if self.closed:
            return "已记录错误"
        if addr != self.pc + len(self.q)*2:
            raise ValueError("路径不连续，跳转要另开一段")
        items = []
        for h in parcels:
            items.append(h)
            if h is None:
                break
            if h < 0 or h > 0xffff:
                raise ValueError("半字越界")
        if len(items)+len(self.q) > self.capacity:
            return "等待"
        if items and items[-1] is None:
            self.closed = True
        self.q.extend(items)
        return "接收"

    def peek(self):
        out = []
        h = list(self.q)
        i = 0
        while len(out) < 2 and i < len(h):
            pc = self.pc + i*2
            if h[i] is None:
                out.append(Word(pc,None,1,pc))
                break
            n = 2 if h[i]&3 == 3 else 1
            if i+n > len(h):
                break
            if n == 2 and h[i+1] is None:
                out.append(Word(pc,None,2,pc+2))
                break
            raw = h[i] if n == 1 else h[i] | (h[i+1]<<16)
            out.append(Word(pc,raw,n))
            i += n
        return out

    def pop(self, count):
        offered = self.peek()
        if not 0 <= count <= len(offered):
            raise ValueError("不能接收尚未凑齐的指令")
        for instr in offered[:count]:
            for _ in range(instr.parcels):
                self.q.popleft()
            self.pc += 2 * instr.parcels
        return offered[:count]


def admit(demands, credits, width=2):
    """一个槽中的需求同时生效。下一槽只能使用前面扣除以后的余额。"""
    left = credits.copy()
    n = 0
    for request in demands[:width]:
        if any(num > left.get(kind,0) for kind,num in request.items()):
            break
        for kind,num in request.items():
            left[kind] = left.get(kind,0) - num
        n += 1
    return n,left


def demo():
    u = Aligner(0x1ff8)
    for cycle,(b,quota) in enumerate([(0,2),(1,1),(2,0),(None,2),(None,2)],1):
        if b is not None:
            # 只追到 c.jr。此处假定条件分支猜不跳，返回以后另开路径。
            start, data = BLOCKS[b]
            u.feed(u.epoch,start,data[:2] if b == 2 else data)
        show = " ".join(f"{w.pc:04x}" for w in u.peek())
        u.pop(min(quota,len(u.peek())))
        print(f"拍 {cycle}   提出 {show:9}  接收 {quota}  余 {len(u.q)} 个半字")
    u.redirect(0x1ffe)
    u.feed(u.epoch,0x1ffe,[0x2283,None])
    fault = u.pop(1)[0]
    print(f"故障指令 {fault.pc:#x}，缺少 {fault.fault:#x} 的半字")


if __name__ == "__main__":
    demo()
