"""第 2 章的单组替换和四个存储体示例。每个字母代表不同的行。"""
from dataclasses import dataclass, field
import argparse


def split(addr, sets=64, size=64):
    block, offset = divmod(addr, size)
    tag, index = divmod(block, sets)
    return tag, index, offset


@dataclass
class Set4:
    tree: bool
    ways: list = field(default_factory=lambda: [None] * 4)
    recent: list = field(default_factory=list)  # 最久未用在前
    bits: list = field(default_factory=lambda: [0, 0, 0])

    def access(self, name):
        hit = name in self.ways
        if hit:
            way = self.ways.index(name)
        elif None in self.ways:
            way = self.ways.index(None)
        elif self.tree:
            side = self.bits[0]
            way = side * 2 + self.bits[1 + side]
        else:
            way = self.recent[0]
        old = self.ways[way]
        self.ways[way] = name
        if way in self.recent:
            self.recent.remove(way)
        self.recent.append(way)
        half, leaf = divmod(way, 2)
        self.bits[0] = 1 - half
        self.bits[1 + half] = 1 - leaf
        return hit, way, old if not hit else None


def trace(seq):
    models = [Set4(False), Set4(True)]
    for ch in seq:
        result = []
        for m in models:
            hit, way, victim = m.access(ch)
            state = "".join(v or "-" for v in m.ways)
            order = m.bits if m.tree else [m.ways[i] for i in m.recent]
            result.append((hit, way, victim, state, "".join(map(str, order))))
        yield ch, result


def banks(address, size, count=4, unit=8):
    """每个存储体一次读 unit 个字节。返回这次访问要读的各个单元所在的体号。"""
    if size <= 0 or address < 0 or min(unit, count) <= 0:
        raise ValueError("地址须为非负数，访问长度、体数及单元宽度须为正数")
    return [i % count for i in range(address//unit, (address + size - 1)//unit + 1)]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sequence", nargs="?", default="ABCDAECB")
    args = p.parse_args()
    misses = [0, 0]
    print("输入   LRU 各路 次序 淘汰   PLRU 各路 树位 淘汰")
    for ch, results in trace(args.sequence):
        fields = []
        for i, (hit, way, old, state, order) in enumerate(results):
            misses[i] += int(not hit)
            fields.append(f"{'H' if hit else 'M'}   {state} {order:4}  {old or '-'}")
        print(f" {ch}     {fields[0]}      {fields[1]}")
    print(f"缺失次数  LRU {misses[0]}   PLRU {misses[1]}")
