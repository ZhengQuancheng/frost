#    Copyright 2026 Two Sigma Open Source, LLC
#
#    Licensed under the Apache License, Version 2.0 (the "License");
#    you may not use this file except in compliance with the License.
#    You may obtain a copy of the License at
#
#        http://www.apache.org/licenses/LICENSE-2.0
#
#    Unless required by applicable law or agreed to in writing, software
#    distributed under the License is distributed on an "AS IS" BASIS,
#    WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#    See the License for the specific language governing permissions and
#    limitations under the License.

"""Publish a complete X3 CoreMark record and its two README views."""

import argparse
import importlib
from pathlib import Path
import re
import shlex

from fpga.coremark_results import (
    BASELINE,
    BOARD_CONFIG,
    ENVIRONMENTS,
    MODES,
    Measurement,
    Record,
    ddr_clock_mhz,
    gcc_version,
)

ROOT = Path(__file__).resolve().parents[1]
HEADLINE_START = (
    "FROST 是面向 FPGA 的双发射乱序 RISC-V 处理器，采用 SystemVerilog 编写。\n"
)


def _section(text: str, start: str, end: str, body: str) -> str:
    """Replace a delimited block, failing before publication if it moved."""
    if text.count(start) != 1:
        raise ValueError(f"expected one CoreMark section starting with {start!r}")
    before, _, tail = text.partition(start)
    _, stop, after = tail.partition(end)
    if not stop:
        raise ValueError(f"missing end of CoreMark section: {end!r}")
    return before + start + body + stop + after


def _report_line(row: Measurement, ratio: str) -> str:
    """List benchmark options in addition to the flags printed by the port."""
    place = row.variant.split("-", 1)[0]
    memory = {
        "bram": "On-chip code, data and stack, 1:1 memory",
        "ddr": f"DDR4 code, data and stack, MMU off, {ratio}:1 memory",
        "sv39": f"DDR4 code, data and stack, MMU on, {ratio}:1 memory",
        "linux": f"DDR4 code, data and stack, Debian Linux, {ratio}:1 memory",
    }[place]
    options = shlex.split(row.flags)
    for arg in row.extra_options():
        if not arg.startswith(
            (
                "-DUART_",
                "-DTOMASULO_",
                "-DMEM_LOCATION=",
                "-DFROST_",
                "-Wl,--defsym=__frost_ddr_usable_bytes=",
            )
        ):
            options.append(arg)
    return (
        f"CoreMark/MHz 1.0 : {row.coremark_per_mhz:.2f} / GCC {gcc_version(row.compiler)} "
        f"{shlex.join(options)} / {memory}, 1:1 cache"
    )


def _reports(rows: list[Measurement], ratio: str) -> str:
    """Give each table row its reporting line in the same order."""
    lines = "\n".join(_report_line(row, ratio) for row in rows)
    return f"""每行依次列出性能得分、编译选项、存储位置和时钟频率比。为简洁起见，省略了头文件搜索路径（`-I`）、链接脚本（`-T`）、UART 和性能分析计数器设置、CPU 时钟、容量宏定义、DDR 容量符号以及移植层打印的自身描述。

```text
{lines}
```"""


def _reference_settings(record: Record, iterations: str) -> str:
    """Recommend a divider only when both clocks match the X3 design."""
    rated = BOARD_CONFIG["x3"]["clock_freq"]
    ddr = ddr_clock_mhz("x3")
    build = importlib.import_module("fpga.build.build")
    for divider in build.CPU_CLOCK_DIV_CHOICES:
        if not record.same_clocks((rated // divider) / 1e6, ddr):
            continue
        if divider == 1:
            return f"使用 X3 默认时钟并关闭性能分析计数器。不要设置 `FROST_CPU_CLK_HZ`。{iterations}"
        settings = f"""将 [CPU 时钟分频系数](../../../fpga/README.md#divided-clock-builds) 设为 {divider}，
关闭性能分析计数器。将构建时打印的频率设为环境变量 `FROST_CPU_CLK_HZ` 的值并导出。"""
        break
    else:
        settings = """使用[记录](scores.json)中的 CPU 和 DDR 时钟并关闭性能分析计数器。
将以 Hz 为单位的 CPU 时钟频率设为环境变量 `FROST_CPU_CLK_HZ` 的值并导出。"""
    return f"{settings}{iterations}\n在 X3 默认时钟下，只有片上存储器的阈值适用。"


def _details(record: Record) -> str:
    """Give the full performance and validation figures for the on-chip build."""
    rows = {m.dataset: m for m in record.measurements if m.variant == "bram-pgo"}
    lines = [
        "只有性能集的运行结果用于计算 CoreMark 得分。",
        "",
        "| 数据集 | `seedcrc` | 迭代次数 | 迭代次数/s/MHz | 迭代次数/s | 周期数/次 | 总计时单位数 | 耗时（秒） |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for dataset in ("performance", "validation"):
        row = rows[dataset]
        assert row.ticks is not None
        lines.append(
            f"| {'性能集' if dataset == 'performance' else '验证集'} | `0x{row.crcs[0]}` | {row.iterations:,} | "
            f"{row.coremark_per_mhz:.2f} ({row.coremark_per_mhz:.6f}) | "
            f"{row.iterations / row.seconds:.6f} | {row.ticks / row.iterations:,.2f} | "
            f"{row.ticks:,} | {row.seconds:.3f} |"
        )
    return "\n".join(lines)


def _headline(ranked: list[Measurement]) -> str:
    """Lead the README with the highest score, then the highest on Linux."""
    best = ranked[0]
    place, mode = best.variant.split("-", 1)
    text = (
        f"{ENVIRONMENTS[place].intro}，{MODES[mode].intro}，\n"
        f"得分达到 **{best.coremark_per_mhz:.2f} [CoreMark®/MHz](#coremark)**。"
    )
    if place != "linux":
        linux = next(row for row in ranked if row.variant.startswith("linux-"))
        text += f"在 Debian Linux 上的最高分为 {linux.coremark_per_mhz:.2f}。"
    return text


def _check_guide_options(row: Measurement) -> None:
    """Require the stock code model, ISA extensions and tuning the guide names."""
    options = row.common_options() + row.extra_options()

    def last(prefix: str) -> str:
        return next(
            (option for option in reversed(options) if option.startswith(prefix)), ""
        )

    if (
        last("-mcmodel=") != "-mcmodel=medany"
        or last("-mabi=") != "-mabi=lp64d"
        or (row.variant.startswith("linux-") and "musl" not in row.compiler)
    ):
        raise ValueError(f"{row.variant} differs from the guide's description")
    extensions = last("-march=").split("_")[1:]
    if not all(
        any(re.fullmatch(ext + r"(?:\d+(?:p\d+)?)?", token) for token in extensions)
        for ext in ("zbc", "zbkc")
    ):
        raise ValueError(f"{row.variant} lacks the guide's Zbc and Zbkc options")
    if row.variant.endswith(("-tuned", "-pgo")):
        required = {
            "-mtune=": "-mtune=generic-ooo",
            "-fira-algorithm=": "-fira-algorithm=CB",
            "--param=max-inline-insns-auto=": "--param=max-inline-insns-auto=200",
        }
        toggles = ("unroll-loops", "selective-scheduling")
        if any(last(prefix) != value for prefix, value in required.items()) or any(
            next(
                (
                    option
                    for option in reversed(options)
                    if option in (f"-f{toggle}", f"-fno-{toggle}")
                ),
                "",
            )
            != f"-f{toggle}"
            for toggle in toggles
        ):
            raise ValueError(f"{row.variant} differs from the guide's tuning flags")


def documents(record: Record, root: Path) -> dict[Path, str]:
    """Render every result, including the comparisons outside the tables."""
    record.check_complete()
    if (record.board, record.vector) != ("x3", True):
        raise ValueError("the README requires an X3 record")
    for row in record.measurements:
        _check_guide_options(row)
    ranked = record.ranked()
    gcc = gcc_version(ranked[0].compiler)
    ratio = f"{record.ddr_mhz / record.cpu_mhz:.1f}"
    scores = {row.variant: row.coremark_per_mhz for row in ranked}
    plain, compressed = scores["linux-o3"], scores["linux-o3-rvc"]
    readme = root / "README.md"
    guide = root / BASELINE.with_name("README.md")
    summary = _section(
        readme.read_text(),
        HEADLINE_START,
        "\n\n",
        _headline(ranked),
    )
    summary = _section(
        summary,
        "## CoreMark®\n\n",
        "\n\nCoreMark 是 Standard Performance Evaluation Corporation（SPEC）的注册商标",
        f"""{record.table(summary=True)}

以上成绩均来自同一版 X3 硬件，在 GCC {gcc} 下运行单线程 CoreMark® 1.0 测得。
代码、数据和栈一起放在片上存储器（存储器与内核的时钟频率比为 1:1）或带缓存的 DDR4（{ratio}:1）中。
裸机 DDR 和 Debian 的得分都受该频率比影响。缓存与内核同频。开启 MMU 时，裸机程序先在机器模式下配置 Sv39，再在用户模式下运行 CoreMark。Debian 运行静态链接的 POSIX 程序。

调优版本启用循环展开，并调整内联、寄存器分配和指令调度策略。使用剖析数据的版本还采用 CoreMark 独立训练集的分支计数。
[完整指南](sw/apps/coremark/README.md#benchmark-results)列出了全部 {len(ranked)} 种配置在验证集上的吞吐量。
[测试记录](sw/apps/coremark/scores.json)注明了被测 FROST 版本（`{record.commit[:12]}`）、编译参数、镜像哈希值和计时结果。

在 Debian 上仅使用 `-O3` 编译 CoreMark 源码时，启用 C 扩展得 {compressed:.2f} 分，禁用时得 {plain:.2f} 分。表中其他配置均对基准测试源码禁用 C 扩展。CoreMark 的工作缓冲区为 2,000 字节。这些结果无法预测其他程序的吞吐量。

<details><summary>完整报告行</summary>

{_reports(ranked, ratio)}

</details>""",
    )
    counts = {row.iterations for row in record.measurements}
    if len(counts) == 1:
        count = counts.pop()
        example = f"X3 记录使用 {count:,} 次迭代。"
        instruction = f"每个数据集迭代 {count:,} 次。"
    else:
        example = "X3 的迭代次数因数据集而异。"
        instruction = "请在记录中查看每个数据集的迭代次数。"
    full = _section(
        guide.read_text(),
        "下例使用 30,000 次迭代。",
        "\n如果任一次运行不足 10 秒",
        example,
    )
    full = _section(
        full,
        "要复现 X3 的结果，请",
        "\n\n在仓库根目录运行第一条命令",
        _reference_settings(record, instruction),
    )
    full = _section(
        full,
        "## 基准测试结果\n\n",
        "\n\n编译方式说明",
        f"""这份 [CoreMark® 1.0 记录](scores.json)涵盖了在 X3（Alveo X3522PV）上针对 FROST 版本 `{record.commit[:12]}` 完整运行一次 CoreMark 测试组的结果。
全部 {len(ranked)} 个构建版本均使用同一套硬件，关闭可选的性能分析计数器，采用单个基准测试线程和 GCC {gcc}。
下表按性能集吞吐量除以 CPU 时钟频率（MHz）所得的分数排序。最后一列以相同方式列出验证集吞吐量。每次运行均持续至少 10 秒并通过验证。

{record.table()}""",
    )
    full = _section(full, "DDR4 存储器时钟频率为内核时钟频率的 ", " 倍。", ratio)
    full = _section(
        full,
        "<!-- coremark-reports -->\n\n",
        "\n\n</details>",
        _reports(ranked, ratio),
    )
    full = _section(
        full,
        "片上存储器默认构建的详细结果\n\n",
        "\n\n<!-- /coremark-details -->",
        _details(record),
    )
    return {readme: summary, guide: full}


def publish(path: Path, root: Path = ROOT) -> None:
    """Validate the input and both destinations before changing any file."""
    record = Record.read(path)
    result = documents(record, root)
    record.write(root / BASELINE, success=True)
    for document, text in result.items():
        document.write_text(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    publish(parser.parse_args().record)
