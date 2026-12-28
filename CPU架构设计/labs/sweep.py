"""不改镜像，改变 DDR_MODEL_LATENCY，重做第 11 章末的 129 次实验。"""
from pathlib import Path
import argparse
import csv

from analyze import cycle, main_code, read, trace, RECORDS
from run import HERE, ROOT, build, save_records, simulate


def measure(events, ref, latency, marker):
    """先比较所有正常退休指令，再以第一次送入 0x5000 的时间为原点。"""
    def result(e):
        return e["pc"], e.get("rd"), e.get("val")
    retired = main_code(events)
    if list(map(result, retired)) != list(map(result, ref)):
        raise ValueError("主程序退休的指令或寄存器记录改变了")
    start = next(cycle(e) for e in events if e["kind"] == "input" and e["va"] == 0x5000)
    first, last = cycle(retired[0]), cycle(retired[-1])
    branches = [e for e in main_code(events, "branch") if e["pc"] == 0x1008]
    comparisons = [e for e in main_code(events, "compare") if e["pc"] == 0x1008]
    if [(e["time"], e["tag"]) for e in comparisons] != [(e["time"], e["tag"]) for e in branches]:
        raise ValueError("比较和判定记录不符")
    miss, = [e for e in branches if e["miss"]]
    recover = next(e for e in events if e["kind"] == "recover" and e["partial"] and
                   e["time"] > miss["time"] and e["tag"] == miss["tag"])
    keep = (recover["tag"] - recover["head"]) % 32 + 1
    faults = [e for e in events if e["kind"] == "output" and e["fault"] and
              0x5000 <= e["addr"] < 0x6000]
    return dict(delay=latency, marker=marker, span=last-first+1, first=first-start,
                last=last-start, c3=cycle(miss)-start, faults=len(faults),
                compares=len(branches), dropped=recover["n"]-keep,
                order=" ".join(f"{e['tag']}@{cycle(e)-start}" for e in comparisons))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--prefix", default="riscv64-unknown-elf-")
    p.add_argument("--sim", type=Path, required=True, help="启用 RUNTIME_DDR 及两份标量观察点的仿真器")
    p.add_argument("--out", type=Path, default=HERE / "build" / "sweep")
    p.add_argument("--delays", type=int, nargs="+", default=range(129))
    a = p.parse_args()
    if not a.sim.is_file() or not all(0 <= i < 65536 for i in a.delays):
        p.error("请检查仿真器路径和延迟参数")
    out = a.out.resolve()
    if out == RECORDS:
        p.error("输出目录不能是随书记录目录")
    ref = main_code(trace(RECORDS / "0.retire"))
    build(0, out / "image", a.root.resolve(), a.prefix)
    results = []
    for n in a.delays:
        dest = out / str(n)
        summary, data = simulate(a.sim.resolve(), dest, out / "image", [f"+DDR_MODEL_LATENCY={n}"])
        if f"DDR latency={n} jitter=0 reorder=0 stress=0 " not in (dest / "native.log").read_text():
            raise ValueError("请核实 RUNTIME_DDR 及延迟设置")
        save_records(dest, "0", data)
        row = measure(read("0", dest), ref, n, summary["marker_cycle"])
        print(n, "比较次数", row["compares"], "次序", row["order"])
        results.append(row)
    with (out / "sweep.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
