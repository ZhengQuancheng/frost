# FROST RTL

本目录包含 FROST 可综合的 SystemVerilog 源码，包括单 hart 的 RV64GCB 乱序 CPU、存储系统和外设。向量配置还支持 V 扩展。CPU 采用 Tomasulo 算法调度，每周期最多可译码、重命名和提交两条指令，支持 M、S、U 三种特权模式和 Sv39 虚拟内存。系统还包括 256 KiB 片上 BRAM、覆盖可配置 DDR 地址窗口的三级缓存、APLIC、RISC-V 调试模块和 10GBASE-R 网卡。

RTL 支持跨平台移植。定义 `FROST_XILINX_PRIMS` 后，少数模块会显式使用 Xilinx 原语。仅供仿真使用的 `FROST_RVFI_DII` 用于构建 [TestRIG](../../verif/testrig/README.md) 变体，该变体执行注入的指令流并报告每条退休指令。板级集成代码位于 `boards/` 和 `fpga/`，`frost.f` 按编译顺序列出所有源文件。

## 顶层结构

[CPU 与系统架构图](../../docs/diagrams/frost-architecture.svg) 展示了数据通路、地址转换、存储层次、MMIO 和调试接口。[缓存层次结构图](../../docs/diagrams/cache-hierarchy.svg) 展示了 CPU 的一致性缓存层次和组件测试平台使用的行缓存层次。

`frost.sv` 封装了 `platform_top`，负责复位同步、UART 跨时钟域传输和 MMIO FIFO。`platform_top` 通过一个 AXI4 主接口和可选的一致性代理入口，将可复用的 [cpu_top](cpu_top/README.md) 连接到 FROST 的 [soc_top](soc_top/README.md)。`cpu_top` 包含流水线、MMU、缓存和存储系统逻辑，由一个 hart（`frost_hart`）及其下层的共享 L2 和 AXI 主接口（`frost_cluster_memory`）组成。`soc_top` 负责低地址 BRAM、外设寄存器、定时器、APLIC、调试传输、网卡、DMA 和 DDR 连接。

`i_clk` 驱动 SoC 逻辑，`i_clk_div4` 驱动 UART 和编程逻辑。默认配置 `ASYNC_CPU_CLOCK=0` 下，CPU 也使用 `i_clk`。当 `ASYNC_CPU_CLOCK=1` 时，`i_cpu_clk` 驱动 CPU、一致性桥、IMSIC 译码器和调试模块。两个时钟域通过 `soc_top` 内的 AXI 异步 FIFO 和控制信号同步器连接。独立 CPU 只有一个时钟，跨时钟域处理由集成时的外层模块负责。

| 阶段 | 主要文件 | 角色 |
|-------|------------|------|
| IF | `cpu_and_mem/cpu/if_stage/` | 64 位取指窗口、分支预测、指令对齐 |
| PD | `cpu_and_mem/cpu/pd_stage/` | 压缩指令解码与早期分支重定向 |
| ID | `cpu_and_mem/cpu/id_stage/` | 每周期最多译码两条指令并准备分派 |

后端包含 32 项重排序缓冲区（ROB）、独立的整数和浮点重命名表、四个预留站、加载队列、存储队列及两条结果广播通道。整数预留站向两个 ALU 发射指令，分支指令只使用第一个 ALU。其余预留站各自每周期发射一个操作。前端和分支预测详见 [CPU 指南](cpu_and_mem/cpu/README.md)，调度、执行和提交详见 [Tomasulo 指南](cpu_and_mem/cpu/tomasulo/README.md)。

Sv39 地址转换使用 16 项 ITLB、16 项 DTLB 和 2,048 项二级 TLB。数据 MMU 中的 256 项 S1 缓存为 DTLB 提供 4 KiB 页的转换结果。二级 TLB 另有 32 项超级页辅助阵列。两个 MMU 共用一个只读页表遍历器，支持 4 KiB、2 MiB 和 1 GiB 页。访问位和脏位由软件管理（Svade），需要将其中任一位置位的访问会触发缺页异常。`satp.ASID` 宽 9 位，TLB 表项保存 ASID 和叶子页表项的全局位。因此，写入 `satp` 时如果只改变 ASID，原有表项会保留。`sfence.vma` 可按地址、按 ASID 或同时按两者刷新。若写入 `satp` 时在同一 ASID 下更换根页表，则刷新所有表项。

## 目录映射

| 路径 | 用途 |
|------|---------|
| `frost.sv`, `frost.f` | SoC 封装器与 RTL 源代码列表 |
| `platform_top.sv` | FROST CPU/系统芯片组成 |
| `cpu_top/` | 独立 CPU：一个 hart（`frost_hart.sv`）、共享的 L2 缓存以及外出的 AXI 主控制器（`frost_cluster_memory.sv`），以及它们的组合（`cpu_top.sv`） |
| `soc_top/` | FROST 内存、外围设备与调试功能的整合 |
| `cpu_and_mem/` | 共享流水线与平台组件实现 |
| `cpu_and_mem/imem_predecode.sv` | 具有可选取指元数据的低 BRAM 指令存储器 |
| `cpu_and_mem/low_bram_fetch_presenter.sv` | 固定延迟测试平台与单元测试平台取指器 |
| `cpu_and_mem/fetch_provider.sv` | 缓存和未缓存的取指缓冲区 |
| `cpu_and_mem/dma_test_engine.sv`, `dma_test_engine_axi.sv` | 连贯的 DMA 复制/填充引擎，以及其 AXI4 主控器 |
| `cpu_and_mem/hang_triage.sv` | 用于硬件挂起的 UART 诊断（`ENABLE_HANG_TRIAGE=1`，默认值为 0） |
| `cpu_and_mem/memory_error_unit.sv` | DDR ECC 与总线错误报告设备 |
| `cpu_and_mem/debug/` | JTAG 传输与 RISC-V 调试模块 |
| `cpu_and_mem/cpu/cpu_ooo/` | CPU 集成与流水线控制 |
| [cpu_and_mem/cpu/tomasulo/](cpu_and_mem/cpu/tomasulo/README.md) | 分派、重命名表、队列以及功能单元适配器 |
| `cpu_and_mem/cpu/{if_stage,pd_stage,id_stage}/` | 前端流水线阶段 |
| `cpu_and_mem/cpu/mmu/` | Sv39 传输层协议栈与硬件页表遍历器 |
| `cpu_and_mem/cpu/misaligned/` | 硬件未对齐访问引擎（`ma_engine.sv`、`ma_pkg.sv`） |
| `cpu_and_mem/cpu/csr/`, `cpu_and_mem/cpu/control/trap_unit.sv` | 特权状态、异常与中断 |
| `cpu_and_mem/cpu/wb_stage/generic_regfile.sv` | 整数和浮点寄存器堆 |
| `cpu_and_mem/cpu/ex_stage/` | ALU、乘法/除法单元、浮点运算单元以及分支执行 |
| `cpu_and_mem/cpu/vector/` | RV64V 向量单元（控制、合法性、寄存器堆、执行单元、虚拟机器码和虚拟机） |
| [lib/cache/](lib/cache/README.md) | 归属节点 `coherent_hart_cache.sv` 中的连贯 L1 缓存、`coherence_home.sv` 中共享的 L2 归属节点、DDR 桥接以及仿真 DDR 模型 |
| [lib/axi/](lib/axi/README.md) | AXI4 直接内存访问互连、一致性接入桥、寄存器切片以及 AXI4-Lite 寄存器桥 |
| `lib/` | RAM、FIFO 以及时钟域交叉的基元，`line_align.sv`，用于在寄存器顺序与一对缓存行之间移动访问操作 |
| [peripherals/imsic/](peripherals/imsic/README.md) | AIA IMSIC 在每个 CPU 中包含机器和主管中断文件，且 SoC 的 MSI 存储进行解码 |
| [peripherals/nic/](peripherals/nic/README.md) | 具有一致性 DMA 功能的以太网 NIC |
| [peripherals/aplic/](peripherals/aplic/README.md) | AIA APLIC 包含机器域和主管域，支持直接转发以及可选的 MSI 转发功能 |
| [net10g/](net10g/README.md) | 便携式 10GBASE-R MAC/PCS 设备 |
| `peripherals/` | UART 发送和接收模块 |

<a id="memory-map"></a>

## 内存映射

| 地区 | 地址 | 大小 | 内容 |
|--------|---------|------|----------|
| ROM | `0x0000_0000` | 95 KiB | 代码和只读数据（低 BRAM） |
| DEBUG | `0x0001_7C00` | 1 KiB | 调试模块执行片段（参见 [调试](#debug)），由所有使用低 BRAM 的链接脚本保留。hart 还可以在调试模式下写入程序缓冲区 |
| RAM | `0x0001_8000` | 160 KiB | 数据、BSS 区域和栈（低内存容量） |
| MMIO | `0x4000_0000` | 196 KiB | 设备寄存器（下表） |
| APLIC | `0x4400_0000` | 4 MiB | AIA 直接交付和 MSI 交付，M 和 S 领域各为 32 KiB |
| IMSIC | `0x4800_0000` | 2 MiB | 在 `0x4800_0000` 和 `0x4810_0000` 处分别有 4 KiB 的 M 和 S 页面，且 `0x1000` 处的 hart 步长为 |
| DDR | `0x8000_0000` | 配置 1–128 GiB（默认扇区为 1 GiB） | 缓存区域：`.ddr_text` 代码、大量数据以及堆内存，软件必须使用已填充的大小。 |
| 无缓存的 DDR 别名 | 设置了第 30 位的 DDR 地址（`0xC000_0000`，1 GiB 的 DDR）、设置了第 32 位的地址（`0x1_8000_0000`，2 GiB 的 DDR）或设置了第 c 位的地址（2^c 字节的 DDR 窗口，c >= 32：`[2^c + 2^31, 2^(c+1))`） | 别名 DDR | 不在 PMA 映射中。Svpbmt：取指器提供 NC 和 IO，这些地址以该别名表示，MMUs 生成这样的访问 MMIO（在 ROB 头部，没有 AMOs，也没有取指操作），而 SoC 将其转换为单传输拍的连贯 DMA 传输，传输的目标地址是真正的 DDR 地址。在那里进行的未地址转换的访问，或者任何具有自身 PPN 的 PBMT 的叶子节点，都属于访问故障。 |

当 DDR 的内存容量不足 1 GiB 时，或者当使用自定义的 PMA 映射时，无缓存别名会被禁用，此时基于 DDR 的 NC 或 IO 操作会引发访问故障。对于 2 GiB 的 DDR 内存（`c = 31`，即 VCU118），该内存的别名容量超过 4 GiB，因此物理地址为 33 位。当有一个名为 `[0x1_0000_0000, 0x1_8000_0000)` 或该别名的 NC 或 IO 节点时，会引发访问错误。对于 `c >= 32`，DDR 内存窗口的前 2 GiB（`[2^c, 2^c + 2^31)`）没有别名，而该位置的 NC 或 IO 节点同样会引发访问错误。

定义区域之外的地址，包括设备的其他象限 `[0x4000_0000, 0x8000_0000)` 以及配置的内存端或超出内存端的地址 `0x8000_0000 + 2^FROST_DDR_CAPACITY_LOG2_BYTES`，将不会被映射到内存中：在这些地址进行取指、加载、存储或 AMO 操作时会引发精确的访问错误（原因 1、5 或 7），并且这些地址永远不会被重新映射到内存中。当 DDR 地址超过 4 GiB 时，只要它们位于已配置的内存区域内，仍然有效。在默认的 1 GiB 容量下，`0xc000_0000` 及更高地址会出现故障（通过 NC 或 IO 页面访问 DDR 时，只能访问到 Svpbmt 别名）。在 128 KiB 代码区域 `[0, 0x2_0000)` 以上的低 BRAM 区域中，也会发生取指错误。在 Sv39 版本中，标量数据 MMU 会在进行物理访问权限检查之前，先检查转换和页面权限。在 Bare 版本和 Sv39 版本中，访问错误都优先于数据错位问题。即使物理地址无法映射，被拒绝的 Sv39 权限也会引发缺页异常。

ROM、DEBUG 和 RAM 区域根据统一链接器脚本（`sw/common/link.ld`）的划分，将 256 KiB 的低端 BRAM 区域进行了划分。低端 BRAM 中分别存储了指令和数据副本。数据存储覆盖了全部 256 KiB，指令存储仅覆盖前 128 KiB，即代码区域，该区域包含 ROM、DEBUG 以及 RAM 的前 32 KiB。JTAG 加载器会同时写入这两种存储内容（仅指令存储会覆盖前 128 KiB）。在调试模式之外，普通 CPU 的存储功能仅能访问数据存储。 VCU118 的 [启动控制器](soc_top/README.md) 对两个副本都有独立的编程路径。它通过状态寄存器来报告编程完成情况。在确认编程完成之后，使用 `FENCE I,R` 读取已编程的数据。请将自修改代码存储在 DDR 中。低带宽的 BRAM 数据和指令访问操作，与其他 CPU 请求一样，可以跨越相同的变量延迟 AXI 边界。FROST 支持普通读取缓存功能：32 字节的数据读取会填充 8 KiB 的直译指令缓存，而对齐的整字数据读取则会填充 L0 缓存。存储仍然采用窄写方式访问，而调试数据页会绕过读取缓存。独立的 CPU 默认采用严格的无缓存访问方式，指令获取时每次获取 8 个字节的数据。CPU 会从返回的数据中计算出预解码的元数据。该 SoC 每次执行一次本地访问操作，并独立于 AXI 背压来缓冲其完成结果，请参阅 [CPU 接口](cpu_top/README.md)。

取指和数据访问都到达缓存区域。默认层次结构包括 128 KiB 的 L1D 缓存、16 KiB 的 L1I 缓存以及共享的 2 MiB 的 L2 缓存。X3 选择 64 KiB 的 L1I 缓存。VCU118 选择 32 KiB 的 L1I 缓存和 4 MiB 的 L2 缓存。这三种缓存都是 4 路组相联缓存。 L1I 和 L2 采用树形伪 LRU 替换策略，而 L1D 则采用每条路径 1 位 NRU 以及 1/128 双模式插入机制。L1I 为只读存储。L1D 和 L2 会将脏数据写回存储，L1D 在更改扇区之前会先存储获取到的 M 数据。 L1 缓存行使用 32 字节的缓存行，L2 缓存行使用 64 字节的缓存行，每个缓存行包含两个 32 字节的缓存行。L2 缓存行通过单个 512 位长度的 AXI 传输来在 L1 缓存行和 DDR 之间传输整个缓存行。使用 `L2_LINE_BYTES=32` 时，L2 缓存行使用 L1 缓存行的缓存行大小，而 DDR 端口的宽度为 256 位。缓存访问的延迟是变化的，当发生未命中时，L1 缓存的访问仍会继续。L1D、页表查找器、L1I 以及 DMA 将它们的请求发送到 L2 的一致性归属节点，该节点会根据 32 字节的扇区对请求进行排序。DMA 和页表查找器会看到脏的 L1D 数据，而无需软件缓存维护。从 DDR 取指后的代码会经过一个 64 缓存行的直接映射存储，该存储前面有两个填充引擎，位于 L1I 之前。参见 [缓存指南](lib/cache/README.md)。

`fence.i` 通过 L1D 存储进行存储的清除，等待指令的复制写入操作，使 L1I 失效，并在重新取指之前清空取指缓冲区。主探测会探测 L1D 以获取指令的补充信息以及 PTE 的读取结果，因此脏数据仍可以保留在 L1D 中。复位操作会使缓存失效。

使用 `ENABLE_CACHED_TIER=0` 时，取指仅使用少量的 BRAM 资源。加载队列会拒绝存在加载错误的 DDR 加载和 LR（原因 5），以及存在存储/AMO 访问错误的 AMO（原因 7）。向量 DDR 在 DECERR 的未缓存端口上发生加载和存储错误。纯标量 DDR 存储系统在写入数据之前可以保持完整状态。 NIC 和 DMA 测试引擎窗口显示的值为零。在缓存层启用的情况下，`USE_BEHAVIORAL_DDR=0` 将 DDR 桥接器连接到板的 `o_ddr_axi_*` 端口。

MMIO 寄存器：

| 地址 | 名称 | 说明 |
|---------|------|-------------|
| `0x4000_0000` | UART_TX | UART 发送写入 |
| `0x4000_0004` | UART_RX_DATA | 在数据可用时读取一个字节 |
| `0x4000_0008` | FIFO0 | 32 位 FIFO。存储一个字（或双字存储的低字）会加载一个字。加载操作会弹出一个字，当存储空间为空时则返回零。 |
| `0x4000_000C` | FIFO1 | 32 位 FIFO。存储一个字时，存储单元会推送一个字。加载一个字时，如果存储单元为空，则会返回零。 |
| `0x4000_0010` | MTIME_LO | 机器计时器低字位 |
| `0x4000_0014` | MTIME_HI | 机器计时器高位字 |
| `0x4000_0018` | MTIMECMP_LO | 定时器比较低字 |
| `0x4000_001C` | MTIMECMP_HI | 定时器比较高字位 |
| `0x4000_0020` | MSIP | 机器软件中断待处理 |
| `0x4000_0024` | UART_RX_STATUS | 第 0 位为可用数据 |
| `0x4000_0028` | UART_TX_STATUS | 位 0 表示传输准备就绪：传输 FIFO 中至少还能容纳 64 字节的数据。 |
| `0x4000_1000`–`101C` | ns16550a  UART 接口 | 16550 寄存器堆（字步长）对 Linux 8250 驱动程序的 UART_TX/RX 进行了别名处理 |
| `0x4001_0000` | CLINT MSIP | SiFive CLINT，MSIP 的别名 |
| `0x4001_4000`/`4004` | CLINT MTIMECMP_LO/HI | SiFive CLINT，MTIMECMP 的别名 |
| `0x4001_BFF8`/`BFFC` | CLINT MTIME_LO/HI | SiFive CLINT，MTIME 的别名 |
| `0x4002_0000`–`0057` | [直接内存访问测试引擎](#dma-test-engine) | Legacy CTRL/ACK/SRC/DST/LEN/MODE/PATTERN/STATUS_ADDR/STATUS_VALUE/LINES，加上版本号 ABI_CTRL 以及 SRC64/DST64/STATUS_ADDR64（`dma_test_engine.sv`, `sw/lib/include/dma_engine.h`） |
| `0x4002_1000`–`1038` | 内存错误单元 | CAPS/状态/IRQ_EN/CE_COUNT/UE_COUNT/AXI_RD_ERRS/AXI_WR_ERRS/CE_ADDR/UE_ADDR/AXI_ERR/ECC_POLLS (`memory_error_unit.sv`, `sw/lib/include/memory_error.h`) |
| `0x4002_2000`–`2FFF` | 1G NIC | 带有同步 DMA 功能和共享 APLIC 源 2 的辅助 SGMII 端口（VCU118，`ENABLE_1G_ETH=1`） |
| `0x4002_3000`–`3017` | 启动 SPI 控制器 | 闪存控制、启动状态、字节和字传输，以及指令 SRAM 地址和数据（VCU118，`ENABLE_1G_ETH=1`） |
| `0x4002_4000`–`7FFF` | 外部 AXI4-Lite 窗口 | 可选的 16 KiB 板载外围设备窗口（`EXT_AXIL_WINDOW=1`），位于 `axil_register_slice`（[AXI 集成指南](lib/axi/README.md#integrating-board-level-blocks)）之后 |
| `0x4002_F000` | SYSRESET | 在存储地址存储数据，同时设置低字节脉冲且低 16 位 `0x7777` 复位，此时核心域的行为与 `ndmreset` 相同，包括双字存储，高数据位被忽略，读取操作返回零。CPU 在启动地址重新开始执行。BRAM 和 DDR 存储仍然有效，但脏的缓存行会被丢弃。 OpenSBI 通过 `syscon-reboot` 来使用它（参见 [复位约定](soc_top/README.md)）。 |
| `0x4003_0000`–`0FFF` | NIC | 4 KiB 窗口：控制与状态信息、站点地址、呼叫处理、链路与物理层信息，以及 64 位计数器（`peripherals/nic/nic_pkg.sv`、`sw/lib/include/nic.h`） |

推送一个 32 位字需要设置目标字的四个字节 strobes。字节和半字存储不会进行推送操作。FIFO0 处的双字存储只会将低字推送到 FIFO0 中。每个 FIFO 可以存储 512 个字，并且不会向软件报告任何满状态标志。向 FIFO 中推送数据时会覆盖最旧的数据，并使计数递增至超过容量限制。进一步的推送可能会使计数归零。软件在每个 FIFO 中最多只能排队 512 个数据项。


[VCU118 设备树](../../boards/vcu118/dts/frost_vcu118.dts) 同时描述了 `ethernet@40022000` 和 `spi@40023000`。启动 ROM、FSBL 和 U-Boot 都使用 SPI 控制器。[Linux DTB 生成器](../../linux/buildroot-external/board/frost/frost_boot_image.py) 包含了 VCU118 上的 1G 网卡，并且省略了 `spi@40023000`，因为 Linux 镜像中没有适用于 `frost,boot-spi` 的驱动程序。

UART 控制台以 115200 波特率、8N1 格式运行。对于 Linux 系统，同一个 UART 在 `0x4000_1000` 处表现为 ns16550a（字距：设备树 `reg-shift=2`、`reg-io-width=4`，`earlycon=uart8250,mmio32`），而定时器则表现为 `0x4001_0000` 处的 SiFive CLINT（`mtimecmp` 在 `+0x4000` 处，`mtime` 在 `+0xBFF8` 处）。这两者都是原生寄存器的别名，因此内核的标准 8250 和 CLINT 驱动可以在没有特定于板的驱动程序的情况下正常工作。16550 的 LSR.THRE 及其 THRE 中断遵循 UART_TX_STATUS 的优先级，因此 8250 驱动程序每 THRE 的 16 字节突发数据总是能够被正确处理。当传输队列和移位器都为空时，LSR.TEMT 读取 1。

当读取时该字节可用时，本地的 `UART_RX_DATA` 寄存器以及 ns16550 的 RBR（在 DLAB 被清除的情况下）才会消耗一个字节。可以使用 `UART_RX_STATUS[0]` 或 `LSR.DR` 来检测是否有字节可用。从空读取中得到的数据是不确定的，而读取操作会保留任何后来到达的数据。如果一帧数据在接收器仍在等待入队时完成，且 RX FIFO 没有空间，接收器会保留未处理的字节，并丢弃刚刚完成的数据帧。

将 RX 信号保持为低电平超过十次，表明需要暂停。接收器会将一个零字节放入队列中，并等待标记信号（高电平）以及新的开始位（低电平）后再继续接收。仅低电平的停止位就足以丢弃该帧。即使软件清除了 RX FIFO，同样的低电平也无法启动另一个帧。

当断点字节到达队列的头部时，位于 `0x4000_1014` 位置的 LSR 会同时报告 FE（第 3 位）和 BI（第 4 位），以及 DR（第 0 位）。读取 LSR 可以清除该字节的 FE 和 BI 位。读取 RBR 或 `UART_RX_DATA` 则可以移除该字节及其标志。当 IER 位 2 被启用时，线路状态中断（IIR 代码 6）会优先于接收数据（代码 4）和 THRE（代码 2）。当 IER 位 0 被启用时，接收数据会持续触发中断，直到队列为空为止，包括在 LSR 读取之后也是如此。

在 `0x4000_1008` 处，一次写入操作会访问 FCR，而一次读取操作会访问 IIR。当启用时，FCR 的位 0 会复位为 0，并且 IIR 的 7:6 位也会被设置。对位 0 进行写入操作会清除两个队列。当位 0 被设置时，将 FCR 的位 1 写入 1 会清除 RX，将位 2 写入 1 会清除 TX。这些清除位是一次性的命令。它们会丢弃队列中的字节，包括那些在 FIFO 输出处等待的字节，同时串行移位器中的一帧数据仍会继续处理。物理缓冲区在两种模式下都服务于 MMIO 接口。该别名实现了 FIFO 报告功能，并采用固定的 RX 中断阈值（1 字节）和现有的 TX 状态阈值来进行清除操作。接收触发选择和 DMA 模式被忽略。线路格式和波特率保持为 115200、8N1 不变。

[APLIC](peripherals/aplic/README.md) 实现了 AIA 1.0 的直接传输和 MSI 传输方式。其机器域和主管域分别位于 `0x4400_0000` 和 `0x4400_8000`，负责驱动 CPU 的 IMSIC 直接输入。每个文件都会复位到 APLIC 传输状态，其经寄存的线路提供 `mip.MEIP`，或者外部贡献提供 `mip.SEIP`，这两个值会与 SEIP 位进行或运算，SEIP 位可以由 M 模式软件设置。每个域占用 32 KiB 的空间，并且每个 hart 0 都有一个 IDC。 ns16550 UART 为源 1，DMA 测试引擎为 3，QSFP 网卡为 4，内存错误单元为 5。源 2 通过或运算将外部引脚与可选的 1G 网卡中断结合在一起。OpenSBI 将所有五个源点委托给监督域处理。生成的 Linux 设备树中包含了所有已启用的设备的高级别中断信息。对于没有配置 MSI 的程序，两个 APLIC 域都重新设置为直接传输方式。生成的固件文件结构将 APLIC 域与相应的 IMSIC 节点连接在一起。

`claimi` 读取操作返回身份信息，其第 25 至 16 位表示身份，第 7 至 0 位表示优先级。该操作会清除与边缘状态相关的待处理位，对于与电平状态相关的读取操作，该操作会一直保持待处理状态，直到设备改变其电平状态。该操作不提供完成标志。SoC 仅在 32 位读取操作时执行相关操作（参见 [数据层总线协议](#data-tier-bus-contract)）。

内存错误单元会统计 DDR 控制器修正的和无法修正的 ECC 错误，以及 DDR 返回给缓存层次结构的 AXI 桥的错误响应。它保存了每种类型的最新 ECC 报告的物理地址，以及最新错误响应的响应代码和 AXI ID，并且会触发 `IRQ_EN` 类型的中断。当桥接器接收到 DDR 错误响应时，该单元会记录一个 AXI 错误。一次失败的填充操作会导致缓存中的缓存行失效，同时一次等待的加载操作会引发精确的加载访问故障（原因 5）。一次失败的脏写回操作会使 hart 停止工作。在 X3 上，`boards/x3/x3_ecc_reader.sv` 负责报告 DDR4 控制器的 ECC 状态，通常需要在两次查询之间等待 262,144 个 CPU 时钟周期。复位操作会保留原有的报告数据，保持 CE 基线状态，并重新启动粘性 UE 报告功能。 polling 操作会立即恢复。如果终端总线出现错误，系统会传递所有采样到的字段数据，而不会增加 `ECC_POLLS` 的值。在没有 ECC 读取器的情况下，`CAPS` 位 0 的值为零，只有 AXI 错误响应会被计数。

如果这些地址发生变化，则需要更新 `soc_top/soc_top.sv`、`riscv_pkg.sv` 中的设备窗口页面（`MmioFirstPage` 到 `ImsicLastPage`）、链接器脚本中的 MMIO `PROVIDE` 符号（`sw/` 下的 `sw/common/link.ld`、`sw/common/link_ddr.ld` 以及几个应用程序特定的脚本）、`sw/lib/include/mmio.h`、`verif/config.py` 中的验证常量，以及由 `linux/buildroot-external/board/frost/frost_boot_image.py` 生成的 Linux 设备树。如果设备窗口的页面与 `soc_top/soc_top.sv` 中的窗口不一致，或者破坏了 PMA 页面解码所假设的布局（参见 `soc_top/soc_top.sv` 中的检查），则仿真会在时间零时停止。调试切片的位置是 `riscv_pkg::DebugSliceBase`，所有使用低 BRAM 空间的 FROST 链接脚本都会将其作为 `DEBUG` 区域进行分配。

<a id="dma-test-engine"></a>

### 直接内存访问测试引擎

`CTRL` 位的第 3 位表示引擎在 APLIC 源 3 上的 IRQ 级别。当 `START` 被置位时，会清除 `DONE` 和 `ERROR`，并保留当前的 IRQ 级别。当传输完成后，包括在发生中止或一致性响应错误之后，引擎会将级别设置为 `MODE` 位的第 2 位，该位会被锁存为 `START`。如果 IRQ 已经被激活，那么该位将会保持高状态，而当该位被清除时，IRQ 的状态也会随之改变。被拒绝的闲置 `START` 会清除 `DONE` 的状态，设置 `ERROR` 的值，同时保留 IRQ 级别不变。为了处理每一个中断事件，需要先读取当前状态，并在空闲状态下将数值设置为 `ACK`，然后再发出下一个 `START` 信号。该确认操作清除了 `DONE`、`ERROR` 以及 IRQ 级别。

复制模式要求 `SRC` 和 `DST` 在 32 字节的行内具有相同的偏移量。引擎按地址递增的顺序遍历这两个范围，在读取下一行源数据之前完成对每一目标数据的写入。重叠的范围也是被允许的。如果 `SRC < DST < SRC + LEN`，则先前的写入操作可能会覆盖后续源读取操作之前的字节。在没有并发写入的情况下，将两行完整的数据复制到比原位置高一个行的目标位置时，第一行数据会被写入两次。

<a id="data-tier-bus-contract"></a>

### 数据层总线协议

通道与队列、请求路由器以及 CPU 适配器之间的内部数据侧接口，都包含一个 64 位双字容器（`riscv_pkg::MemDataBits`），该容器具有 8 通道的字节选通信号（`MemStrbBits`）。传输拍由配置的物理地址位中第 2 位以上的位决定，第*i*个通道具有与字节偏移量*i*相同的传输拍地址。生产者通过 `addr[2:0]` 定位数据，消费者通过 `addr[2:0]` 提取数据：

- 标量存储在 SQ 输出端，其数据会按照传输拍（`{8{byte}}`、`{4{half}}`、`{2{word}}` 或整个字）的方式分布在各个通道上。选通信号则通过 `riscv_pkg::mem_strobe_for` 来选择通道：`BYTE = 8'h01 << addr[2:0]`、`HALF = 8'h03 << {addr[2:1], 1'b0}`、`WORD = addr[2] ? 8'hF0 : 8'h0F`、`DOUBLE = 8'hFF`。
- 一种简单的缓存写入缓冲区排空方式，使用对齐的整字地址和大小。它携带合并后的数据和字节启用标志，这些标志可以选择非连续的通道。只有启用的通道才会携带有效的字节数据。
- 缓存传输拍和可选的普通传输拍-缓存填充可以返回整个通道。严格的无缓存传输拍以及设备 AXI 传输拍仅保证返回请求的字节通道，且永远不会填充 L0。`load_unit` 根据 `addr[2]` 选择字，然后是半字或字节，接着进行符号扩展或零扩展。LD 和 FLD 则接收整个通道的数据。
- MMIO 寄存器位于与其地址匹配的通道中（偏移量+4 处的 32 位寄存器占用通道[63:32]），因此提取操作没有特殊的 MMIO 处理需求。
- 一个双字传输拍的访问永远不会跨越多个传输拍，因此不存在跨传输拍的逻辑，大小区分的错位检查涵盖了 8 字节的类别（`|addr[2:0]`）。
- 加载队列的 L0 缓存和存储到加载的转发操作以字节为单位进行。数据 BRAM 的 `$readmemh` 映像是与字节对配对的 `sw64.mem`（`sw/common/make_dword_mem.py`），`sw.mem`、`sw.txt` 以及两个 DDR 映像则保持以 32 位字节为单位。
- 加载的内容会被标记。加载队列会在每个已缓存的传输拍上分配一个 `riscv_pkg::CachedLoadSlots` 槽位，响应结果会显示在传输拍旁边，因此多个加载内容可以同时处于传输过程中，并且可以以任意顺序完成。该连贯的 L1D 会将其加载中的每个元素分别存储在各自的读取槽中，并同时向归属节点发送多达七次加载未命中事件，每次事件对应 32 字节的扇区。未缓存的普通读取和设备读取在 AXI R 被消耗之前共享同一个响应所有者。路由器会将其传输拍与缓存的传输拍进行仲裁，之后进行的未缓存读取不会覆盖原有的数据。输出的 256/512 位 AXI 端口保留了原始的窄设备尺寸、地址和脉冲信号，可选的普通读取缓存仅能扩展符合条件的读取操作。详见 [CPU 接口](cpu_top/README.md) 部分。

MMIO 总线遵循相同的规则。本地计时器窗口和 CLINT 别名都会使用写脉冲逐字节更新 `mtime` 和 `mtimecmp` 字节。对 `mtime` 的任何字节进行写操作，就相当于完成了该周期的计数。对任一加载对进行对齐的 64 位加载会原子性地返回整个寄存器的值，而对齐的 64 位存储则会在某一边缘处更新该值。MTIP 会将完整的 64 位值与 `mtime >= mtimecmp` 进行比较的结果进行记录，包括对任一寄存器的部分写入之后的结果。当字节 0 被触发时，MSIP 存储会更新位 0。UART 写入操作使用被寻址寄存器的低字节。FIFO 推送需要被寻址字的四个字节。更宽的 UART 或 FIFO 存储仅影响被寻址的寄存器。每个空的 FIFO 对其 32 位读取通道没有任何贡献，空的读取操作也不会返回任何数据。非空的 FIFO 会返回其首字，只有被寻址的 FIFO 才会被读取。响应在读取操作之前被捕获，并且在背压情况下仍然保持稳定。APLIC 仅接受 32 位访问。字节、半字和双字的写入操作会被忽略，对这些大小的读取操作会返回零，且不会产生任何副作用。DMA 测试引擎、内存错误单元以及 NIC 窗口都提供了 32 位寄存器。窄写操作会选择字内特定的字节。内存错误状态以及 IRQ_EN 仅使用其相应字的低字节。DMA ACK 是一个仅接受地址命令，可以接受任何已同步的写入操作。64 位的加载操作会返回一个对齐的寄存器对，而 64 位的存储操作只写入上面的寄存器。 NIC 的 RX_BASE64/TX_BASE64 寄存器以及 DMA 引擎的 SRC64/DST64/STATUS_ADDR64 存储区可以接受完全对齐的 64 位存储数据，对这些寄存器的部分写入不会产生任何效果。NIC 和 DMA 的寄存器窗口使用 64 位 AXI4-Lite 接口。每个块的寄存器桥分别独立地存储 AW 和 W，执行一次寄存器访问，并保留其已确认的响应，直到被接受。其他窗口使用本地 MMIO 序列。设备仅在 MMIO、APLIC 和 IMSIC 窗口内进行加载和存储操作。设备象限中其他位置的加载或存储操作会引发访问故障（原因 5 或 7）。象限中的 AMO、LR 或 SC 分别会引发原因 7、5 或 7 的故障。这些故障在发出设备读取或写入操作之前就到达了 ROB。[内存映射](#memory-map) 表示故障的优先级。

IMSIC 页面仅接受对齐的 32 位存储，对于小端序的标识数据，存储偏移量为 0，对于大端序的数据，存储偏移量为 4。其他存储大小和偏移量均被忽略。在 2 MiB 的窗口内进行的所有加载操作都会返回零，且不会产生任何副作用。SoC 会在 CPU 时钟域中寄存解码后的 MSI。通过可选的异步边界，FIFO 会将 MSI 存储内容传递给该解码器。

MMIO 具有严格的顺序性：来自一个 hart 的访问以程序顺序完成，无需使用 屏障指令。未缓存的存储仅在 B 之后退休，读取操作则等待 R。出现错误时会引发精确的访问故障。缓存读取失败不会导致缓存被填充，而缓存存储上的延迟错误会以顽固的致命指示方式使 CPU 停止运行。对物理设备的标量读取以及 Svpbmt IO 页面的读取会等待已提交的存储数据被清除后才能继续。从接受指令退休之前到指令退休期间，中断和调试屏蔽始终处于激活状态，因此 UART RX 的弹出或 APLIC 的声明只会发生一次。NC 内存加载仍然可以重放。通过 NC 或 IO 页面进行每次数据访问时，内核都会保留设备属性、自身的字节地址和大小，这些数据存储在低级别的 BRAM 中，但实际上存储的是 DDR 内存。详见 [加载队列指南](cpu_and_mem/cpu/tomasulo/load_queue/README.md) 部分。

<a id="debug"></a>

## 调试

`cpu_and_mem/debug/` 中的调试模块实现了 RISC-V Debug Spec 0.13.2 标准：调试器可以暂停、检查、修补、单步执行，并通过 JTAG 恢复 hart 的运行。在仿真和便携式综合目标中，传输方式采用通用的 TAP 方式，其中 `frost` 的 `i_jtag_*` 引脚（`DEBUG_JTAG_TAP=1`）上有一个五位数的 IR。其默认 IDCODE 为 `0x1F057093`，其中 Xilinx JEP106 制造商字段为 `0x49`（银行 0）。对于其他目标，将 `jtag_tap.IDCODE` 设置为实现该制造商部件 ID。在 Xilinx FPGA 上，传输通过 FPGA 自身的 TAP 使用两个 BSCANE2 USER 链路进行。有关详细信息，请参阅 `fpga/debug/` 中的 OpenOCD 配置。

对于不存在的 DMI 寄存器，活动模块会返回零值，并忽略对这些寄存器的写操作。目前只实现了访问寄存器相关的命令（类型为零）。

Halt 和单步执行请求使用陷入机制，该机制会消耗存储资源，但能保护原子操作和设备读取操作。调试模式会保存 `dpc` 和 `dcsr`，屏蔽中断，并从预留的低-BRAM 调试区域执行模块的命令。一个 `dmcontrol` 写操作，用于设置 `haltreq` 和 `resumereq` 的请求，需要暂停操作。在复位释放过程中请求的暂停操作会将引导地址保存在 `dpc` 中。

只有 hart 0 是可选择的。`hartsel` 和 `hasel` 的读取值均为零。`hartinfo` 的读取值为 `0x002017b4`，用于两个临时寄存器以及一个位于 `0x7b4` 的 64 位 CSR，该寄存器用于映射数据对。当 `abstractcs.busy` 被设置时，调试器在写入 `dmcontrol` 时必须使 `haltreq`、`resumereq` 和 `ackhavereset` 保持清零状态。这些写入操作仍然可以分别改变暂停请求、清除恢复确认或清除复位指示。

该模块支持 64 位通用寄存器传输、将 32 位通用寄存器数据写入 `data0` 以保留 `data1` 的值，并具备八字长程序缓冲器。32 位通用寄存器写入操作会返回不支持的命令错误。仅支持写入的 `command` 寄存器的值为零。该模块会保留最后一个命令以供自动执行。在 `abstractauto` 中，第 1 位到第 0 位用于选择两个数据字，第 23 位到第 16 位用于选择八个程序字。通过 DMI 读取或写入选定的字后，该命令会在下一次访问时重复执行。程序写入在命令执行之前就对 hart 可见。存储操作不会触发自动执行。该缓冲区支持将 AUIPC 地址和控制传输代码存储在缓冲区内部和外部。

访问寄存器要求第 23 位为 0。当没有命令正在执行且 `cmderr` 为清位状态时，如果检测到不支持的命令或选项，则 `cmderr` 会置位。而受支持的命令则需要处于停止状态、停放状态以及空闲状态才能执行。

当命令运行时，会向 `abstractcs`、`abstractauto` 或 `command` 写入数据，或者将数据或程序缓冲区字设置为 `cmderr` 为 1。这些写入操作没有其他效果。命令执行完成后，即使是在最后一个繁忙周期，繁忙错误也会优先于命令的执行结果。先 poll `abstractcs.busy` 直到清除状态，然后再通过写入 1 来清除错误位。调试器的内存访问会贯穿整个程序缓冲区。没有系统总线的访问。

激活后，调试模块会保持第一个 `haltreq`，直到切片写入器使停车循环（`jal x0, 0` 位于 `0x17c00`）对取指可见。后续的命令和程序缓冲区写入操作则不会改变该状态。每个命令或恢复操作在呈现已经寄存的目标之前，都会等待一个干净的切片。确认、模块复位、`ndmreset`、内核复位或致命停止会在该时钟边沿清除 GO 状态。

当模块看到 hart 处于调试模式之外时， resumes 就完成了，通常是在 resumes 字后的 `dret` 之后。禁用该模块并不会停止在调试模式下运行的程序，而在重新激活该模块后，程序在运行时该模块会接受 `resumereq`。程序自身的 `dret` 会在 GO 被提出之前或之后完成待处理的恢复操作。这会设置 `resumeack`，除非在同一边缘上出现了新的没有 `haltreq` 的 `resumereq`。正在运行的 hart 会忽略这个新的请求，模块也会清除两个确认位。没有任何 GO 会一直处于待处理状态，直到后续的操作。在 Debug Mode 之外，第一个时钟周期中，`dret` 可以读取 1，此时 hart 不占用任何资源，而下一个时钟周期则会将其移除。

系统复位（板级复位，在 X3 模式下，复位操作会在时钟锁定和 DDR 准备就绪之后进行，此外还有镜像加载复位）也会使调试模块复位，因此 `dmactive` 这个待处理的停止请求以及程序缓冲区在复位后不会继续存在。 Debug Spec 0.13.2（第 3.2 节）仅在上电时以及当 `dmactive` 为 0 时才会复位模块。FROST 将这些复位视为上电行为。在写入时清除 `dmactive` 可以复位模块，而其他的 `dmcontrol` 位则被忽略。不活跃的 `dmstatus` 仍然会显示版本 2，而经过认证且为隐式的 `ebreak` 则不会被影响。 `ndmreset` 和 SYSRESET 仅会复位内核。

传输报告了 `dtmcs` 版本 1，七个地址位，以及三个空闲提示。在开机复位后的第一次 DMI 捕获中，地址、数据和状态均读取为 0。在后续的一次 NOP 操作后的捕获中，没有指定有效载荷。

在系统复位期间到达的 DMI 请求会等待释放。写入 `dtmcs.dmireset` 可以清除粘性状态，并保留该请求。写入 `dtmcs.dmihardreset` 则立即放弃该请求，以便可以开始新的扫描，而无需等待旧的回复。这次硬复位后的第一次捕获会返回零地址、数据和状态，这与 Debug 1.0 中 `dtmhardreset` 的规格要求一致。传输模块会保留旧的数据，直到内核确认取消操作完成，之后可以在该握手过程中缓冲一个新的数据。取消操作会丢弃与硬复位同时进行的回复。已经生效的写入操作仍然有效。

`ndmreset` 和 SYSRESET 仅复位内核。除非忙错误优先，内核复位会取消正在等待 GO 被接受的抽象命令并将 `cmderr` 设为 4。它也会取消待处理的恢复操作，包括等待 `dret` 的阶段，但不会设置 `resumeack`。之前已完成的简历的确认信息在复位后仍然有效，直到下一个 `resumereq` 时刻。

对于 `ndmreset`，模块在写入数据后从时钟开始执行此操作，并报告 hart 不可用，而无需等待内核进入复位状态。当 CPU 和 SoC 的时钟独立时，内核会在稍后的几个时钟周期后进入复位状态。当 `ndmreset` 被写入时，原本应该发生的 GO 操作仍然可以读取到 1，因为该时钟周期已经过去了。下一个边缘被撤回，对该边缘的取操作也被取消了。

对于 `dmcontrol`，需要编写一个能够保持模块激活的时钟，而 `resumereq` 在没有 `haltreq` 的情况下会清除 `resumeack`，即使之前的恢复操作在该时钟上已经完成。这一点在存在或不存在 `ndmreset` 的情况下都是成立的。否则，完成操作会设置 `resumeack`。结合 `ndmreset` 的请求永远不会触发 GO 或保持待处理状态，无论使用共享时钟还是独立时钟。复位后，hart 会运行，或者如果设置了 `haltreq`，则会停止运行。Debug Spec 0.13.2 中的第 3.2 节和第 3.4 节指出，停止请求决定了复位后的状态。无法连接的 hart 不会对简历作出任何回应（第 3.5 节）。

hart 出现致命的内存错误导致调试模块报告其无法使用：`dmstatus`、`allunavail` 和 `anyunavail` 的值为 1，而 `allrunning`、`anyrunning`、`allhalted` 和 `anyhalted` 的值为 0，而且这种情况发生在 hart 已经处于调试模式时。`haltsum0` 的值为 0。在停止后，无论哪种配置，hart 都拒绝接受 halt 和 step 请求。当 hart 不可用时编写的抽象命令会设置 `cmderr` 为 4，而不会启动。当停止发生时，正在执行的命令会清除 `abstractcs.busy` 并报告 4，除非出现繁忙错误。当仅使用 `resumereq` 进行写入时，如果同时使用 `haltreq`，则会清除恢复确认信号，并且不会开始恢复操作。当停止信号到达时，正在进行的恢复操作将以确认信号仍为 0 的状态结束。`haltreq` 保持调试器写入时的状态，因此，在复位清除停止信号后，设置 `haltreq` 可以暂停 hart 的操作。系统复位、`ndmreset`、SYSRESET 以及 DDR 或 fabrics 复位可以清除停止状态。清除 `dmactive` 则会使 hart 处于停止状态。在发生致命停止后检查 hart 是不被支持的（请参阅路线图）。

一旦 hart 接受了 GO 命令，模块就会等待其再次停止运行。因此，通过程序缓冲区写入 SYSRESET 键可能会使该命令在内核复位期间保持忙碌状态。需要停止重新启动的 hart 以完成该操作。

[`debug_slice_writer`](cpu_and_mem/debug/README.md) 通过 BRAM 编程端口对模块的字进行编程。它还将调试模式下的存储内容复制到 BRAM 的代码区域，以便软件断点和调试器对 BRAM 代码的写入可以被取指。 FIFO 头部的时钟可以在加载器访问之间的独立接口中进行读写操作。它会在读取后一个时钟周期内捕获数据，并在捕获后在第一个空闲边缘上进行写入操作。将存储到程序缓冲区中，也会更新 `progbuf0` 到 `progbuf7` 中对应的字节，用于 DMI 读取回读。在两种时钟配置下，`soc_top` 会捕获写地址所在的调试模式，并在内核复位时保留该状态。本地存储的响应需要等待镜像和模块副本的响应。这使得较晚的存储远离作者的 BRAM 读取，并在 FENCE 之前对镜像进行回填。对于位于 DDR 中的代码，OpenOCD 会执行 `fence.i`，并通过归属节点探测来回填数据。在调试模式下，调试 CSRs 和 `dret` 是合法的。

对于 OpenOCD、GDB 和 VS Code 的使用，请参阅 [FPGA 指南](../../fpga/README.md#vs-code-debugging) 文档。

<a id="build-and-simulation"></a>

## 构建与仿真

在 `frost` 处对硬件 DDR 进行复位时，能够异步地屏蔽 AWVALID、WVALID、ARVALID、BREADY 和 RREADY 信号，即使时钟被暂停也是如此。在公共时钟模式下，一个四阶段的释放链会驱动原始屏蔽触发器。两个仅包含时钟信号的样本以及一个分布寄存器会驱动平台传输复位。在边缘 1 处开始实时运行，先检测到脉冲，然后在边缘 3 之后，分配寄存器被置位（对于延迟样本为 4）。传输样本在边缘 4 处被复位（对于延迟样本为 5），同时掩码仍然被置位。所有者样本则在之后一个边缘被处理。在边缘 5 之后，原始掩码会下降，在边缘 8 之后，分布也会下降。因此，边缘 9 是第一个可能的实时传输样本。在没有其他请求的情况下，桥接器和 CPU 的复位会在边缘 9 和 10 之后分别下降。时钟停止会中断这一序列。

复位操作会取消旧的流量，包括在检测过程中平台内发生的任何潜在进展。对端必须在重新使用之前丢弃待处理的消息和回复。重新使用的 ID 无法区分迟来的旧回复。仅使用 CPU 进行的复位操作会使呈现的 AXI 请求保持活跃状态，以便继续处理。复位后的硬件会保持三阶段的释放过程以及相应的捕获机制。行为式内存使用系统复位。

复位操作应在翻牌阶段进行，因为 `if (rst) ... else ...`。在第一次复位周期中，组合输出可以保持有效状态，此时所有在同一时刻被复位的接收器都会忽略这些输出。复位项只有在接收器未被同一信号复位的情况下才会在组合逻辑中保留，并附有说明说明原因。 `tests/test_combinational_reset.py` 在 `tests/combinational_reset_allowlist.txt` 未列出的术语上失败。

同步复位可以建立流水线有效性、队列所有权、控制状态以及架构控制寄存器。缓存复位在接受请求之前会清除标签和替换状态，缓存数据数组则不需要进行清除。一致性数组在硬件层面采用按集合进行扫描的方式进行处理。在仿真过程中，`SIM_FAST_MAINT=1` 在观察到复位后在一个周期内清除其元数据，然后在接受请求之前释放待处理的 RAM 内存。BTB 会清除其有效位，而返回地址栈则会清除其占用状态。方向和 TAGE 表提供推测性提示，其内容会影响预测的准确性，而不是架构状态。有效载荷 RAM 根据所有权或有效性进行划分，或者在使用前就已写入。整数消费者将零替代为 x0，未写入的寄存器堆行具有一个未指定的读取值。软件会初始化它使用的其他整数和浮点寄存器。程序映像能够独立于复位状态来提供指令和数据存储器。

`platform_top.i_power_on_rst` 是一个异步的开机请求，与系统复位无关。在第一个时钟边沿之前必须同时置位这两个引脚，并且在复位期间保持 `i_clk`、`i_clk_div4` 以及 `ASYNC_CPU_CLOCK=1`、`i_cpu_clk` 处于活动状态（参见 [SoC 指南](soc_top/README.md)）。在独立的时钟驱动下，上电复位会异步地设置 SoC 和 NIC 复位寄存器，这样即使在上电时存在请求等待处理，DMA 交叉操作也会在复位时开始。复位信号通过两阶段的 SoC 同步器进行传递。通过开机复位保持系统复位状态，从而使交叉复位的两端能够同时生效。内核在同步复位调试传输握手和调试模块的待处理 DMI 请求之前，会同步处理开机请求。这些状态在系统复位后仍然保持。 TCK 的复位是异步进行的，在两次 TCK 信号翻转后才会释放，即使 TCK 被停止，也能使 TAP 和传输握手复位。TRST_N 单独用于复位 TAP。以下两个传输域可以首先进行复位：被保留的 TCK 不会产生请求，而在内核被保留期间发起的请求在内核复位后才会等待其响应。

该编程时钟域还会同步上电复位。它会清除指令存储中的分阶段写入功能，并阻止在第一次复位时进行的写入操作。系统复位会使该编程路径可用于镜像加载。取指复位则会清除元数据准备状态和重复地址历史信息。 FPGA 在加载状态下，可以复位以忽略未激活的加载请求，选择 `POWER_ON_RESET_ENABLE=0` 来省略其同步器，并使用已配置的初始值。默认情况下，`platform_top` 会启用电源复位。在普通模式下以及 [随机开机模式](../../tests/README.md#random-power-up-state) 模式下，仿真可以独立于系统复位进行。随机模式会检查初始化器以及未初始化的存储项的依赖关系。

在带有复位功能的全餐仿真中，使用配置初始化器。DTM 所有权断言仅在复位后生效，这样配置就不会检查 DTM 的所有权。运输验证使用了一个测试平台，该平台在时钟运行的情况下，能够触发并脉冲式地执行上电复位操作。

在固定容器中，使用 [测试指南](../../tests/README.md) 进行仿真形式验证和 Yosys 运行，在原生 Vivado 构建中，使用 [FPGA 指南](../../fpga/README.md)，在 OpenROAD 流中，使用 [ASIC 指南](../../asic/README.md)。`frost.f` 是系统源代码列表，`cpu_top/cpu_top.f` 是独立的 CPU。 TestRIG 对 `hw/sim/frost_rvfi_platform.sv` 进行了流水线处理，以进行位置指令注入测试，并使用了固定延迟的流水线测试接口。`rvfi_memory` 和 `rvfi_no_cached_tier` 测试平台也对其进行了编译。

仿真通过 Verilator 的 `-G` 参数设置进行初始化。对于 `frost` 参数，`tests/Makefile` 将低端 BRAM 的大小设置为其 256 KiB 的硬件大小（`SIM_MEM_SIZE_BYTES`），启用具有默认大小的缓存层，设置 DDR 模型的大小和延迟，并开启快速一致性阵列复位和 L1I 维护功能（`SIM_FAST_MAINT=1`）。 `tests/test_run_cocotb.py` 中的各个缓存条目会添加自己的覆盖值，例如 `-GFETCH_VALID_FUZZ=1` 用于取指模糊测试以及 DDR 延迟抖动或重排序测试。缓存行层次结构测试则使用 `frost_cache_test_harness`，它实例化 `frost_cache_hierarchy`。其他缓存测试则使用单独的缓存块或 `coherence_cluster_test_harness` 作为顶层缓存。许多人使用较小的缓存来进行逐出操作。

`ASYNC_CPU_CLOCK=1` 用于选择 `i_cpu_clk` 上的独立时钟。`CLK_FREQ_HZ` 描述了 `i_clk`，包括 NIC 的时钟和 UART 的除数。机器定时器在 `i_clk` 上递增，CPU 通过其时间 CSR 读取一致的快照。启动地址是一个静态参数。复位释放需要等待两个时钟的释放。复位操作将这种配对系统和结构复位分开处理，它们在 CPU/SoC 之间建立所有权关系。[SoC 指南](soc_top/README.md) 表示这些所有权关系以及复位操作。

## 参数

主要参数，`frost.sv` 记录了其余内容。

| 模块 | 参数 | 默认值 | 说明 |
|--------|-----------|---------|-------------|
| `frost.sv` | `CLK_FREQ_HZ` | 在 `frost.sv` 中定义 | SoC 时钟频率 |
| `frost.sv` | `ASYNC_CPU_CLOCK` | `0` | 1 选择独立的 `i_cpu_clk` 输入和异步 CPU 边界 |
| `frost.sv` | `MEM_SIZE_BYTES` | `2 ** 18` | 低 BRAM 大小。`soc_top` 至少需要 256 KiB 用于低数据窗口。指令取指能够到达前 128 KiB（`riscv_pkg::LowBramCodeAddrBits`） |
| `frost.sv` | `SIM_TIMER_SPEEDUP` | `1` | `mtime` 每周期增量（仿真） |
| `frost.sv` | `CACHED_BASE` | `32'h8000_0000` | 缓存区域基址 |
| `riscv_pkg.sv` | `FROST_DDR_CAPACITY_LOG2_BYTES` | `30` | 编译时 DDR 的地址窗口大小以 log2 字节为单位，30–37 表示 1–128 GiB 的范围，并据此确定物理层和 AXI 偏移宽度 |
| `frost.sv` | `CACHED_SIZE_BYTES` | `riscv_pkg::DdrCapacityBytes` | 缓存区域设置应与包设置保持一致，以确保 PMA、缓存、DMA 和 AXI 能够协同工作 |
| `frost.sv` | `ENABLE_CACHED_TIER` | `0` | 1 构建缓存层次结构，仿真用 `-G` 对其进行初始化，然后由 DDR 控制器第 1 层进行最终配置 |
| `frost.sv` | `L1_CACHE_BYTES` / `L1I_CACHE_BYTES` / `L2_CACHE_BYTES` | `128 KiB` / `16 KiB` / `2 MiB` | L1D、L1I 和 L2 大小 |
| `frost.sv` | `L2_NUM_MSHR` | `8` | L2 归属节点已满，1 到 16 个使用一个或两个 L1D 端点，而 2 到 16 个则使用三个或更多的端点。当预取请求未能得到满足时，`L2_NUM_MSHR / 4` 状态会保持填充状态，数值会向下取整。 |
| `frost.sv` | `L2_PREFETCH` | `1` | 1 构建归属节点的一致性预取代理（`coherence_prefetch_agent`）：对 hart 的上升数据流和指令流之前的线路进行预取请求 |
| `frost.sv` | `L2_PREFETCH_DISTANCE` / `L2_PREFETCH_INFLIGHT` | `8` / `3` | 前瞻线和数据请求标识（1 到 3），以及一个指令标识 |
| `frost.sv` | `L2_VECTOR_PREFETCH_INFLIGHT` / `L2_VECTOR_CROSS_PAGE` | `6` / `1` | 在连续两次页面转换后，将向量填充预算以及读取权限写入下一个缓存的 DDR 页面中。 |
| `frost.sv` | `USE_BEHAVIORAL_DDR` | `1` | 1 在仿真 DDR 模型中终止该层，0 在 `o_ddr_axi_*` 上导出桥接器的 AXI 主设备 |
| `frost.sv` | `DDR_MODEL_BYTES` / `DDR_MODEL_LATENCY` | `64 MiB` / `80` | DDR 大小以及基延迟以周期为单位，再考虑抖动、调度和背压（[仿真时序](lib/cache/README.md)） |
| `frost.sv` | `DDR_MODEL_LATENCY_JITTER` / `DDR_MODEL_REORDER` | `0` / `0` | 仿真中每个事务的延迟抖动，以及不同 ID 之间的无序完成情况，`FROST_DDR_MODEL_SEED` 记录了这些参数以及一次测试运行的延迟情况（[tests/README.md](../../tests/README.md#environment-and-output)） |
| `frost.sv` | `SIM_FAST_MAINT` | `0` | 仿真模式：1 表示在一个周期内清除一致性阵列标签、状态和替换位，并批量清除复位时以及每次“无效全部”操作时的 L1I 标签和替换 RAM，0 则保持每次集合的复位扫描。L1I“无效全部”操作可以在任一模式下在一个周期内清除所有有效的触发器。 |
| `frost.sv` | `FETCH_VALID_FUZZ` | `0` | 仅仿真：1 个延迟导致本地指令 AXI 对练习变量取指延迟的响应出现延迟 |
| `frost.sv` | `L1D_NUM_MSHR` | `8` | L1D 请求端点，共 1 到 8 个。端点 0 负责存储和原子操作，当它是唯一的端点时，还负责加载操作。其他非零端点则负责处理加载失败的情况，并且可以可选地进行流预取。具有至少三个端点的系统可以借用其中一个端点来进行预取存储操作。至少有四个存储的情况下，存储端可以借用一个，同时端点 0 会释放其请求。 |
| `frost.sv` | `PERF_COUNTERS` | `0` | 1. 构建 `mperf*` 性能分析计数器，并设置 `misa.X` |
| `frost.sv` | `VECTOR` / `VLEN` | `0` / `256` | 1. 构建 RV64V 向量单元（VRF）、整数单元、浮点单元和加密执行单元、VIQ、VMT、VMU、`vec_cfg_unit`、合法性检查、`mstatus.VS` 以及向量 CSRs，`VLEN` 表示向量寄存器的宽度，可以是 128 位、256 位或 512 位（[CPU README](cpu_and_mem/cpu/README.md#vector-state)）。 |
| `frost.sv` | `VECTOR_ADVERTISE` | `0` | 1 需要 `VECTOR=1` 并设置 `misa.V`，X3 通过 `VLEN=256` 使两者均被启用，而 VCU118 通过 `--vector` 使两者均被启用。软件通过 `mstatus.VS` 启用向量状态。 |
| `frost.sv` | `MISALIGNED_HW` | `0` | 使硬件能够完成未对齐的加载和存储操作，并将结果存储到缓存的 DDR 中。需要 `ENABLE_CACHED_TIER`。X3、VCU118 和仿真默认情况下会启用此功能（[CPU README](cpu_and_mem/cpu/README.md#misaligned-accesses)） |
| `frost.sv` | `DEBUG_JTAG_TAP` | `1` | 1 使用 `i_jtag_*` 上的通用 TAP，0 从板上获取 BSCAN 指令包 |
| `frost.sv` | `RAW_LOOPBACK` | `1` | 1 用于构建 NIC 的原始 TX 到 RX 回环功能，该功能需要在两个 MAC 时钟端口上各有一个时钟，0 则表示收发器的时钟是独立的。 |
| `frost.sv` | `ENABLE_1G_ETH` | `0` | 1 使能位于 `0x4002_2000` 的辅助 1 Gb/s GMII 网卡（`nic_engine` + `nic_mac_1g`）以及位于 `0x4002_3000`（VCU118）的启动 SPI 控制器。0 则省略了这两项功能。 |
| `frost.sv` | `EXT_DMA_PORTS` / `EXT_DMA_ID_BITS` | `0` / `3` | 可选的外部 256 位一致性 AXI4 DMA 从端口的数量和 ID 宽度，每个端口都位于 `axi_register_slice`（[AXI 集成指南](lib/axi/README.md#integrating-board-level-blocks)）之后 |
| `frost.sv` | `EXTERNAL_MAC` | `0` | 1 省略 `nic_mac_10g`，并导出主 `nic_engine` 的内核时钟 AXI4-Stream TX/RX 和 MAC 侧带端口 |
| `frost.sv` | `EXT_AXIL_WINDOW` | `0` | 1 在 `axil_register_slice` 的后面，`0x4002_4000`–`0x4002_7FFF` 位置展示了一个 16 KiB 的 64 位 AXI4-Lite 主窗口 |
| `cpu_ooo.sv` | `MMIO_ADDR` | `32'h4000_0000` (`riscv_pkg::MmioWindowAddr`) | MMIO 窗口基准，UART 的 RX 数据寄存器和 FIFO 弹出寄存器相对于该基准有固定的偏移量 |

编译时预留的地址空间是一个地址传输限制，并不是说主板必须安装这么多容量的 DRAM。裸机链接会保留一个安全的 1 GiB 可用 DRAM 默认值，并在 `sw/common/common.mk` 中接受 `FROST_DDR_USABLE_LOG2_BYTES=30..37` 值，该值应不大于实际安装的内存以及 RTL 预留的地址空间。 Linux 从生成的设备树中的 `/memory` 节点获取其可用范围，`frost_boot_image.py --mem-size` 节点的 64 位单元支持相同的 1–128 GiB 矩阵。引导加载程序必须提供已安装的大小，CPU 的 PA 宽度或 1 GiB 的默认值都无法确定 DIMM 的容量。

## 许可证

Copyright 2026 Two Sigma Open Source, LLC

Licensed under the Apache License, Version 2.0.
