"""为第 11 章的对照实验建立一份临时 RTL。原工程不改动。

只在 0 号程序上使用。用 +book_hint 人为指定第三次 C 的方向。
该提示利用输入已知这一事实，不是可推广的预测算法。
"""
from pathlib import Path
import argparse
import shutil

from run import ROOT, HERE, build, simulate, save_records

IF_STAGE = "hw/rtl/cpu_and_mem/cpu/if_stage/if_stage.sv"
BEFORE = "  always_comb begin\n    o_from_if_to_pd.program_counter = s1_pc;"
OLD = "    o_from_if_to_pd.bp_dir_taken = s1_p.bp_dir_taken;"
NEW = "    o_from_if_to_pd.bp_dir_taken = s1_p.bp_dir_taken || book_hint;"
CIRCUIT = """
  // 《CPU架构设计》仿真专用。数 IF 向 PD 交出的第一个位置，饱和后不再改动。
  logic [1:0] book_seen;
  logic book_enabled;
  initial book_enabled = $test$plusargs("book_hint");
  wire book_c = s1_valid && !s1_fault && s1_pc == 'h1008;
  wire book_hint = book_enabled && book_c && book_seen == 2;
  always_ff @(posedge i_clk) begin
    if (i_pipeline_ctrl.reset) book_seen <= 0;
    else if (i_pd_accept && book_c && book_seen != 3) begin
      book_seen <= book_seen + 1'b1;
      if (book_hint) begin
        assert(!s1_p.bp_dir_taken && !s1_tage_pred_valid && !s1_btb_taken);
        $display("STEP %0t hint pc=%0h pred=1", $time, s1_pc);
      end
    end
  end

"""


def prepare(root, dest):
    original = (root / IF_STAGE).read_text()
    if original.count(BEFORE) != 1 or original.count(OLD) != 1:
        raise ValueError("IF 接口已经变动，请核实 RTL 版本")
    dest.mkdir(parents=True, exist_ok=False)
    shutil.copytree(root / "hw/rtl", dest / "hw/rtl")
    src = root / "hw/sim"
    target = dest / "hw/sim"
    (target / "native").mkdir(parents=True)
    for directory in (Path("."), Path("native")):
        for path in (src / directory).iterdir():
            if path.is_file() and (path.suffix in {".sv", ".v", ".svh", ".vlt", ".cpp", ".h", ".mk", ".py"}
                                   or path.name == "Makefile"):
                shutil.copy2(path, target / directory / path.name)
    changed = original.replace(BEFORE, CIRCUIT + BEFORE).replace(OLD, NEW)
    (dest / IF_STAGE).write_text(changed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=HERE / "build" / "hint")
    parser.add_argument("--prepare", action="store_true", help="在输出目录下新建 model 源码副本")
    parser.add_argument("--sim", type=Path, help="用副本编译的原生仿真器")
    parser.add_argument("--near", action="store_true", help="配合第 6 页输出实验")
    parser.add_argument("--prefix", default="riscv64-unknown-elf-")
    args = parser.parse_args()
    out = args.out.resolve()
    if args.prepare:
        if args.sim or args.near:
            parser.error("请先单独使用 --prepare 准备源码")
        prepare(args.root.resolve(), out / "model")
        print("请在以下副本里编译仿真器", out / "model")
        return
    if not args.sim or not args.sim.is_file():
        parser.error("运行实验需要 --sim")
    name = "near" if args.near else "0"
    for_hint = "nearhint" if args.near else "hint"
    images = out / name / "image"
    build(0, images, args.root.resolve(), args.prefix, near=args.near)
    for command, label in (([], name), (["+book_hint"], for_hint)):
        result, data = simulate(args.sim.resolve(), out / name / label, images, command)
        if not command:
            for ext, payload in data.items():
                if payload != (HERE / "records" / f"{name}.{ext}").read_bytes():
                    raise ValueError(f"未开提示时 {ext} 与参考不同，先核实配置")
        elif data["steps"].count(b" hint pc=1008 pred=1") != 1:
            raise ValueError("未观察到恰好一次方向提示")
        save_records(out / "records", label, data)
        print(label, "通过，串口标记", result["marker_cycle"])


if __name__ == "__main__":
    main()
