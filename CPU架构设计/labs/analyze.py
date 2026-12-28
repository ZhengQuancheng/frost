"""将第 11 章三种原始记录排在同一时标上。只用标准库。"""
from collections import Counter
from pathlib import Path
import argparse

RECORDS = Path(__file__).resolve().parent / "records"
PERIOD = 3000
ORIGIN = 2070000
HEX = set("pc target dest addr va vpn tval val data mask key old next live done hist hit "
          "own prov alloc down altupd we a b".split())


def trace(path):
    """返回记录字段。时间戳保留原单位。tag、row 为十进制，位串和地址为十六进制。"""
    out = []
    for line in path.read_text().splitlines():
        tokens = line.split()
        if tokens[0] in ("STEP", "BOOK"):
            time, kind, fields = tokens[1], tokens[2], tokens[3:]
        else:
            time, kind, fields = tokens[0], "retire", tokens[1:]
        event = dict(time=int(time), kind=kind)
        if event["time"] % PERIOD:
            raise ValueError(f"时间戳没有落在采样沿上。{line}")
        for field in fields:
            key, s = field.split("=")
            if key == "rd":
                s = s.removeprefix("x")
            # btb/f0 的位置、标签均为十进制。save 的 hit 是四张表的命中掩码。
            event[key] = int(s, 16 if key in HEX else 10)
        out.append(event)
    return out


def read(case, root=RECORDS):
    streams = [trace(root / f"{case}.{ext}") for ext in ("retire", "events", "steps")
               if (root / f"{case}.{ext}").is_file()]
    if not streams:
        raise FileNotFoundError(f"{root} 中没有 {case} 号记录")
    return sorted(sum(streams, []), key=lambda x: x["time"])


def cycle(event):
    return (event["time"] - ORIGIN) // PERIOD


def main_code(events, kind="retire"):
    return [e for e in events if e["kind"] == kind and 0x1000 <= e["pc"] < 0x2000]


def key_for(pc, history, length):
    """复算本配置下四张方向表中的一张。支持同一字内的两个半字入口。"""
    def fold(x, n):
        m = (1 << n) - 1
        out = 0
        while x:
            out ^= x & m
            x >>= n
        return out
    h = history & ((1 << length) - 1)
    row = ((pc >> 3) ^ (pc >> 12) ^ fold(h, 9)) & 0x1ff
    tag = ((pc >> 2) ^ fold(h, 10) ^ (fold(h, 9) << 1) ^ ((pc >> 1) & 1)) & 0x3ff
    return (pc >> 2) & 1, row, tag


def pattern(events):
    """只分析 pattern.S 的主程序。两条条件分支分属不同的体。
    先用提交的 PC 和 tag 回找本次分配，再按保存位置和训练端口核对。
    不把分配流或执行流直接当作正确路径。"""
    begin = main_code(events, "new")[0]["time"]
    end = main_code(events, "rob")[-1]["time"] + PERIOD
    by_slot, by_row, saved = {}, {}, {}
    steps = [e for e in events if begin - 2*PERIOD <= e["time"] <= end]
    writes = {e["time"]: e for e in steps if e["kind"] == "write"}
    choices = {e["time"] + PERIOD: e for e in steps if e["kind"] == "select"}
    edits = {}
    for e in steps:
        if e["kind"] == "edit":
            edits.setdefault(e["time"], []).append(e)
    commits, training = [], []
    for e in steps:
        kind = e["kind"]
        if kind == "save":
            saved[e["row"]] = e
        elif kind == "link":
            by_row[e["tag"]] = saved[e["row"]]
        elif kind == "new":
            by_slot[e["tag"]] = e
        elif kind == "rob" and e["pc"] in (0x1008, 0x101c):
            a, s = by_slot[e["tag"]], by_row[e["tag"]]
            if a["pc"] != e["pc"] or not s["valid"] or s["jalr"] or a["time"] > e["time"]:
                raise ValueError(f"分配、保存和提交不能配对 {a} {s} {e}")
            commits.append((e, a, s))
        elif kind == "train":
            training.append(e)
    results = []
    if len(training) != len(commits):
        raise ValueError("本段两条条件分支的训练总数和提交总数不同")
    for (r, a, s), tr in zip(commits, training):
        ts = tr["time"]
        sel = choices[ts]
        changed = edits.get(ts, [])
        if (sel["row"] != s["row"] or sel["time"] < r["time"] or
                s["bank"] != tr["bank"] or s["hit"] != tr["hit"] or
                r["taken"] != tr["actual"] or r["miss"] != tr["miss"] or
                (a["pred"] ^ r["taken"]) != r["miss"]):
            raise ValueError(f"预测和训练没有对上 {r} {a} {s} {tr}")
        if tr["we"] != sum(1 << e["table"] for e in changed):
            raise ValueError("训练使能和写项不符")
        if changed and writes.get(ts + PERIOD, {}).get("mask") != tr["we"]:
            raise ValueError("训练下一拍的写使能不符")
        results.append(dict(pc=r["pc"], pred=a["pred"], tag=r["tag"], row=s["row"],
                            hist=s["hist"], ret=cycle(r)-1, train=cycle(tr),
                            port=r["port"], edits=changed, **tr))
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", choices=["0", "1", "2", "p", "near", "hint", "nearhint", "d34", "d35", "s0", "s1", "s2", "s3"],
                   nargs="?", default="0")
    p.add_argument("--records", type=Path, default=RECORDS)
    p.add_argument("--from-t", type=int, default=-25)
    p.add_argument("--to-t", type=int, help="末拍，s0～s3 默认为 430，其他实验默认为 130")
    p.add_argument("--align", action="store_true", help="将首次送出的 0x5000 数据地址作为第 0 拍")
    p.add_argument("--only", help="按事件名称筛选，可用逗号分隔")
    args = p.parse_args()
    ev = read(args.case, args.records)
    retired = main_code(ev)
    span = cycle(retired[-1]) - cycle(retired[0]) + 1
    widths = Counter(Counter(cycle(e) for e in retired).values())
    print(f"主程序正常退休 {len(retired)} 条，首尾计入共 {span} 拍，"
          f"双交 {widths[2]} 拍，单交 {widths[1]} 拍，其余 {span-sum(widths.values())} 拍")
    shift = 0
    split = args.case.startswith("s")
    if args.to_t is None:
        args.to_t = 430 if split else 130
    if split:
        start = next((e for e in ev if e["kind"] == "mastart"), None)
        if not start:
            p.error("记录中缺少非对齐访存的启动事件")
        shift = cycle(start)
        print(f"以首次 mastart（时间戳 {start['time']}）为第 0 拍。madone 另计，不走普通提交口。")
        if not args.only:
            args.only = "mastart,mawalk,mapte,mareq,madata,maack,mawb,mafault,madone,macount,marf,trap,store"
    elif args.align or args.case in ("d34", "d35"):
        shift = next((cycle(e) for e in ev if e["kind"] == "input" and e["va"] == 0x5000), None)
        if shift is None:
            p.error("记录中没有向 DMMU 送入 0x5000 的事件")
        print(f"以时间戳 {ORIGIN + shift * PERIOD} 为第 0 拍")
    if args.case == "p" and not args.only:
        branches = pattern(ev)
        print(" 次  预测 实际  号  FTQ   保存的历史（十六进制）           命中 分配  退休拍 训练拍")
        for pc in (0x1008, 0x101c):
            group = [b for b in branches if b["pc"] == pc]
            for j, b in enumerate(group):
                if pc == 0x1008 and j < 12:
                    print(f"{j+1:3}   {'NT'[b['pred']]}   {'NT'[b['actual']]}   {b['tag']:2}   "
                          f"{b['row']:2}  {b['hist']:32x}  {b['hit']:2x}   {b['alloc']:2x}   "
                          f"{b['ret']:4}  {b['train']:4}")
            print(f"0x{pc:x}  条数 {len(group)}，误判 {sum(b['miss'] for b in group)}，"
                  f"命中掩码分布 {dict(Counter(b['hit'] for b in group))}")
        return
    keep = args.only.split(",") if args.only else (
        "input", "output", "response", "branch", "recover", "retire", "trap")
    for e in ev:
        if e["kind"] in keep and args.from_t <= cycle(e)-shift <= args.to_t:
            fields = [f"{k}={v:x}" if k in HEX else f"{k}={v}"
                      for k, v in e.items() if k not in ("time", "kind")]
            print(f"{cycle(e)-shift:5} {e['kind']:10} " + " ".join(fields))


if __name__ == "__main__":
    main()
