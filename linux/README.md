<!--
   Copyright 2026 Two Sigma Open Source, LLC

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

# FROST Linux

在 Alveo X3 和 VCU118 上，使用未修改的 riscv64 内核运行 Debian 13 系统。OpenSBI 以 S 模式启动内核，内核在 Sv39 分页模式下运行。内核的 initramfs 加载 FROST 网卡驱动程序作为模块，并通过该网卡通过 NFS 挂载根文件系统。如果没有 NFS 根目录，系统会启动一个小型的 Buildroot 测试初始化文件系统。CI 系统同样会在 QEMU 环境下启动这个文件系统。

要设置电路板，请遵循 [Debian 安装指南](../docs/debian_nfsroot.md) 步骤。要构建测试镜像，请参考 [Buildroot 树结构](buildroot-external/README.md) 步骤。

## 启动链与进入状态

```mermaid
flowchart LR
    BRAM[BRAM 启动垫片] --> SBI[OpenSBI 在 DDR 中的实现]
    SBI --> Kernel[Debian 内核]
    Kernel --> Init[Initramfs 加载 NIC]
    Init --> Root[Debian NFS 根目录]
    Init --> Test[Buildroot 测试用户空间]
```

在地址零处的垫片在 M 模式下以 `0x8000_0000` 进入 OpenSBI，其中 `a0 = 0`（hart ID）和 `a1` 指向 DTB。如 [内存映射](#memory-map) 部分所述，打包器将 DTB 放置在有效载荷之后。

该固件是来自 `linux/opensbi` 子模块的 OpenSBI v1.9 通用平台，由 [`opensbi_build.py`](opensbi_build.py) 构建：

- `FW_TEXT_START=0x80000000` 和 `FW_JUMP_OFFSET=0x200000`.
- 一个空的 `FW_JUMP_FDT_OFFSET`，因此 `a1` 中的 DTB 地址保持不变。
- [`opensbi_frost_defconfig`](opensbi_frost_defconfig) 中的驱动程序（ns16550 UART、APLIC、IMSIC 和 CLINT）以及 `FDT_ASSUME_MASK=7`，这使得 libfdt 能够信任打包器的 DTB。

默认情况下，该工具是使用 Bootlin `riscv64-linux-` 工具链构建的，该工具链可以在 PATH 路径中找到，或者也可以在 Buildroot 的输出文件 `linux/build-mmu/host/bin` 中找到。另一个工具链，通过 `FROST_LINUX_CROSS_COMPILE` 或 `--cross` 进行选择，必须是针对 Linux 的，并且需要使用具有 PIE 功能的链接器：OpenSBI 可以链接位置独立的文件。

每次调用都会检查内容标记，以获取配置信息、OpenSBI 版本号、本地源代码编辑内容、[固件补丁](opensbi_frost.patch) 值、构建选项以及工具链的前缀和版本信息。构建过程会使用 `patch` 值将补丁应用到 OpenSBI 源代码的临时副本上。未命中的原始 PMU 事件查询和计数器配置具有相同的事件映射匹配。如果缺少或匹配项不同，则构建结果会输出到空目录中，此时会重新使用已匹配的固件，而无需运行 make 命令。如果 Git 无法识别源目录，每次调用都会从头开始构建，而不会记录可复用的标记。只有空目录、带有辅助标记的目录，以及被识别为 OpenSBI 输出目录的目录可以被替换。 `--out` 的最后一个组件不得是符号链接，其父路径中的链接会被解析。

OpenSBI 以 `satp` Bare 和 `sstatus.SIE=0` 进入 S 模式，将有效载荷放入该模式。它负责处理 SSI、STI、SEI 以及本地计数器溢出（LCOFI）中断，同时还处理未对齐取指、断点、U 模式异常调用以及缺页异常异常。它将 `mcounteren` 设置为所有值（WARL 之后的 0x7FF）、`scounteren=0x2` 和 `menvcfg.STCE=1`，这样 S 模式可以读取每个计数器，而 U 模式则只能访问 `time`。默认情况下，X3、VCU118 和仿真模式会启用 `MISALIGNED_HW`，因此，对缓存的 DDR 数据进行未对齐的加载和存储操作可以在硬件层面完成。当引擎处于禁用状态时，这些访问操作会触发陷阱。对低 BRAM 的错位访问，以及对 LR、SC 和 AMO 的错位访问也会引发问题。OpenSBI 会在 M 模式下处理地址错位的异常，直到内核通过 FWFT 请求将其委托给其他组件处理。该固件能够模拟未对齐的 `FLH` 和 `FSH` 操作，同时还能处理更宽的标量浮点数据的存储和加载。对于被屏蔽的向量访问操作，它每次最多可以复制 128 字节的 `v0` 数据（当 VLEN=256 时，为 32 字节）。全寄存器传输会使用自身的元素计数，并保留调用者的 `vl` 和 `vtype` 寄存器的值，包括在处理重定向的故障时也是如此。OpenSBI 不会模拟低 BRAM 或设备空间中的未对齐元素，并且对于这些未对齐的访问，会报告为非法指令。

<a id="memory-map"></a>

## 内存映射

这些开发板和仿真设备共享相同的主地址范围。VCU118 还配备了一个 1GNIC 以及闪存启动寄存器。

| 范围 | 内容 |
|---|---|
| `[0x0000_0000, 256 KiB)` | 在 Linux 的内存节点之外加载 BRAM。FROST 缓存指令获取和普通的加载操作。存储操作则直接写入 BRAM。代码仅从前 128 KiB 开始运行。调试模块使用 `[0x17C00, 0x18000)`，在页面内绕过数据读取缓存进行操作。 |
| `[0x4000_0000, 0x4003_1000)` | 针对 UART、FIFO、定时器、DMA 测试引擎、内存错误单元、SYSRESET 以及网络功能的原生 MMIO 功能。详见 [软件内存映射](../sw/README.md#memory-map) 部分。 |
| `[0x4000_1000, +0x100)` | ns16550a UART 别名，APLIC 源 1，包含 `reg-shift=2` 和 `reg-io-width=4`，并且控制台波特率为 115200 波特，波特率固定不变。 |
| `[0x4001_0000, +0xC000)` | SiFive CLINT 的别名：`msip` 在 `+0` 位置，`mtimecmp` 在 `+0x4000` 位置，`mtime` 在 `+0xBFF8` 位置 |
| `[0x4002_1000, +0x100)` | 内存错误单元，APLIC 源文件 5，受 `frost_memerr` 驱动程序([设备树绑定](buildroot-external/board/frost/frost,memory-error.yaml))控制 |
| `[0x4002_2000, +4 KiB)` | VCU118 RJ-45 1GNIC，APLIC 源文件 2 |
| `0x4002_3000` 到 `0x4002_3014` | VCU118 SPI 闪存、启动状态及启动 SRAM 寄存器 |
| `[0x4002_F000, +4 KiB)` | SYSRESET：OpenSBI 使用 DT 的 `syscon-reboot` 节点来实现冷启动和温启动的 SBI SRST 请求。`0x7777` 存储单元会复位内核域，并返回到启动地址。 |
| `[0x4003_0000, +4 KiB)` | 受 `frost_net10g` 驱动程序（[设备树绑定](buildroot-external/board/frost/frost,net10g.yaml)）控制的 DMA 协同网卡 |
| `[0x4400_0000, +4 MiB)` | AIA APLIC 采用直接传输和 MSI 传输方式，M 域和 S 域分别位于 `0x4400_0000` 和 `0x4400_8000`，每个域大小为 32 KiB，且每个域都包含一个用于 hart 0 的 IDC。来源 1 到 5 分别是 UART、与可选的 RJ-45 网卡进行或连接的外部引脚、DMA 测试引擎、QSFP 网卡以及内存错误检测单元。 OpenSBI 将所有源地址委托给 S 模式，并禁用 Linux 的 DT 中的 M 域节点。 |
| `[0x4800_0000, +2 MiB)` | IMSIC 设备窗口。机器文件从 `0x4800_0000` 开始，主管文件从 `0x4810_0000` 开始，每个 hart 占用 4 KiB 的空间，每个文件包含 63 个身份信息。 |
| `[0x8000_0000, +DDR size)` | 缓存型 DDR。DTB 标注了该板的 DDR 容量：X3 接口支持 1 GiB，VCU118 接口支持 2 GiB。 |

FROST 没有物理内存保护（PMP）的条目。OpenSBI 会检测 `pmp_count = 0`，将其 M 模式 RAM 标记为 `no-map` 在 `/reserved-memory/mmode_resv*` 中，并禁用传递给 Linux 的 DTB 中的 APLIC 和 IMSIC 节点。 Linux 尊重这些保留权限，但 S 模式代码仍然可以访问固件内存，并直接写入 SYSRESET。仅运行受信任的内核和模块。

[内核检查](#kernel) 需要 `CONFIG_STRICT_DEVMEM=y` 和 `CONFIG_IO_STRICT_DEVMEM=y` 的支持。这些设置会阻止系统 RAM 以及通过 `/dev/mem` 访问的繁忙 MMIO 范围，即使是 root 用户也无法访问这些区域。未被占用的 MMIO 仍然可以访问。这些过滤器不会将 M 模式与内核分离。

SYSRESET 和调试 `ndmreset` 会保留 BRAM 和 DDR，但会丢弃脏的 L1D 和 L2 缓存行。当可用时，Linux 会通过 SBI SRST 请求冷启动和热启动。SBI SRST 并不保证缓存行会被冲刷。为了在复位过程中保留 DDR 缓冲器，需要将其设置为不可重用状态，停止对其写入数据，在每个重叠的 64 字节块上使用 Zicbom 的 `cbo.clean` 指令，并在请求复位之前执行 `fence iorw, iorw` 指令。仅使用 fence 并不能将脏数据写回 DDR。系统中没有用于关闭设备的装置。 SBI 关闭返回了不支持的返回值，因此 Linux 系统在 `poweroff` 处停止了运行。

在 Zicbom hart 上执行 SBI 重启之前，OpenSBI 会清理前 `reg` 个范围，这些范围内最多有八个启用的 `/reserved-memory` 子节点，这些子节点被标记为 `frost,persist-on-reset` 或与 `ramoops` 兼容。固件在启动时保存这些范围，检查它们是否适合存储在 DDR 内存中，并使用 CPU 的 `riscv,cbom-block-size` 来清理所有重叠的块。直接 SYSRESET 存储和调试复位会跳过此步骤。

位于 `syscon-reboot` 上的可选 `frost,flush-l2-bytes` 单元格，用于指定四路 L2 级别的容量，单位以字节表示。该请求要求的逐出次数，是容量的两倍以上，起始值比 DDR 基础值高出 1 MiB。如果固件的大小超过规定的限制，或者扫描时间超过允许的时间，那么 OpenSBI 就会跳过该过程。默认的系统架构中省略了这一步骤。对于必须存储在 DDR 中的数据，应使用明确的保留范围进行管理。

JTAG 和仿真模块在进入 OpenSBI 之前会占用一个数据 BRAM 单元。如果进行复位操作但没有重新加载数据，则会回到该状态，此时仿真模块会在原生 UART 上输出 `Reload BRAM and DDR`，并停止运行。这样可以防止在 `.data` 状态下重复使用 OpenSBI 的启动状态。始终将两张图片一起重新加载，即使使用 `opensbi_smoke` 也是如此。对于 VCU118 闪存启动，幸存的 BRAM ROM 会重新加载 FSBL。FSBL 会在 DDR 地址探测区写入不同的标签，将带有标签的块刷新到 DRAM 中，然后再将其重新加载以检查地址是否发生别名现象。它会重新加载 OpenSBI、DTB 和 U-Boot，并检查每个负载的 CRC 校验码。之后，U-Boot 会执行其配置的启动命令。

PMA 映射图包含五个区域：BRAM、MMIO 寄存器窗口 `[0x4000_0000, 0x4003_1000)`、APLIC 窗口 `[0x4400_0000, 0x4440_0000)`、IMSIC 窗口 `[0x4800_0000, 0x4820_0000)`，以及配置好的缓存 DDR 区域。在这些区域之外的访问，包括设备象限 `[0x4000_0000, 0x8000_0000)` 中的空白区域，会引发精确的访问故障（对于取指、加载或存储操作，故障原因分别为 1、5 或 7），并且故障地址会存储在陷入值寄存器中。在 Sv39 下，标量加载、存储和原子操作会先检查地址转换和页面权限，然后是物理访问权限，最后是对齐问题。裸模式会跳过地址转换步骤。在两种模式下，访问错误都优先于对齐问题，包括使用 `MISALIGNED_HW=0` 的情况。设备窗口允许进行加载和存储操作。 Fetch、AMO、LR 和 SC 分别会向这些窗口发送 1、7、5 和 7 个请求。地图之外的地址永远不会被这些窗口取指到。

镜像打包器将 DDR 的布局如下所示，与 `0x8000_0000` 的偏移量如下：

| 组件 | 偏移量 | 大小与对齐方式 |
|-----------|--------|--------------------|
| OpenSBI `fw_jump.bin` | `+0` | 最多 1 MiB。OpenSBI 在 DTB 中保留了其运行区域。 |
| 内核 `Image` 或其他 S 模式负载 | `+2 MiB` | 2 百万字节对齐 |
| DTB | 位于或高于 `+16 MiB` 以及数据负载末尾的前 2 MiB 边界 | 64 KiB 的插槽，有足够的空间用于 OpenSBI 的就地修复操作 |
| 初始内存文件系统（如有） | 紧接着 DTB 插槽之后 | 必须符合所声明的内存规格 |

Linux 中的 `Image` 在其头部的 `image_size` 处结束，该区域包含 BSS 段，而原始有效载荷则在其文件末尾结束。Linux 将其镜像文件保留到下一个 2 MiB 的边界处，并在此边界处生成一个与预留区域重叠的 initramfs 文件。因此，DTB 文件从该边界处开始，而 initramfs 文件则紧随其后。容量高达 14 MiB 的负载会使 DTB 处于 `+16 MiB` 级别，而 initramfs 则处于 `+16 MiB + 64 KiB` 级别，Debian 内核的容量更大，因此其 DTB 会落在更后面的边界上。

默认情况下，DTB 显示的是 64 MiB，即仿真 DDR 模型的大小，这给 Debian 内核后面的 initramfs 留下了有限的空间。而板载加载则显示的是板的完整 DDR 容量，当仿真模式启用时，会使用 `DDR_MODEL_BYTES` 来表示。打包工具会拒绝那些无法适配的镜像。

## 中断与时间

DT 将 CLINT 连接到 hart 的 `cpu-intc` 端口，用于机器软件中断（原因 3）和机器定时器中断（原因 7）。机器和主管的 IMSIC 文件连接到原因 11 和 9，每个文件有 63 个标识符。每个 APLIC 域都使用 `msi-parent` 链接连接到其 IMSIC 节点，每个源节点有两个中断单元：身份中断单元和级别高中断单元（4 个）。OpenSBI 选择其 `aia-imsic` IPI 设备，并禁用传递给 Linux 的树状结构中的 APLIC 节点和 IMSIC 节点。 Linux 使用 supervisor IMSIC 来处理 IPIs，而使用 APLIC MSIs 来处理有线源。FROST 在复位时锁定 APLIC 的机器和 supervisor MSI 的基址。每个域可以编程其源目标的寄存器，以选择直接传输优先级或 MSI 身份。那些将 `eidelivery` 设置为复位值 `0x40000000` 的程序会继续接收直接的 APLIC 指令。CLINT 寄存器采用双字对齐方式，支持 64 位访问：一个 `ld` 可以原子性地读取 `mtime`，没有 rv32 风格的 hi/lo/hi 循环，并且 8 字节的存储到 `mtimecmp` 也是原子性的。

自由运行的 `mtime` 计数器在默认 `SIM_TIMER_SPEEDUP=1` 下，每 SoC `i_clk` 时间片递增 1。仿真构建可以通过该参数增加递增量。在提供的 Linux 配置中，CPU 和 SoC 以相同的速率运行。该封装器从所选的板和标量或向量构建中获取 DTB 计时器和时钟信号。使用 `--clk` 或 `FPGA_CPU_CLK_FREQ` 来指定时钟源。VCU118 仅接受所选构建的时钟信号。对于具有不同 CPU 频率的 X3 构建，加载器接受 `FROST_CPU_CLK_HZ` 作为时钟源。 UART 的 `clock-frequency` 提供 8250 驱动程序的除数计算所需的数据。DLL 和 DLM 存储并返回已编程的除数字节。无论这些数值如何，发射器和接收器都以 115200 波特的速度工作。由于 OpenSBI 直接处理 `menvcfg.STCE=1`，内核通过 Sstc（`stimecmp`）直接编程制时间，而不是通过 SBI 调用。

<a id="advertised-isa"></a>

## 设备树声明的 ISA

所有配置在 `riscv,isa` 和 `riscv,isa-extensions` 中均会显示 `smstateen` 和 `ssstateen` 信息，包括默认的 X3 构建版本。Smstateen 描述了 FROST 实现的机器控制机制，Ssstateen 则是 RVA23S64 的 Sha 聚合体中的监督组件。H 和 Sha 则没有被显示。详见 [状态启用 CSR 掩码](../hw/rtl/cpu_and_mem/cpu/README.md#state-enable-csrs) 部分。

默认标量配置在 `riscv,isa` 和 `riscv,isa-extensions` 中均显示 `Zfbfmin`。 X3 设备树以及可选的 VCU118 向量设备树（`frost_boot_image.py` 和 `load_software.py` 上的 `--vector`），以及 `boards/vcu118/dts/frost_vcu118_vector.dts` 等节点，通过 Zvbb、Zvbc、Zvdot4a8i、Zve32f、Zve32x、Zve64d、Zve64f、Zve64x、Zvfbfmin、Zvfbfwma、Zvfh 等参数来发布有关 V 的信息，Zvfhmin、Zvkb、Zvkg、Zvkn、Zvknc、Zvkned、Zvkng、Zvknha、Zvknhb、Zvkt、`zvqdotq`，而 `Zvl*b` 长度则足以满足构建过程中 `VLEN` 的要求。向量树列表包含 `Zvl32b`、`Zvl64b` 和 `Zvl128b`，以及对应宽度的 `Zvl256b` 和 `Zvl512b`。X3 和默认的 VCU118 向量树通过 `Zvl256b` 进行标识。对于 VCU118，`frost_boot_image.py --vlen` 和 U-Boot 的 `VLEN` 用于选择 Linux 和闪存设备树的长度。生成的树结构在 `FROST_VECTOR_ZVFH=0` 时省略了 Zvfh，在 `FROST_VECTOR_DOT4=0` 时省略了所有点积名称，在 RTL 开关设置为 `0` 时省略了每个 BF16 令牌（`FROST_ZFBFMIN=0`、`FROST_VECTOR_ZVFBFMIN=0`、`FROST_VECTOR_ZVFBFWMA=0`）。在向量构建中，禁用任一最小值也需要 `FROST_VECTOR_ZVFBFWMA=0`。默认向量树在具有两个或四个 FP 通道的属性中列出了 Zfbfmin、Zvfbfmin 和 Zvfbfwma。在 VLEN 为 256 且采用 Zvfbfmin 的情况下，双通道单元默认会使用专用的 BF16 预读功能。四个通道都使用了适用于相关操作的通用 FP 预读功能。设置 `FROST_VECTOR_BF16_ROLLING=0` 后，ISA 保持不变。在封装时，使用匹配的 RTL 开关。

VLEN 128 和 256 也支持 Zvvmtls、Zvvmttls、Zvvi4i32mm、Zvvi8i32mm、Zvvi16i32mm 以及 Zvvbf16fp32mm。[矩阵交换机](#integrated-matrix-extension) 可以独立选择这些名称，而无需考虑向量 BF16 流水线的情况。

这些构建设置了 `misa.V`，并且具有 `ELEN=64`（在 X3 上还有 `VLEN=256`，而默认的 VCU118 为 `--vector`），或者 `VLEN` 为 128/256/512，而 VCU118 为 `--vlen`。这些条目描述了 Linux ISA 发现的向量功能。在固定的 Debian 7.3 内核中，RISC-V 向量加密功能（`Zvkned`、`Zvknha`/`Zvknhb`、`Zvkg`、`Zvkb`、`Zvbb`）以及无进位 CRC32 功能（`Zbc`）的实现分别位于 `lib/crypto` 和 `lib/crc` 中：`aes-lib`、`ecb-aes-lib`、`cbc-aes-lib`、`cts-cbc-aes-lib`、`ctr-aes-lib`、`xts-aes-lib` 和 `sha224/256/384/512-lib` 是内置的，而 `chacha`、`gcm`（具体实现为 `gcm_base(ctr-aes-lib,ghash-lib)` 到 `tcrypt mode=35`）以及 `crc32-cryptoapi`…… 而 `crc32c-cryptoapi` 则是可加载的模块。 [`crypto_selftest.py`](crypto_selftest.py) 会检查运行内核版本所需的 `/proc/crypto` 自测试集（支持 Linux 6.12 的 `arch/riscv/crypto` 模块以及 Linux 7.3 的 `lib/crypto` 驱动程序）。默认的 VCU118 设备树描述了其标量配置。

`Zvdot4a8i` 扩展的草案（以前称为 `Zvqdotq`）定义了打包的字节点积运算。其 `vdot4a*` 助记符与早期的 `vqdot*` 编码相同。默认情况下，FROST 向量设备树在 `riscv,isa` 和 `riscv,isa-extensions` 中同时列出 `zvdot4a8i` 和 `zvqdotq`，因此软件可以选择使用其中任何一种表示方式。

在 `frost_boot_image.py` 中，使用 `--zvdot4a8i`（别名 `--zvqdotq`）在生成的向量树中同时显示这两个名称。这需要使用 V，并且与 `FROST_VECTOR_DOT4=0` 发生冲突。默认情况下，X3 会选择使用 V。在 VCU118 上，使用 `--vector`。若想从生成的树中省略这两个名称，可以使用 `--no-zvdot4a8i`（别名 `--no-zvqdotq`），或者设置 `FROST_VECTOR_DOT4=0`。

使用 `--dtb` 参数，打包器会检查 hart 0 上存在的每个 ISA 属性。对于向量树，`--zvdot4a8i` 要求每个属性中至少包含这两个名称中的一个，而 `--no-zvdot4a8i` 则不需要包含任何名称。如果没有任何选项可用，那么提供的向量树可以列出任意一种名称、两种名称，或者根本不列出任何名称，除非设置了 `FROST_VECTOR_DOT4=0`，这种情况下就不允许列出两种名称了。标量树必须省略两个名称。在 `riscv,isa` 中，打包器忽略版本，只接受单个字母之后的第一个多字母名称。在 `riscv,isa-extensions` 中，只有名称本身才起作用。

[固定版的 Debian 内核](#kernel) 无法识别该名称，因此 `/proc/cpuinfo` 不会列出点积结果，而 `riscv_hwprobe` 也没有相关的位。在提交 `08c00f2becc85024ef5cb4d705e402bf9a65b0a0` 时，llama.cpp 同样无法识别该名称，其 RISC-V 特征探测仅检查标准的 V 位。

`frost_isa_probe dot4` 以子进程的形式运行 `vdot4a.vv`，并检查其返回的结果是否为 40，以及 `vstart` 的返回值是否为零。使用 `--expect present` 可以强制执行该结果，而使用 `--expect absent` 则可以在点积指令时强制执行 `SIGILL` 的结果（在标量 hart 的初始 `vsetivli` 位置）。默认的 `--expect auto` 模式可以接受两种结果。即使没有设备树公告，执行也可以成功。探测会报告 `dt_zvdot4a8i` 作为 hart 0 的 `riscv,isa-extensions` 的声明，并报告 `hw_zvdot4a8i` 表示执行成功。如果使用了广告名称，则无论哪种模式，都会陷入，且 `dt_claims_zvdot4a8i_but_sigill` 的值为失败。

<a id="integrated-matrix-extension"></a>

### 集成矩阵扩展

在 VLEN 128 和 256 下的向量树会显示 Zvvm 0.9.0 中启用的组，这些组同时存在于 `riscv,isa` 和 `riscv,isa-extensions` 中。这三个组默认都是启用的。而标量树和 VLEN 512 树则不会显示这些组。

| 组 | 设备树名称 | 探测掩模 |
| --- | --- | --- |
| 瓦片传输 | `zvvmtls`, `zvvmttls` | 1 |
| 整数乘积 | `zvvi4i32mm`, `zvvi8i32mm`, `zvvi16i32mm` | 2 |
| BF16 产品 | `zvvbf16fp32mm` | 4 |

`frost_boot_image.py --no-zvvm` 省略了名称。使用 `FROST_LINUX_ZVVM=0` 在 Make 中也能达到相同的效果。[硬件交换机](../fpga/README.md#vector-and-floating-point-switches) 选择固件可以使用的指令。`--zvvm` 需要所有三个组。提供的 DTB 可能会省略支持的扩展。存在的每个 ISA 属性都必须对矩阵名称达成一致，必须排除不受支持的组，并且必须符合列出全部或没有的明确要求。向量 BF16 预读设置不会影响 BF16 矩阵乘积。

运行 `frost_isa_probe zvvm` 可以检查所有四个转移操作以及所有四个计算形式在各自的子程序中的情况。它会检查结果、`fflags`、`vstart` 以及确切的故障处理码，并拒绝那些缺失的指令的调用。在自动模式下，即使某些程序被隐藏，它们仍然可以被执行。对于全部八条指令，使用 `--expect present`，对于没有指令的情况，使用 `--expect absent`，对于部分构建，使用 `--zvvm-mask N` 并汇总该组的值。该套指令包含相应的检查功能。对于 ptrace，探测会记录内核对全宽写入的响应，写入标准的 8 位数据，然后在恢复后检查规范值。所有其他向量上下文情况都会比较完整的 `vtype`，包括上面的字段。

在固定的 Debian 内核中，调试器可以读取进程的向量寄存器，但只能将寄存器中的值写入，且必须清除最高位的 `vtype` 位。在基于 base-vector 和 Zvvm 的内核版本中，内核会拒绝大于 255 的值。

### 其他设备树属性

生成的 DTB 声明了 [实现的扩展和配置文件属性](../README.md#supported-risc-v-extensions)，其中包括 Sstc、Smaia、Ssaia、Smstateen、Ssstateen、Sscofpmf、Sstvala、Svade、Svinval、Svpbmt 和 Svvptc。此外，还包含了 64 字节的 `riscv,cbom-block-size`、`riscv,cboz-block-size` 和 `riscv,cbop-block-size` 以及 `mmu-type = "riscv,sv39"`。用户空间使用 RV64 ELF 和 LP64D ABI。指令集列表包括 Zihintntl、Zimop、Zcb 和 Zcmop。 Svvptc 通知 Linux，当一个 PTE 从无效状态变为有效状态后，它会在有限的时间内对访问者可见，而无需使用 `sfence.vma`，因此内核可以跳过对这些映射更新的同步操作。在存储操作之后的访问操作仍可能出现缺页异常，但可以通过重试来解决这个问题（[订单页面存储](../hw/rtl/cpu_and_mem/cpu/README.md#ordering-page-table-stores)）。其他 PTE 变更保留了其现有的地址转换同步要求。该 FROST 地址转换结构不会无限期保留无效的 PTE：TLB 始终不会安装 V 为空的 PTE， 页表遍历器 通过 L1D 探测来连贯地读取页表，而指令 MMU 每 64 个时钟周期就会更新其故障记录和已完成的拒绝记录。即使是从备忘录中复制并粘贴的拒绝声明，在 128 个时钟内也会被冲刷掉。触发陷阱、xRET 以及 FENCE 级别的完全冲刷也会使备忘录中的条目和裁决失效，包括冲刷边缘上的响应内容。

Svpbmt：当 DTB 列出 `svpbmt` 时，OpenSBI 会设置 `menvcfg.PBMTE`，随后 Linux 会将 `ioremap` 区域映射为 PBMT = IO 的情况，并使用写合并或非一致性 DMA 重新映射技术，将 PBMT 设置为 NC（`_PAGE_IO_SVPBMT`、`_PAGE_NOCACHE_SVPBMT`，由内核的替代方案进行修补）。设备页面已经通过 PMA 进行了无缓存处理，因此每个 MMIO 驱动器的行为与之前相同，在 DDR 上使用的 NC 或 IO 页面则通过 coherent DMA 端口使用已配置的无缓存别名进行传输。加载操作在 ROB 头部进行发射，而存储操作则在总线响应完成后进行。中断和调试会等待一个被接受的 IO 加载操作才能退休。被中断的 NC 内存加载可以在返回时重新执行。[CPU 内存类型描述](../hw/rtl/cpu_and_mem/cpu/README.md) 详细说明了每个物理地址范围的排序方式。VCU118 的别名位于 4 GiB 以上（[VCU118 内存映射](../boards/vcu118/README.md#memory-and-reset)）。对于 4 GiB 及以上的地址空间，前 2 GiB 没有别名。在缓存行视图和未缓存视图之间切换时，需要 `fence iorw, iorw; cbo.flush; fence iorw, iorw` 来表示位置。NIC 的 `dma-coherent` 属性使其正常的 DMA 缓冲区可以被缓存，其 IO 寄存器映射使用 PBMT，而不使用 DDR 别名。在 X3 和 VCU118 上，`/proc/cpuinfo` 在其 `isa` 行中列出了 `svpbmt`。

Ssnpm：DTB 列表中标记为 `ssnpm`，而固定的 Debian `trixie-backports` 7.3 内核支持 `CONFIG_RISCV_ISA_SUPM`，提供用户指针掩码功能(Supm)：`prctl(PR_SET_TAGGED_ADDR_CTRL, PR_TAGGED_ADDR_ENABLE | PMLEN << 24)` 为进程设置 `senvcfg.PMM`，内核授予 FROST 的 PMLEN 中最小的值，即 7 或 16，以覆盖该请求(HWASAN 的 8 标签位被设置为 16)。 U 模式下的加载、存储、AMO、LR/SC 和 CBO 会忽略最高位的 PMLEN 地址位，取指操作以及内核自身的访问操作则不会被屏蔽。`riscv_hwprobe` 会报告 `RISCV_HWPROBE_EXT_SUPM` 的值，而 `/proc/cpuinfo` 会列出 `ssnpm` 的值。 `frost_supm_probe` 执行发现操作，对标记为存储和加载的操作在 PMLEN 7 和 16 处进行标记取消，对系统调用操作进行标记取消，并对标记为存储和加载的操作在禁用标记取消后产生 `SIGSEGV` 错误。

Svnapot：DTB 列表中包含 `svnapot`。当启用 `CONFIG_RISCV_ISA_SVNAPOT` 和 hugetlb 功能时，Linux 会提供 64 KiB 的 hugetlb 页面（`hugepages-64kB`）。工作负载必须分配并映射这些页面，才能使用 NAPOT PTE，普通的启动过程以及提供的 Linux 压力测试工作负载并不会使用这些页面。该处理器会地址转换请求的 4 KiB 页面，因此，一个 64 KiB 范围的地址区域会占用十六个 TLB 条目。Linux 会在每个 4 KiB 页面使用地址围栏来使该范围无效，或者使用覆盖整个地址空间的围栏来实现这一功能。单个地址围栏会删除该页面的条目，ASID 会过滤掉多余的全局条目。

<a id="counters-and-mcounteren"></a>

## 计数器与计数器组件

FROST 将 `cycle`、`time` 和 `instret` 实现为 64 位的 Zicntr CSRs，`time` 读取 CLINT 的 `mtime`。仅适用于 rv32 架构的 `*h` 别名在每种权限级别下都是非法的指令。

在 M 模式下，两个 WARL 寄存器用于门控计数器访问。在 S 模式下，计数器位需要设置在 `mcounteren` 中（0x306），在 U 模式下，则需要设置在 `mcounteren` 和 `scounteren` 中（0x106）。M 模式则 never 使用门控。阻塞访问是一种非法指令（`mcause` 2，`mtval` 指令的位）。

| CSR | 行为 |
|---|---|
| `mcounteren`, `scounteren` | CY、TM、IR 和 HPM3..10 占用第 10 位到第 0 位，第 31 位到第 11 位的值为零，可以忽略这些值的写入操作。这两种状态都复位为 `0x7ff`。 |
| `mcountinhibit` (0x320) | CY 位（第 0 位）、IR 位（第 2 位）以及 HPM3 至 HPM10 位（第 10 位至第 3 位）会使其计数器停止计数。TM 位以及第 31 位至第 11 位的值为零。 |
| `mcycle` (0xB00), `minstret` (0xB02) | 接受完整的 64 位 M 模式写入操作 |
| `mhpmcounter3`-`10` (0xB03-0xB0A), `mhpmevent3`-`10` (0x323-0x32A) | 可回填的 64 位机器计数器。事件字段（第 55 至 0 位）用于选择第 N 个计数器的固定事件，计数器 8、7 和 4 还接受地址转换选择器 16、17 和 18，而计数器 3、6 和 5 则接受缓存回填选择器 19、20 和 21（详见下文）。向量结构可以在所有八个计数器上使用 `0x020..0x02f`。通过性能分析计数器，每个计数器还可以接受 `PerfHpmEventSelectable` 中的 `0x100 + index` 作为索引（参见 [通过 perf 进行性能分析](#profiling-events-through-perf)），任何其他值都会选择零并禁用计数功能。第 63 位到第 60 位是 Sscofpmf OF、MINH、SINH 和 UINH 位，VSINH、VUINH 以及第 57 位到第 56 位则读取为零。 |
| `mhpmcounter11`-`31`, `mhpmevent11`-`31` | 机器模式下的读取操作返回零，写入操作将被忽略。 |
| `hpmcounter3`-`10` (0xC03-0xC0A) | 在 S/U 模式下，只读别名功能通过计数器进行启用。 |
| `hpmcounter11`-`31` (0xC0B-0xC1F) | 在 M 模式下，只读零值，在写入或低于 M 模式时，访问会引发非法指令（`mcounteren` 位 11..31 被硬编码为零）。 |
| `scountovf` (0xDA0) | Sscofpmf：只读模式，访问位 3 到 10。M 可以读取所有位，S 只能读取被设置为 `mcounteren` 的位，U 模式的访问是非法的行为。 |

计数器 9 和 10 用于计数周期，并记录已退休的指令，如 `mcycle` 和 `minstret`，同时支持 Sscofpmf 溢出处理及权限过滤功能。OpenSBI v1.9 在支持 Sscofpmf 的同时，不支持 Smcntrpmf，因此对于这些事件，系统不会回退到固定的计数器。因此，DTB 将 `cycles` 映射到计数器 9，将 `instructions` 映射到计数器 10。

### Sscofpmf

那个 64 位计数值会触发其 `mhpmevent` 位被设置成 1。如果“OF”已经明确指明的話，那麼 `mip.LCOFIP` 位也會被指定为中断号 13。而 `mideleg` 位的第 13 位则被映射到 S 模式下，该位在 `sip`/`sie` 和 `stopi` 中有所体现。LCOFI 的默认优先级最低，低于 STI。 OpenSBI 通过读取 `scountovf` 来检测 Sscofpmf，并委托 LCOFI 处理，同时启动 MINH 和请求的 SINH/UINH 过滤器，内核的 `riscv-pmu-sbi` 驱动程序通过 AIA 的 `stopi` 路径处理溢出中断，读取 `scountovf`，并清除 `sip.LCOFIP`。这就是 `perf record` 和 `perf top` 所代表的机制。指令退休的事件（分支、误预测、指令）计入指令退休时的特权，其他事件则计入它们发生的周期的特权。调试模式被视为 M。Smcntrpmf 未实现，因此固定的计数器 `mcycle` 和 `minstret` 会计入每个特权。

OpenSBI 的 SBI PMU 使用 `mcountinhibit`、`mcycle` 和 `minstret` 来停止、启动和预加载固定计数器，而其特权版本的探测在设置 `menvcfg.STCE` 之前需要 `mcountinhibit`。 OpenSBI 将内核参数 `scounteren=0x2` 传递出去，因此用户空间仅从 `rdtime` 开始，内核决定是否允许直接访问 `rdcycle` 和 `rdinstret`。

用户空间通过 `perf_event_open`（`PERF_COUNT_HW_CPU_CYCLES`，`PERF_COUNT_HW_INSTRUCTIONS`）来计数循环和指令，Linux 则通过 SBI PMU 来实现这一功能。DTB 的 `riscv,pmu` 节点将这两种事件映射到计数器 9 和 10。标准事件则映射了已退休的分支、分支预测错误、ITLB 读取未命中以及 L1D 权限未命中。权限缺失包括需要缓存权限的原子性请求。第 3 到第 10 个原始选择器分别选择分支、误预测、L1 ITLB 缺失、DMMU 遍历请求、L1D 权限缺失、存储-队列容量停顿、循环以及已退休的指令。这两种未命中事件都包括由二级 TLB 处理的请求。选择器 6 统计了在 16 个条目级的 L1 DTLB 及其 256 个条目级的 S1 4 KiB 缓存都未命中的情况下，来自 DMMU 的被接受的标量数据请求，其中包括来自 LR、SC、AMO 以及缓存块操作的请求。 SQ 停顿是后端停顿的一个来源。DMMU 遍历和 SQ 停顿事件仅通过 `riscv,raw-event-to-mhpmcounters` 进行暴露。三个原始地址转换选择器共享这些计数器：计数器 8 上记录了 16 次页表遍历操作产生的繁忙周期，计数器 7 上记录了 17 次 SFENCE.VMA 和 SINVAL.VMA TLB 无效的记录，计数器 4 上记录了 18 次由 CSR 请求导致的地址转换状态刷新操作（任何 `satp` 访问，或任何改变 MPRV 的 `mstatus` 写入操作，以及在 MPRV 被设置时进行的 MPP 操作）。 L1 ITLB 未命中次数与 DMMU 遍历请求（选择器 5 和 6）的总和，统计了指令和标量数据的请求次数，这些请求被转发到二级 TLB 和遍历器，其中统计了二级 TLB 的命中次数，并排除了由 S1 缓存处理的 DTLB 未命中次数。将向量和未对齐访问辅助向量循环的数量除以该总和，可以得到每个请求对应的繁忙循环次数，此时只有那些使用向量的请求者才会产生繁忙循环。因此，分子可以是正数，而分母为零。 CSR 请求的刷新操作可以保留带有 ASID 标签的 TLB 条目。接下来的三个缓存回填选择器：第 3 个计数器进行 19 次 L1I 回填操作（从 L2 中取指 L1I 请求，包括取指提供者的下一行预取操作），第 6 个计数器进行 20 次 L2 需求缺失操作（为 CPU 和 DMA 请求从内存中读取一致性归属节点数据），以及计数器 5 上 21 次 L2 预取未命中（缓存行被 L2 预取器从内存中读取）的情况。通用的 `L1-icache-load-misses`、`LLC-load-misses` 和 `LLC-prefetch-misses` 事件与它们相对应，`perf stat -e r13,r14,r15` 则将它们称为原始事件。计数器会统计其固定事件或替代选择器的情况，因此选择器 19 会替代计数器 3 上的分支操作，而 20 和 21 则替代 DMMU 的遍历请求以及 L1 ITLB 的未命中情况。 L1I 事件统计了取指到的缓存行所进行的分配操作，其中包括后来被丢弃的推测性取指。L2 事件则统计了被接受的内存缓存行读取操作，其中包括返回错误的读取操作。当需求增加时，预取填充操作仍被视为预取事件。零填充操作不会发送任何读取操作，也不会产生任何事件。`LLC-load-misses` 包含指令读取、页表遍历、数据所有权填充以及连贯的 DMA 或 NIC 传输。多个请求共享一次填充操作，则相当于进行一次内存读取。该连贯的 L1D 使其回填缓存行为零，其未命中事件与这些 L2 缓存行读取是分开的。

缓存观察器和 `cpu_ooo` 在 CSR 逻辑采样回填脉冲之前分别对其进行记录。权限过滤会使用该样本时 hart 的模式，包括用于 DMA 流量的模式。因此，在权限转换之前发生的回填可以计入转换之后的模式中。

<a id="vector-events-through-perf"></a>

### 通过性能分析来检测向量事件

向量设备树将原始事件 `r20` 到 `r2f` 映射到 3 到 10 之间的任何计数器，包括使用 `PERF_COUNTERS=0` 的流水线。使用 `perf stat -e '{r9:u,r20:u,r21:u,r22:u,r23:u,r24:u,r25:u,r26:u}' -- ./workload` 来表示经过的用户周期、向量活动以及六个有用的传输拍数。PMU 在观察到的流水线阶段对权限进行采样。在离开该地区之前，先处理掉未处理的工作。[事件表](../docs/vector-pmu.md) 解释了事件的重叠情况，以及传输拍对利用率的影响。

<a id="profiling-events-through-perf"></a>

### 通过 perf 进行性能分析

带有性能分析计数器的构建（`build.py --perf-counters`、`PERF_COUNTERS=1`）会统计 `PerfHpmEventSelectable` 中的事件，这些事件来自 `mhpmcounter3` 到 `mhpmcounter10` 中的任何一个。使用原始选择器 `0x100 + index`，并以 [参考计数器](../hw/rtl/cpu_and_mem/cpu/cpu_ooo/perf/README.md#profiling-events-on-the-hpm-counters) 中的索引作为依据。位于索引 134 到 140 之间的 L2 写回、预取和 DMA 组仅在性能分析内存中可用。不支持的索引会选择零值。HPM 计数器会应用常规的溢出处理和权限过滤。DTB 的 `riscv,raw-event-to-mhpmcounters` 将整个范围映射为一个带掩码的项（`<0x0 0x100 0xffffffff 0xffffff00 0x7f8>`），而通用事件则被映射到这些项上：

| 性能事件 | SBI 事件 | mhpmevent | 计数 |
|---|---|---|---|
| `stalled-cycles-frontend` | `0x8` | `0x102` | 前端气泡周期（分析指标 2） |
| `stalled-cycles-backend` | `0x9` | `0x101` | 分派停顿周期（索引 1） |
| `L1-icache-loads` | `0x10008` | `0x16a` | L1I 访问（索引 106） |
| `LLC-loads` | `0x10010` | `0x172` | L2 访问（索引 114） |
| `L1-dcache-load-misses` | `0x10001` | `7` | L1D 权限缺失（计数器 7，包括存储） |

FROST 的 `mvendorid` 和 `marchid` 的值为零，因此内核的 perf JSON 事件表无法以它们为键，这些事件的名称在 `perf list` 中不存在，而 `perf stat -e r1NN` 则通过代码来计数它们：

```sh
perf stat -e cycles,instructions,stalled-cycles-frontend,stalled-cycles-backend -- ./app
perf stat -e r102,r101,r112,r12a,r12e,r16c,r174 -- ./app
perf stat -a -e r100,r120,r117,r118 -- sleep 5
```

命名事件需要经寄存的 `marchid` 和 `tools/perf/pmu-events/arch/riscv` 条目。如果没有使用性能分析计数器（`PERF_COUNTERS=0`）、`0x100 + index` 代码以及与之对应的四个通用事件（`stalled-cycles-frontend`、`stalled-cycles-backend`、`L1-icache-loads` 和 `LLC-loads`），则这些事件的计数将为零，`L1-dcache-load-misses` 使用第 7 个计数器的固定事件，并且在每次构建过程中都会进行计数。

HPM 的存储管理和事件计数与可选的性能分析计数器是独立的。`frost_stress --counters` 计数器用于统计一个子进程执行固定工作负载的过程，从启动到结束，而启动压力测试负载则会报告其自身工作负载的周期、指令执行时间以及 IPC 差异。

<a id="kernel"></a>

## 内核

[`debian_kernel.py`](debian_kernel.py) 从 snapshot.debian.org 下载 Debian 的 riscv64 内核和头文件，并检查它们的文件大小以及 SHA-256 校验和。如果发生临时传输错误，包括在所有字节传输完成之前就结束传输的情况，则允许在 20 秒和 110 秒后重试两次。在缓存的重新使用以及重新复位时，会检查 `REQUIRED_KERNEL_CONFIG` 中的所有 20 个选项是否都已启用（`=y`）。这些选项包括 APLIC 和 IMSIC 中断、RISC-V 指令集和 SBI 内存管理单元支持、8250 驱动程序及其控制台、设备树串行端口发现、系统复位、网络功能、debugfs 以及 [`/dev/mem` 限制](#memory-map) 选项。该错误报告了所有未命中、禁用或模块化的选项。固定的版本为 `7.3.4+deb13-riscv64`（`7.3.4-1~bpo13+1` 来自 Debian 13 的 `trixie-backports`），快照、软件包版本和校验和都在脚本中有所说明。FROST 以未修改的方式运行该内核，其网络接口和内存错误驱动程序作为单独的模块进行构建。

其子命令 `fetch`、`release`、`image`、`module` 和 `initramfs` 会在标准输出上打印结果，在标准错误输出上显示进度。`module` 和 `initramfs` 的描述在 [驱动模块](#driver-modules) 中有所说明。`FROST_DEBIAN_KERNEL_CACHE` 会覆盖默认的 `linux/debian-kernel` 缓存设置。原生和容器构建可以同时使用缓存，并且不完整的条目会被重新构建。

要切换到新的内核，需要更改 `debian_kernel.py` 中的固定值，重新构建镜像，并在每个板的 NFS 根目录下安装与 [Debian 指南](../docs/debian_nfsroot.md#operation) 中描述的相同的版本。然后重新运行 Linux 启动检查。

使用 `FROST_LINUX_KERNEL` 选择的替换内核必须提供：

| 选项 | 为什么 |
|---|---|
| `CONFIG_MMU`, `CONFIG_ARCH_RV64I`, `CONFIG_64BIT` | Sv39 RV64 内核处于 S 模式。不要设置 `CONFIG_RISCV_M_MODE`。 |
| `CONFIG_RISCV_SBI` | 在 OpenSBI 下运行，并调用 SBI 接口 |
| `CONFIG_RISCV_APLIC`, `CONFIG_RISCV_APLIC_MSI`, `CONFIG_RISCV_IMSIC` | 内置了用于有线中断和 IPIs 的 APLIC MSI 传递机制以及 IMSIC 中断文件。这三种功能都在固定的内核中得到了支持。 |
| `CONFIG_RISCV_ISA_SUPM` | 通过 `senvcfg.PMM` 和 `prctl(PR_SET_TAGGED_ADDR_CTRL)` 实现用户指针掩码(Supm)功能。该功能在固定内核中启用，并由 `frost_supm_probe` 进行验证。 |
| `CONFIG_RISCV_PMU`, `CONFIG_RISCV_PMU_SBI` | 通过 SBI PMU 遍历周期和指令计数器 |
| `CONFIG_RISCV_MISALIGNED` | 在内核接管 FWFT 委托后，处理未对齐的访问操作。通过 `CONFIG_RISCV_PROBE_UNALIGNED_ACCESS` 进行引脚选择，`CONFIG_RISCV_EMULATED_UNALIGNED_ACCESS` 同样有效。 |
| `CONFIG_BINFMT_ELF`, `CONFIG_FPU` | 采用 LP64D 硬浮点运算的 ELF 用户空间 |
| `CONFIG_BLK_DEV_INITRD` | 通过 `linux,initrd-*` 进行外部初始化文件系统。压缩的初始化文件系统还需要其 `CONFIG_RD_*` 解压缩工具，而测试中的初始化文件系统是不压缩的。 |
| `CONFIG_DEVTMPFS`, `CONFIG_TMPFS`, `CONFIG_PROC_FS`, `CONFIG_SYSFS` | 由测试 initramfs 的 inittab 挂载。它自己会挂载 devtmpfs，因此不需要 `CONFIG_DEVTMPFS_MOUNT`（引脚将其设置为未设置状态）。 |
| `CONFIG_SERIAL_8250`, `CONFIG_SERIAL_8250_CONSOLE`, `CONFIG_SERIAL_OF_PLATFORM` | 在 ns16550a 别名上找到了控制台，通过 DT 发现。需要内置这些组件：测试的初始文件系统中没有串行模块。 |
| `CONFIG_OF`, `CONFIG_OF_EARLY_FLATTREE` | 设备树探测与早期控制台（`earlycon=uart8250,mmio32,0x40001000`） |
| `CONFIG_NET`, `CONFIG_INET`, `CONFIG_PACKET` | 用于 `frost_nettest` 的数据包套接字，以及用于 NFS 根节点的 IPv4 地址 |
| `CONFIG_MODULES`，或内置的驱动程序（`CONFIG_NETDEVICES`、`CONFIG_ETHERNET`、`CONFIG_NET_VENDOR_FROST`、`CONFIG_FROST_NET10G`、`CONFIG_FROST_MEMERR`） | `frost_net10g` 驱动程序用于 `frost,net10g` 节点，而 `frost_memerr` 驱动程序用于 `frost,memory-error`。这两个引脚的加载都作为模块处理（[驱动模块](#driver-modules)）。 |
| `CONFIG_DEBUG_FS` | 内存错误驱动程序的手册中包含了清洗文件和自测试文件。由于硬件回归，需要进行自测试。 |
| `CONFIG_NFS_FS`, `CONFIG_NFS_V3` | 内核的 NFS 客户端，对于这两种类型的 [NFS 根节点](#nfs-root) 都是必需的：即使初始化文件系统请求时，内核也会执行挂载操作。这些模块被构建为两个模块，并由初始化文件系统携带。 |
| `CONFIG_ROOT_NFS`, `CONFIG_IP_PNP` (`CONFIG_IP_PNP_DHCP` 代表 `ip=dhcp`) | 仅适用于那些能够从 `ip=` 和 `nfsroot=` 挂载 NFS 根目录的内核。该内核还需要内置的 NFS 客户端和 NIC 驱动程序。而 pin 则不具备这两种功能。 |
| `CONFIG_CGROUPS`, `CONFIG_UNIX` | 系统 d 在 NFS 根目录下有此要求，需要 cgroup v2 层次结构，但不需要特定的控制器（pin 可以启用常用的控制器）。建议使用 `CONFIG_AUTOFS_FS`、`CONFIG_TMPFS_POSIX_ACL` 和 `CONFIG_TMPFS_XATTR`。系统 d 的其他要求以及它推荐的 seccomp 支持都是内核默认设置。 |

测试镜像在 `ipv6.disable=1` 状态下启动：Debian 的内核会启用 IPv6，其自动配置帧会通过网络接口返回，从而导致 `frost_nettest` 的空闲检查失败。在 NFS 根环境下，无法关闭 IPv4 功能，而且当接口处于回环状态时，内核可能会向服务器发送 ARP 请求。 `frost_nettest` 负责捕获界面的每一帧数据，并且只有在数据包计数器、内核发送的帧以及它们的循环副本完全一致时，才会接受这样的帧数据，有关具体规则，请参见 [数据包 README](buildroot-external/README.md)。

<a id="driver-modules"></a>

## 驱动模块

`debian_kernel.py module` 根据固定的内核头文件构建 [NIC 驱动程序](frost-net10g/README.md) 和 [内存错误驱动程序](frost-memerr/README.md)，并检查每个模块的名称以及 `vermagic` 的发布版本与那个内核的对应关系（当 `CONFIG_MODVERSIONS` 启用时，还会检查符号 CRC，固定的 7.3.4 内核会使 `CONFIG_MODVERSIONS` 保持未设置状态，因此 `vermagic` 的发布版本匹配是精确的）。镜像构建是通过 Buildroot 的跨工具链来编译模块的，而独立构建则使用 `FROST_LINUX_CROSS_COMPILE` 或 `--cross`。

`debian_kernel.py initramfs` 会为每个模块添加一个启动脚本，并将它们一起添加到 Buildroot 的 `rootfs.cpio` 中，作为第二个 cpio 归档文件。内核会在第一个归档文件之后解压这个归档文件，因此不需要重新构建 Buildroot。每个脚本在加载其模块之前都会检查 `uname -r`，然后在登录之前打印 `FROST_NET10G_MODULE_PASS <release>` 或 `FROST_NET10G_MODULE_FAIL <reason>`，以及 `FROST_MEMERR_MODULE_PASS <release>` 或 `FROST_MEMERR_MODULE_FAIL <reason>`。`FROST_NET10G_MODULE` 和 `FROST_MEMERR_MODULE` 表示要使用的预构建模块，无需再次构建它们。

对于 Debian NFS 启动方式，需要通过 DKMS 安装网卡驱动程序，并将其包含在 Debian 的 initramfs 中，如 [驱动程序指南](frost-net10g/README.md#an-nfs-root-needs-the-module-in-the-initramfs) 所述。挂载根目录时不需要内存错误驱动程序，硬件回归版本会自行安装并加载自己的驱动程序，而通过 DKMS 安装（[其指南](frost-memerr/README.md)）则会在每次启动时加载该驱动程序。

内存错误驱动程序会为已报告的修正错误地址安排清除操作。其后台巡逻功能会在在线系统 RAM 页面上，每 64 字节行进行一次 8 字节的读取操作，并跳过无法读取的行。有关巡逻设置的详细信息，请参阅 [驱动程序指南](frost-memerr/README.md) 文档。

<a id="nfs-root"></a>

## NFS 根节点

按照 [Debian 安装指南](../docs/debian_nfsroot.md) 步骤来构建并导出 riscv64 根文件系统。Debian 的内核将 NFS 客户端作为模块来构建，并且没有 `ip=` 自动配置机制，因此它会从包含 NFS 客户端和 [NIC 驱动程序](frost-net10g/README.md#an-nfs-root-needs-the-module-in-the-initramfs) 的 initramfs 中挂载根文件系统。该导出功能必须允许从板卡进行读写访问，且不会造成根压缩问题。

`sw/apps/linux_boot` 会读取这些环境变量，这些环境变量会被加载器传递：

| 变量 | 用途 |
|----------|---------|
| `FROST_LINUX_NFSROOT` | 导出为 `<server-ip>:/<path>` 格式。如果仅需要基于生成的 DTB 进行初始化引导，则可以不设置该选项。 |
| `FROST_LINUX_IP` | 内核 `ip=` 值，默认值为 `dhcp`，需要 `FROST_LINUX_NFSROOT` |
| `FROST_LINUX_KERNEL` | 替换内核的绝对路径 `Image` |
| `FROST_LINUX_INITRD` | 替换初始文件系统的最终路径 |
| `FROST_LINUX_DTB` | 编译后的设备树二进制文件（`.dtb`）的绝对路径，该文件是预先打包好的，而非通过生成过程产生的。 |
| `FROST_LINUX_MAC` | 生成的 DTB 中，Primary 10G 端口的 MAC 地址，默认值为 `02:11:22:33:44:55` |

打包器会原封不动地复制提供的 DTB。需要设置 bootargs、MAC 地址、时钟以及该树中的内存节点。在打包 initramfs 时，将 `/chosen` 中的 `linux,initrd-start` 和 `linux,initrd-end` 设置为其打包后的范围。

所提供的 DTB 必须描述一个从 `0x80000000` 开始的单个启用内存块，该内存块位于选定的电路板或模拟器容量范围内。其可用大小限制了打包后的镜像。打包器会检查电路板的兼容性（`frost,x3` 或 `frost,vcu118`）、启用的 hart 0 的向量 ISA，以及计时器和外围设备时钟。没有兼容板的树形结构通过其 RJ45 或启动 SPI 节点来识别 VCU118，而 X3 则通过 Svpbmt 进行识别，但不使用这些节点。当 Svpbmt 识别 X3 时，如果两个节点都存在，那么 ISA 属性必须一致。所选的 initrd 范围必须与打包的 initrd 完全匹配，如果没有 initrd，则不应使用该范围。加载器使用由分阶段 BRAM shim 传递的 DTB 地址来验证预构建的镜像。稀疏的 DDR 镜像必须在 0 和 2 MiB 的偏移位置提供固件和负载数据的入口字。 initramfs 必须在 64 KiB 的 DTB 插槽之后立即开始，并包含从第一个字到最后一个填充字的所有内容。在更换板卡、内存大小或有效载荷后，需要重新生成预构建的镜像。该打包工具会拒绝 OpenSBI 对堆大小的复位请求。

提供给 `frost_boot_image.py` 的每个二进制文件必须非空，即使指定了文件大小。如果不需要初始化文件系统，可以省略 `--initrd`，并将 `FROST_INITRD` 置为未设置状态。对于自定义原始输入，如果实时数据的大小超过二进制文件的大小，则需要提供 `--payload-footprint` 和 `--firmware-footprint`，并将它们以字节为单位进行指定。包括 BSS 区、栈、临时空间以及堆。Linux 镜像头提供了内核的跨域信息。原始二进制文件不包含此类元数据，因此其作者必须检查任何未声明的空间，包括闪存镜像中的空间。固件的大小必须控制在有效载荷下方，且不小于 DDR + 2 MiB。烟雾链接器还将整个负载绑定到其映射的 2 MiB 页面上。

对于 Debian 系统，需要将根设备的 `/boot/vmlinux-<version>` 与对应的 `/boot/initrd.img-<version>` 进行打包。由于硬件回归问题，需要指定特定的发布版本，并自行选择内核和初始化文件系统，具体信息请参阅其 [设置](../docs/debian_nfsroot.md#hardware-regression) 文档。

静态 IP 地址使用 `<client>::<gateway>:<netmask>:<hostname>:<device>:off`，例如 `192.0.2.2::192.0.2.1:255.255.255.0:frost:eth0:off`。共享网络上的每个接口都需要自己管理的 MAC 地址。该工具会拒绝格式错误、多播地址以及全零地址。对于生成的 VCU118 树结构，它通过将主地址的最后一个八位字节加 256 的余数来得出 RJ-45 MAC 地址。如果这会产生一个全零的地址，那么就会使用 `00:00:00:00:00:01`。默认的 RJ-45 地址是 `02:11:22:33:44:56`。

在生成了 DTB 并且设置了 `FROST_LINUX_NFSROOT` 和 `FROST_LINUX_INITRD` 之后，打包器会为 initramfs-tools 的 NFS 启动方式（`boot=nfs`）以及通过 TCP 进行的 NFSv3 挂载操作编写启动参数。

```
earlycon console=ttyS0 boot=nfs root=/dev/nfs nfsroot=<server-ip>:/<path>,vers=3,tcp,hard rw ip=<FROST_LINUX_IP>
```

仅使用 `FROST_LINUX_NFSROOT` 时，打包工具无法打包初始化根文件系统。而使用生成的 DTB 后，内核可以直接挂载根文件系统。为此，需要使用带有 `CONFIG_IP_PNP`、`CONFIG_ROOT_NFS` 功能的替换内核，以及内置的 NFS 客户端和网卡驱动程序。固定的 Debian 内核将 NIC 驱动程序作为模块使用，并且需要 NFS 启动所需的 initramfs。这两种路径都使用 `nolock` 进行挂载，因此文件锁是本地化的，仅限该板卡使用。

在生成的 DTB 且 `FROST_LINUX_NFSROOT` 未设置的情况下，内核会从 initramfs 中执行 `/sbin/init`。替换的 initramfs 必须提供该入口点。Debian 的 initramfs-tools 镜像从 `/init` 开始，并使用 NFS 启动方式。

## 镜像与测试

`sw/apps/linux_boot` 用于构建 FPGA 加载器所写入的镜像：`sw.{mem,txt}` 是适用于低容量 BRAM 的启动层，`sw_ddr.{mem,txt}` 是 DDR 镜像，而 `sw64.mem` 则是用于 64 位数据 BRAM 的以 dword 行形式排列的层。默认情况下，DDR 镜像包含 OpenSBI、固定的 Debian 内核，以及来自 [Buildroot 流程](buildroot-external/README.md) 的测试初始化文件。

在 X3 和 VCU118 硬件上支持 Linux 启动，并在 QEMU 环境下进行了测试。仿真涵盖了 OpenSBI 和定向的裸机测试，但并未包含完整的 Linux 启动过程。在硬件上，[硬件回归](../fpga/README.md#hardware-regression) 从其 NFS 根目录启动 Debian 系统。在 NFS 和镜像覆盖功能未启用的情况下，`fpga/linux_boot_soak.py` 会反复在 X3 和标量 VCU118 上启动测试镜像。

NFS-root 阶段接受 systemd `running`，或者当所有失败的设备都是具有 `Result=resources` 属性的 `session-N.scope` 设备时接受 `degraded`。该阶段还会记录可容忍的 scopes。在丢弃 dentry 和 inode 缓存之后，从 `/dev/shm` 开始执行静态 NIC 回环测试。在链接处于活动状态期间，该测试会打开缓存和载体文件，然后让接口保持关闭状态 65 秒，以使 NFS 的默认目录属性缓存失效。在回环过程中，它会继续读取这些描述符。该 shell 通过测试前打开的文件恢复链接，然后检查 NFS 的写入操作以及同步过程。

CI 在 QEMU 的 `virt` 机器上启动打包后的内核和 initramfs（使用 `ssnpm=true` 作为目标机器），系统内存为 256 MiB。启动过程中同时使用了内置的 OpenSBI 固件和 FROST 的固件。第三种启动方式则使用 FROST 的固件，并且从 `0x8000_0000` 开始，系统内存为 3 GiB。每次启动必须报告模块加载的成功情况，对于每一个 `frost_sigprobe` 变体，从 `v0` 到 `v10` 的顺序中，每个变体对应一个小写 `ok`，还要报告探测完成情况、用户空间压力情况以及 `frost_supm_probe` 次成功，最后还需要显示一个登录提示符。探测会报告每一个选定的结果，如果任何一个变体失败，探测就会失败并退出。 3 GiB 的启动配置还需要 Linux 的 `NODE_DATA` 分配超过 4 GiB。CI 接受干净退出或在登录时达到预期超时时间。其他退出情况、故障令牌以及内核 panic 都会导致检查失败，即使提示符已经出现。发布者在上传之前会检查提取出的 Debian 横幅文件以及所有六个固件文件、内核文件、设备树文件以及初始化文件系统文件。这会检查固件以及 Linux 在 QEMU 上对大量物理内存的使用情况。同时，该检查不会让 FROST 的 RTL 模块、DDR 控制器或网络接口器的流量超过 4 GiB。


<a id="opt-in-rva23-user-state"></a>

### 选择加入的 RVA23 用户状态

该独立的状态指令包使用版本 2 的清单文件的标量启动器。在固定的环境中使用 `python3 tests/rva23_linux.py build --suite rva23_u_state --libc musl --out DIR`。对于 glibc，使用 `--libc glibc --prefix PREFIX --sysroot ROOT` 以及与之匹配的私有根归档文件。运行 `python3 tests/rva23_qemu.py --manifest DIR/build.json --root BASE.cpio --image SHA256_ID --out PAIR`。musl 归档文件为 `linux/build-mmu/images/rootfs-frost.cpio`。固件来自同一个镜像目录。在检查任一路径之前，主机会保留两种状态：子状态、信号以及独立的截止日期标志。使用 `python3 tests/rva23_linux.py verify --suite rva23_u_state --manifest DIR/build.json --records PAIR/on/run.jsonl` 进行重放。另一条路径必须继续与其并存。

每个支持 V 的单元都执行策略、首次使用、可运行的进程转移以及原生信号检查。每个向量镜像在第一个向量指令之后的长度读取时包含所有 32 个寄存器。对于已部署的根节点，检查器使用设备树中最大的 `Zvl*b` 保证来设定预期的镜像大小。对应的 QEMU 配置文件使用 VLEN 256。观察者在唤醒工作进程之前，会先对 PID 进行过滤后的跟踪操作，然后再通过私有的共享 futex 来唤醒工作进程。一次性使用的 V-enabled QEMU 启动方式会暂时禁用标记过的系统调用 ABI，以检查是否出现拒绝情况，然后在矩阵启动前恢复该状态。而 V-disabled 启动方式则使用相同的二进制文件，并且需要精确匹配的第一个非法指令。客户端需要支持 tracefs 功能，并且需要相应的加载器和库集。一个配对的仿真器收据仅适用于那个分阶段的根节点。部署的根节点需要独立的发现和执行证据。默认构建以及版本 1 的执行指令包保持其原始界面。

硬件没有 `v=false` 开关，因此会一次检查一个引导过程中的硬件根节点。指令包目录中需要有一个名为 `pair` 的文件，该文件必须包含恰好 32 个小写十六进制数字，且末尾不能有换行符，否则启动程序会以状态 2 退出。去运行 `./frost_rva23_launch --suite rva23_u_state --manifest ./build.json`，然后使用 `python3 tests/rva23_linux.py verify --suite rva23_u_state --single-boot --nonce DIGITS --manifest DIR/build.json --records RECORDS.jsonl` 检查保存的输出结果。该检查工具需要每个编译单元的所有五个阶段、加载器的测试结果，以及来自客户设备树的时间基准。其 V-off 控制策略阶段中，其子进程在 `AT_HWCAP` 中处于 V clear 状态，而第一个向量字则触发陷阱，同时，`hwprobe` 以及启动器自身的 `AT_HWCAP` 则保持 V 状态。禁用标记检查仅在仿真器环境下才会执行。客机的 C 库和加载器必须使用构建系统根目录中的文件，因为检查器会对比它们的哈希值。

在每次加载器试验中，启动器会在最小化的 C 语言环境（`LC_ALL=C`、`LANG=C`、`PATH=/bin:/usr/bin`）中运行子程序，并启用关闭执行时的捕获描述符和关闭执行时的错误流水线，以确保没有任何额外的描述符穿过 `execle`。预执行设置失败时会生成一个 8 字节的标记数据包（`0x50524501`、`errno`），退出状态为 126，标准输出为静默状态。解释器缺失失败时会生成一个 4 字节的 `ENOENT` 数据包，`sched_process_exec` 事件为零，退出状态为 127，标准输出也为静默状态。未命中的 `DT_NEEDED` 固定点故障要求在错误流水线上输出 EOF（0 字节），有一个与相同 PID 的 `sched_process_exec` 事件相匹配，正常退出状态为 127，标准输出为空，未在 `main()` 处停止，并且精确的 C 语言主文件缺失诊断名称为 `libstatefixture.so`（musl 可能会为固定点符号 `state_ready` 输出额外的 `Error relocating` 行）。每个加载器记录还会绑定私有根阶段文件摘要（`root_files`），以及每个工作控制节点（`checks[i].obs`）的子节点实时 `/proc/<pid>/maps`、`/proc/<pid>/exe`，以及私有根解析后的库哈希到被审计的指令包。

要检查将 `rva23_u_exec` 和 `rva23_u_state` 关联起来的多启动活动，请运行 `python3 tests/rva23_linux.py verify-campaign --campaign CAMPAIGN.json`（添加 `--require-full` 以要求同时启用 `musl` 和 `glibc`）。版本 1 的活动文件包含确切的 `version`（`1`）、`target`、`libcs`、`state_mode` 和 `boots`。 `target` 必须与 `state_mode` 匹配：`x3-rva23-non-h` 只能接受 `single-boot`（对于 `libcs` 中列出的每个 libc，需要两个插槽，`<libc>-1` 和 `<libc>-2`，通过 `--require-full` 可以同时满足 `musl` 和 `glibc` 的需求），而 `qemu-virt` 只能接受 `paired`（需要由 `verify_pair()` 支持的 `<libc>-N` 插槽）。每个启动条目都包含精确的键 `slot`、`libc`，小写的 UUID `boot_id`，32 位十六进制数 `nonce`、`exec`（`manifest`、`manifest_sha256`、`records`、`records_sha256`），以及 `state`（`manifest`、`manifest_sha256`、`audit_sha256`、`records`、`records_sha256`）。其中，`audit_sha256` 将兄弟节点 `audit.json` 与状态清单相关联。在 `paired` 模式下，`state.records` 引脚、`on/run.jsonl` 引脚以及 `verify_pair()` 引脚会验证两条路径的接收结果、锁定状态、日志信息以及控制台回放内容。同时，系统还会检查 `exec`、`on` 和 `off` 是否对 `kernel`、`root` 和 `firmware` 的值达成一致（注意，默认的 `rva23_qemu.py` 仿真器配置文件会设置 `zicbom=false`），因此，一个 `qemu-virt` 活动需要一个满足 X3 衍生出的 `rva23_u_exec` 发现协议的 `exec` 记录。该活动及相关的验证工具会拒绝 manif 中重复的 JSON 键、审计记录、转录数据以及配对的元数据、格式错误的非对象形状、重复使用的引导标签、非 ces、路径、原始摘要或规范解析后的记录摘要、摘要漂移，以及空的转录数据。在成功执行时，会始终打印出一个 JSON 摘要，退出状态为 0，在失败情况下，则输出 1。版本 1 中，`rva23_u_exec` 的转录内容并未嵌入内核 `boot_id`，也并未运行 nonce。因此，将 `exec` 的证据与 `state` 相同的物理启动环境绑定，仍然是捕获协议的责任，不属于独立版本 1 格式的范畴。
