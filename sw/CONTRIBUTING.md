# 为 FROST 软件做出贡献

本指南介绍了在 `sw/` 目录下添加裸机应用程序和库的相关内容。[软件指南](README.md) 部分则涵盖了库文件、构建选项、内存映射以及测试命令等内容。

<a id="adding-a-new-application"></a>

## 添加新应用程序

使用源代码和包含共享规则的 Makefile 来创建 `apps/<app>/`：

```makefile
SRC_C := ../../lib/src/uart.c main.c
include ../../common/common.mk
```

在 `include` 之前设置应用程序特定的变量，如果应用程序需要编译器运行时辅助功能，则添加 `EXTRA_LDFLAGS := -lgcc`。定义了一个自己的 `_start` 的汇编应用程序将使用独立后端，而不是 C 语言启动代码：

```makefile
include ../../common/arch.mk
ARCH := $(FROST_XLEN_PREFIX)imac_zicsr_zicntr_zifencei_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause
ABI := $(FROST_INT_ABI)
ASM_SRC := main.S
include ../../common/standalone_asm.mk
```

两个后端都生成了在 [生成输出结果](README.md#build-outputs) 项下列出的低 BRAM 和 DDR 镜像。独立后端直接运行汇编器，因此其 `.S` 文件无法使用 `#if`（应使用 `.if`），并且它没有 `make size` 目标。只有初始的 BRAM 程序（`hello_world`; VCU118 启动 `bootrom`）需要 `GENERATE_IMEM_INIT=1`，它负责写入 Vivado 会读取的分割指令-BRAM 初始化文件。

`build_all_apps.py` 在 `sw/apps` 直接下的每个非隐藏目录中查找 Makefile。若要在其他位置运行应用程序，请对其进行寄存：

| 在…中运行 | 在…中注册 |
|--------------|----------------|
| 仿真 | `TEST_REGISTRY` 中的 `CocotbRunConfig` 条目，`tests/test_run_cocotb.py` |
| FPGA 加载器 | `VALID_APPS` 在 `fpga/load_software/load_software.py` 中，`valid_apps` 在 `fpga/load_software/load_software.tcl` 中 |

[FPGA 回归选择](../fpga/README.md#hardware-regression) 从所选目标上可用的应用程序开始，并应用 `fpga/hw_regression.py` 中的排除条件。将调试器驱动的程序排除在无人值守序列之外。`sw/apps/software_registry.py` 描述了共享构建目录的程序，例如 CoreMark-PRO 工作负载。

在应用程序的主要源文件的顶部描述该应用程序的用途和预期输出，让自动化测试打印出 `<<PASS>>` 或 `<<FAIL>>`，并在 [应用表格](README.md#applications) 中添加一行信息。

## 添加新库

在 `lib/include/` 中添加一个有文档说明的头部，并在 `lib/src/` 中实现该头部。保留包含保护文件和许可证头部，在头部中说明 API 的限制，添加一个测试该头部应用程序，并将该应用程序列表在 [图书馆表](README.md#libraries) 中。

## 纯硬件约束

- `common.mk` 是由 `-nostdlib` 和 `-ffreestanding` 构建的，因此程序只能获得 FROST 的运行时功能，除此之外没有其他功能（此外还有 `libgcc` 和 `-lgcc`）。不支持 C++ 异常和 RTTI 机制。
- 通过 `volatile` 指针访问 MMIO，并自然保持加载和存储的对齐。即使 `mtvec` 为零，AXI hart 也会检查对齐情况。当 `MISALIGNED_HW` 被启用时，硬件可以完成对缓存 DDR 的未对齐的普通加载和存储操作。MMIO、LR、SC 和 AMOs 需要自然对齐。传统的固定延迟标量接口使用非零的 `mtvec` 基数来实现校验功能。
- 低级别的 BRAM 为程序提供了 95 KiB 用于代码和只读数据，以及 160 KiB 用于数据和堆栈。其中，链接器为堆栈预留了 112 KiB（参见 [内存映射](README.md#memory-map)）。`make size` 则报告了 C 构建版本的使用情况。
- 将大型对象存储在 `.ddr_*` 段中，或者从 DDR 堆中分配这些对象。`MEM_CONFIG=ddr` 将应用程序的代码和数据链接到缓存的 DDR 中。启动 stub 保留在低 BRAM 中。根据常见的 C 语言规则，栈默认位于低 BRAM 中，而具有 `v` 或 `zve` 子集的 ISA 则会选择使用 DDR 栈。
- 为您加载的比特流中的时钟进行构建（`FPGA_CPU_CLK_FREQ`，由 FPGA 加载器设置）。调试版本会更改代码生成，不得产生基准测试成绩。

## FreeRTOS 应用程序

从 `apps/freertos_demo/` 开始，该节点拥有 FROST 端口（`port_frost.c`、`port_frost_asm.S`）、两个内存层的链接脚本，以及示例 `FreeRTOSConfig.h`。内核是 `sw/FreeRTOS-Kernel` 子模块，`scripts/frost.py` 负责初始化它，而原生构建则需要先使用 `git submodule update --init --recursive`。该示例配置从 `FPGA_CPU_CLK_FREQ` 中派生出 `configCPU_CLOCK_HZ`，并在 `0x40000010` 和 `0x40000018` 处从本地的 `mtime` 和 `mtimecmp` 寄存器中执行 tick 操作。

## 测试

从仓库的根目录开始执行，替换受影响的应用程序：

```bash
./scripts/frost.py run python3 sw/apps/build_all_apps.py            # 构建每一个普通的应用程序
./scripts/frost.py cocotb hello_world                               # 从低 BRAM 状态开始模拟
FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb hello_world   # 从缓存的 DDR 内存中模拟
./scripts/frost.py check                                            # 精简且快速的 Python 测试
```

在构建过程中，会跳过 `arch_test`、`riscv_tests` 和 `riscv_torture`。修改它们时，使用 [运行者](../tests/README.md)。在构建过程中，添加 `--include-linux-boot` 来构建 `linux_boot`。这些工具可以原生运行：

```bash
./fpga/program_bitstream/program_bitstream.py x3
./fpga/load_software/load_software.py x3 hello_world
```
