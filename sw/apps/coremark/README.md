# CoreMark®

[EEMBC® CoreMark® 1.02 版](https://github.com/eembc/coremark/tree/v1.02) 的源代码位于 `coremark/`，对应提交 `96a71e474305e2ba177bcc5427a46f5429582bc8`。FROST 的裸机版本使用 `core_portme.c` 和 `core_portme.h`，Linux 版本使用上游的 POSIX 移植层。结果标签 `CoreMark 1.0` 遵循上游报告规范。

<a id="build"></a>

## 构建

默认的裸机构建是从片上 RAM（BRAM）中运行的，其工作空间位于堆栈上，且指令未被压缩。项目镜像中包含了 Bootlin GCC 16.2.0（2026.08-1）版本。该构建使用 `-O3` 架构以及 RV64 硬浮点 ABI。它使用了基于官方配置文件集（1,200 字节，种子 8/8/8）训练出的分支配置文件，以及这些调整标志：

```text
--param max-inline-insns-auto=200 -fira-algorithm=CB -fstrict-aliasing -fselective-scheduling -fbranch-probabilities -fprofile-correction -Wno-missing-profile -mtune=generic-ooo
```

该架构标志包括用于无进位乘法的 Zbc 和 Zbkc。CoreMark 的 UART 报告列出了常见的 RISC-V 标志，包括架构和 ABI，以及调优和调试标志。构建命令中还包括 `EXTRA_CFLAGS`。保留用于运行定义的编译器与链接器命令行、所有额外的 C 语言标志以及链接器选项。两种构建方式都会验证发布版本的 `coremark.md5` 列表以及它所包含的所有六个文件。使用 `make -C sw/apps/coremark COREMARK_PGO=0 check-sources` 仅执行源代码检查。如果 GCC 拒绝某个分支配置文件，包括来自不兼容编译器版本的配置文件，则构建会失败。请参阅 [个人培训指南](iss/README.md)。

| 构建变量 | 目的 |
| --- | --- |
| `COREMARK_PGO=0` | 保持默认调优，并省略分支配置文件（默认为 `1`） |
| `COREMARK_PLAIN=1` | 使用 GCC 的 `-O3` 选项，无需进行调优、生成配置文件或显式循环展开。最终的 `-fstrict-aliasing` 会抵消通用标志 `-fno-strict-aliasing` 的影响。 |
| `MEM_CONFIG=ddr` | 将代码和静态数据存储在缓存的 DDR 中。默认的标量栈仍保留在 BRAM 中。 |
| `COREMARK_DDR_STACK=1` | 将堆栈和工作区也存储在缓存的 DDR 中。需要 `MEM_CONFIG=ddr`。程序会报告 `DDR (stack)`。预留空间为 `FROST_DDR_STACK_BYTES`（默认 1 MiB） |
| `COREMARK_SV39=1` | 以用户模式运行，并采用 Sv39 翻译方式。需要 `MEM_CONFIG=ddr`，并选择 DDR 栈。 |
| `APP_TUNE_FLAGS` | 需要替换整个调优和配置文件标志列表。对于配置了配置文件的构建，保留上述显示的配置文件标志。普通构建则忽略此变量。 |
| `COREMARK_SEED_SET` | `performance`（默认）或 `validation`，这两个是官方提供的种子集 |
| `COREMARK_COMPRESSED=1` | 使用压缩指令进行构建 |
| `COREMARK_SOURCE_ORDER` | 重新排序基准测试中的翻译单元 |
| `ITERATIONS` | 定时迭代次数（默认 20,000 次） |

Sv39 条目将 DDR 的前 2 MiB 以及 UART 页面映射到其物理地址，采用 4 KiB 的页面结构，但有一个探测页面除外。通过读取根页表的这个别名，可以确认该转换功能正常后再开始计时。程序会报告 `Sv39 DDR (stack)`。它使用户能够访问 `cycle`，并使用 `mret` 输入基准测试数据。在这种模式下，端口会忽略机器分析快照。当发生陷入时，系统会打印出原因、处理器计数器值以及 `<<FAIL>>` 的值。代码、数据和堆栈的大小必须符合映射的 DDR 内存范围。

对于一次迭代的 CRC 校验，请从仓库根目录运行 `./scripts/frost.py cocotb coremark_ddr_stack` 或 `./scripts/frost.py cocotb coremark_sv39`。

## Linux

从仓库根目录开始，`make -C sw/apps/coremark linux` 会构建一个具有相同架构、ABI 和优化选项的静态 `coremark-linux.elf`。将 `RISCV_PREFIX` 设置为 Linux 工具链的前缀。根据情况选择 `COREMARK_PGO=0` 或 `COREMARK_PLAIN=1`。添加 `COREMARK_COMPRESSED=1` 到普通构建中以启用 C 语言扩展。两种普通构建都使用 `-mcmodel=medany`。 POSIX 入口点接受参数。该入口点的配置文件保护功能允许 GCC 对源代码位置进行警告，并会拒绝时间函数中出现的配置文件不匹配情况。

在 Debian 上进入可执行文件所在的目录，运行以下命令。前三个参数选择种子，第四个参数指定迭代次数。下例使用 30,000 次迭代。X3 记录使用 20,000 次迭代。
如果任一次运行不足 10 秒，请增加迭代次数。第五个参数 `7` 启用全部三种算法。此版本在编译时固定使用一个上下文和 2,000 字节的栈缓冲区，忽略最后两个参数。

```bash
./coremark-linux.elf 0 0 0x66 30000 7 1 2000
./coremark-linux.elf 0x3415 0x3415 0x66 30000 7 1 2000
```

POSIX 移植层以毫秒计时。计算吞吐量时使用实际耗时（秒），再按 CPU 频率归一化。

<a id="measuring"></a>

## 测量

两个标准数据集各运行至少 10 秒。使用 2,000 字节的缓冲区，性能集的种子为 `0,0,0x66`，验证集的种子为 `0x3415,0x3415,0x66`。保留两次验证成功的日志、种子和算法 CRC，以及取决于迭代次数的最终 CRC。
性能集的吞吐量即为得分，除以 CPU 时钟频率（MHz）得到 CoreMark/MHz。面向 CPU 的代码和数据 BRAM 端口与 CPU 同频（1:1）。硬件构建应关闭可选的性能分析计数器。

配置 [FPGA 测试运行器](../../../fpga/README.md#hardware-regression)和 [Debian NFS 根文件系统](../../../docs/debian_nfsroot.md#coremark-executables)。
要复现 X3 的结果，请将 [CPU 时钟分频系数](../../../fpga/README.md#divided-clock-builds) 设为 2，
关闭性能分析计数器。将构建时打印的频率设为环境变量 `FROST_CPU_CLK_HZ` 的值并导出。每个数据集迭代 20,000 次。
在 X3 默认时钟下，只有片上存储器的阈值适用。

在仓库根目录运行第一条命令可测试全部 13 对配置。第二条命令只执行 Debian 检查并测试采用普通 `-O3` 且对基准测试源码禁用 C 扩展的那一对配置。

```bash
./fpga/hw_regression.py --board x3 --timeout 4200 --linux-timeout 3600 coremark
./fpga/hw_regression.py --board x3 --timeout 4200 --linux-timeout 3600 --coremark-variant linux-o3
```

使用表格中的任何条目，并标注为 `--coremark-variant`。如果需要选择多对参数，可以重复此操作。每次选择都会对性能和验证进行测试。

| 环境 | 根据配置进行优化 | 未使用配置文件的调整 | 纯 GCC `-O3` |
| --- | --- | --- | --- |
| 片上代码、数据和堆栈 | `bram-pgo` | `bram-tuned` | `bram-o3` |
| 缓存的 DDR 代码、数据和堆栈，翻译完成 | `ddr-pgo` | `ddr-tuned` | `ddr-o3` |
| 用户模式下缓存的 DDR 内存，采用 4 KiB 的 Sv39 页面结构 | `sv39-pgo` | `sv39-tuned` | `sv39-o3` |
| Debian，CPU 0 上的单个进程 | `linux-pgo` | `linux-tuned` | `linux-o3` |
| Debian，CPU 0，启用压缩指令 | — | — | `linux-o3-rvc` |

最后一个 Debian 选项会在纯 Linux 构建版本中添加压缩后的指令。两者都使用了 `-mcmodel=medany`。选择 Linux 选项时，需要包含 Debian 的检查项，并且需要 [NFS 根节点](../../../docs/debian_nfsroot.md#coremark-executables)。而仅选择基础版本时，则不需要进行 Linux 设置。

将编译器、内存和数据的设置覆盖值设置为未设置。运行程序将使用板上通常的迭代次数与每秒/ MHz 的迭代次数所需的数量中的较大值。将 `ITERATIONS` 设置为覆盖两个端口上的计数。经过的时间在每次运行之间可能会有所不同。

发布该文档还需要提供基准测试指南中描述的 ABI、代码模型、无进位乘法扩展以及默认优化设置。

[X3 记录](scores.json) 包含了构建程序的检出的提交信息、目标、时钟、DDR 时钟、编译器、标志、镜像哈希值、迭代次数、时间和 CRC 值。这四个参考 CRC 值分别涵盖了种子、列表、矩阵和状态等信息。最终的 CRC 值还取决于迭代次数。 [运行选项](../../../fpga/README.md#coremark-results) 覆盖比较及部分记录。发布者在更新记录和指导信息之前，会检查有效的优化级别、配置文件设置以及构建定义。包含路径和链接脚本中可能包含类似编译器选项的文本。

完整的 X3 命令在成功执行后会将 `sw/apps/coremark/coremark-results-x3.json` 写入文件。单对命令则会将 `sw/apps/coremark/coremark-results-x3.partial.json` 写入文件，并保留之前已完成的文件。要更新参考文件和README文件，请确认完整的运行程序已成功写入完整的文件，然后运行 `python3 -m fpga.coremark_docs sw/apps/coremark/coremark-results-x3.json` 命令。

`scripts/coremark_sweep.py` 运行并归档与种子集、链接顺序、压缩代码以及内存层相关的精确仿真结果。每次仿真都使用一次迭代和一个合成计时器。仿真过程中，仿真结果会同时归档源代码以及每组模拟周期计数的上游校验和列表。这些诊断结果不符合基准测试评分的条件。默认情况下，扫描会使用分支配置文件。`--pgo 0` 选项会保留调整标志，并忽略配置文件。如果您使用 `--tune-flags` 选项，请检查记录的标志，以了解哪些选项处于激活状态。

原生仿真器和演示程序要求 UART 日志以移植层输出的空行和唯一一条启动横幅开头。横幅中的迭代次数和仿真时钟必须与报告一致。上游验证必须在最后的 `<<PASS>>` 行之前完成。

<a id="benchmark-results"></a>

## 基准测试结果

这份 [CoreMark® 1.0 记录](scores.json)涵盖了在 X3（Alveo X3522PV）上针对 FROST 版本 `7ca228a4d2e0` 完整运行一次 CoreMark 测试组的结果。
全部 13 个构建版本均使用同一套硬件，关闭可选的性能分析计数器，采用单个基准测试线程和 GCC 16.2.0。
下表按性能集吞吐量除以 CPU 时钟频率（MHz）所得的分数排序。最后一列以相同方式列出验证集吞吐量。每次运行均持续至少 10 秒并通过验证。

| 运行环境 | 编译方式 | CoreMark/MHz | 验证集迭代次数/s/MHz |
| --- | --- | ---: | ---: |
| 裸机，DDR，关闭 MMU | 调优参数和 CoreMark 剖析数据 | 7.08 | 6.97 |
| 裸机，片上存储器 | 调优参数和 CoreMark 剖析数据 | 6.92 | 6.86 |
| 裸机，DDR，开启 MMU | 调优参数和 CoreMark 剖析数据 | 6.60 | 6.48 |
| 裸机，DDR，关闭 MMU | 调优参数，无剖析数据 | 6.47 | 6.41 |
| Debian Linux | 调优参数和 CoreMark 剖析数据 | 6.36 | 6.32 |
| 裸机，DDR，开启 MMU | 调优参数，无剖析数据 | 6.17 | 6.12 |
| 裸机，片上存储器 | 调优参数，无剖析数据 | 6.15 | 6.14 |
| Debian Linux | 调优参数，无剖析数据 | 6.01 | 5.96 |
| 裸机，DDR，关闭 MMU | 仅 `-O3` | 6.00 | 5.97 |
| 裸机，DDR，开启 MMU | 仅 `-O3` | 5.77 | 5.67 |
| 裸机，片上存储器 | 仅 `-O3` | 5.72 | 5.68 |
| Debian Linux | 仅 `-O3`，启用压缩指令 | 5.64 | 5.59 |
| Debian Linux | 仅 `-O3` | 5.59 | 5.52 |

编译方式说明。只有标为“启用压缩指令”的行对基准测试源码启用了 C 扩展。

- **调优参数和 CoreMark 剖析数据** 使用前文默认构建的调优参数。两个移植版本使用相同的训练数据。
- **调优参数，无剖析数据** 保留优化和 CPU 调优选项，去掉 `-fbranch-probabilities`、`-fprofile-correction` 和 `-Wno-missing-profile`。Linux 版本还去掉 `-Wno-error=coverage-mismatch`。
- **仅 `-O3`** 使用架构、ABI 参数及 `-O3`，不使用 `-funroll-loops`、调优参数或剖析数据。保留 `-O3` 隐含的严格别名规则。
- **仅 `-O3`，启用压缩指令** 与上一项相同，另在 `-march` 中启用 C 扩展。

所有运行环境都将 CoreMark 的 2,000 字节工作缓冲区放在栈上。

- **裸机，片上存储器** 在机器模式下运行，代码、数据和栈均位于 BRAM。
- **裸机，DDR，关闭 MMU** 在机器模式下运行，代码、数据和栈均位于带缓存的 DDR4。程序直接使用物理地址。开启内存管理单元（MMU）后，它会将虚拟地址转换为物理地址。
- **裸机，DDR，开启 MMU** 存储位置同上，在用户模式下运行，使用 Sv39 地址转换。基准测试使用 4 KiB 页，虚拟地址与物理地址相同。
- **Debian Linux** 在使用 Debian riscv64 内核的 Debian 13 上占用一个 CPU，程序与 musl 静态链接。代码、数据和栈都位于带缓存的 DDR4，MMU 开启。

裸机使用 FROST 的移植版本并统计 CPU 周期。Linux 使用 CoreMark 自带的 POSIX 移植版本和 `clock_gettime`。记录列出每个数据集的迭代次数。裸机 DDR 构建预留 1 MiB 栈空间。面向 CPU 的片上存储器端口以及 L1 和 L2 缓存与内核同频（1:1）。DDR4 存储器时钟频率为内核时钟频率的 8.3 倍。DDR 得分受这一比例影响。

<details>
<summary>以 CoreMark 报告格式查看同一组结果</summary>

<!-- coremark-reports -->

每行依次列出性能得分、编译选项、存储位置和时钟频率比。为简洁起见，省略了头文件搜索路径（`-I`）、链接脚本（`-T`）、UART 和性能分析计数器设置、CPU 时钟、容量宏定义、DDR 容量符号以及移植层打印的自身描述。

```text
CoreMark/MHz 1.0 : 7.08 / GCC 16.2.0 -march=rv64imafd_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -Wall -Wextra -nostdlib -nostartfiles -ffreestanding -static -fno-pie -no-pie -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections -O3 -funroll-loops -fno-strict-aliasing --param max-inline-insns-auto=200 -fira-algorithm=CB -fstrict-aliasing -fselective-scheduling -fbranch-probabilities -fprofile-correction -Wno-missing-profile -mtune=generic-ooo -DITERATIONS=20000 -DMEM_METHOD=MEM_STACK -DPERFORMANCE_RUN=1 -Wl,--gc-sections -lgcc -Wl,--defsym=__frost_ddr_stack_bytes=0x100000 / DDR4 code, data and stack, MMU off, 8.3:1 memory, 1:1 cache
CoreMark/MHz 1.0 : 6.92 / GCC 16.2.0 -march=rv64imafd_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -Wall -Wextra -nostdlib -nostartfiles -ffreestanding -static -fno-pie -no-pie -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections -O3 -funroll-loops -fno-strict-aliasing --param max-inline-insns-auto=200 -fira-algorithm=CB -fstrict-aliasing -fselective-scheduling -fbranch-probabilities -fprofile-correction -Wno-missing-profile -mtune=generic-ooo -DITERATIONS=20000 -DMEM_METHOD=MEM_STACK -DPERFORMANCE_RUN=1 -Wl,--gc-sections -lgcc / On-chip code, data and stack, 1:1 memory, 1:1 cache
CoreMark/MHz 1.0 : 6.60 / GCC 16.2.0 -march=rv64imafd_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -Wall -Wextra -nostdlib -nostartfiles -ffreestanding -static -fno-pie -no-pie -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections -O3 -funroll-loops -fno-strict-aliasing --param max-inline-insns-auto=200 -fira-algorithm=CB -fstrict-aliasing -fselective-scheduling -fbranch-probabilities -fprofile-correction -Wno-missing-profile -mtune=generic-ooo -DITERATIONS=20000 -DMEM_METHOD=MEM_STACK -DPERFORMANCE_RUN=1 -DCOREMARK_SV39 -Wl,--gc-sections -lgcc -Wl,--wrap=main -Wl,--defsym=__frost_ddr_stack_bytes=0x100000 / DDR4 code, data and stack, MMU on, 8.3:1 memory, 1:1 cache
CoreMark/MHz 1.0 : 6.47 / GCC 16.2.0 -march=rv64imafd_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -Wall -Wextra -nostdlib -nostartfiles -ffreestanding -static -fno-pie -no-pie -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections -O3 -funroll-loops -fno-strict-aliasing --param max-inline-insns-auto=200 -fira-algorithm=CB -fstrict-aliasing -fselective-scheduling -mtune=generic-ooo -DITERATIONS=20000 -DMEM_METHOD=MEM_STACK -DPERFORMANCE_RUN=1 -Wl,--gc-sections -lgcc -Wl,--defsym=__frost_ddr_stack_bytes=0x100000 / DDR4 code, data and stack, MMU off, 8.3:1 memory, 1:1 cache
CoreMark/MHz 1.0 : 6.36 / GCC 16.2.0 -march=rv64imafd_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -static -O3 -funroll-loops --param max-inline-insns-auto=200 -fira-algorithm=CB -fstrict-aliasing -fselective-scheduling -fbranch-probabilities -fprofile-correction -Wno-missing-profile -mtune=generic-ooo -Wno-error=coverage-mismatch -DMEM_METHOD=MEM_STACK -DMULTITHREAD=1 / DDR4 code, data and stack, Debian Linux, 8.3:1 memory, 1:1 cache
CoreMark/MHz 1.0 : 6.17 / GCC 16.2.0 -march=rv64imafd_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -Wall -Wextra -nostdlib -nostartfiles -ffreestanding -static -fno-pie -no-pie -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections -O3 -funroll-loops -fno-strict-aliasing --param max-inline-insns-auto=200 -fira-algorithm=CB -fstrict-aliasing -fselective-scheduling -mtune=generic-ooo -DITERATIONS=20000 -DMEM_METHOD=MEM_STACK -DPERFORMANCE_RUN=1 -DCOREMARK_SV39 -Wl,--gc-sections -lgcc -Wl,--wrap=main -Wl,--defsym=__frost_ddr_stack_bytes=0x100000 / DDR4 code, data and stack, MMU on, 8.3:1 memory, 1:1 cache
CoreMark/MHz 1.0 : 6.15 / GCC 16.2.0 -march=rv64imafd_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -Wall -Wextra -nostdlib -nostartfiles -ffreestanding -static -fno-pie -no-pie -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections -O3 -funroll-loops -fno-strict-aliasing --param max-inline-insns-auto=200 -fira-algorithm=CB -fstrict-aliasing -fselective-scheduling -mtune=generic-ooo -DITERATIONS=20000 -DMEM_METHOD=MEM_STACK -DPERFORMANCE_RUN=1 -Wl,--gc-sections -lgcc / On-chip code, data and stack, 1:1 memory, 1:1 cache
CoreMark/MHz 1.0 : 6.01 / GCC 16.2.0 -march=rv64imafd_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -static -O3 -funroll-loops --param max-inline-insns-auto=200 -fira-algorithm=CB -fstrict-aliasing -fselective-scheduling -mtune=generic-ooo -DMEM_METHOD=MEM_STACK -DMULTITHREAD=1 / DDR4 code, data and stack, Debian Linux, 8.3:1 memory, 1:1 cache
CoreMark/MHz 1.0 : 6.00 / GCC 16.2.0 -march=rv64imafd_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -Wall -Wextra -nostdlib -nostartfiles -ffreestanding -static -fno-pie -no-pie -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections -O3 -fno-strict-aliasing -fstrict-aliasing -DITERATIONS=20000 -DMEM_METHOD=MEM_STACK -DPERFORMANCE_RUN=1 -Wl,--gc-sections -lgcc -Wl,--defsym=__frost_ddr_stack_bytes=0x100000 / DDR4 code, data and stack, MMU off, 8.3:1 memory, 1:1 cache
CoreMark/MHz 1.0 : 5.77 / GCC 16.2.0 -march=rv64imafd_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -Wall -Wextra -nostdlib -nostartfiles -ffreestanding -static -fno-pie -no-pie -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections -O3 -fno-strict-aliasing -fstrict-aliasing -DITERATIONS=20000 -DMEM_METHOD=MEM_STACK -DPERFORMANCE_RUN=1 -DCOREMARK_SV39 -Wl,--gc-sections -lgcc -Wl,--wrap=main -Wl,--defsym=__frost_ddr_stack_bytes=0x100000 / DDR4 code, data and stack, MMU on, 8.3:1 memory, 1:1 cache
CoreMark/MHz 1.0 : 5.72 / GCC 16.2.0 -march=rv64imafd_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -Wall -Wextra -nostdlib -nostartfiles -ffreestanding -static -fno-pie -no-pie -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections -O3 -fno-strict-aliasing -fstrict-aliasing -DITERATIONS=20000 -DMEM_METHOD=MEM_STACK -DPERFORMANCE_RUN=1 -Wl,--gc-sections -lgcc / On-chip code, data and stack, 1:1 memory, 1:1 cache
CoreMark/MHz 1.0 : 5.64 / GCC 16.2.0 -march=rv64imafdc_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -static -O3 -fstrict-aliasing -DMEM_METHOD=MEM_STACK -DMULTITHREAD=1 / DDR4 code, data and stack, Debian Linux, 8.3:1 memory, 1:1 cache
CoreMark/MHz 1.0 : 5.59 / GCC 16.2.0 -march=rv64imafd_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause -mabi=lp64d -mcmodel=medany -static -O3 -fstrict-aliasing -DMEM_METHOD=MEM_STACK -DMULTITHREAD=1 / DDR4 code, data and stack, Debian Linux, 8.3:1 memory, 1:1 cache
```

</details>

CoreMark 是 Standard Performance Evaluation Corporation（SPEC）的注册商标。测试结果遵循基准测试的[运行与报告规则](https://github.com/eembc/coremark/tree/v1.02#run-rules)。

### 片上存储器默认构建的详细结果

只有性能集的运行结果用于计算 CoreMark 得分。

| 数据集 | `seedcrc` | 迭代次数 | 迭代次数/s/MHz | 迭代次数/s | 周期数/次 | 总计时单位数 | 耗时（秒） |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 性能集 | `0xe9f5` | 20,000 | 6.92 (6.923239) | 1115.560907 | 144,441.07 | 2,888,821,417 | 17.928 |
| 验证集 | `0x18f2` | 20,000 | 6.86 (6.857723) | 1105.004127 | 145,821.00 | 2,916,420,095 | 18.099 |

<!-- /coremark-details -->
