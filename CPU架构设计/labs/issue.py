"""第 8 章。计算从第一拍发射到最后一拍发射的区间。"""
from dataclasses import dataclass
import argparse
from schedule import PROGRAM, READS, allowed, verify


@dataclass(frozen=True)
class Step:
    t: int
    window: tuple[str,...]
    eligible: tuple[str,...]
    chosen: tuple[str,...]
    entered: tuple[str,...]


def trace(size=15, refill=2, load=4, policy="oldest", lag=0, initial=None):
    """先就绪再按优先级选，送出后填空，下一拍才可用新项。"""
    if initial is None:
        initial = size
    if min(initial,size,refill,load)<1 or initial>size or lag<0:
        raise ValueError("容量、初值、补入宽度及延迟要合理")
    q = PROGRAM[:initial]
    cursor = len(q)
    priorities = {"oldest": "", "chain":"AB", "reverse":""}
    ready = {}
    t = 1
    while q:
        eligible = [op for op in q if allowed(op,[],ready,t)]
        order = sorted(eligible, key=lambda op: (
            op[0] not in priorities[policy],
            PROGRAM.index(op)*(-1 if policy=="reverse" else 1)))
        chosen = []
        for op in order:
            if allowed(op,chosen,ready,t):
                chosen.append(op)
                ready[op] = t + (load if op[0]=="A" else 1) + lag
        rest = [op for op in q if op not in chosen]
        entered = PROGRAM[cursor:cursor+min(refill,size-len(rest))]
        cursor += len(entered)
        yield Step(t,tuple(q),tuple(eligible),tuple(chosen),tuple(entered))
        q = rest + entered
        t += 1
    assert cursor == len(PROGRAM)


def eligible_matrix(age, requests):
    """age[i][j] 为真表示 i 比 j 老，只在有效条目之间比较。"""
    return [i for i,v in enumerate(requests) if v and
            not any(age[j][i] and req for j,req in enumerate(requests))]


def optimum(size=5, load=4):
    """初装满，拍末最多补两项，普通延迟 1。逐层枚举所有可用选择，合并相同状态。

    状态为待发射指令（含暂时看不见的队尾）和已有写者所余的等待拍数。
    在每一层中，队首 size 项就是本拍窗口。允许单发和主动等候。
    """
    from itertools import combinations
    if size <= 0 or load <= 0:
        raise ValueError("必须至少有一个位置和一拍延迟")
    init = (tuple(PROGRAM), ())
    layer = {init:[]}
    seen = {init}
    while layer:
        nxt = {}
        for (pending,timers),history in layer.items():
            if not pending:
                return history
            wait = dict(timers)
            eligible = [op for op in pending[:size] if
                        all(s not in pending and s not in wait for s in READS[op])]
            for n in (2,1,0):
                for row in combinations(eligible,n):
                    if any(sum(op[0] in group for op in row)>1 for group in ("AF","CEG")):
                        continue
                    rest = tuple(op for op in pending if op not in row)
                    remain = {k:v-1 for k,v in timers if v>1}
                    if load>1:
                        remain.update({op:load-1 for op in row if op[0]=="A"})
                    key = (rest,tuple(sorted(remain.items())))
                    if key not in seen:
                        seen.add(key)
                        nxt[key] = history+[" ".join(row)]
        layer = nxt
    raise AssertionError("没有合法的发射表")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name,default in (("size",15),("refill",2),("load",4),("lag",0),("initial",None)):
        p.add_argument("--"+name,type=int,default=default)
    p.add_argument("--policy",choices=("oldest","chain","reverse"),default="oldest")
    args=p.parse_args()
    rows=list(trace(**vars(args)))
    print("拍   拍初可选者                         选中       拍末补入")
    for r in rows:
        print(f"{r.t:2}   {' '.join(r.eligible):32}  {' '.join(r.chosen):10} {' '.join(r.entered)}")
    print("发射区间",verify([" ".join(row.chosen) for row in rows],args.load),"拍")
