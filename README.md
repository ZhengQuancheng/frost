# FROST

**F**PGA **R**ISC-V **O**pen-sourced in **S**ystemVerilog by **T**woSigma

FROST 是面向 FPGA 的双发射乱序 RISC-V 处理器，采用 SystemVerilog 编写。
在使用 DDR 并关闭 MMU 的裸机上，使用调优参数和 CoreMark 分支剖析数据，
得分达到 **7.08 [CoreMark®/MHz](#coremark)**。在 Debian Linux 上的最高分为 6.36。

处理器实现 RV64GCB，支持机器模式、监管者模式、用户模式和 Sv39 虚拟内存。
X3 配置还支持 V 扩展，VLEN 为 256 位。VCU118 默认采用标量配置。
使用 `--vector` 构建时，`--vlen` 可设为 128、256 或 512，默认值为 256。
AMD Alveo X3522PV 配置可以直接使用 Debian 原版 riscv64 内核启动 Debian 13，
并通过自带的万兆以太网卡以 NFS 方式挂载根文件系统。

[![FROST 架构图，展示双发射乱序 CPU、Sv39 地址转换、X3 缓存层次和系统外设](docs/diagrams/frost-architecture.svg)](docs/diagrams/frost-architecture.svg)

上图展示 X3 配置，点击可查看原图。

## 主要特性

- 支持从 NFS 根文件系统启动使用 systemd 的 Debian 13，配置步骤见 [Debian 指南](docs/debian_nfsroot.md)。内存错误单元的 Linux 驱动会报告 DDR ECC 错误，回写已纠错的缓存行，并在后台巡检内存。
- 万兆以太网卡采用 FROST 自研的 MAC 和 PCS，配有与数据缓存保持一致的描述符环 DMA 及 Linux 驱动。支持分散/聚集发送、校验和卸载、TCP 分段、可配置的接收缓冲、802.3x 流量控制，以及数据包和错误计数。
- 持续执行架构测试、仿真、形式验证和综合检查。作业选择规则见[测试指南](tests/README.md#ci-integration)。
- CPU 可独立复用。`cpu_top` 将内核、MMU 和缓存封装为单时钟模块，对外提供 AXI4 存储器主接口。SoC 中的网卡和 DMA 测试引擎通过 AXI4 接入，DMA 突发传输经桥接器进入一致性数据缓存，寄存器则挂接在 AXI4-Lite 上。
- 开源开发流程在固定版本的 Docker 镜像中运行仿真（Verilator 和 cocotb）、综合检查（Yosys）和形式证明（SymbiYosys）。OpenROAD 在 FreePDK45 工艺下完成从综合到生成 GDS 的流程。OpenRAM 为缓存、指令和数据存储器以及网卡缓冲区生成 SRAM 宏。[ASIC 指南](asic/README.md)列出了简化或使用替代模型的部分。只有生成比特流、烧写 FPGA 和向板卡加载软件时才需要 AMD Vivado。
- CPU 和存储系统的[性能模型](perf-modeling/README.md)按周期近似建模，可用于扫描设计空间、捕获 RTL 事件，并将 CoreMark 的 IPC 与 RTL 实测结果对比。架构级 HPM 计数器 3–10 分别统计已退休分支、分支预测错误、一级指令 TLB 未命中、数据 MMU 页表遍历请求（DTLB 及其 S1 缓存均未命中）、L1D 权限未命中、存储队列容量不足引起的停顿、周期数和退休指令数。
  计数器 3–8 的备选事件包括 L1I 回填、L2 按需访问和预取未命中、页表遍历器忙碌周期、`sfence.vma` 和 `sinval.vma` 导致的 TLB 失效，以及 CSR 发出的地址转换状态清除请求。CSR 请求可以保留 TLB 条目。Linux `perf` 使用 OpenSBI 的 PMU 映射，通过 Sscofpmf 溢出中断支持 `perf record` 采样，并支持按特权级过滤。可选的自定义性能分析计数器可统计停顿原因、资源占用和缓存流量。
- 支持 FreeRTOS 和 EEMBC CoreMark-PRO 的全部 9 项工作负载。
- [VS Code 扩展](tools/vscode-frost/README.md)可在本机或通过 Remote-SSH 烧写 FPGA、构建和加载软件，并支持源码断点和双向串口控制台调试。
- RTL 直接用 SystemVerilog 编写，未使用 Chisel 或 SpinalHDL 生成。可选的 Xilinx 原语与板级集成逻辑独立维护。
- 采用 Apache 2.0 许可证。

## CoreMark®

| CoreMark/MHz | 运行环境 | 编译方式 |
| ---: | --- | --- |
| 7.08 | 裸机，DDR，关闭 MMU | 调优参数和 CoreMark 剖析数据 |
| 6.92 | 裸机，片上存储器 | 调优参数和 CoreMark 剖析数据 |
| 6.60 | 裸机，DDR，开启 MMU | 调优参数和 CoreMark 剖析数据 |
| 6.47 | 裸机，DDR，关闭 MMU | 调优参数，无剖析数据 |
| 6.36 | Debian Linux | 调优参数和 CoreMark 剖析数据 |
| 6.17 | 裸机，DDR，开启 MMU | 调优参数，无剖析数据 |
| 6.15 | 裸机，片上存储器 | 调优参数，无剖析数据 |
| 6.01 | Debian Linux | 调优参数，无剖析数据 |
| 6.00 | 裸机，DDR，关闭 MMU | 仅 `-O3` |
| 5.77 | 裸机，DDR，开启 MMU | 仅 `-O3` |
| 5.72 | 裸机，片上存储器 | 仅 `-O3` |
| 5.64 | Debian Linux | 仅 `-O3`，启用压缩指令 |
| 5.59 | Debian Linux | 仅 `-O3` |

以上成绩均来自同一版 X3 硬件，在 GCC 16.2.0 下运行单线程 CoreMark® 1.0 测得。
代码、数据和栈一起放在片上存储器（存储器与内核的时钟频率比为 1:1）或带缓存的 DDR4（8.3:1）中。
裸机 DDR 和 Debian 的得分都受该频率比影响。缓存与内核同频。开启 MMU 时，裸机程序先在机器模式下配置 Sv39，再在用户模式下运行 CoreMark。Debian 运行静态链接的 POSIX 程序。

调优版本启用循环展开，并调整内联、寄存器分配和指令调度策略。使用剖析数据的版本还采用 CoreMark 独立训练集的分支计数。
[完整指南](sw/apps/coremark/README.md#benchmark-results)列出了全部 13 种配置在验证集上的吞吐量。
[测试记录](sw/apps/coremark/scores.json)注明了被测 FROST 版本（`7ca228a4d2e0`）、编译参数、镜像哈希值和计时结果。

在 Debian 上仅使用 `-O3` 编译 CoreMark 源码时，启用 C 扩展得 5.64 分，禁用时得 5.59 分。表中其他配置均对基准测试源码禁用 C 扩展。CoreMark 的工作缓冲区为 2,000 字节。这些结果无法预测其他程序的吞吐量。

<details><summary>完整报告行</summary>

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

CoreMark 是 Standard Performance Evaluation Corporation（SPEC）的注册商标。

<a id="quick-start"></a>

## 快速入门

无需 FPGA 即可试用 FROST。请在安装了 Git、Docker 和 Python 3.12 或更高版本的 x86-64 Linux 主机上运行以下命令。

```bash
git clone --recurse-submodules https://github.com/twosigma/frost.git
cd frost
docker build -t frost .                   # 构建工具链镜像
./scripts/frost.py doctor                 # 检查设置（只读）
./scripts/frost.py cocotb hello_world     # 模拟运行“Hello World”的 SoC
```

首次构建镜像要从源码编译 GCC、Verilator、Yosys、QEMU、Spike 等工具，需要一些时间。
如果 Dockerfile 的改动要求重新构建，`doctor` 会给出提示。最后一条命令会编译程序，
用 Verilator 仿真整个 SoC，并通过仿真的 UART 输出 `Frost: Hello, world!`。
`scripts/frost.py` 在镜像内以当前用户的身份运行工具，因此构建产物仍归你所有。
仿真、形式验证和静态检查都应通过这个脚本运行。

还可以试试以下仿真命令。

```bash
./scripts/frost.py cocotb directed_traps      # 定向 M 模式陷入与中断测试
./scripts/frost.py cocotb isa_test            # ISA 自测
./scripts/frost.py cocotb coremark            # CoreMark 基准测试
./scripts/frost.py cocotb coremark_pro_core   # CoreMark-PRO 内核工作负载
./scripts/frost.py cocotb freertos_demo       # FreeRTOS 演示
./scripts/frost.py cocotb ddr_heap_test       # 通过缓存从 DDR 分配数 MiB 内存（malloc）
./scripts/frost.py cocotb frost_cache         # 缓存层次结构测试平台
./scripts/frost.py cocotb --list-tests        # 每个仿真目标

# 从带缓存的 DDR 运行程序，替代片上 BRAM
FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb hello_world

# 写出波形（tests/dump.fst）
WAVES=1 ./scripts/frost.py cocotb directed_traps

# 在镜像中启动 shell
./scripts/frost.py shell
```

<a id="try-it-without-an-fpga"></a>

## 无需 FPGA 的演示

独立的 C++ Verilator 运行器可以仿真 `frost` 的 SystemVerilog RTL，实时输出 UART 数据，时钟循环中无需 Python。
在完整的 CI 流程中，`test-native` 会将 BRAM 和 DDR 上的 `hello_world` 以及 BRAM 上的 CoreMark 与现场运行、未指定随机种子的 cocotb 仿真进行对比。
检查项包括准备好的镜像、实测总周期数、CoreMark 计时值，以及第一次运行中 CPU 在 TX FIFO 之前发起的每一次 UART 写入。每项工作负载还必须通过自身的完成条件和结果验证。
运行 `./scripts/frost.py run python3 tests/test_native_sim.py --all` 可执行完整对比，额外覆盖 DDR 上的 CoreMark 和两种存储配置下的 `hello_world` 检查点回放。

```bash
./scripts/frost.py native hello_world
./scripts/frost.py native coremark --threads 4
./scripts/frost.py native coremark --mem-config ddr --threads 4
```

首先构建 `frost` 开发镜像（`docker build -t frost .`，参见 [快速入门](#quick-start)），并初始化 CoreMark 子模块后，`demo/Dockerfile` 将基线 x86-64 模拟器二进制文件（`1`、`4` 和 `8` 线程）以及预构建程序打包到一个小型独立的运行时容器中（`frost-demo:local`）。在完整的持续集成过程中，`test-demo-image` 会进行构建并运行该容器。

```bash
git submodule update --init --recursive sw/apps/coremark/coremark
docker build -f demo/Dockerfile -t frost-demo:local .
docker run --rm -it -e COLORTERM frost-demo:local
```

容器使用四个核心时，整个演示约需 5 分钟。仿真 CPU 计算图像的同时，[光线追踪程序](sw/apps/raytrace)在终端逐行绘制夕阳下瓷砖地面上的红蓝两颗亮面球体。
状态栏显示已绘制的行数、预计剩余时间和内核运行情况，包括每周期指令数、分支预测命中次数、重排序缓冲区占用条目数和同时退休两条指令的周期数。
随后演示运行一次 CoreMark 迭代，报告是否通过及所用周期数，并以表格汇总光线追踪渲染阶段和 CoreMark 计时循环期间的内核活动。两个程序都会自检。
如果主机无法在约 6 分钟内绘制完整图像，演示会提示并切换到小图。用 `--full` 强制绘制大图，或用 `--quick` 绘制小图。
`--raw` 可打印 `hello_world` 和 CoreMark 的 UART 原始输出。用 `--app hello_world` 或 `--app coremark` 单独选择程序，用 `--help` 查看选项。

演示程序识别以下 `TERM` 系列：`xterm`、`screen`、`tmux`、`rxvt`、`vt100` 及后续型号、`linux`、`alacritty`、`kitty`、`foot`、`wezterm`、`ghostty`、`konsole`、`gnome`、`st`、`iterm` 和 `iterm2`。检测时忽略连字符后缀，并接受以 `xterm`、`screen` 或 `rxvt` 开头的任何名称。

对于已识别的终端，如果 `COLORTERM` 为 `truecolor` 或 `24bit`，或 `TERM` 指明支持直接色，自动模式会使用 24 位色。否则会从 256 色调色板中选取最接近的颜色，不做抖动处理。使用这种回退模式时，图像下方会提示使用 `-e COLORTERM=truecolor` 或 `--truecolor`。
自动模式下，如果 `NO_COLOR` 非空、`TERM` 未设置或无法识别（如 `tty33`、`dumb`、`unknown`），或标准输出被重定向，则输出纯文本。即使在这些情况下，`--truecolor` 和 `--256` 仍可指定颜色，但会禁用光标控制。

使用 `docker run -t` 时，Docker 默认设置 `TERM=xterm`。传入 `-e TERM` 可沿用 shell 的设置。`-e COLORTERM` 会转发 shell 的颜色设置，也可用 `-e COLORTERM=truecolor` 显式指定。

渲染器按终端宽度将图像缩小整数倍。大图原尺寸需 77 列，缩小后需 39 列，小图需 25 列。如果终端比所选图像的最小宽度还窄，就不显示图像。

RTL 仿真在每个时钟周期都要用软件计算硬件模型，速度远低于实际硬件。有关运行内容、与 cocotb 的对比、汇总数据的含义和运行其他应用的方法，见 [hw/sim/native/README.md](hw/sim/native/README.md)。

## 在 FPGA 上运行

FPGA 的构建和板卡工具可以在配备 Vivado 2025.2 及 [RISC-V 工具链](docs/tooling.md#shared-risc-v-toolchain) 的宿主设备上原生运行：

```bash
# 1. 构建比特流（需要数小时）
./fpga/build/build.py x3

# 2. 对 FPGA 进行编程
./fpga/program_bitstream/program_bitstream.py x3

# 3. 加载软件，软件独立于比特流。
./fpga/load_software/load_software.py x3 hello_world
./fpga/load_software/load_software.py x3 coremark
./fpga/load_software/load_software.py x3 isa_test

# CoreMark-PRO：-v1 用于验证结果，-v0 用于测量性能
./fpga/load_software/load_software.py x3 coremark_pro_core -v1
./fpga/load_software/load_software.py x3 coremark_pro_radix2 -v1
```

UART 控制台以 115200 波特率、8N1 格式运行，VS Code 扩展程序内置了串行终端功能。[FPGA 指南](fpga/README.md) 部分涵盖了目标选择、调试以及硬件回归功能，而 [Debian 指南](docs/debian_nfsroot.md) 部分则涉及 Linux 系统的启动。

## 架构

<a id="supported-risc-v-extensions"></a>

### 支持的 RISC-V 扩展

表格总结了支持的扩展和特权模式。G 包括 IMAFD、Zicsr 和 Zifencei。向量构建的 Linux 设备树声明 `Zve32x`、`Zve32f`、`Zve64x`、`Zve64f`、`Zve64d` 以及通过配置的 VLEN 所支持的 `Zvl*b` 扩展。

X3 默认使用四个向量浮点通道。当启用向量功能时，VCU118 使用两个通道。[通道设置](fpga/build/README.md) 控制在给定 VLEN 下可以同时运行的元素数量。

| 扩展        | 描述                                    |
|------------------|------------------------------------------------|
| **RV64I**        | 64 位整数指令集 |
| **M**            | 整数乘/除                        |
| **A**            | 原子级内存操作（LR/SC、AMO，单字和双字操作） |
| **F**            | 单精度浮点运算（32 位）       |
| **D**            | 双精度浮点运算（64 位）       |
| **Zfh, Zfhmin**  | 半精度浮点运算（16 位），以及其存储、加载、移动和转换为单精度及双精度运算的子集 |
| **Zfbfmin**      | 向量向量之间的标量 BF16 转换至单精度（`fcvt.s.bf16`、`fcvt.bf16.s`），默认启用（`FROST_ZFBFMIN=0` 在标量构建中可选，向量构建同样需要 `FROST_VECTOR_ZVFBFWMA=0`） |
| **Zfa**          | 额外的浮点指令：`fli`、`fminm`/`fmaxm`、`fround`/`froundnx` 以及 `fleq`/`fltq`，支持半精度、单精度和双精度，还有 `fcvtmod.w.d` |
| **C**            | 压缩指令（16 位编码） |
| **Zcb**          | 压缩字节/半字加载和存储，`c.zext.*`、`c.sext.*`、`c.not`、`c.mul`，在指令填充时展开 |
| **Zcmop**        | 压缩的可能操作 `c.mop.n`，不会写入任何寄存器 |
| **B**            | 位操作（B = Zba + Zbb + Zbs）         |
| **V**            | 向量扩展（ELEN 64）。X3 的 VLEN 为 256 位。VCU118 向量构建支持的 VLEN 为 128、256 或 512 位（默认 256）。支持整数、定点、浮点、掩码、排列指令和全部向量加载与存储形式。 |
| **Zvfhmin**      | 向量半精度浮点转换（`vfwcvt.f.f.v`、`vfncvt.f.f.w`） |
| **Zvfh**         | 在 SEW 16 中，向量半精度浮点运算、比较、归约、移动以及转换 |
| **Zvfbfmin**     | 向量 BF16 格式与单精度格式的转换（分别用 `vfwcvtbf16.f.f.v`、`vfncvtbf16.f.f.w` 表示），在向量架构下默认启用此功能（若禁用 `FROST_VECTOR_ZVFBFWMA=0` 选项，则使用 `FROST_VECTOR_ZVFBFMIN=0` 表示） |
| **Zvfbfwma**     | 向量 BF16 扩展融合乘加运算（`vfwmaccbf16.vv`、`vfwmaccbf16.vf`），在向量架构下默认启用（`FROST_VECTOR_ZVFBFWMA=0` 选项可禁用） |
| **Zvbb, Zvkb**   | 向量基本位操作（`vandn`、`vbrev`、`vbrev8`、`vrev8`、`vclz`、`vctz`、`vcpop`、`vrol`、`vror`、`vwsll`）及其密码学子集（`Zvkb`） |
| **Zvbc**         | SEW 64 中的向量无进位乘法（`vclmul`、`vclmulh`） |
| **Zvkned**       | 向量 AES 加密/解密轮次和密钥调度（`vaes*`） |
| **Zvknha, Zvknhb** | 向量 SHA-256（SEW 32）和 SHA-512（SEW 64）压缩及消息调度表（`vsha2*`） |
| **Zvkg**         | 向量 GCM/GMAC 无进位乘法累加（`vghsh.vv`, `vgmul.vv`） |
| **Zvkt**         | Zvkt 向量指令的与数据无关的执行延迟 |
| **Zvkn, Zvknc, Zvkng** | NIST 向量密码学套件（`Zvkn` = `Zvkned` + `Zvknhb` + `Zvkb` + `Zvkt`, `Zvknc` = `Zvkn` + `Zvbc`, `Zvkng` = `Zvkn` + `Zvkg`) |
| **Zvdot4a8i** | 草案中的向量打包 4×8 位整数点积，在 SEW 32 下以 32 位累加（原名 `Zvqdotq`）。`vdot4a*` 与早期的 `vqdot*` 助记符使用相同编码。 |
| **Zvvmtls, Zvvmttls** | 保持顺序且能翻转向量 tile 的加载和存储（`vmtl.v`、`vmts.v`、`vmttl.v`、`vmtts.v`） |
| **Zvvi16i32mm, Zvvi8i32mm, Zvvi4i32mm** | 32 位结果的整数矩阵乘累加运算（`vwmmacc.vv`、`vqmmacc.vv`、`v8wmmacc.vv`） |
| **Zvvbf16fp32mm** | BF16 矩阵乘累加，结果采用 FP32 浮点运算（`vfwmmacc.vv`） |
| **Zicsr**        | CSR 访问指令                        |
| **Zicntr**       | 基础计数器（周期、时间、接口）           |
| **Zihpm**        | 性能计数器 `hpmcounter3`-`10`，由 `mcounteren`/`scounteren` 控制 |
| **Zifencei**     | 指令边界                              |
| **Zicond**       | 条件性零                               |
| **Zbkb**         | 加密算法的位操作                    |
| **Zbc**          | 无进位乘法（clmul、clmulh、clmulr） |
| **Zbkc**         | 用于加密的无进位乘法（clmul、clmulh） |
| **Zbkx**         | 位和字节的交叉排列（xperm4、xperm8） |
| **Zihintpause**  | 旋转等待循环中的暂停提示                 |
| **Zihintntl**    | 非时间局部性提示（`ntl.*`、`c.ntl.*`），已作为无操作处理而不再使用 |
| **Zimop**        | 可能操作 `mop.r.n`/`mop.rr.n`，将零写入 rd |
| **Zawrs**        | `wrs.nto`/`wrs.sto` 立即退休;`wrs.nto` 在 M 以下陷入，`mstatus.TW` 被设置 |
| **Zicboz**       | 缓存块零（`cbo.zero`，64 字节的缓存 DDR 内存和低 BRAM 内存块） |
| **Zicbom**       | 针对 64 字节的缓存一致性 DDR 内存块，通过可缓存、非缓存或 I/O 映射方式进行缓存块管理。`cbo.clean` 和 `cbo.flush` 在完成操作前将脏的缓存一致性数据写入 DDR。`cbo.flush` 和 `cbo.inval` 则会驱逐缓存的一致性数据副本，而 `cbo.inval` 在执行时会将脏数据丢弃，使其失效。在 M 模式下，适用的 `menvcfg.CBIE` 和 `senvcfg.CBIE` 字段可以使 `cbo.inval` 陷入或执行冲刷操作。`CBO_INVAL_AS_FLUSH` 使得允许的无效操作在每次权限检查时都执行冲刷操作。设备树声明了 `riscv,cbom-block-size = <64>`。指令缓存同步使用 `fence.i`。 |
| **Zicbop**       | 缓存块预取提示（`prefetch.i/r/w`），以无操作的形式执行 |
| **机器模式** | M 模式权限（mret、wfi、ecall、ebreak）    |
| **监管者模式** | S 模式特权、陷入委托、Sv39 虚拟内存、Sstc 计时器 |
| **Smaia, Ssaia** | AIA CSRs 以及包含 63 个身份的机器/监督者 IMSIC 文件 |
| **Smstateen, Ssstateen** | 用于监督环境、AIA 以及状态启用 CSRs 的机器状态启用控制，`sstateen0`-`3` 为只读零值。 |
| **Sscofpmf**     | HPM 计数器溢出（OF，`scountovf`：本地计数器溢出中断 13）以及计数器 3 至 10 上的 MINH/SINH/UINH 权限过滤机制 |
| **Ssnpm**        | U 模式的指针掩码（`senvcfg.PMM`，PMLEN 为 7 和 16）：显式的标量 U 模式访问，包括 AMO、LR/SC 和 CBO，会忽略最高位的 PMLEN 地址位（在 Sv39 下采用符号扩展，在 Bare 下采用零扩展）。向量内存执行对每个元素地址都应用相同的转换。 |
| **Supm**         | 由 Ssnpm 提供的 U 模式指针掩码，由固定的 Debian 7.3 Linux 内核（`CONFIG_RISCV_ISA_SUPM`）通过 `prctl(PR_SET_TAGGED_ADDR_CTRL)` 暴露出来 |
| **Sstvala**      | 非法指令异常会将发生错误的指令的位写入 `mtval` 或 `stval`，压缩指令的 16 位零扩展值，如果发生未对齐的指令或数据访问，或者发生缺页异常，或者总线响应失败，则会将发生错误的虚拟地址写入该值。 |
| **Ssu64xl**      | UXLEN 为 64：`mstatus.UXL` 和 `sstatus.UXL` 的值均为 2，无法更改 |
| **Svade**        | 软件管理的访问位和脏位：需要设置某个访问位的访问会引发缺页异常 |
| **Svinval**      | 细粒度地址转换缓存失效（`sinval.vma`、`sfence.w.inval`、`sfence.inval.ir`） |
| **Svnapot**      | 64 KiB NAPOT 叶 PTE（第 0 级，N = 1，PPN[3:0] = 1000）。每页转换时取 PPN[3:0] = VA[15:12]，并按 4 KiB 条目填入 TLB。其他 N 编码均引发缺页异常。 |
| **Svpbmt**       | 在 `menvcfg.PBMTE` 启用的情况下，PTE 位 62:61 选择内存类型。标量 NC 和 IO 加载在 ROB 头部进行无缓存发射。中断和调试操作会等待接受的 IO 加载完成才能退休。它们可以中断并重新执行 NC 内存加载。DDR 映射需要配置一个别名，以便将其映射到相干 DMA 端口中。 X3 和 VCU118 的映射配置了一个，VCU118 的存储容量超过 4 GiB。设备映射不需要使用。AMO/LR/SC、`cbo.zero` 以及在 NC 或 IO 页面上的取指操作都是访问错误。 |
| **Svvptc**       | PTE 从无效变为有效后，无需 `sfence.vma`，页表遍历器即可在有限时间内观察到变化。紧接写入的访问仍可能触发缺页异常，此时须重试。其他影响地址转换且必须观察到新值的改动均需要 `sfence.vma`（[详情](hw/rtl/cpu_and_mem/cpu/README.md#ordering-page-table-stores)）。 |
| **Zic64b, Ziccif, Ziccrse, Ziccamoa, Zicclsm, Za64rs, Zkt, Ssccptr, Sstvecd, Sscounterenw** | RVA22 配置文件属性：64 字节的缓存块、取指、LR/SC、AMOs 以及缓存内存中的未对齐加载和存储操作（在 X3 和 VCU118 上默认由硬件执行）、最多 64 字节的保留集、Zkt 指令的与数据无关的延迟、缓存内存中的页表遍历、直接模式的 `stvec` 以及为每个非只读零值的计数器提供一个可写入的 `scounteren` 位。 |
| **用户模式**    | U 模式权限与系统调用 |

<a id="profile-strings"></a>

### 架构配置字符串

以下 `-march` 字符串为 VLEN 为 256 或 512 的向量构建选择标准架构配置（Profile）和所列扩展。[验证目标](verif/README.md#non-h-rva23-target)跟踪各项配置的验证进度。直接使用这些配置名且不启用实验性选项，需要 GCC 16、Clang 20 或更高版本。旧编译器须以 `rv64imafdcv` 为基础逐项列出扩展，并能识别所有扩展。

VCU118 在 VLEN 为 512 时，Linux 和闪存设备树均声明 `Zvl512b`。打包 Q4 基准测试和向量利用率矩阵支持这一宽度。各指令的执行宽度不同，向量访存路径按 32 字节扇区传输。浮点预读、打包点积与浮点运算共享端口以及 BF16 预读都要求 VLEN 为 256。已纳入测试套件的架构配置 BRAM 测试采用 VLEN 128 和 256。
每拍工作量见[向量性能事件](docs/vector-pmu.md)，各宽度的覆盖情况见[仿真指南](tests/README.md)。[glibc 对比](docs/vector_libc.md)按长度和对齐方式列出 VLEN 为 256 时标量和向量字符串函数的仿真周期数。

默认启用 [`FROST_ZFBFMIN=1`、`FROST_VECTOR_ZVFBFMIN=1`、`FROST_VECTOR_ZVFBFWMA=1` 和 `FROST_VECTOR_ZVFH=1`](fpga/README.md#vector-and-floating-point-switches)，在 VCU118 上由硬件处理[非对齐访问](fpga/README.md#misaligned-accesses)，并在 RTL 中设置 `FROST_VECTOR_DOT4=1` 以支持打包点积。
点积草案和[集成矩阵扩展](hw/rtl/cpu_and_mem/cpu/vector/README.md#integrated-matrix-extension-switches-and-vtype-state)不在这些编译器字符串中。VLEN 为 128 和 256 的向量构建默认启用 Zvvm 0.9.0 的全部 6 项扩展。
将 `FROST_VECTOR_ZVFH` 或某个 BF16 开关置零会从下列字符串中移除相应扩展。若向量构建设置了 `FROST_ZFBFMIN=0` 或 `FROST_VECTOR_ZVFBFMIN=0`，还必须设置 `FROST_VECTOR_ZVFBFWMA=0`。

```text
# 用户模式
-march=rva23u64_zvl256b_zfbfmin_zvfbfmin_zvfbfwma_zvfh_zvbc_zvkng_zvknc_zfh_zbc_zbkb_zbkc_zbkx

# 监管者模式，Clang
-march=rvb23s64_v_zvl256b_zfbfmin_zvfbfmin_zvfbfwma_zvfh_zvbb_zvbc_zvkng_zvknc_zfh_zbc_zbkb_zbkc_zbkx_smaia_ssaia_smstateen_ssstateen_ssnpm_supm_svvptc

# 监管者模式，GCC
-march=rvb23s64_v_zvl256b_zfbfmin_zvfbfmin_zvfbfwma_zvfh_zvbc_zvkng_zvknc_zfh_zbc_zbkb_zbkc_zbkx_smaia_ssaia_smstateen_ssstateen_ssnpm_svvptc
```

用户模式采用 RVA23U64，包括 V、`Zvfhmin`、`Zvbb`、`Zvkt`、`Zfhmin`、`Zfa`、`Zicond`、`Zimop`、`Zcmop`、`Zcb`、`Zawrs`、`Zihintntl` 和 `Supm`。
后缀额外指定 VLEN 至少为 256 位（`Zvl256b`，VLEN 256 和 512 均满足），并增加 BF16 转换和加宽乘加（`Zfbfmin`、`Zvfbfmin`、`Zvfbfwma`）、向量半精度运算（`Zvfh`）、向量无进位乘法（`Zvbc`）、`Zvkng` 和 `Zvknc` 密码扩展套件、标量半精度运算（`Zfh`）以及标量扩展 `Zbc`、`Zbkb`、`Zbkc` 和 `Zbkx`。

监管者模式以 RVB23S64 为基础，因为 RVA23S64 要求实现虚拟机监控器扩展，FROST 尚未实现该扩展。
在 RVB23S64 中，V、`Zvbb`、`Zfhmin`、`Supm`、`Ssnpm` 和 `Svvptc` 均为可选项。由于 `Zfh` 隐含 `Zfhmin`，Clang 字符串在用户模式后缀之外列出了另外五项，以及 AIA（`Smaia`、`Ssaia`）和状态使能扩展（`Smstateen`、`Ssstateen`）。
GCC 16 的 `rvb23s64` 额外包含 `Zfhmin`、`Zvbb` 和 `Supm`，且 GCC 不接受重复指定的扩展，因此 GCC 字符串省略了 `Zvbb` 和 `Supm`。

RVB23S64 还包含 `Svpbmt`。它在 X3 和 VCU118 上均使用不经过缓存的 DDR 别名（在 VCU118 的 2 GiB 映射中，该别名位于 4 GiB 以上）。X3 的 `--no-vector` 构建和 VCU118 的标量构建均无向量单元，不满足上述任何配置。

### 微架构

- 采用 Tomasulo 乱序执行架构，支持每周期译码、重命名和提交两条指令，配备 32 项重排序缓冲区，支持精确异常。
- 配有 4 个预留站、2 个整数 ALU 和 1 个支持无进位乘法的整数乘除单元。使用默认乘法流水线时，依赖 `MUL`、`MULH*`、`MULW` 或无进位乘法结果的指令分别可在 6、8、3、3 个周期后通过寄存后的结果总线发射。符合条件的整数 ALU 消费指令均可再提前 1 个周期发射。禁用 `MUL_LOW_EARLY` 会使 `MUL` 增加 2 个周期。基数为 16 的除法器最多用 19 个周期，W 形式最多用 11 个周期。加载结果可在公共数据总线广播前 1 个周期唤醒依赖它的整数、乘法、访存和浮点操作。
- 半精度、单精度和双精度浮点运算分为四条路径。七级流水线执行加、减、乘和融合乘加，每周期可接收一次操作。它在结果到达末级寄存器前 1 个周期唤醒依赖指令，使其能直接从该寄存器读取操作数。两级标量流水线每周期可接收一次操作，处理比较、移动、最小值/最大值、分类、符号注入和指令编码中的浮点常量，还为向量指令提供标量浮点操作数。若 FMA 路径未占用唤醒端口，等待中的浮点指令可在启动后 2 个周期直接使用快速路径的结果。
  对规格化操作数，统一除法/平方根单元执行基数为 16 的除法分别需要 9、12、19 个周期（半精度、单精度、双精度），执行基数为 8 的平方根运算分别需要 8、12、22 个周期。除数为 2 的幂时只需 5 个周期，对 4 的幂精确开方只需 4 个周期。余数为零时，除法可在 7 个周期后结束，开方可在 6 个周期后结束。
  转换引擎负责类型转换和舍入。整数转浮点数需要 4 个周期，零值只需 2 个。浮点数转整数时，零、NaN、无穷大以及未通过指数和符号检查的输入需要 3 个周期，其他输入需要 5 个周期，包括舍入后才检测到溢出的情况。`FCVTMOD.W.D` 使用独立路径。规格化浮点数加宽需要 3 个周期，在规格化范围内缩窄需要 4 个周期。
- 分支预测使用 256 项 BTB 和 1024 项两路组相联后备 BTB。后者对跳转、调用和返回的预测可在预译码阶段重定向取指。若历史记录在早期高度匹配，可以影响条件分支 BTB 命中时的预测方向。预译码还使用双模预测器、带备选选择器和标签的全局方向历史预测器、64 项两路组相联循环预测器、带标签的路径历史间接目标预测器和 16 项返回地址栈。
  条件分支或 JALR 预测错误时，在解析后的下一个周期重定向取指并恢复重命名表。若 JAL 预测错误，只要恢复路径空闲就能提前恢复，无需等待更早且尚未解析的分支或 JALR。若在启动提前恢复前就已到达 ROB 队首，则在提交时恢复。
- Sv39 虚拟内存支持硬件页表遍历。指令 TLB 和数据 TLB 各有 16 项，数据 MMU 内有 256 项 S1 缓存，保存 4 KiB 页的地址转换。共享的二级 TLB 有 2,048 项，另配 32 项超级页数组。支持 9 位 ASID、全局页和选择性 `sfence.vma`。页内指令地址转换使用当前页内偏移，不产生取指气泡。符合条件的加载和存储操作命中任一数据 TLB 条目时均可旁路查询级。
- 指令和数据经独立路径进入缓存层次结构。X3 配有 64 KiB L1I、128 KiB L1D 和 2 MiB L2，均为四路组相联。加载队列另有 512 项 L0 缓存。L1D 以 32 字节扇区保存数据，状态为 I、S 或 M，配有 8 个读槽。最多允许 8 个发往 L2 的在途请求，其中 7 个可用于加载未命中。控制器处理未命中或存储操作时，读命中流水线仍可服务符合条件的加载操作。8 条有序存储记录通过掩码写更新命中 M 态的扇区，并在存储操作之间为等待读取的请求安排执行机会。
  L2 一致性归属节点按扇区为各 L1、页表遍历和 DMA 请求排序，配有 8 个回填槽，支持数据流和指令流预取。当前构建连接一个 hart。低地址 BRAM 使用 8 KiB 指令缓存，数据读取经过 L0，存储操作采用写直达。DMA 与数据缓存保持一致。流式访问未命中时优先选择 L2 的第 0 路，若连续命中导致该路一直被占用，则可选择其他路。命中时可使用任一路。
- X3 配有 256 KiB 片上 BRAM 和 1 GiB 带缓存的 DDR4 地址窗口。默认的 cocotb 稠密 DDR 模型采用 X3 的[内存映射](sw/README.md#memory-map)，实际分配 64 MiB 后备存储。超出后备存储范围的读取返回零，并可能发出警告。超出范围且写选通有效的写入会导致仿真失败。若工作集较大，可增大 `DDR_MODEL_BYTES`。
- 外设包括 UART、兼容 CLINT 的定时器、APLIC 中断控制器、内存错误单元和 10GBASE-R 以太网。APLIC 可直接递送中断，也可以 MSI 形式发送到 CPU 的 IMSIC 中断文件。
- 通过 OpenOCD 和 GDB 进行 JTAG 调试，支持暂停、继续运行和单步执行。

各部分的工作原理见下方[设计文档](#design-documentation)。

## 支持的 FPGA 板卡

| 开发板 | FPGA | 以太网 | 缓存层次结构 → 主内存 |
|---|---|---|---|
| Alveo X3522PV | UltraScale+ (xcux35) | 10GBASE-R | 128 KiB L1D + 64 KiB L1I → 2 MiB URAM L2 → 1 GiB DDR4 内存 |
| VCU118 评估板 | Virtex UltraScale+ (xcvu9p) | 1 Gb/s RJ-45 和 QSFP1 通道 0 上的 10GBASE-R | 128 KiB L1D + 32 KiB L1I → 4 MiB URAM L2 → 2 GiB DDR4 内存 |

请参阅 [板卡指南](boards/README.md) 文档，了解引脚布局、时钟设置以及如何添加电路板。

<!-- FPGA_UTILIZATION_START -->

<a id="fpga-resource-utilization"></a>

### FPGA 资源利用率

**Alveo X3522PV**（UltraScale+ xcux35，最终报告）

| 资源 | 已用 | 可用总量 | 利用率 |
|----------|-----:|----------:|------:|
| CLB LUTs | 461,894 | 1,029,600 | 44.9% |
|   用作逻辑的 LUT | 431,379 | 1,029,600 | 41.9% |
|   用作分布式 RAM 的 LUT | 29,269 | - | - |
|   用作移位寄存器的 LUT | 1,246 | - | - |
| CLB Registers | 259,005 | 2,059,200 | 12.6% |
| Block RAM Tile | 290 | 2,112 | 13.7% |
| URAM | 66 | 352 | 18.8% |
| DSPs | 120 | 1,320 | 9.1% |
| CARRY8 | 6,918 | 128,700 | 5.4% |
| F7 Muxes | 248 | 514,800 | 0.1% |
| F8 Muxes | 57 | 257,400 | 0.0% |
| Bonded IOB | 132 | 364 | 36.3% |
| MMCM | 1 | 11 | 9.1% |
| PLL | 3 | 22 | 13.6% |

<!-- FPGA_UTILIZATION_END -->

## 开发

### 测试与检查

```bash
./scripts/frost.py check                     # CI 的 lint 功能以及快速的 Python 测试任务
./scripts/frost.py pytest                    # 已注册到 pytest 的 cocotb 目标
./scripts/frost.py cocotb directed_traps     # 一个目标
./scripts/frost.py formal                    # 形式验证
./scripts/frost.py synthesis                 # 开源综合检查工具（Yosys）
./asic/orfs.py run                           # 运行从综合到 GDS 的 OpenROAD 流程
```

`check` 中的 lint 工具可以修改文件，因此之后请查看差异文件。单独使用 `./scripts/frost.py lint` 进行 lint 操作，或者将 `--fail-fast` 与 `check` 结合使用，以在第一个失败阶段停止操作。

推送到 `main` 会触发 CI。创建拉取请求本身不会触发 CI。对目标分支为 `main` 的拉取请求添加 `run-ci` 标签可运行 CI，添加 `run-asic` 标签可运行 OpenROAD 综合和布局规划。
[CI 测试矩阵](tests/README.md#ci-integration)介绍了工作流、选择规则和命令。手动运行的方法见[前端等价性](tests/README.md#automatic-frontend-equivalence)、[覆盖率](tests/README.md#coverage)和[生成的向量程序](tests/README.md#generated-vector-programs-in-ci)。

### 构建软件

仿真、FPGA 加载以及比特流构建可以自动编译应用程序。如需手动编译：

```bash
./scripts/frost.py run make -C sw/apps/hello_world         # 一个应用程序
./scripts/frost.py run python3 sw/apps/build_all_apps.py   # 普通独立应用程序
```

在批量构建中添加 `--include-linux-boot`，以包含 Linux 镜像。使用专门的测试运行器来执行参数化的测试套件。

对于容器外的原生构建，请先使用 `git submodule update --init --recursive` 初始化子模块。

## 仓库结构

| 目录 | 内容 |
|-----------|----------|
| [hw/rtl/](hw/rtl/README.md) | CPU、缓存、外围设备以及可复用的硬件模块 |
| [hw/sim/native/](hw/sim/native/README.md) | 用于 SoC RTL 的独立 C++ Verilator 运行器 |
| [demo/](demo/Dockerfile) | 演示用 Docker 运行时镜像。`frost-show` 展示在 RTL 上运行的光线追踪器和 CoreMark，也可查看 `hello_world` 和 CoreMark 的原始输出。 |
| [sw/](sw/README.md) | 裸机库、应用程序和基准测试 |
| [linux/](linux/README.md) | Linux 启动镜像、固件以及 NIC 驱动程序 |
| [fpga/](fpga/README.md) | FPGA 构建、编程以及软件加载工具 |
| [boards/](boards/README.md) | 板级封装与引脚约束 |
| [tests/](tests/README.md) | 测试运行器 |
| [verif/](verif/README.md) | Cocotb 测试、参考模型与监控工具 |
| [formal/](formal/README.md) | 形式验证 |
| [perf-modeling/](perf-modeling/README.md) | CPU 和 SoC 的周期近似性能模型，包含 RTL 事件捕获以及 CoreMark IPC 对比检查 |
| [asic/](asic/README.md) | 基于 FreePDK45 工艺的 OpenROAD 流程和 OpenRAM SRAM 宏 |
| [tools/vscode-frost/](tools/vscode-frost/README.md) | VS Code 扩展程序 |
| [docs/](docs/) | Debian 系统配置与工具链指南，图表说明 |
| [scripts/](scripts/) | Docker 封装工具与开发工具 |

<a id="design-documentation"></a>

### 设计文档

| 文档 | 内容 |
|----------|--------|
| [RTL 概述](hw/rtl/README.md) | SoC 结构、内存映射以及数据总线规则 |
| [CPU 集成边界](hw/rtl/cpu_top/README.md) | 独立 CPU AXI、PMA、复位、调试和一致性接入协议 |
| [SoC 封装](hw/rtl/soc_top/README.md) | MMIO 解码、外围设备，以及 AXI4 DMA 和 AXI4-Lite 寄存器路径 |
| [CPU](hw/rtl/cpu_and_mem/cpu/README.md) | 前端、分支预测、地址转换与调试 |
| [乱序后端](hw/rtl/cpu_and_mem/cpu/tomasulo/README.md) | 重命名、调度、内存排序以及提交操作，每个模块都有相应的说明文档。 |
| [缓存层次结构](hw/rtl/lib/cache/README.md) | 缓存、一致性与 DMA 端口 |
| [NIC](hw/rtl/peripherals/nic/README.md) 和 [MAC/PCS](hw/rtl/net10g/README.md) | 万兆以太网 |

<a id="toolchain"></a>

## 工具链

Docker 镜像固定了 CI 所用工具的版本。Vivado 需要在主机上单独安装。ASIC 流程使用 OpenROAD-flow-scripts 自带的镜像，版本由 [asic/orfs.py](asic/README.md#the-orfs-image) 固定。
原生工具链的配置和镜像更新方法见 [docs/tooling.md](docs/tooling.md)。

| 类别 | 工具 | 版本 |
|----------|------|---------|
| **镜像** | Ubuntu | 26.04 |
| **运行时** | Python | 3.14.9 (原生脚本支持 3.12+) |
| | Node.js / npm | 26.12.1 / 12.2.1 |
| **编译器** | 本机 GCC / G++ | 16.2.0 |
| | Clang / clang-tidy / clang-format | 23.1.4 |
| | RISC-V GCC 用于裸机、OpenSBI 和 Linux (Bootlin musl) | 16.2.0 (2026.08-1 bleeding-edge) |
| | pip / setuptools / wheel | 26.2.2 / 84.2.1 / 0.48.0 |
| **构建** | CMake / Meson / Ninja | 4.4.4 / 1.12.1 / 1.13.2 |
| | Buildroot / OpenSBI | 2026.08.1 / 1.9 |
| | Debian Linux 内核 | 7.3.4-1~bpo13+1 (`7.3.4+deb13-riscv64`, trixie-backports) |
| **测试平台** | Cocotb / pytest / pytest-cov | 2.1.0 / 9.1.1 / 7.1.0 |
| **仿真器** | Verilator / QEMU | 5.054 / 11.1.2 |
| | Spike | `02b1dc182164bb73b19b050676dd89f0834f8b2e` |
| | Sail RISC-V 模型 / QuickCheckVEngine | 0.16 / `5e15965a819ca1be9f14d2e8e319e98fd89a557f` |
| | riscv-vector-tests (用 Go 构建) | `f76bff121dce91b6b23e1d37be77a5e44af914c3` (Go 1.24.4, 仅构建阶段) |
| **综合** | Yosys / sv2v | 0.70 / 0.0.13 |
| **形式验证** | SymbiYosys / Z3 / Boolector | 0.70 / 5.3.2 / 3.2.4 |
| **调试** | OpenOCD | 0.12.0 (Ubuntu 软件包) |
| **FPGA** | Vivado (原生运行，单独安装并验证) | 2025.2 |
| **ASIC** | OpenROAD-flow-scripts (独立镜像) | 26Q4 |
| **静态检查** | pre-commit / Ruff / mypy | 4.7.0 / 0.17.2 / 2.4.0 |
| | Verible | 0.0-4296-g0f262651 |
| **CLI** | Click | 8.5.0 |
| **扩展** | TypeScript / vsce | 7.0.2 / 4.0.0 |

## 现状与路线图

FROST 在 Alveo X3522PV 和 VCU118 评估板上均支持一个 hart。两款板卡都支持一致性以太网 DMA，并可通过 JTAG/OpenSBI 启动使用 NFS 根文件系统的 Debian。
VCU118 配有 RJ-45 和 QSFP1 以太网接口，可从 SPI 闪存启动 OpenSBI 和交互式 U-Boot 控制台。
启动方式见 [VCU118 指南](boards/vcu118/README.md)，项目计划见 [ROADMAP.md](ROADMAP.md)。

## 贡献者与许可证

贡献者名单见 [CONTRIBUTORS.md](CONTRIBUTORS.md)。FROST 采用 [Apache License 2.0](LICENSE)。
Linux 驱动采用双许可证，可选 GPL-2.0-only 或 BSD-2-Clause。U-Boot 驱动采用 GPL-2.0-or-later。
子模块中的第三方代码保留各自的许可证。
