# FPGA 板卡支持

支持的板卡包括 Alveo X3522PV (X3)和 VCU118。这两款板卡的缓存行大小均为 256 KiB，L1 数据缓存的大小均为 128 KiB。X3 的 L1 指令缓存大小为 64 KiB，L2 缓存的大小为 2 MiB，并支持 1 GiB 的 DDR4 内存，VCU118 的 L1 指令缓存大小为 32 KiB，L2 缓存的大小为 4 MiB，并支持 2 GiB 的 DDR4 内存。这两款板卡的 L2 缓存均为四路结构，每路缓存的缓存行大小为 64 字节。 X3 具有 10GBASE-R 以太网功能，VCU118 具有 1 Gb/s 的 RJ-45 接口，并且在 QSFP1 的通道 0 上支持 10GBASE-R。两者的网络接口都使用一致性 DMA 技术。默认情况下，两种型号都通过硬件直接将未对齐的加载和存储操作直接执行到缓存中的 DDR 中（`MISALIGNED_HW`）。VCU118 还支持通过 SPI 闪存启动 OpenSBI 和 U-Boot。关于 X3 的使用，请参阅 [FPGA 指南](../fpga/README.md) 文档，关于其板卡集成和使用情况，请参阅 [VCU118 指南](vcu118/README.md) 文档。

X3 指令缓存有四种方式，包含 512 个缓存集和 32 字节的缓存行。它根据转换后的地址的第 13 位到第 5 位来选择相应的缓存集，因此两个虚拟地址对应同一物理缓存行时，会使用相同的缓存集。较深的缓存行会与 16 KiB 的默认块 RAM 共享同一块内存。加载器会为 X3 设置 `L1I_TEST_BYTES=65536`，除非环境进行了覆盖。

X3 有八个 L1D 读取插槽和八个 L1D 请求端点，因此最多有七个加载未命中情况以及一次存储或 LR 获取操作同时发送到 L2 队列，还有八个加载队列条目。其 L2 一致性归属节点有八个存储位置，每个位置有三个需求席位。 A demand fill 使用一个席位来处理其发起请求。Prefetch fill 则从三个席位都空闲开始。归属节点拥有四个写回插槽，并且有一个 stream prefetcher，它可以提前读取 hart 的数据和指令未命中流。

<a id="architecture-overview"></a>

## 架构概述

[![X3 时钟、内存、加载和调试连接](../docs/diagrams/x3-board-integration.svg)](../docs/diagrams/x3-board-integration.svg)

| 模块 | 角色 |
|--------|------|
| `xilinx_frost_subsystem.sv` | CPU 与 BRAM，BSCAN 调试，组合式 CPU 复位 |
| `xilinx_bram_loader.sv` | JTAG 对低 BRAM、启动计时器和镜像加载复位进行写入操作 |
| `x3/x3_frost.sv` | 板级时钟、DDR 与 NIC 集成、复位序列 |
| `x3/x3_ddr_init.sv` | 初始化已暴露的 DDR 区域，使其包含有效的 ECC 信息 |
| `x3/x3_ecc_reader.sv` | 对 DDR4 控制器的 ECC 寄存器进行查询，以检测 FROST 的内存错误单元是否存在错误 |
| `x3/x3_nic_gty.sv` | 以太网收发器、MAC 时钟、收发器复位控制器 |
| `x3/x3_cpu_clock_gty.sv` | 来自专用 GTY 发射器的时钟 |
| `x3/constr/x3.xdc` | 引脚和时序约束 |
| `x3/constr/x3_cdc.tcl` | 复位时钟检查、DDR 复位检查以及 JTAG FIFO 边界检查 |
| `../fpga/build/nic_recovery.tcl` | 针对脱离上下文的 MAC 操作，对两块开发板的复位恢复约束进行复位检查 |
| `../fpga/build/ddr_isolation.tcl` | 两块板上的通用硬件 DDR 掩码、采样器以及复位分配检查 |
| `x3/constr/cpu_clock_boundary.tcl` | 在综合之后，应用了调试传输时钟/CDC 以及可选的 CPU 时钟边界约束。Tcl 测试会拒绝在两种取消方向上缺失或重复的源和目标。 |

`x3/x3_frost.f` 列出了板级的 RTL 代码。Vivado 流程从 `fpga/build/build_step.tcl`、`x3_ddr_bd.tcl` 和 `x3_gty_ip.tcl` 生成加载器、DDR 接口以及收发器 IP 模块。

缓存层次结构的桥梁负责发射 512 位的 AXI 传输，每个传输包含 64 字节的 L2 缓存行，且这些传输的地址是区域相关的。SmartConnect 将这些传输与 DDR JTAG 主控制器和 ECC 读取器进行合并，并同时处理 CPU、CPU/4 以及 DDR 的时钟。 CPU 端口的宽度与控制器的 512 位接口相同，只有 JTAG 主控制器的数据传输会被扩展。CPU 地址 `0x80000000` 对应前 1 GiB 的数据。ECC 管理位于区域偏移 `0x40000000`，可以通过 DDR JTAG 主控制器和 ECC 读取器访问。

在 X3 和 VCU118 上，CPU 端口请求 16 个未完成的读取操作和 8 个未完成的写入操作，同时有 16 个读取线程和 8 个写入线程。在验证之后，块设计脚本会在保存之前检查 `S00_AXI` 和 `ddr_smc/S00_AXI` 上的这些设置。同时到达控制器的事务数量也取决于所生成的互连方式。

经过校准后，`x3_ddr_init` 会清空该区域，使得每个字都具有有效的 ECC（大约需要 0.1 秒）。它会按传输拍顺序写入整个 512 位的控制字，每个字一个传输拍：如果只写入部分字，控制器会读取未初始化的其余字以重新计算 ECC。即使时钟停止，CPU 时钟锁丢失也会触发复位。它会清除校准样本，并在时钟重新启动时保持复位状态，包括传输模块、初始化器、ECC 读取器以及两个请求器。

DDR 控制器在 16 个 CPU 操作或 4 次边缘处理之后会进行系统复位，同时也会锁定时钟。其独立的 UI 复位功能还会使控制器的 AXI 复位，并可以丢弃已接受的请求。无论是复位，都会立即清除初始化程序、ECC 读取器以及 DDR 加载器，同时使 CPU 和 SmartConnect 处于复位状态。 SmartConnect 及其 CPU 侧主控在两种源都被清除 16 个 CPU 周期/4 个边沿后，会同时复位时钟。UI 的复位不会反馈到控制器的系统复位中。只有通往 16 个异步清除的 UI 复位路径不受时间限制。 CPU/4 控制器对那些引脚的复位路径，以及释放保持状态的移位操作，其时序仍然保持不变。

在重新校准后，初始化器会从零偏移处重新开始。DDR 加载器在初始化完成后，会让复位状态停留在两个 CPU/4 边缘之后。CPU 需要连续 20 个时钟周期，使得初始化完成且校准信号处于高电平状态，这一过程至少持续五个 CPU/4 边缘。即使只有一个低样本也会重新启动这些进程。仅初始化后的校准损失就足以使 DDR 加载器释放。它会保留已完成的扫描过程和未完成的 AXI 事务，包括任何等待响应的 ECC 读取数据。在新的扫描结束后，控制器 AXI 的复位会重新启动在 ECC_ON_OFF 处的轮询。使用 `fpga/ddr_ecc/ddr_ecc_status.py` 检查 ECC 错误。

一旦初始化完成，`x3_ecc_reader` 会在内存错误单元处于复位状态时继续检查 ECC_ON_OFF。即使检查功能已关闭， STATUS 轮询在释放时也会开始。消费者复位可以使得正在进行的轮询完成，在复位期间保留结果，并立即请求后续操作。每次启动只能看到一次持续的 UE 状态。CE 基线在复位后仍然有效，包括成功写入计数后的哨兵状态。AXI-Lite 错误会导致活动状态中断，无需再次轮询即可传递已获取的字段，并停止读取操作，直到整个系统复位。如果响应缺失，可能会导致停顿。正常的等待时间为 262,144 个时钟周期，在此期间会进行多次轮询。因此，时钟的计数遵循 CPU 的计数方式。时钟会向 FROST 的内存错误单元（`hw/rtl/cpu_and_mem/memory_error_unit.sv`）报告修正后的错误以及无法修正的错误，同时还会报告控制器捕获到的 64 字节行的物理地址。它将控制器的行、列和银行信息转换回一个地址，该地址是根据该板的控制器映射规则确定的。控制器的 ECC 数据在行的 8 字节数据之间交错排列，因此该行的精度达到了捕获所能达到的水平。它只会清除控制器的 CE 状态位，因此控制器会捕获下一个地址，并在达到 128 时将 CE_CNT 重新设置为 1，之后计数才会饱和到 255。它永远不会将 CE_CNT 设置为 0，也永远不会清除 UE 位，因此即使存在错误，`ddr_ecc_status.py` 仍然会失败。控制器在該周期中优先进行寄存器写入操作，而非进行自身的更新。因此，在读取器的 CE 清除周期中出现不可纠正的错误时，该错误会被忽略，控制器的状态也不会受到影响。不过，运行的 CE_CNT 仍然会失败检查，对字数据的 CPU 读取仍然会报告错误响应。

## 时钟生成

| 领域 | 时钟 |
|--------|-------|
| CPU | 161.1328125 MHz 以太网参考时钟 × 2 = 322.265625 MHz（GTY X0Y29 TXOUTCLK） |
| 加载器、UART、启动计时器 | CPU/4 = 80.56640625 MHz |
| DDR 参考 | 独立频率：300 MHz |
| 以太网发送/已恢复接收 | GTY 用户时钟，约 161.13 MHz |
| GTY 复位控制器 | 300 MHz 输入 / 2 = 150 MHz，与收发器和链路均无关 |

时钟来源于其自身的 GTY 通道 X0Y29，该通道位于 NIC 的四通道结构中：一个频率为 3.22265625 GHz 的 CPLL，它从以太网参考时钟获取时钟信号，还有一个 6.4453125 Gb/s 的发射器，该发射器不传输任何数据（处于电气空闲状态），此外，还有来自发射器可编程分频器的 TXOUTCLK 信号（即 CPLL 时钟除以 10）。两个 BUFG_GTs 构成了时钟电路和 CPU/4 时钟。XDC 将它们固定在 X2Y7 位置（否则 Vivado 会将它们固定在设备的右侧收发器位置），而推荐的放置方案则将固定点移动到 X1Y9 位置。该通道仅与 NIC 共享参考时钟缓冲器，因此，当 NIC 的 PHY 被复位时，会复位 NIC 的 QPLL0 和通道，但 CPU 的时钟仍然会继续运行。在 150 MHz 时钟下，一个小规模的 supervisor 会在通道的复位序列在通电后 100 毫秒内未完成时，或者当 CPLL 失去锁定时，重新启动复位序列，并将 CPU 保持在复位状态，直到时钟恢复正常。

`build.py --cpu-clock-div N` 设置主板顶部的 `CPU_CLK_DIV` 通用引脚，该引脚将 CPU 和 CPU/4 时钟按 N 进行划分，DDR 和以太网时钟则保持不变。N=2 时，时钟会在 BUFG_GTs 处进行划分。当 N 为 3 或 4 时，需要 12 和 16 的 CPU/4 分频器，这超出了 BUFG_GT 的 8 倍，因此这些构建方式会直接使用 300 MHz 输入端的 MMCM 提供的时钟（300 MHz / 8 × 34.375 / 4N），时钟通道仍然可以正常运行。加载具有相应时钟的软件。 `PERF_COUNTERS` 通用版本包含性能分析计数器（`--perf-counters`）。X3 版本默认包含向量单元（`VECTOR`，其 `VLEN` 为 256 位），而 `./fpga/build/build.py x3 --no-vector` 版本则不包含向量单元（参见 [FPGA 指南](../fpga/README.md#vector-unit)）。 VCU118 默认是关闭的，但提供了可选的 256 位向量版本（`./fpga/build/build.py vcu118 --vector`，参见 [VCU118 指南](vcu118/README.md)），并且在加载器和回归运行器中提供了相应的 `--vector` 选项。`vec_state_test` 版本适用于这两种板卡。加载器在可用时使用记录的 VCU118 向量宽度，并且需要显式的 `--vlen` 来匹配它。使用 `--vec-advertise` 或 `--no-vec-advertise` 来覆盖此测试的广告状态。

在 X3 上，Linux `reboot` 返回到 BRAM 启动层。当该层同时请求 BRAM 和 DDR 时，需要重新加载这两个模块。[Linux 指南](../linux/README.md#memory-map) 描述了复位时的行为。

<a id="jtag-based-software-loading"></a>

## 基于 JTAG 的软件加载

加载器通过两个 JTAG-to-AXI 主接口来写入镜像，一个用于低 BRAM（AXI4-Lite），另一个用于 DDR（`jtag_axi_ddr`，全 AXI4）。加载器通过调试内核单元名称或各接口报告的协议来区分它们，而绝不会通过写入内存来实现这种区分。如果所需的 master 未命中或未被识别，或者有两个看起来相似的 master，那么它会停止，不会进行任何写入操作。否则：

1. 它向 BRAM 窗口的最后一个字写入一个复位命令，这将使 CPU 进入复位状态，然后将复位条目存储在地址零处，使用 `jal x0, 0` 来表示。
2. 如果 `sw_ddr.txt` 不为空，即使只有一个字，它也能写入 DDR 镜像。
3. 它写入 BRAM 镜像（`sw.txt`），但首词除外。
4. 它输出 `FROST_LOAD_COMPLETE`，并等待两秒钟，以便主机可以开始其 UART 捕获。
5. 它重复执行保持命令，写入 BRAM 镜像的第一个字，并将释放键写入命令字中。

BRAM 窗口的大小为 512 KiB，而低端的 BRAM 则占据其下半部分。对上半部分进行写入，或者对 32 位 BRAM 主控制器能够寻址的任何更高地址进行写入，这些写入内容永远无法到达内存。无论写入的地址和字节位如何，这些写入操作都会使 CPU 进入复位状态。只有那个复位键，以所有四个字节的形式写入 `0x7FFFC`，在它的响应被接受并且接下来的两个 CPU/4 边沿完成且没有新的写入操作之后，才会结束复位过程。任何后续的写入操作都会使 CPU 保持复位状态，或者使其重新回到复位状态，直到该键再次被写入为止。复位没有超时时间，而板级复位并不会结束复位过程。如果在第二个 CPU/4 边沿之前达到释放逻辑，那么待处理的释放操作也会被清除，因此 CPU 会一直保持复位状态，直到发送新的释放键。如果复位信号与那个边缘信号同时到达，那么释放操作仍然可以完成，加载后的镜像会在开发板复位后开始显示。

在第一个命令执行后但在写入释放键之前，如果加载过程中出现停顿、失败或中断，那么 CPU 及其调试模块将处于复位状态，直到下一个加载操作发送释放键，或者重新配置 FPGA。在第一次写入之前就失败的加载操作会使正在运行的程序中断，而在释放操作完成后，如果会话关闭，则不会使 CPU 复位。配置启动时不进行这种复位，因此内置在 FPGA 中的镜像在没有加载器的情况下运行。

加载器与 FPGA 镜像必须就这一协议达成一致。如果没有命令字的 FPGA 镜像，在最后一次 BRAM 写入之后，CPU 会空闲 2^27 个 CPU/4 周期，这大约相当于在 X3 平台上以最大 CPU 时钟频率运行时约 1.67 秒。这种加载器也能与这样的镜像协同工作。其命令会落在最后一个 BRAM 字中，该字用于存储堆栈，如果加载过程中定时器超时，复位条目会保持 CPU 处于部分映像状态。定时器也可以在两秒的暂停期间超时，因此加载器会在替换该复位字之前再次执行保持命令。释放键会直接生效，因为如果在定时器到期之前程序就已经启动，那么释放键会重新启动程序。

在复位后，如果停顿时间超过计时器所设定的时间，那么这样的停顿会在镜像中的两个位置显现出来。在第一个暂停命令和“ parked”字之间，之前的程序会重新开始运行。在第一个字和释放键之间，新的程序会开始运行，然后该键会将其复位。加载失败也不会被保留在那里：当计时器到期时，CPU 会从地址零开始执行，该地址会保留已停放的跳转指令，除非在停放之前或写入第一个字之后加载失败。

如果加载器不发送释放键，那么包含该命令字的 FPGA 镜像会使 CPU 处于复位状态。

CPU 和 BRAM 加载器共享 BRAM。通过 JTAG 进行的第一次写入操作会使 CPU 进入复位状态，然后等待 CPU 时钟域将 BRAM 控制权转移给 CPU。已经存储在总线上的 CPU 存储内容可能会受到 DDR 写入操作的影响而延迟，因此切换时需要 CPU 处于复位状态，且不允许有 DDR 写入地址或数据的等待，连续 1,024 个 CPU 时钟周期都是如此。虽然 DDR 不接受任何数据，但加载操作仍然需要等待。每次镜像加载都需要一个新的切换过程。之后，一次只能写入一个数据块。

复位操作会清除 16 位的启动计时器，并将 BRAM 编程端口置于复位状态。同时，它还会阻止在没有时钟信号的情况下，编程端口进行未采样写入操作，因此，如果时钟信号中断，未采样写入操作在时钟信号恢复后也无法到达 BRAM。如果在停止之前，编程端口已经在 CPU/4 边缘采样到选通信号（例如，在 AXI 接受之前，提前采样到的选通信号被中断），那么数据复制已经完成，指令阶段的锁存写入仍然会在第一个返回的 CPU/4 边缘完成，同时镜像加载保持信号仍然处于有效状态。在加载过程中复位板后，再次启动加载操作。CPU 会等待启动计时器和镜像加载完成，同时 `frost` 会将复位同步到两个时钟域中。计时器会计算 CPU/4 个边沿，因此当时钟停止时，复位无法结束。[SoC](../hw/rtl/soc_top/README.md) 需要其时钟在复位过程中继续运行。

## RISC-V 通过 BSCAN 进行调试（OpenOCD）

Debug 共享了 FPGA 自身的 TAP。BSCANE2 的用户 3 携带 `dtmcs`，用户 4 携带 `dmi`，而 Vivado 调试中心保留 USER1。子系统设置 `DEBUG_JTAG_TAP=0`。六位 IR 使用 IDCODE `0x09`，DTMCS `0x22`，以及 DMI `0x23`，OpenOCD 的配置在 `fpga/debug/` 中。只有一个进程可以拥有该电缆，因此在启动 OpenOCD 之前，请停止 Vivado 的硬件服务器，反之亦然。

## 输入输出连接

| 信号       | 方向 | 引脚  | 说明                            |
|--------------|-----------|------|----------------------------------------|
| `i_sysclk_p` | 输入     | AK23 | 300 MHz 差分时钟（正端） |
| `i_sysclk_n` | 输入     | AL23 | 300 MHz 差分时钟（负极性） |
| `o_uart_tx`  | 输出    | AP24 | 用于调试控制台的 UART 传输        |
| `i_uart_rx`  | 输入     | AR24 | 用于调试控制台的 UART 接收   |
| `i_nic_refclk_p` / `i_nic_refclk_n` | 输入 | P9 / P8 | 161.1328125 MHz 以太网参考时钟（MGTREFCLK0，Quad 231） |
| `o_nic_txp` / `o_nic_txn` | 输出 | J7 / J6 | NIC 收发器 TX（GTY X0Y28，标记为 2 的 DSFP28 封装，通道 1） |
| `i_nic_rxp` / `i_nic_rxn` | 输入 | K4 / K3 | NIC 收发器接收端（地址：GTY X0Y28） |
| `o_cpu_clock_txp` / `o_cpu_clock_txn` | 输出 | H5 / H4 | CPU 时钟收发器 TX（GTY X0Y29），电气空闲状态 |
| `i_cpu_clock_rxp` / `i_cpu_clock_rxn` | 输入 | J2 / J1 | 时钟时钟收发器接收端（GTY X0Y29），未使用 |

UART 控制台使用 115200 波特率，8N1 数据位设置。

<a id="adding-support-for-new-boards"></a>

## 为新的板卡添加支持功能

以支持另一块 Xilinx FPGA 板为条件：

1. 创建一个以该主板命名的子目录。
2. 从 `x3_frost.sv` 封装层开始。
3. 调整时钟生成：为板的输入时钟设置 MMCM 参数，从 CLKOUT0 驱动 CPU 时钟，并使用适合该 FPGA 系列的全局时钟分频器来生成/4 时钟。
4. 实例化 `xilinx_frost_subsystem`。对于具有 DDR 的板卡，还需要实例化其 `ddr_subsys` 块设计，将缓存桥的 AXI 端口连接到该设计上，并将 `ENABLE_CACHED_TIER=1` 和 `USE_BEHAVIORAL_DDR=0` 传递给该设计。将 CPU 保持在复位状态，直到完成 DDR 校准（`mem_ok`），如果内存具有 ECC 功能，则直到该区域被写入为止。缓存层包含可配置的指令缓存（`L1I_CACHE_BYTES`，默认为 16 KiB）和可配置的 UltraRAM L2（`L2_CACHE_BYTES`，默认为 2 MiB），因此 FPGA 需要足够的 UltraRAM 来满足其选定的容量需求。仅包含 BRAM 的板卡则不需要缓存层，也无需 DDR 模块设计。
5. 编写一份约束文件，其中包含板的引脚分配信息，包括 DDR 引脚，除非是由 MIG `.prj` 或板级接口提供的引脚。
6. 将该子系统添加到板的 `.f` 文件列表中。
7. 将板的 FPGA 部分及其 `has_ddr` 和 `has_gty` 功能添加到 `fpga/build/build_step.tcl` 中的 `board_build_configs` 中。Tcl 脚本从板的名称中推导出其封装、文件列表、约束条件以及 IP 创建程序的名称。带有 DDR 的板还需要 `fpga/build/<board>_ddr_bd.tcl` 来用于其 `ddr_subsys` 模块设计。将这块板卡添加到 `fpga/build/build.py` 中的 DDR 容量检查中。它会读取 CPU 端口的 `S00_AXI` 范围，并将 `FROST_DDR_CAPACITY_LOG2_BYTES` 设置为综合结果。使用 1 到 128 GiB 的 2 的幂次范围。带有 NIC 收发器的板卡需要 `fpga/build/<board>_gty_ip.tcl` 来供其收发器核心使用。
8. 在 FPGA 工具中注册该板卡：
   - `fpga/build/build.py` 中的 `BOARD_CONFIG`：时钟、家族和综合指令。
   - `fpga/build/extract_timing_and_util_summary.py` 中的 `BOARD_INFO`。
   - 在 `fpga/load_software/load_software.py` 中设置 `BOARD_CONFIG` 中的 `clock_freq`、`coremark_iterations`、`has_ddr`、`l1i_cache_bytes` 和 `l2_cache_bytes`。
   - `BOARD_VENDOR_INFO` 在 `fpga/common/hw_target.py` 中，而 `DEFAULT_TARGETS`、`DEFAULT_SERIALS` 和 `DEFAULT_TIMEOUTS` 在 `fpga/common/hw_defaults.py` 中。
   - 在 `fpga/program_bitstream/program_bitstream.tcl` 中的 `supported_boards`，用于直接使用 Tcl。Python 编程人员、回归测试工具、浸泡测试工具以及扫描工具都从上述注册表中获取它们的板列表。
   - 对于 Linux 系统，需要在 `linux/buildroot-external/board/frost/frost_boot_image.py` 中的 `--board` 参数中寄存该板卡，并在那里选择其 ISA 架构和设备信息。加载器会从板卡的 `S00_AXI` 范围内获取默认的内存大小。
9. 校准主板的核心 Mark-PRO `hardware_iterations` 在 `sw/apps/software_registry.py` 的位置，如果设置过程耗时超过主板的默认超时时间，则设置 `hardware_timeout_minimums`。可选地，在 `BASELINE_SCORES` 和 `fpga/hw_regression.py` 中记录得分门限。
10. 将此主板添加到此 README 文件中。

在首次构建之前，请检查以下内容：

- MMCM VCO 时钟和分频器产生目标 CPU 时钟，
- 时间限制与输入时钟周期相匹配，
- I/O 标准与板的电源电压相匹配，
- DDR 控制器 IP 与主板上的焊接内存或 SODIMM 内存相匹配。

非Xilinx的 FPGA 需要不同的子系统，因为 `xilinx_frost_subsystem` 使用Xilinx的 IP，而 `BSCANE2` 则使用原始技术。

## 板级 AXI 和 MAC 插件端口

`frost` 暴露了三个编译时集成参数（默认值为零，这些参数由 `xilinx_frost_subsystem` 保留，用于 X3 和 VCU118），以及内核域的同步复位输出 `o_soc_rst`:

- `EXT_DMA_PORTS`（与 `EXT_DMA_ID_BITS` 一起）将连续的 256 位 AXI4 DMA 从端口附加到 `dma_interconnect`，每个端口通过 `axi_register_slice` 进行隔离。
- `EXTERNAL_MAC=1` 省略了内部的 `nic_mac_10g` 模块，并导出主 `nic_engine` 的内核时钟 64 位 AXI4-Stream TX/RX 和 MAC 侧带端口，以便电路板封装器可以连接不同的 MAC。
- `EXT_AXIL_WINDOW=1` 在 `0x4002_4000`-`0x4002_7FFF` 位置提供了一个 16 KiB 的 64 位 AXI4-Lite 主窗口，该窗口位于 `axil_register_slice` 之后，并且在缓存版本和仅使用 BRAM 的版本中均可用。

有关端口宽度、一致性地址窗口规则以及复位条件，请参见 [hw/rtl/lib/axi/README.md](../hw/rtl/lib/axi/README.md#integrating-board-level-blocks)。
