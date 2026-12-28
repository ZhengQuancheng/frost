"""第 7 章。统一物理寄存器堆，顺序改名/提交，分支检查点及倒序撤销。

这是用于核对物理编号寿命的顺序参考模型。commit 要由调用者保证指令已经做完，
且没有异常。未实现寄存器共享、提前回收和迟到写回通路。
"""
from dataclasses import dataclass, field
from decode import decode, WORDS

OPS = {chr(ord("A")+n):decode(w) for n,w in enumerate(WORDS)}


@dataclass(frozen=True)
class Entry:
    label: str
    logical: tuple[int,...]
    src: tuple[int,...]
    arch: int | None = None
    old: int | None = None
    new: int | None = None


@dataclass
class Snapshot:
    entry: Entry
    mapping: list[int]
    allocated: set[int] = field(default_factory=set)


class Rename:
    def __init__(self, n=48):
        if n < 32:
            raise ValueError("本例至少需要 32 个物理编号（含常量 P0）")
        self.universe = set(range(n))
        self.free = set(range(32,n))
        self.spec = list(range(32))
        self.committed = self.spec.copy()
        self.rob = []
        self.cps = []

    def rename(self, label, src, dest=None, branch=False):
        if dest == 0:
            dest = None
        if dest is not None and not self.free:
            raise BufferError("没有空闲的物理寄存器")
        tags = tuple(self.spec[i] for i in src)
        old = new = None
        if dest is not None:
            old = self.spec[dest]
            new = min(self.free)
            self.free.remove(new)
            self.spec[dest] = new
            for q in self.cps:
                q.allocated.add(new)
        row = Entry(label,tuple(src),tags,dest,old,new)
        self.rob.append(row)
        if branch:
            # 检查点位于本条之后，故本条若写链接寄存器，结果也保留。
            self.cps.append(Snapshot(row,self.spec.copy()))
        self.check()
        return row

    def add(self, label):
        ins = OPS[label[0]]
        src = tuple(x for x in (ins.src1,ins.src2) if x is not None)
        return self.rename(label,src,ins.dest,ins.op in {"beq","jalr"})

    def commit(self):
        row = self.rob.pop(0)
        self.cps = [c for c in self.cps if c.entry is not row]
        if row.arch is not None:
            assert self.committed[row.arch] == row.old and row.old not in self.free
            self.committed[row.arch] = row.new
            self.free.add(row.old)
        self.check()
        return row

    def recover(self, branch, method="checkpoint"):
        # 恢复顺序相同，两条路径只在如何找回映射和空位上有区别。
        i = next(i for i,r in enumerate(self.rob) if r is branch)
        cp = next(c for c in self.cps if c.entry is branch)
        if method == "checkpoint":
            self.spec = cp.mapping.copy()
            self.free |= cp.allocated
        elif method == "walk":
            for row in reversed(self.rob[i+1:]):
                if row.arch is not None:
                    assert self.spec[row.arch] == row.new
                    self.spec[row.arch] = row.old
                    self.free.add(row.new)
        else:
            raise ValueError(method)
        self.rob = self.rob[:i+1]
        self.cps = [c for c in self.cps if c is not cp and
                    any(c.entry is r for r in self.rob)]
        self.check()

    def flush(self):
        self.spec = self.committed.copy()
        self.rob.clear()
        self.cps.clear()
        self.free = self.universe - set(self.spec)
        self.check()

    def check(self):
        """把已提交表按在途记录向前重放，独立检查源、旧号和空闲集合。"""
        ref = self.committed.copy()
        busy = set(ref)
        assert len(busy) == 32 and ref[0]==0
        for row in self.rob:
            assert row.src == tuple(ref[i] for i in row.logical)
            if row.arch is not None:
                assert row.new not in busy and row.old == ref[row.arch]
                ref[row.arch] = row.new
                busy.add(row.new)
            for cp in self.cps:
                if cp.entry is row:
                    assert ref == cp.mapping
        assert ref == self.spec
        assert busy == self.universe - self.free and not busy & self.free
        assert self.free <= self.universe


def parallel(mapping, free, group):
    """同批只有有效指令。group 为 (名字, 源元组, 目的)，所有候选先从拍初映射读取。"""
    rows = []
    numbers = iter(sorted(free))
    for label, src, dest in group:
        logical = tuple(src)
        def bypass(reg):
            # rows 中还没有自己，倒序搜索的第一项便是最近写者。
            return next((r.new for r in reversed(rows) if r.arch == reg),mapping[reg])
        new = next(numbers,None) if dest else None
        if dest and new is None:
            raise BufferError("本批需要的物理寄存器过多")
        rows.append(Entry(label,logical,tuple(bypass(s) for s in src),
                          dest or None,bypass(dest) if dest else None,new))
    after = mapping.copy()
    last = {r.arch:r.new for r in rows if r.arch is not None}
    for dest,num in last.items():
        after[dest] = num
    return rows,after,free-set(r.new for r in rows)


def main():
    for method in ("walk","checkpoint"):
        u = Rename()
        for label in "A1 B1 C1 D1 E1 A2 B2 C2 D2 E2 A3 B3 C3".split():
            br = u.add(label)
            if method == "walk":
                print(f"{label}  源 {str(br.src):10}  旧号 {br.old}  新号 {br.new}")
        free0 = u.free.copy()
        u.commit()
        d3 = u.add("D3")
        for label in "E3 A4 B4".split():
            u.add(label)
        print(f"{method}: D3 获得 P{d3.new}，错误路径结束前空闲 {sorted(u.free)}")
        assert d3.new == 5 and 5 not in (free0 | u.free)
        u.recover(br,method)
        assert 5 in u.free and u.free==free0 | {5}
        print("恢复：x5、x10、x12 =",*(u.spec[i] for i in (5,10,12)))
        assert u.add("F").src == (11,37)
        u.add("G")
        while u.rob:
            u.commit()
        assert len(u.free)==16


if __name__ == "__main__":
    main()
