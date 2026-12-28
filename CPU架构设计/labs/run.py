"""在 FROST 原生仿真器中运行《CPU架构设计》的用例。仅依赖 Python 标准库。"""
from pathlib import Path
import argparse
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SECTIONS = [".probe", ".finish", ".pages", ".input", ".result", ".nearby", ".upper"]


def build(case, dest, root, prefix, pattern=False, near=False, split=False):
    dest.mkdir(parents=True, exist_ok=True)

    def run(tool, *args, stdout=None):
        subprocess.run([prefix + tool, *args], check=True, cwd=dest, stdout=stdout)

    march = "rv64i_zicsr_zifencei"
    source = "split.S" if split else "pattern.S" if pattern else "zero.S"
    run("gcc", "-march=" + march, "-mabi=lp64", "-nostdlib", "-nostartfiles",
        "-Wl,--no-relax,--build-id=none", "-T", HERE / "zero.ld", f"-DCASE={case}",
        *(["-DNEAR"] if near else []),
        HERE / source, "-o", "zero.elf")
    with (dest / "zero.dis").open("wb") as f:
        run("objdump", "-d", "-M", "no-aliases,numeric", "zero.elf", stdout=f)
    fmt = ("-O", "verilog", "--verilog-data-width", "4")
    run("objcopy", *fmt, "-j", ".boot", "zero.elf", "sw.mem")
    subprocess.run([sys.executable, root / "sw/common/make_dword_mem.py",
                    "sw.mem", "sw64.mem"], check=True, cwd=dest)
    run("objcopy", *fmt, *(k for s in SECTIONS for k in ("-j", s)),
        "--change-addresses", "-0x80000000", "zero.elf", "sw_ddr.mem")


def simulate(sim, dest, images, extra=()):
    """在独立目录保存本次总输出，并另取三种记录。"""
    dest.mkdir(parents=True, exist_ok=True)
    with (dest / "native.log").open("wb") as log:
        proc = subprocess.run([sim, "--mem-dir", images, "--max-cycles", "500000",
                               "--retire-trace", dest / "retire.log", "--uart-out", dest / "uart.txt",
                               "--summary-json", dest / "summary.json", *extra],
                              cwd=dest, stdout=log, stderr=subprocess.STDOUT)
    if proc.returncode:
        raise SystemExit(f"仿真器退出码 {proc.returncode}。请查看 {dest / 'native.log'}")
    summary = json.loads((dest / "summary.json").read_text())
    if ("<<PASS>>" not in (dest / "uart.txt").read_text() or
            not summary["passed"] or summary["failed"]):
        raise SystemExit(f"用例未通过。请查看 {dest / 'native.log'}")
    output = (dest / "native.log").read_bytes().splitlines(keepends=True)
    data = {"retire": (dest / "retire.log").read_bytes()}
    for name, prefix in (("events", b"BOOK "), ("steps", b"STEP ")):
        data[name] = b"".join(x for x in output if x.startswith(prefix))
    return summary, data


def save_records(root, label, data):
    root.mkdir(parents=True, exist_ok=True)
    if root.samefile(HERE / "records"):
        raise SystemExit("请选择另一个目录，以免覆盖书中的参考记录。")
    if not all(data.values()):
        raise SystemExit("记录不全，请检查仿真器是否编入相应的观察点。")
    for name, body in data.items():
        (root / f"{label}.{name}").write_bytes(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="FROST 仓库根目录")
    parser.add_argument("--sim", type=Path, help="frost-native 可执行文件")
    parser.add_argument("--out", type=Path, default=HERE / "build", help="工作目录")
    parser.add_argument("--records", type=Path, help="另存可交给 analyze.py 的三种记录")
    parser.add_argument("--prefix", default="riscv64-unknown-elf-")
    parser.add_argument("--build-only", action="store_true", help="只生成镜像和反汇编")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pattern", action="store_true", help="运行 96 轮 NNT 分支实验")
    mode.add_argument("--near", action="store_true", help="将 0 号输出改映到 0x6000")
    mode.add_argument("--split", action="store_true", help="运行四组非对齐访存实验")
    args = parser.parse_args()
    if args.build_only and args.records:
        parser.error("--build-only 不运行仿真，不能配合 --records")
    root = args.root.resolve()
    sim = (args.sim or root / "hw/sim/native/sim_build/model_t1_a1_s0_host/frost-native").resolve()
    if not args.build_only and not sim.is_file():
        parser.error("找不到仿真器，请指定 --sim 或使用 --build-only")
    for case in range(4 if args.split else 1 if args.pattern or args.near else 3):
        dest = args.out.resolve() / (f"split{case}" if args.split else "near" if args.near else "pattern" if args.pattern else f"case{case}")
        build(case, dest, root, args.prefix, args.pattern, args.near, args.split)
        if args.build_only:
            continue
        label = f"s{case}" if args.split else "near" if args.near else "p" if args.pattern else str(case)
        summary, data = simulate(sim, dest, dest)
        if args.records:
            save_records(args.records.resolve(), label, data)
        print(f"{label} 通过，串口标记在第 {summary['marker_cycle']} 拍。日志在 {dest}")


if __name__ == "__main__":
    main()
