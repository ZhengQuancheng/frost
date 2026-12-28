<!--
   Copyright 2026 John Goodacre

   Licensed under the Apache License, Version 2.0 (the "License");
   you may not use this file except in compliance with the License.
   You may obtain a copy of the License at

       http://www.apache.org/licenses/LICENSE-2.0

   Unless required by applicable law or agreed to in writing, software
   distributed under the License is distributed on an "AS IS" BASIS,
   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
   See the License for the specific language governing permissions and
   limitations under the License.
-->

# VCU118 评估板目标

VCU118 目标设备使用 `xcvu9p-flga2104-2L-e`，这是一个共享的 FROST 子系统，包含一个 USB-UART 控制台、状态 LED、一个 DDR4 控制器以及两个以太网接口：RJ-45 和 QSFP1 通道 0。该设备拥有 256 KiB 的 BRAM、32 KiB 的指令缓存、128 KiB 的数据缓存，以及 4 MiB 的 L2 缓存。 L1I 使用四种方式、256 个缓存行和 32 字节的缓存行，其缓存行地址是索引的，因此其 8 KiB 的缓存行不会产生虚拟别名，其 256 层缓存行也占用与 16 KiB 默认配置中的 128 层缓存行相同的块 RAM。L2 使用四种方式、16,384 个缓存行和 64 字节的缓存行。缓存将 `L1I_CACHE_BYTES` 和 `L2_CACHE_BYTES` 数据通过共享子系统传输。子系统的默认值是 16 KiB 和 2 MiB。软件加载器的默认值分别设置为 `L1I_TEST_BYTES=32768` 和 `FROST_L2_CACHE_BYTES=4194304`，用于 VCU118 应用程序。导出的值具有优先权。如果同时取消这两个变量的设置，则使用缓存的几何结构来进行测试。

## 开发板整合

`vcu118_clock.sv` 通过由 `SYSCLK1_300` 驱动的 MMCM 来生成 CPU 和 CPU/4 时钟。默认的标量构建和可选向量构建都使用在综合阶段选定的固定时钟配置。DDR 控制器使用其独立的参考输入。可选的 GTY CPU 时钟封装不在活动板文件列表中。网络构建会生成 GTY 和 SGMII 的 PCS/PMA 内核。

该时钟源的跳线必须选择 SYSCLK1_300 源。Rev 2.0 版本的时钟源默认为 0.85 V VCCINT，之前的版本则使用 0.72 V。

| 信号 | 引脚 | 银行 | SLR |
|---|---|---|---|
| SYSCLK1_300 | G31/F31 | 47 | 1 |
| CPU 复位，SW5 | L19 | 73 | 2 |
| FPGA UART TX/RX | BB21/AW25 | 64 | 1 |
| 状态指示灯 | AT32, AV34, AY30, BB32 | 40 | 0 |
| DDR 参考 | E12/D12 | 71 | 2 |

该控制台使用 CP2105 标准端口，接口 1，波特率为 115200。`hw_regression.py` 更倾向于在 `/dev/serial/by-id/` 中选择接口 1，然后是另一个 CP2105 接口，最后是 `/dev/ttyUSB0`。使用 `--serial` 可以选择不同的控制台。加载器通过 JTAG 方式传输应用程序。 LED 指示灯显示时钟锁定、DDR 初始化完成、心跳以及复位按钮的状态。

`pblock_slr2` 包含来自 FROST 子系统、DDR 子系统和 DDR 初始化器的可移动逻辑。XDC 直接创建该区域，并将该逻辑分配给 SLR2。时钟发生器的专用原语不计入该区域。配置原语则保留在其固定的设备位置。外围引脚跨越多个 SLR，顶层复位和状态逻辑位于该层次结构之外。

向量单元在所有三种寄存器长度下默认都包含两个浮点通道。当使用 `--vector --vlen 256` 或 `--vector --vlen 512` 时，将 `--vector-fp-lanes 4` 相加，从而发射出最多四个独立的算术元素。对于 VLEN 128 来说，需要两个向量单元。有关 [区域比较](../../docs/vector_fp_lanes.md) 的详细信息，请参见相关文档。

综合中的向量构建（`./fpga/build/build.py vcu118 --vector`）包括 256 位向量单元（`VECTOR=1`、`VLEN=256`、`VECTOR_ADVERTISE=1`，以及广告相关的 `misa.V`），并在综合过程中选择其 MMCM 时钟配置、DDR 模块设计以及嵌入式引导 ROM。在综合、优化和布局过程中，该操作在 `constr/vcu118.xdc` 之后应用 `constr/vcu118_vector.xdc`，以将向量单元层次结构（`gen_vector_unit.u_vec_unit`，包括其寄存器堆）从 `pblock_slr2` 移动到 `pblock_vec_slr1` 中，从而在 SLR1 中实现这一操作。对于 `--vector`，第一次路由处理使用 `AggressiveExplore`，之后再进行最多三次的 `AggressiveExplore` 物理优化处理。默认的 VCU118 构建版本省略了向量单元，并保持 `constr/vcu118.xdc` 默认标量时钟配置以及默认的实现指令不变。

标量 VCU118 设备树默认情况下会显示 Zfbfmin。向量树（`dts/frost_vcu118_vector.dts`）以及使用 `--vector` 在 `frost_boot_image.py` 或 `load_software.py` 生成的默认 VLEN 为 256 的向量树，分别表现出 V、Zvbb、Zvbc、Zvdot4a8i、Zve32f、Zve32x、Zve64d、Zve64f、Zve64x、Zvfbfmin、Zvfbfwma、Zvfh、Zvfhmin、Zvkb、Zvkg、Zvkn、Zvknc、Zvkned、Zvkng、Zvknha、Zvknhb、Zvkt、`zvqdotq`、Zvl32b、Zvl64b、Zvl128b 和 Zvl256b 等特性。 `riscv,isa` 和 `riscv,isa-extensions` 分别列出了当前名称为 `Zvdot4a8i` 和之前名称为 `Zvqdotq` 的向量点积结果。生成的树结构列表长度最多可达所选的 VLEN 大小，并且在广告功能禁用时，会省略这两个点积名称。无论是标量树还是向量树，都会列出 `svpbmt` 和 Zfbfmin。默认的向量树列出了所有三种 BF16 扩展在 VLEN 128、256 和 512 的情况。在 VLEN 256 时，双通道默认情况下使用专用的 BF16 预读功能。四通道则对符合条件的流使用通用的 FP 预读功能。这两种设置都列出了相同的扩展，即使预读功能被禁用也是如此。

在 VLEN 为 128 和 256 时，生成的树结构还会列出用于瓷砖传输的启用 [Zvvm 0.9.0 组](../../linux/README.md#integrated-matrix-extension) 选项（Zvvmtls 和 Zvvmttls）、整数乘积选项（Zvvi4i32mm、Zvvi8i32mm 和 Zvvi16i32mm）以及 BF16 乘积选项（Zvvbf16fp32mm）。当 VLEN 为 512 时，这些选项被省略。BF16 矩阵扩展与滚动操作无关。

<a id="cluster-memory-in-slr1"></a>

### SLR1 中的集群内存

`--memory-link-stages N`（0 到 3，默认值为 0）将 N 个寄存器阶段放置在 [集群内存周围的链接](../../hw/rtl/cpu_top/README.md#hart-and-cluster-memory-links) 上。`--split-cluster-slr1` 同样会将簇内存移动到 SLR1，并且需要两个或更多的阶段：

```bash
./fpga/build/build.py vcu118 --memory-link-stages 2 --split-cluster-slr1
```

该分割仅在网表模型上进行了检查。Vivado 尚未对该布局进行仿真。

然后，优化和布局步骤在其他约束文件之后应用 `constr/vcu118_cluster_slr1.xdc`。SLR1 中的硬区域 `pblock_cluster_slr1` 包含归属节点、L2 缓存器、仲裁器、预取器和 DMA 入口。hart、内存结构、SoC 以及 DDR 控制器则位于 SLR2 中。该结构为 hart 的未缓存端口服务，这些端口没有寄存器阶段。每个链接在发送方的 SLR 中有其发送寄存器，在接收方的 SLR 中有其接收寄存器，分别位于 `pblock_cluster_slr1` 和 `pblock_links_slr2` 中。向量单元保留了自己的区域，因此，在 `--vector` 的情况下，SLR1 同时包含了向量单元和簇内存。

如果某个链接寄存器没有对应的区域，或者被合并到移位寄存器中，或者某个链接在两个 SLR 中都没有寄存器，那么优化和放置步骤就会停止。线端点的四个链接仅在采用错位访问引擎或向量单元的情况下才需要。事件链接的有效输入值很高，因此综合可以移除其有效寄存器。在这种情况下，除非事件负载的一部分直接从发送方 SLR 区域的第一个阶段传递到接收方 SLR 区域的第二个阶段，否则相关步骤将停止。该负载的一个阶段为 45 位，包括 L2 缓存和写入事件，综合会保留其中任何一个。因此，如果最后阶段第 44 位上的最高负载寄存器既不是基础寄存器，也不是被识别的副本，或者负载寄存器的生成范围或循环与其阶段和链接类型不匹配，那么这些步骤也会停止。

在放置之后，构建过程会读取所有穿过 SLR 边界的网络，并在日志中打印 `FROST_SLR_CROSSING` 行。如果集群内存或其链接中的网络不是从寄存器到寄存器传输，或者某个链接的网络进入的不仅仅是寄存器的数据输入，构建过程就会停止。唯一的例外是有效的或信用返回位（在具有返回通道的链接上，`KIND 0` 链接则没有），该位可能会通过接收端的一个 LUT，该 LUT 会添加复位或保持一个等待的探测，当由基础驱动或识别为 `_rep` 或 `_replica` 时，该驱动仅用于操作下一阶段寄存器的数据输入，以及其 `_rep` 或 `_replica` 副本的数据输入（后缀标记的检查在用于分组的同一边界处进行解析，因此后缀标记中的 `_q_reg[n]` 后缀被忽略）。发送寄存器的副本（包括已接受的返回 LUT）必须从同一网络中获取数据。如果每个链接的有效位在从第一阶段到第二阶段的过程中没有交叉，那么构建过程就会停止，同样，如果该寄存器的每个副本也没有交叉，构建过程也会停止。任何名称末尾带有后缀的寄存器都会被作为副本进行检查，而用作交叉证据的每个阶段组必须包含基础寄存器名称或已识别的 `_rep` 或 `_replica` 副本。只有链接自身的阶段寄存器会被计算：其他模块中不存在同名寄存器，`KIND 0` 链接上的 `return` 寄存器也不计算在内，且生成范围或循环中的寄存器如果不符合该链接的类型、信用模式以及配置的阶段数要求，则也不会被计算（扁平化名称仍然被接受）。此外，同一阶段的两个不同名称的寄存器会导致构建过程中断。当事件链接没有有效的基址或可识别的副本寄存器时，其有效载荷中的一位必须以相同的方式从第一阶段传递到第二阶段。那些会留下复位叶寄存器的向量，将预取复位带入复位叶寄存器，或者来自时钟缓冲器的向量，都会被计数，并且不会停止构建过程。同样，向量单元自身的交叉点，以及集群内存及其链接之外的逻辑交叉点，也会被计数。该日志还统计了 SLR 边界位置中的交叉寄存器数量。检查会在已放置的设计上进行一次。如果出现故障，已放置的检查点及其报告会保留在 `work_place_*` 中。

默认构建版本包含直接链接，并将集群内存保留在 `pblock_slr2` 中。

### 时钟和复位约束

PCS/PMA IP 提供 SGMII 参考时钟约束。复位按钮和 UART 接收输入是异步输入，UART 接收器使用双寄存器同步器。MDC 为双向 MDIO 接口提供时钟。在启动过程中，序列器会驱动 MDIO 接口进行写入操作，在读取操作完成后则释放该接口。启动之后，序列器会轮询 PHY 接口的接收错误计数器，并在每次确认读取操作后清除该计数器。

对于 10G（`nic_mac`）和 1G（`nic_1g_mac`）MAC，`constr/vcu118.xdc` 独立地限定了两个发送复位断言分支（`core_clk` 到 `sync_*/chain_q_reg*/PRE` 与 `3.0 ns -datapath_only`，然后 `1.0 ns` 仅对 `sync_req -> req_sample_q_reg[0]/D`、`sync_core -> core_hold_q_reg*/PRE` 和 `core_hold_q_reg[2] -> core_sample_q_reg[0]/D` 进行非数据路径上的限定，以便发送域的保持和移除检查保持激活），并将 `set_false_path` 限制在 `u_rx_reset` 预置范围内。在 1G 接口上，`vcu118_eth1g.sv` 寄存器在 `i_clk_div4` 上设置 `clk_ok_q`（驱动 `o_tx_clk_ok`、`o_rx_clk_ok` 和 `o_phy_status[PhyStatusBitGtResetDone]`），而 `constr/vcu118_cdc.tcl` 负责验证 `div4` 是否成功启动以及是否将 PCS 启动信号正确地传送到这些同步引脚，在 `constr/vcu118.xdc` 中，传统的 `-from $pcs_clk` 选择器通过 `u_clk_ok_sync` 和 `u_phy_status_sync[0][1]` 继续发挥作用，直到实施后端的审查确认了安全的信号传输。

最后的时序检查会读取每个 MAC 的 Gray 事件以及 FIFO 指针总线，这些信息来自总线偏斜报告。同时，检查会将其单元选择器与关联的设计进行匹配，包括字面列表以及嵌套的引脚和网络查询信息。当所需的总线缺乏包含所有第一阶段单元及其驱动器的约束时，系统会发出警告。

<a id="memory-and-reset"></a>

## 内存与复位

该板卡拥有两个物理的 80 位 DDR4 接口。该目标使用第 71 至 73 组接口，每个接口包含 64 位数据位和 8 位 ECC 位，能够在 CPU 地址 `0x80000000` 处访问 2 GiB 的数据。CPU 桥接器使用 512 位宽的 AXI 数据格式，31 位的区域偏移量以及 5 位的数据 ID。 CPU 和 JTAG 加载器通过 SmartConnect 共享控制器。`ddr_ecc` 阶段通过位于区域偏移 `0x80000000` 处的 JTAG 控制窗口读取控制器的 ECC 寄存器。CPU 的内存错误单元会报告 DDR AXI 错误。

物理地址由 33 位组成，而 2 GiB 的 DDR 具有两种视图：

| 物理地址 | 查看 |
|------------------|------|
| `0x0_8000_0000` 到 `0x0_FFFF_FFFF` | DDR，缓存 |
| `0x1_8000_0000` 到 `0x1_FFFF_FFFF` | 相同的 DDR，无缓存：使用 Svpbmt 别名，位于 DDR 地址加 4 GiB 处 |

对于通过 DDR 访问的 Svpbmt NC 或 IO 页面，页表遍历器会返回别名地址，其中第 32 位被设置。SoC 通过 DDR 地址处的 coherent DMA 端口将每次访问的地址传递给别名地址，因此两种视图都使用相同的 31 位区域偏移量，而 DDR 接口永远不会看到别名地址。该别名不在 PMA 映射表中。对其的未地址转换访问会引发访问错误，同样，通过包含在该别名中的帧或处于未使用范围 `0x1_0000_0000` 到 `0x1_7FFF_FFFF` 中的页表叶子进行访问也会引发错误。 VCU118 设备的树结构和启动镜像列表为 `svpbmt`，因此 OpenSBI 会设置 `menvcfg.PBMTE`，而 Linux 可以使用 PBMT 页面属性。将列出 `svpbmt` 的 DTB 与使用该别名构建的 FPGA 镜像进行配对，较早的 2 GiB 镜像会在 DDR 上产生 NC 和 IO 映射问题。

CPU 默认情况下会执行对缓存中的 DDR 数据的未对齐加载和存储操作。如果访问的是低级别的 BRAM 或映射的设备寄存器，则会引发地址未对齐的异常（异常码为 4 或 6）。要使用固件仿真，需要以 `fpga/build/build.py vcu118 --no-misaligned-hw` 构建程序。这样，顶层参数 `MISALIGNED_HW` 将被设置为 0。禁用缓存层也会使引擎无法运行。

复位时，按下 SW5 或失去 CPU 时钟锁定会复位 DDR 控制器，并丢弃映射的 2 GiB 内容。即使两个时钟都停止了，封装器仍会为子系统、初始化器、JTAG DDR 加载器、SmartConnect 和 DDR 传输提供复位输入。内核样本在 CPU 时钟边沿上复位。失去锁定状态也会使校准就绪的同步器失效。当时钟被锁定且 SW5 被释放时，传输过程就会结束。初始化器在三个 CPU 时钟边沿后才会释放复位状态。一旦同步校准完成，系统会从偏移零开始，将 64 字节的全零字写入该区域内的每个地址，以建立其 ECC 位。

地址通道和数据通道会保留其有效载荷，直到被接受为止，并且在每次传输之后会插入一个空闲周期。CPU 和 JTAG 加载器会等待整个扫描过程结束，包括最后一个“OK”写入响应。如果出现写入错误，系统会进入复位状态，直到下一次控制器复位开始新的扫描过程。在初始化完成且校准值处于高位的情况下，包装器会在连续 20 个时钟周期后释放子系统的复位输入。每个坏样本都会触发整个测试周期的重新启动，并清除所有 DDR JTAG 释放阶段的状态。在子系统输入上升后，加载器会在两个 CPU/4 边缘之后进行复位操作。内核版本加载还需要等待子系统同步器、65,536 个周期的 CPU 启动延迟以及任何 BRAM 加载完成。

仅校准丢失就会使内核和 JTAG 加载器进入复位状态。它会保留已完成的扫描结果，并让传输机制及其写入多路复用器继续运行，以便接受请求的操作可以继续进行。重新校准则可以在不再次清除内存的情况下释放请求者。该控制器提供了 ECC 功能，但此封装器不会将错误遥测数据转发给 CPU 内存错误处理单元。

## 以太网与启动控制器

RJ-45 接口采用 DX83867 物理层协议，并配备了 SGMII 协议处理单元和 PMA 模块。该接口连接着一个可插拔的 1G GMII MAC 模块（`nic_mac_1g`），同时该接口还拥有自己的 `nic_engine` 模块，两者能够以全双工模式进行通信。这些寄存器的地址位于 `0x40022000` 位置，它们使用 APLIC 源 2 进行操作。PHY 模块通过 SGMII 接口报告协商好的铜线连接状态。 QSFP1 通道 0 使用了一个 GTY 通道和一个 10GBASE-R MAC 块（`nic_mac_10g`），同时还有一个属于自己的 `nic_engine`。其 NIC 寄存器占用 `0x40030000` 地址，并使用了 APLIC 源 4。两种 NIC 引擎都通过共享内存层次结构使用一致的 DMA 技术，并且通过相同的内核-时钟 64 位 AXI4-Stream 和边带边界与它们的 MAC 块进行通信。

SW5 或 CPU 时钟锁丢失时，即使 CPU/4 停止运行，也会触发复位机制。前两个返回的 CPU/4 信号会复位 PHY 管理模块。PHY 必须在编程设定的稳定时间间隔结束时提供稳定的 625 MHz 参考信号。 PCS 配置和链路解码器使用相同的同步 125 MHz 回环选择。

在综合之后，PCS 复位和两种 PLL 锁定都需与 CPU/4 同步，才能形成 1G NIC 的时钟准备状态，因此即使时钟频率降至 125 MHz，仍可能出现锁定丢失的情况。`constr/vcu118_cdc.tcl` 定义了 PCS 复位的边界。如果 PCS 启动达到时钟准备就绪的样本，或者异常导致它们的等待检查被隐藏，那么构建就会停止。

PHY 管理序列器在轮询 DP83867 RECR 之前，会完成现有的引导过程。每个被确认的读取操作之后，都会执行一次虚拟写入操作，以清除饱和计数器，轮询操作不会重新写入链路配置。样本在 NIC 确认之前会保持稳定状态。未命中的 PHY 响应使得最后一个样本保持不变。FCS 诊断位已经被预留，并且被设置为零，因为此物理层并不报告任何 FCS 错误情况。请使用 MAC 地址中的 `rx_mac_bad_fcs` 字段。请查看 [网络接口计数器映射](../../hw/rtl/peripherals/nic/README.md) 这个选项。

位于 `0x40023000` 的启动控制器通过 STARTUPE3 提供 SPI 传输，同时支持 DDR 状态以及一个编程端口，该端口可用于写入低电平数据到 SRAM 中，并写入代码区域中的指令副本。SPI 控制和 SRAM 地址寄存器都遵循字节顺序。字节传输命令使用低字节，而字传输和 SRAM 数据命令则需要完整的字负载。要消耗已编程的数据，需等待 `0x40023004` 的第 1 位清除后，再执行 `FENCE I,R` 进行读取。执行新代码时也需要使用 `FENCE.I`。初始的 BRAM 应用程序将一份 FSBL 从闪存加载到可执行的 SRAM 中。FSBL 会等待 DDR 校准和 ECC 冲刷操作完成，然后通过对地址探测进行冲刷和重新读取来检测是否存在误码。对于 OpenSBI、设备树和 U-Boot，FSBL 会验证闪存头部，将有效载荷复制到 DDR 中，并检查加载后的字节的 CRC-32 值。如果 CRC 值不匹配，FSBL 会提前停止操作，并将有效载荷保留在 DDR 中。通过这种快速启动路径，Linux `reboot` 会请求 SYSRESET，重新进入幸存的 BRAM ROM，并重新加载这些阶段，之后 U-Boot 才会执行其启动命令，`poweroff` 则在电源仍然接通的情况下停止。

## 构建并加载

使用 Vivado 和 RISC-V 工具链，从仓库根目录运行。Vivado 许可证必须涵盖目标设备。

```bash
./fpga/build/build.py vcu118
python3 fpga/program_bitstream/program_bitstream.py vcu118
python3 fpga/load_software/load_software.py vcu118 hello_world
```

对于选择式向量配置，在构建、加载和回归命令中传递 `--vector`。

```bash
./fpga/build/build.py vcu118 --vector
```

在加载应用程序之前，请重复上述编程命令。默认列表包括 `vec_dot4_q4_bench`，该配置使用 VLEN 256 或 512。在 128 位版本中，需要明确选择各个阶段。有关独立的 CoreMark-PRO 扫描结果，请参考 [阶段选择](../../fpga/README.md#hardware-regression)。

```bash
python3 fpga/load_software/load_software.py vcu118 vec_state_test --vector
python3 fpga/load_software/load_software.py vcu118 linux_boot --vector
./fpga/hw_regression.py --board vcu118 --vector vec_state_test
```

`build.py vcu118 --vector --vlen 128` (或 `512`) 以另一种寄存器长度构建向量单元。综合记录了构建宽度、检查点以及比特流信息，当存在时，`load_software.py` 和 `hw_regression.py` 会读取这些元数据，并拒绝不匹配的 `--vlen` 或设备树设置。此外，对于采用向量宽度的应用程序，还会期望有匹配的 `--vlen`，而对于 `linux_boot`（其设备树名称由 `Zvl32b` 至 `Zvl<VLEN>b` 表示），则期望有相应的设置。

`--build-dir` 选择了一个外部构建目录。将其生成的 `.bit` 文件与编程器的 `--bitstream` 选项一起传递。目标选择和硬件服务器选项在 [FPGA 指南](../../fpga/README.md) 中有描述。

软件加载使用独立的 JTAG AXI 主设备来处理 BRAM 和 DDR。加载器会将 CPU 置于复位状态，然后传输 DDR 镜像，接着传输 BRAM 镜像，最后在 CPU 完成最后一次写入后释放 CPU。在这两次写入之间发生的加载操作会使 CPU 处于复位状态，即使按下 SW5 后也是如此，直到下一次加载完成或 FPGA 再次被配置为止。请参阅 [软件加载](../README.md#jtag-based-software-loading)。

Linux 应用程序包包括 OpenSBI、内核、设备树以及初始化文件系统，这些组件都使用相同的 JTAG 加载路径进行加载。除非 `FROST_LINUX_MEM_SIZE` 选择了较小的支持分配方案，否则 Linux 会使用板载的 DDR 内存。

```bash
python3 fpga/load_software/load_software.py vcu118 opensbi_smoke
python3 fpga/load_software/load_software.py vcu118 linux_boot
```

使用串行控制台与 Linux 进行交互。U-Boot 提供了一个交互式控制台、SPI 闪存命令以及通过以太网 NIC 进行网络加载的功能。

## 闪存启动与 U-Boot

Flash 启动需要采用带有 QSPI 配置内存的 Rev 2.0 版本主板，早期版本则使用 BPI 闪存。配置闪存将 FPGA 镜像存储在 128 MiB 存储空间的第一个 64 MiB 区域中，该区域位于偏移零位置，同时还会存储来自 `0x04000000` 的四个软件阶段的数据。每个软件阶段都有一个 32 字节的头部，其中包含加载地址、长度、入口地址以及 CRC-32 值。启动阶段会拒绝无效的边界和校验和。复位时，ROM 会加载 FSBL，FSBL 会进入 OpenSBI，从而启动 U-Boot 的超级模式运行。对于这条路径来说，不需要进行 JTAG 软件加载。 FSBL 是一个闪存阶段，并不是一个独立的 JTAG 应用程序。

为选定的时钟重新构建 ROM、FSBL 和 U-Boot。STARTUPE3 时钟与 MISO 路由在 SLR2 和 SLR1 之间交叉。为了允许 28.6 纳秒的往返时间以及两个 CPU 周期用于同步，启动阶段将 SCK 的频率限制在 12.5 MHz，此时为 200 MHz 时（分频器为 8），或者限制在约 11.61 MHz，此时为 162.5 MHz 时（分频器为 7）。分频器根据半 SCK 周期来计算 CPU 周期数。

| 阶段 | 闪存偏移 | 加载地址 | 最大负载量 |
|---|---|---|---|
| FSBL | `0x04000000` | `0x00004000` | 79 KiB |
| OpenSBI | `0x04100000` | `0x80000000` | 1 百万字节减去 32 字节 |
| 设备树 | `0x04200000` | `0x82200000` | 128 KiB |
| U 型潜艇 | `0x04300000` | `0x80200000` | 1 百万字节减去 32 字节 |

构建固件，并从仓库根目录打包软件镜像：

```bash
./scripts/frost.py run make -C sw/uboot firmware
python3 fpga/flash/make_flash_image.py --output /path/to/boot.bin
python3 fpga/flash/program_flash.py --boot-image /path/to/boot.bin \
  --fpga-image /path/to/vcu118_frost.bit --output-dir /path/to/flash-output \
  --prepare-only
```

U-Boot 构建将固定的 v2026.10 源版本获取到 `sw/uboot/build/source` 中。OpenSBI 使用仓库中的 FROST 配置，标量设备树是从 `dts/frost_vcu118.dts` 中编译出来的。对于向量固件，设置 `VECTOR=1`，并选择 `VLEN=128`、`256` 或 `512`。将相同长度的参数传递给打包器。这两个命令的默认值是 VLEN 256。

```bash
./scripts/frost.py run make -C sw/uboot firmware VECTOR=1 VLEN=512
python3 fpga/flash/make_flash_image.py --vector --vlen 512 --output /path/to/boot_vector.bin
```

该向量构建使用 `dts/frost_vcu118_vector.dts`，并为选定的长度设置两个 ISA 属性。它将 `frost_vector.dtb` 写入 256 处，`frost_vector_v128.dtb` 写入 128 处，`frost_vector_v512.dtb` 写入 512 处的 `boards/vcu118/` 中。

包装器的组件覆盖选项为 `--fsbl`、`--opensbi`、`--dtb` 和 `--uboot`。

在构建向量 DTB 时，使用 FPGA 配置的 ISA 交换机。在 VLEN 为 128 和 256 时，树形结构默认会列出所有六种矩阵扩展。使用 `FROST_LINUX_ZVVM=0` 可以省略这些扩展。当 VLEN 为 512 时，这些扩展会自动被省略。设置 `FROST_VECTOR_DOT4=0` 则可以从 `riscv,isa` 和 `riscv,isa-extensions` 中省略 `zvdot4a8i` 和 `zvqdotq`。程序员会检查打包的设备树中向量的存在情况及长度，并将其与 `.bit` 文件相邻的配置记录进行比对。在 VLEN 为 128 和 512 时，该配置记录是必需的。而在 VLEN 为 256 的情况下，以及对于标量镜像而言，程序员也接受没有该配置记录的配置文件。

移除 `--prepare-only` 以编程选定的 VCU118 配置闪存。使用 `--target-exact` 和 `--hw-server-url` 来选择电缆和服务器。`--boot-only` 在更新四个软件分区时替代 `--fpga-image`。为这些向量配置提供 `--vlen 128` 或 `--vlen 512`。选择 SPI 配置启动模式以从闪存启动。程序员会清除并验证其生成的配置内存文件中的范围。

模式开关为 SW16。第 2、3、4 位分别为 M2、M1 和 M0（ON = 1），第 1 位不是模式位。设置 **ON / OFF / OFF / ON** 以启用主 SPI 功能（M[2:0] = 001）。当 M[2:0] = 101 时（JTAG 模式），FPGA 将忽略闪存，用户 LED 保持熄灭状态，同时 `boot_hw_device` 也会失效。从未配置过的设备中读取引脚信息，其中 `REGISTER.CONFIG_STATUS.SLR0.*` 为 `list_property`，`refresh_hw_device` 之后。这些引脚会随着开关的移动而更新。当 CPU 时钟锁定时，LED 0 会亮起，当 DDR 初始化完成后，LED 1 会亮起。LED 2 会闪烁，而 LED 3 则随着 SW5 的变化而变化。

U-Boot 在 `frost=>` 处停止。其环境不稳定，不支持 `saveenv`。它提供了 `sf` 命令，用于通过网卡进行闪存访问以及通过 DHCP、ping 和 TFTP 进行通信。对于 RJ-45 网络加载，请设置服务器地址并使用该接口。这个示例加载了内核、DTB 和 initramfs，命令链在传输失败时停止：

```text
setenv ethact ethernet@40022000
setenv autoload no
setenv serverip 192.0.2.1
dhcp && tftpboot 0x84000000 Image && tftpboot 0x88000000 frost.dtb && tftpboot 0x88100000 rootfs.cpio && booti 0x84000000 0x88100000:${filesize} 0x88000000
```

内核和初始化文件系统必须支持 FROST 网卡以及选定的根文件系统。软件闪存镜像包含固件和 DTB，但不包含内核或根文件系统。

OpenSBI 从闪存 DTB 中配置 hart，而 Linux 读取 `booti` 传递的 DTB。对两者使用相同的设备树配置文件，并一起进行替换。当闪存 DTB 列出 `zicboz` 时，OpenSBI 会设置 `menvcfg.CBZE`。 Linux 随后使用 `cbo.zero` 将页面置零，为用户空间设置 `senvcfg.CBZE`，并通过 `riscv_hwprobe` 报告扩展名及其 64 字节的块信息。所有这些信息都来自 ZTDB 中的 `zicboz` 和 `riscv,cboz-block-size` 条目。一个列出 `zicboz` 的内核 DTB 需要一个闪存 DTB 来列出该信息：在超级模式下，`cbo.zero` 需要 `menvcfg.CBZE`。同样，当闪存 DTB 列出 `zicbom` 时，OpenSBI 会设置 `menvcfg.CBCFE`，并将 `menvcfg.CBIE` 设置为 11，如果没有这些设置，`cbo.clean`、`cbo.flush` 和 `cbo.inval` 在监管者模式下将是非法的。

Linux 构建过程可以将测试用的 initramfs 与驱动程序模块以及为其固定的 Debian 内核的启动脚本组合在一起，然后将其封装为 `rootfs.uimg` 格式：

```bash
./scripts/frost.py run make -C sw/apps/linux_boot rootfs.uimg
```

目标系统使用来自 `PATH` 的 `mkimage`，或者内置的 U-Boot 主机工具，`MKIMAGE` 则选择另一个可执行文件。通过 TFTP 协议传输匹配的内核 `Image`、VCU118 DTB 以及 `rootfs.uimg`。在按照上述步骤选择接口和服务器之后，使用此命令链：

```text
dhcp && tftpboot 0x84000000 Image && tftpboot 0x88000000 frost.dtb && tftpboot 0x88100000 rootfs.uimg && booti 0x84000000 0x88100000 0x88000000
```

该封装后的镜像为 U-Boot 提供了其长度。所构建的测试初始文件系统包含了网卡加载程序，RJ-45 接口下的 DHCP 和 SSH 密钥设置将在下文中进行说明。

initramfs 会运行一个仅支持密钥登录的 SSH 服务器（禁止使用密码登录）。请将您的公钥添加到 `sw/apps/linux_boot/rootfs.cpio` 中，方法是附加一个包含 `root/.ssh/authorized_keys` 的第二个 newc cpio 存档文件（文件模式为 600，目录模式为 700），然后再用 `mkimage -A riscv -O linux -T ramdisk -C none` 将其封装起来，最后将其复制到 TFTP 目录下。请将这些密钥保存在仓库之外的地方。

### 10G 吞吐量基准测试

`nic_bench` 表示 10G 网卡及其 DMA 引擎通过端口的 TX 端口传输的数据量，这些数据通过 QSFP28 回环模块从 QSFP1 传输到 RX 端口。该系统同时使用两种 256 个元素的环结构，每种环都有一个未使用的插槽（处于 polling 状态，不运行 Linux）。系统会检查每一帧的长度和结果，以 32 字节为单位比较每一帧，并输出帧大小从 64 字节到 9000 字节的帧字节率和线路字节率，同时还会显示 NIC 的错误计数器。 10GBASE-R 的 MAC 速率在线路上为 10 Gb/s。

```bash
export RISCV_PREFIX=riscv64-unknown-elf-
python3 fpga/load_software/load_software.py vcu118 nic_bench
```

完整的基准测试需要外部回环功能，因此被排除在无人值守的测试序列之外。`NIC_BENCH_QUICK` 版本使用原始的 MAC 回环功能以及简短的帧规划来进行功能仿真。

<a id="debian-over-nfs"></a>

## 通过 NFS 访问 Debian

两个以太网接口都支持共享的 Linux 网卡驱动程序和 NFS 引导。使用 [Debian 指南](../../docs/debian_nfsroot.md) 来准备服务器、内核、网卡模块以及 initramfs。使用 `vcu118` 来设置 JTAG 加载器的板载参数。提供的设备树将 QSFP1 标记为 `eth0`，将 RJ-45 标记为 `eth1`，在内核的 `ip=` 参数中使用 `eth1` 来表示 RJ-45，并在 Debian 系统中保留该接口的配置。

```bash
FROST_LINUX_KERNEL=/path/to/Image \
FROST_LINUX_INITRD=/path/to/initrd.img \
FROST_LINUX_NFSROOT=192.0.2.1:/srv/nfs/debian \
FROST_LINUX_IP=192.0.2.2::192.0.2.1:255.255.255.0:frost:eth1:off \
python3 fpga/load_software/load_software.py vcu118 linux_boot
```

默认的 MAC 地址为：QSFP1 接口为 `02:11:22:33:44:55`，RJ-45 接口为 `02:11:22:33:44:56`。JTAG 封装器使用的 `FROST_LINUX_MAC` 作为第一个地址，RJ-45 接口则使用下一个最后一个八位组作为地址。每个接口在其网络中都需要一个唯一的地址。当 RJ-45 接口没有 IPv4 地址时，Buildroot 的测试初始化文件系统会启动 DHCP 服务来分配地址。其 SSH 服务器支持接收密钥，需要在 rootfs 覆盖层中包含一个名为 `root/.ssh/authorized_keys` 的文件，以启用访问功能。
