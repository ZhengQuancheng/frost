"""第 4 章。只在正确路径上串行训练，每次预测后立刻得到真实方向。"""
from dataclasses import dataclass
import argparse

LENGTHS = (0, 2, 4, 8)
PRED = "NT"


def sat(x, good, low=0, high=3):
    return min(high, max(low, x + (1 if good else -1)))


def fold(v, width):
    if v < 0 or width < 1:
        raise ValueError("折叠需要非负数和正的位宽")
    mask, out = (1 << width) - 1, 0
    while v:
        out ^= v & mask
        v >>= width
    return out


def address(pc, hist, bank):
    q = pc >> 2
    if bank == 0:
        return q & 15, 0
    h = hist & ((1 << LENGTHS[bank]) - 1)
    a, b = fold(h, 3), fold(h, 4)
    return (q ^ (q >> 3) ^ a) & 7, ((q >> 3) ^ b ^ (a << 1)) & 15


@dataclass
class Entry:
    tag: int
    ctr: int
    u: int = 0


@dataclass(frozen=True)
class Reply:
    history: int
    keys: tuple
    hits: tuple
    p: int
    a: int
    raw: bool
    alt: bool
    weak: bool
    pred: bool
    selector: int


class TinyTage:
    def __init__(self):
        self.history = 0
        self.base = [1] * 16
        self.t = [None] + [[None] * 8 for _ in range(3)]
        self.selector = 0

    def predict(self, pc):
        keys = tuple(address(pc, self.history, n) for n in range(4))
        hits = []
        votes = [self.base[keys[0][0]] >= 2]
        for n in range(1, 4):
            index, tag = keys[n]
            e = self.t[n][index]
            hit = e is not None and e.tag == tag
            if hit:
                hits.append(n)
            votes.append(hit and e.ctr >= 0)
        p, a = ([0, 0] + hits)[-2:][::-1]
        provider = self.t[p][keys[p][0]] if p else None
        weak = bool(p and provider.u == 0 and provider.ctr in (-1, 0))
        pred = votes[a] if weak and self.selector >= 0 else votes[p]
        return Reply(self.history, keys, tuple(hits), p, a, votes[p], votes[a],
                     weak, pred, self.selector)

    def train(self, r, actual):
        """返回分配的表号。前提是没有其他更新穿插在 predict 和 train 之间。"""
        p = r.p
        j = r.keys[p][0]
        if p:
            e = self.t[p][j]
            if r.weak and r.raw != r.alt:
                self.selector = sat(self.selector, r.alt == actual, -8, 7)
            if r.pred != r.alt:
                e.u = sat(e.u, r.pred == actual)
            e.ctr = sat(e.ctr, actual, -4, 3)
        else:
            self.base[j] = sat(self.base[j], actual)
        allocated = 0
        if r.pred != actual:
            for n in range(p + 1, 4):
                index, tag = r.keys[n]
                old = self.t[n][index]
                if old is None or old.u == 0:
                    self.t[n][index] = Entry(tag, 0 if actual else -1)
                    allocated = n
                    break
            else:
                for n in range(p + 1, 4):
                    self.t[n][r.keys[n][0]].u -= 1
        self.history = ((r.history << 1) | int(actual)) & 255
        return allocated


def experiment(seq, pc=0x1008):
    if not seq or any(a not in PRED for a in seq):
        raise ValueError("序列只含 N 和 T")
    model = TinyTage()
    cnt = 1
    last = False
    hist = 0
    table = [1] * 4
    for n, result in enumerate(seq, 1):
        actual = result == "T"
        r = model.predict(pc)
        v = (False, last, cnt >= 2, table[hist] >= 2, r.pred)
        allocated = model.train(r, actual)
        yield n, r, actual, allocated, v
        last = actual
        cnt = sat(cnt, actual)
        table[hist] = sat(table[hist], actual)
        hist = ((hist << 1) | actual) & 3


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sequence", nargs="?", default="NNT" * 4)
    ap.add_argument("--pc", type=lambda x: int(x, 0), default=0x1008)
    args = ap.parse_args()
    print("序号 历史位串  各表索引及标签  主 备 主见 备见 选择器 输出 实际 新分配")
    misses = [0] * 5
    for n, r, actual, alloc, votes in experiment(args.sequence.upper(), args.pc):
        keys = " ".join(f"{j}:{t:x}" for j, t in r.keys[1:])
        print(f"{n:3}  {r.history:08b}  {keys}    {r.p}  {r.a}   {PRED[r.raw]}   "
              f"{PRED[r.alt]}   {r.selector:3}    {PRED[r.pred]}    {PRED[actual]}    {alloc or '—'}")
        misses = [m + int(a != actual) for m, a in zip(misses, votes)]
    print("错误次数", dict(zip(["固定 N", "一位", "两位", "局部两级", "微型 TAGE"], misses)))


if __name__ == "__main__":
    main()
