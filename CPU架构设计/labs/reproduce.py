"""在干净的目录中编译与第 11 章对应的模型，重新运行，和随书记录比较。

示例  python3 -B reproduce.py scalar
      python3 -B reproduce.py sweep hint --jobs 6 --out /tmp/frost-exp
"""
from pathlib import Path
import argparse
import csv
import json
import os
import subprocess
import sys

from run import HERE, ROOT

REF = HERE / "records"
PARTS = ("scalar", "sweep", "hint")


def native(root, part, out, jobs):
    probes = [str(HERE / "observe.sv"), str(HERE / "follow.sv")]
    if part == "scalar":
        probes.append(str(HERE / "misalign.sv"))
    folder = out / "sim"
    cmd = ["make", "-C", str(root / "hw/sim/native"), "build", f"SIM_BUILD={folder}",
           f"NUMBER_OF_CPU_CORES={jobs}", "CXX=g++", "CXX_OPT_FAST=-O1", "CXX_OPT_GLOBAL=-O1",
           "CXX_OPT_SLOW=-O0", "THREADS=1", "ASSERTIONS=1", "SAVABLE=0", "RANDOM_START=0",
           f"RUNTIME_DDR={int(part == 'sweep')}", "SIM_MEM_SIZE_BYTES=262144",
           "ENABLE_CACHED_TIER=1", "DDR_MODEL_BYTES=67108864", "DDR_MODEL_LATENCY=80",
           "SIM_FAST_MAINT=1", "MEMORY_LINK_STAGES=0", "MISALIGNED_HW=1",
           "FROST_VERILATOR_EXTRA_ARGS=" + " ".join(probes)]
    print(f"开始编译 {part}，日志在 {out / 'build.log'}", flush=True)
    with (out / "build.log").open("w") as f:
        f.write(" ".join(cmd) + "\n")
        f.flush()
        result = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT)
    if result.returncode:
        raise SystemExit(f"构建未完成，请查看 {out / 'build.log'}")
    model, = folder.glob("model_*/frost-native")
    return model


def match(new, original):
    if new.read_bytes() != original.read_bytes():
        raise SystemExit(f"两份记录不同，请比较 {new} 和 {original}")


def reproduce(part, args):
    root = args.root.resolve()
    out = args.out.resolve() / part
    out.mkdir(parents=True, exist_ok=False)

    def run(name, *extra):
        subprocess.run([sys.executable, "-B", HERE / name, "--root", root,
                        "--out", out, *extra], check=True)

    source = root
    if part == "hint":
        run("hint.py", "--prepare")
        source = out / "model"
    sim = native(source, part, out, args.jobs)
    sim_args = ["--sim", sim, "--prefix", args.prefix]
    records = out / "records"
    if part == "hint":
        run("hint.py", *sim_args)
        run("hint.py", *sim_args, "--near")
        paths = {"0": "0/0", "hint": "0/hint", "near": "near/near", "nearhint": "near/nearhint"}
    elif part == "sweep":
        run("sweep.py", *sim_args)
        match(out / "sweep.csv", REF / "sweep.csv")
        paths = {"0": "80", "d34": "34", "d35": "35"}
    else:
        for option in ([], ["--pattern"], ["--near"], ["--split"]):
            run("run.py", *sim_args, *option, "--records", records)
        paths = {"0": "case0", "1": "case1", "2": "case2", "p": "pattern", "near": "near"}
        paths.update({f"s{i}": f"split{i}" for i in range(4)})
    with (REF / "runs.csv").open() as f:
        index = {r["case"]: r for r in csv.DictReader(f)}
    for key, path in paths.items():
        for suffix in (".retire", ".events", ".steps"):
            output = out / path / ("0" + suffix) if part == "sweep" else records / (key + suffix)
            match(output, REF / (key + suffix))
        actual = json.loads((out / path / "summary.json").read_text())
        for field, expected in index[key].items():
            if field != "case" and str(actual[field]) != expected:
                raise SystemExit(f"{key} 的 {field} 与随书记录不符")
    print(f"{part} 的记录与仿真摘要核对通过。", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parts", nargs="+", choices=PARTS)
    parser.add_argument("--root", type=Path, default=ROOT, help="FROST 工程根目录")
    parser.add_argument("--out", type=Path, default=HERE / "build" / "repro", help="为每种模型新建一个子目录")
    parser.add_argument("--prefix", default="riscv64-unknown-elf-")
    parser.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1))
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("编译进程数必须为正")
    if not (args.root / "hw/sim/native/Makefile").exists():
        parser.error("找不到原生仿真工程，请指定 --root")
    if any((args.out / part).exists() for part in args.parts):
        parser.error("所选模型的子目录已经存在，请用 --out 指向新的实验位置")
    for part in dict.fromkeys(args.parts):
        reproduce(part, args)


if __name__ == "__main__":
    main()
