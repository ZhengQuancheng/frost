"""第 10 章。8 项 ROB，按序提交两条，异常独占一拍。

每拍先用拍初状态看提交，再登记本拍完成及恢复。只演示例 1.1 末段，
事件时刻是例机的输入，既不预测前端也不模拟 FROST 的执行延迟。
"""
from dataclasses import dataclass


@dataclass
class Slot:
    name: str
    pc: int
    done: bool = False
    result: tuple[int,int] | None = None
    store: tuple[int,int] | None = None
    fault: tuple[int,int] | None = None


class ROB:
    """队列位置取模得到环形槽号，另配一个单调递增的分配序号。"""
    def __init__(self, size=8, start=6):
        self.size = size
        self.head = self.tail = start
        self.active = {}
        self.issue_id = 0
        self.registers = {5:0xfffffffffffffffe,10:0x4ffc,12:5}
        self.stores = []
        self.trap = None
        self.log = []

    def put(self,name):
        if len(self.active)==self.size:
            raise BufferError("ROB 已满")
        index = self.tail
        pc = 0x1000 + 4*"ABCDEFG".index(name[0])
        self.issue_id += 1
        self.active[index] = (self.issue_id,Slot(name,pc))
        self.tail += 1
        return index,self.issue_id

    def finish(self,tag,result=None,store=None,fault=None):
        i,seq = tag
        if i not in self.active or self.active[i][0]!=seq:
            return False
        r = self.active[i][1]
        if r.done:
            raise ValueError("重复完成")
        r.done,r.result,r.store,r.fault = True,result,store,fault
        return True

    def cut(self,tag):
        i,seq = tag
        if i not in self.active or self.active[i][0]!=seq:
            return False
        for k in range(i+1,self.tail):
            del self.active[k]
        self.tail = i+1
        return True

    def retire(self,width=2):
        accepted = []
        for _ in range(width):
            if not self.active:
                break
            _,r = self.active[self.head]
            if not r.done:
                break
            if r.fault is not None:
                if not accepted:
                    self.trap = (r.pc,*r.fault)
                    self.tail = self.head
                    self.active.clear()
                break
            if r.result is not None:
                rd,v = r.result
                if rd:
                    self.registers[rd] = v
            if r.store is not None:
                self.stores.append(r.store)
            accepted.append(r.name)
            del self.active[self.head]
            self.head += 1
        self.log += accepted
        return accepted

    def check(self):
        assert self.head<=self.tail<=self.head+self.size
        assert set(range(self.head,self.tail))==set(self.active)
        assert len({i%self.size for i in self.active})==len(self.active)


def run(last, verbose=False, observe=None):
    if last not in (0,3):
        raise ValueError("只演示输入 0 或 3")
    u = ROB()
    tags = {n:u.put(n) for n in "A3 B3 C3 D3 E3 A4 B4".split()}
    for t in range(1,10):
        accepted = u.retire()
        if t==1:
            u.finish(tags["B3"],(10,0x5000))
            u.finish(tags["E3"])
        elif t==2:
            u.finish(tags["B4"],(10,0x5004))
        elif t==3:
            u.finish(tags["A4"],fault=(13,0x5000))
        elif t==5:
            u.finish(tags["A3"],(5,last))
        elif t==6:
            u.finish(tags["C3"])
            u.finish(tags["D3"],(12,5+last))
            if last==0:
                u.cut(tags["C3"])
        elif t==7 and last==0:
            tags.update({n:u.put(n) for n in ("F","G")})
            # 改道后，F 恰好重用 D3 的位置。旧的身份再来不应被接收。
            assert tags["F"][0]==tags["D3"][0]
            if u.finish(tags["D3"],(12,99)):
                raise AssertionError("旧写回冒用新位置")
        elif t==8 and last==0:
            u.finish(tags["F"],store=(0x8000,5))
            u.finish(tags["G"])
        u.check()
        if observe is not None:
            observe(t, u, accepted)
        if verbose:
            print(f"{t}   {','.join(accepted) or '—':6}   "
                  f"头 {u.head%u.size} 尾 {u.tail%u.size}  余 {len(u.active)}  "
                  f"a0={u.registers[10]:#x}  a2={u.registers[12]}  "
                  f"陷阱 {u.trap or '—'}  写许可 {u.stores or '—'}")
    return u


if __name__=="__main__":
    for x in (0,3):
        print(f"第三个字为 {x}")
        run(x,True)
