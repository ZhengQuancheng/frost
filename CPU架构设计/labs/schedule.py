"""第 1 章的发射实验。输入按拍排列，结果均以发射拍为基准。"""
from math import ceil
PROGRAM = "A1 B1 C1 D1 E1 A2 B2 C2 D2 E2 A3 B3 C3 F G".split()
READS = {
    "A1": [], "B1": [], "C1": ["A1"], "D1": ["A1"], "E1": [],
    "A2": ["B1"], "B2": ["B1"], "C2": ["A2"], "D2": ["A2", "D1"], "E2": [],
    "A3": ["B2"], "B3": ["B2"], "C3": ["A3"], "F": ["D2"], "G": [],
}
EXAMPLE = ["A1 B1", "A2 B2", "E1 B3", "A3 E2", "C1 D1", "C2 D2", "F G", "C3"]


def allowed(op, row, ready, cycle):
    if len(row) >= 2 or any(ready.get(src, float("inf")) > cycle for src in READS[op]):
        return False
    for group in ["AF", "CEG"]:
        if op[0] in group and any(prev[0] in group for prev in row):
            return False
    return True


def inorder(load_latency=4):
    if load_latency < 1:
        raise ValueError("延迟须为正数")
    ready, table = {}, []
    for op in PROGRAM:
        while not table or not allowed(op, table[-1], ready, len(table)):
            table.append([])
        table[-1].append(op)
        ready[op] = len(table) + (load_latency if op.startswith("A") else 1)
    return [" ".join(row) for row in table]


def verify(table, load_latency=4):
    ready = {}
    for cycle, line in enumerate(table, 1):
        row = []
        for op in line.split():
            if op in ready or not allowed(op, row, ready, cycle):
                raise ValueError(f"第 {cycle} 拍不能发射 {op}")
            row.append(op)
            ready[op] = cycle + (load_latency if op.startswith("A") else 1)
    if set(ready) != set(PROGRAM):
        raise ValueError("指令不全")
    return len(table)


if __name__ == "__main__":
    for name, table in [("顺序发射", inorder()), ("乱序发射", EXAMPLE)]:
        n = verify(table)
        print(name, n, "拍")
        for i, row in enumerate(table, 1):
            print(f"{i:2}", row or "—")
    assert verify(inorder()) == 16 and verify(EXAMPLE) == ceil(len(PROGRAM) / 2)
