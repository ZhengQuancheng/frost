# X3 ECC 捕获顺序

单独使用这个破坏性诊断工具。它需要一个配备普通 ECC 读取器的 X3 设备，还需要一个本地 JTAG 服务器，并且只能使用其 UART 接口。BRAM 程序会等待命令。只有被命令加载的数据才能读取注入的线路。同时，保持 DMA、其他加载器以及调试工具的闲置状态。从刚刚编程好的镜像开始，使用 BRAM 中的“Hello World”程序。**即使在出现故障时，也需重新编程 FPGA。** 当 CPU 被复位时，被注入的指令和控制器的错误状态仍然保持不变。

## 通过 DDR 主控制器进行注入

首先检查所选镜像的控制器。[PG150 寄存器映射](https://docs.amd.com/r/en-US/pg150-ultrascale-memory-ip/AXI4-Lite-Slave-Control/Status-Register-Map) 和 [故障注入](https://docs.amd.com/r/en-US/pg150-ultrascale-memory-ip/Fault-Injection) 描述了一种条件性注入功能。在生成的 DDR4 2.2 源代码中，检查 FI_D0 在 `axi_ctrl_top` 中的写入解码操作，由 ECC_ON_OFF 控制的启用功能在 `axi_ctrl_reg_bank` 中，以及编码后通过 `mc_ecc_fi_xor` 的路径在 `mc_ecc` 中。 X3 块设计支持 ECC 功能。它不会明确选择注入选项。即使 ECC_TEST 处于关闭状态，也需检查生成的连接。原始数据测试模式可以绕过编码器。如果路径不存在或第一个 CE 出现故障，则停止操作。仅成功进行控制写入并不能证明已经进行了注入操作。

在开放的 X3 会话中使用 [x3_ecc_inject.tcl](x3_ecc_inject.tcl)，此时 CPU 处于 BRAM 中等待，而 DDR AXI 主设备由 `find_ddr_hw_axi` 选择。以下示例为单独的三个读取程序准备了两个 UE 线路以及校正数据的控制机制。

```tcl
source fpga/common/ddr_axi.tcl
source fpga/ddr_ecc/x3_ecc_inject.tcl
set axi [find_ddr_hw_axi]
if {$axi eq ""} {error "Missing DDR master"}
x3_inject $axi 0x81000000 ue a55aa55a
x3_inject $axi 0x81010000 ue a55aa55a
x3_inject $axi 0x81020000 ce a55aa55a
```

该辅助程序在 `0x40000008` 处检查 ECC_ON_OFF。它将在 `0x40000300` 处写入只读的 [FI_D0](https://docs.amd.com/r/en-US/mig/FI_D0?contentId=nQxhK9evu2HdfszB_hMzQQ)，其中掩码为 1 用于 CE，3 用于 UE，或 0 用于清洁操作。将 FI_D1 和 FI_ECC 保留为 0。XOR 操作适用于 **下一次内存写入**，并且会自动清除。没有地址匹配的情况。在 CPU 线地址减去 `0x80000000` 的位置，使用一次传输拍为 16 个 32 位的数据传输，重复给定的字。这样就能得到完整的 512 位控制器字。UE 中发生变化的位都属于第一个 ECC 字。不要通过 JTAG 来读取这些线路。在示例中，在三次加载之后释放等待的 CPU，并保留在第一次和第二次加载之间锁定的 UE。预期会收到两次 SLVERR 响应、一次 UE 捕获以及最后一次修正后的读取。

## 运行捕获检查

使用 PATH 中的原生 FPGA 工具，从仓库根目录运行程序。关闭串行监视器和 [对 FPGA 进行编程](../README.md#programming-the-fpga)。使用列表中的确切 X3 目标以及该设备的 UART。默认的 X3 镜像必须使用与软件版本相同的 CPU 频率。

```bash
./fpga/load_software/load_software.py x3 --list-targets
export X3='<exact X3 target>'
export UART=/dev/ttyUSB3
./fpga/load_software/load_software.py x3 x3_ecc_capture_order --target-exact "$X3"
set -o pipefail
vivado -mode batch -nojournal -nolog -source fpga/ddr_ecc/x3_ecc_capture_order.tcl \
    -tclargs "$X3" "$UART" 2>&1 | tee x3-ecc.log
```

保存日志，包括所有错误信息。在使用 DDR 之前，使用相同的编程命令重新编程。为 294 对阶段连接以及 JTAG 和串行通信预留几分钟的时间。每个 UART 的响应都有五秒的超时时间。脚本在目标识别后以 115200 8N1 的波特率打开 UART。

第一个查询不需要任何计数，且捕获结果为空。一个干净的读取结果必须返回 `a55aa55aa55aa55a`，且不会出现错误。位于 `0x80000040` 的 CE 操作员必须返回相同的数据，显示实时 ECC_STATUS 2 个，原始数据 CE_FFA 和 `0100000000000004`，增加两个计数，发布线路信息，并保持 CE 状态为正常。该程序在加载之前冲刷每一行数据。在分阶段流中，探测地址取决于在冲刷之后发出的 ECC_POLLS MMIO 读取操作。这样可以防止推测性读取导致额外的修正。 CE 流每次轮询时加载一个 DDR 数据，这样主机可以在读取器清除该数据之前先检测第一次错误。主机会重新尝试那些因清除而中断的采样操作，并且需要完全匹配数据。读取器必须在每次稳定的轮询中发布正确的数据。

每个用户设备必须给出关于所加载的、带有请求地址的标签的精确故障原因。内存错误单元必须记录一次读取操作产生的 SLVERR 错误（其中 AXI_ERR 位的 2 到 0 位的值为 4），同时保留响应 ID 的 5 位信息，该信息位于 12 到 8 位之间，其余位均为 0。成功的读取操作没有 AXI 错误记录。CPU 会检查这些数据。脚本记录了 UE 锁存器以及两个捕获半部分，然后通过 JTAG 清除 UE 状态。这允许读取器至少进行三次轮询，以观察 UE 的状态是否处于低电平。参见 [PG150 错误报告](https://docs.amd.com/r/en-US/pg150-ultrascale-memory-ip/AXI4-Lite-Slave-Control/Status-Register-Interface-Block)。

[参考对](x3_ecc_checks.tcl) 覆盖这两组数据，包括两个存储体的位、列和行的进位信息、高半位的行位以及最后一行。对于 X3 x16 组件，字节偏移量在 6 位为组位，在 8 到 7 位为存储体位，在 15 到 9 位为列位，在以上位置为行位。在计算机体系结构中，期望在从第 24 行、第 8 列开始的位 56 中未命中一个字标志 0，且该字标志由三个低零组成，组号为 2，库号为 0。位于 `0xbfffffc0` 的 UE 必须产生原始值 `0100003fff03f807` 和 CPU 地址 `0xbfffffc0`。如果字标志不匹配、字标志缺失或地址被伪造，则会导致稳定性检查失败。

## 解读日志信息

`X3ECC` 回复包含命令、参数、读取结果、陷入情况、MT 值、软件状态、累计的 CE_COUNT、UE_COUNT、AXI_RD_ERRS、AXI_WR_ERRS，AXI_ERR、CE_ADDR、UE_ADDR、ECC_POLLS 以及测得的 CPU 延迟值，均以十六进制表示。“STATUS”指的是对命令的响应状态。 `CTRL` 报告控制器状态、十进制 CE 计数以及首次故障的原始地址。会看到这样的行。

```text
CHECKED clean 0x80000040
CHECKED ce 0x80000040
CHECKED ue 0xbfffffc0
CHECKED CE_CNT 0 -> 127 -> 1 -> 2, CE_COUNT +129
CHECKED split reads, JTAG placement inside reader quartet unconfirmed
X3ECC CHECKS PASS (cycle placement unconfirmed)
```

阈值检查使用了 129 次实际校正后的读取操作。在每次独立的计时试验中，主机将 CE_CNT 初始化为 127 用于 CE/CE，或初始化为 0 用于 CE/UE，让读取器进行观察，然后获取一个新的软件基准值。时钟在轮询之后立即读取 A（`0x80000040`, CE)，而在下一个 262144 时钟周期的等待结束时读取 B（`0xbfffffc0`, CE 或 UE）。请求的偏移量范围从−384 到+768 个时钟周期，以每八个时钟周期为一个步长，并且±4096 为边界值。早期的和晚期的 CE 边界值必须跨越重写区域。两位 UE 守卫都必须完成全面的捕获任务。

| 配对结果 | 结算后的控制器 | 软件差异与状态 |
|---|---|---|
| CE/CE 在计数前读取 | CE_CNT 1 | +2 CE, 0x11, A |
| 重写的 CE/CE | CE_CNT 2 | +2 CE, 0x11, B |
| 在重写窗口期间的 CE/CE | CE_CNT 1 | +1 CE, 0x11, 仅限 A 或 B |
| CE/UE 普通级 | UE 设置，B 已捕获 | +1 个 CE 问题，+1 个 UE 问题，+1 个读取错误，0x37 等级，A 和 B 等级 |
| UE 在 CE 上的清除操作 | UE 清除，使 UE_FFA 为空 | +1 的 CE 值，+0 的 UE 值，+1 的读取错误率，0x15 |
| UE 一个控制器时钟后 | UE 设置，空 UE_FFA | +1 个 CE 错误，+1 个 UE 错误，+1 个读取错误，0x17 |

最后两行要求 UE_ADDR 保持**原值**，且 UE_ADDR_NEW 为零。仅在单独的 CE/CE 扫描中允许丢失计数。若出现 UE 却没有相应的读取错误，测试必定失败。分段读取测试交替使用 A 和 B，先读取 CE_FFA 高半部，再通过 JTAG 清除 CE，最后读取低半部，共重复 32 次。主机分两次读出的高低两部分可能来自不同的值。CPU 会独立检查每次发布的数据，并要求在轮询未发现 NEW 时保持地址不变。

主机无法安排特定的时钟，也无法通过标准的 JTAG 主控制器观察读取器的四次内部操作。`PHASE` 和 `SWEEP` 用于分类观察结果。`UNOBSERVED` 表示所指定的案例仍处于开放状态。`*_candidate` 则与指定的窗口范围一致。为了确认时钟在仪器化镜像上的位置，需要将 ECC 更新的控制器时钟边沿与接受的 CE 状态写入（相同的边沿或+1）进行关联，或者与从 CE_CNT 采样到其重写的间隔进行关联。在分割的情况下，需要在读取器的第一个高值和第二个低值之间有一个被认可的 JTAG 清除操作。请对照日志检查相应的行。如果没有这样的证据，即使所有功能检查都通过，循环位置仍然无法确认。
