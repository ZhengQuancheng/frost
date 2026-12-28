"""附录 B。逐拍比对五种折叠部件，证明更新等式，统计通用六输入 LUT 的映射。"""
from pathlib import Path
from functools import lru_cache
import argparse
import csv
import json
import random
import shutil
import subprocess
import tempfile

from branch import fold

HERE = Path(__file__).resolve().parent
TESTS = [(8, 3), (6, 9), (18, 9), (54, 9), (128, 9), (128, 10)]


def stimulus(length, width):
    """开头的指令来自表 4.10。新方向 x 在前，y 在后。"""
    g = random.Random(13081 + length*137 + width)
    # 复位，恢复后造出 b4，X=N、Y=T、Z=N，停顿，恢复 X=T，恢复 X=N、Y=N。
    controls = [(1, 1, 1, 1, 0, 1, 0), (0, 0, 1, 0, 0, 0, 0x5a),
                (0, 1, 0, 0, 0, 0, 0), (0, 1, 0, 0, 1, 0, 0),
                (0, 1, 0, 0, 0, 0, 0), (0, 0, 0, 0, 1, 0, 0),
                (0, 1, 1, 0, 1, 0, 0xb4), (0, 0, 1, 1, 0, 0, 0xb4)]
    for _ in range(4096):
        controls.append((int(g.randrange(200) == 0), g.randrange(2), int(g.randrange(6) == 0),
                         g.randrange(2), g.randrange(2), g.randrange(2), g.getrandbits(length)))
    mask = (1 << length) - 1
    h = 0
    for reset, push, restore, pair, x, y, saved in controls:
        saved &= mask
        if reset:
            h = 0
        elif restore or push:
            h = saved if restore else h
            h = (2*h+x) & mask
            if pair:
                h = (2*h+y) & mask
        yield (f"{reset}{push}{restore}{pair}{x}{y} {saved:x} {fold(saved,width):x} "
               f"{h:x} {fold(h,width):x}\n")


def run(dest, *cmd):
    p = subprocess.run(cmd, cwd=dest, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if p.returncode:
        raise SystemExit(f"{' '.join(cmd)}\n{p.stdout[-1600:]}")
    return p.stdout


def simulate(dest, length, width):
    inputs = list(stimulus(length, width))
    (dest / "input.txt").write_text("".join(inputs))
    run(dest, "iverilog", "-g2012", "-s", "bench", "-o", "sim",
        "-P", f"bench.L={length}", "-P", f"bench.K={width}", "fold.sv", "fold_tb.sv")
    result = run(dest, "vvp", "sim")
    if f"PASS L={length} K={width} n={len(inputs)}" not in result:
        raise ValueError(result)


def prove(dest, length, width):
    script = (f"read_verilog -sv fold.sv; chparam -set L {length} -set K {width} fold_check; "
              "prep -top fold_check -flatten; sat -verify -prove bad 0")
    run(dest, "yosys", "-Q", "-p", script)


def verify_registers(dest, length, width):
    """任取两态寄存器。先查同步复位，再查任意一步能否维持状态关系。"""
    setup = (f"read_verilog -sv fold.sv fold_proof.sv; "
             f"chparam -set L {length} -set K {width} history_step; "
             "prep -top history_step -flatten; ")
    prove = "sat -verify -seq 2 -prove-skip 1 -prove consistent 1"
    script = (setup + prove + " -set-at 1 reset 1; " +
              prove + " -set-at 1 consistent 1 -set-at 1 snapshot_ok 1")
    run(dest, "yosys", "-Q", "-p", script)


def negative(dest):
    """故意选错被移出的位，让求解器验证一个能够辨认接线错误的输入。"""
    script = ("read_verilog -sv fold.sv; chparam -set WRONG 1 fold_check; "
              "prep -top fold_check -flatten; sat -verify -set h 180 -set pair 0 "
              "-set x 0 -set y 0 -prove bad 1")
    run(dest, "yosys", "-Q", "-p", script)
    # 高低位组成的历史恢复正确，只有保存的折叠值错一位。
    script = ("read_verilog -sv fold.sv fold_proof.sv; prep -top history_step -flatten; "
              "sat -verify -seq 2 -prove-skip 1 -prove consistent 0 -set-at 1 consistent 1 "
              "-set-at 1 reset 0 -set-at 1 push 1 -set-at 1 restore 1 -set-at 1 pair 0 "
              "-set-at 1 saved_h 180 -set-at 1 saved_f 4 -set-at 1 x 1 -set-at 1 y 0")
    run(dest, "yosys", "-Q", "-p", script)


def cost(dest, length, width, style, explain=False):
    script = (f"read_verilog -sv fold.sv; chparam -set L {length} -set K {width} "
              f"-set STYLE {style} branch_history; synth -top branch_history -flatten -lut 6; "
              "write_json net.json")
    run(dest, "yosys", "-Q", "-p", script)
    net = json.loads((dest / "net.json").read_text())["modules"]["branch_history"]
    lut, ff = {}, {}
    roots = {"0", "1"}
    for port in net["ports"].values():
        if port["direction"] == "input":
            roots.update(port["bits"])
    for cell in net["cells"].values():
        wires = cell["connections"]
        kind = cell["type"]
        if kind == "$scopeinfo":  # 展平前的层次信息，不是逻辑单元
            continue
        if kind == "$lut":
            lut[wires["Y"][0]] = wires["A"]
        elif kind.startswith("$_") and "DFF" in kind:
            q, = wires["Q"]
            data, = wires["D"]
            ff[q] = data
            roots.add(q)
        else:
            raise ValueError(f"未知单元 {kind}，不能直接计算查找表层数")

    @lru_cache(None)
    def levels(bit):
        if bit in roots:
            return 0
        return 1 + max(levels(a) for a in lut[bit])

    folded = net["ports"]["folded"]["bits"]
    # 统计从 F 反向能走到的 LUT，遇到寄存器或部件输入便停下。
    cone = set()
    history = net["ports"]["history"]["bits"]
    indices = {bit: f"h{i}" for i, bit in enumerate(history)}

    def describe(bit):
        if bit in roots:
            return indices.get(bit, "Q" if bit in ff else "in")
        cone.add(bit)
        return "(" + " ".join(map(describe, lut[bit])) + ")"

    trees = [describe(a) for a in folded]
    partial = {b for name, group in net["netnames"].items() if "partial" in name
               for b in group["bits"] if b in lut}
    if explain:
        print(f"  STYLE={style}  F[0] 的输入分组  {trees[0]}")
    return dict(L=length, K=width, style=style, FF=len(ff), LUT=len(lut),
                cone_LUT=len(cone), kept_outside=len(partial - cone),
                to_F=max(map(levels, folded)), to_D=max(map(levels, ff.values())))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", type=Path, help="另存各组统计数字")
    p.add_argument("--compare", action="store_true", help="核对本书给出的综合网表统计")
    p.add_argument("--explain", action="store_true", help="显示从 F[0] 反查的各级 LUT 输入")
    args = p.parse_args()
    if args.csv and args.csv.resolve().is_relative_to((HERE / "records").resolve()):
        p.error("请把自己的统计文件放在随书记录目录以外")
    data = []
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        for name in ("fold.sv", "fold_tb.sv", "fold_proof.sv"):
            shutil.copy(HERE / name, dest)
        print(run(dest, "yosys", "-V").strip())
        negative(dest)
        # 同时触及 K=2、L=2 以及每列 6/7、11/12、16/17 个输入的分界。
        for length in (2, 13, 23, 33):
            prove(dest, length, 2)
            verify_registers(dest, length, 2)
        print("两处故意接错的试验、四组边界参数检查通过")
        for length, width in TESTS:
            simulate(dest, length, width)
            prove(dest, length, width)
            verify_registers(dest, length, width)
            print(f"仿真、组合等价、复位与逐拍保持检查通过  L={length} K={width}")
            for style in range(5):
                row = cost(dest, length, width, style, args.explain)
                print("  " + " ".join(f"{k}={v}" for k, v in row.items()))
                data.append(row)
    if args.compare:
        with (HERE / "records" / "fold.csv").open() as f:
            expected = list(csv.DictReader(f))
        if [{k: str(v) for k, v in r.items()} for r in data] != expected:
            raise SystemExit("映射统计不同，请比较工具版本、LUT 大小和综合步骤。")
    if args.csv:
        with args.csv.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)


if __name__ == "__main__":
    main()
