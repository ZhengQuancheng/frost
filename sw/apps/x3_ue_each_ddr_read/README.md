# 在 ECC 环境下，X3 DDR 的读取响应

这个 BRAM 应用程序会读取三条冷启动的 DDR 线路。它在两个被标记的加载点分别检查精确的机器加载访问错误，对于每一个错误，使用 `MRET` 来跳过该错误，然后检查返回到第三个加载点的修正后的数据。每次检查完成后，都会保存内存错误单元的 `AXI_RD_ERRS` 和 `AXI_ERR` 值。在第三次读取之后，它会打印出保存的结果以及 ECC 读取器的 UE 报告，这样在捕获间隔结束后，控制台就可以被清空了。请使用下面的独立加载器以及交互式夹具程序。

## 注入路径

X3 块结构设计将 `jtag_axi_ddr` 主设备通过 SmartConnect 路由到 `C0_DDR4_S_AXI_CTRL`，再经由 `0x40000000` 传输到 DDR 数据，数据在零偏移处传输。CPU 的 DDR 端口连接到数据段。ECC 读取器使用控制段进行轮询和 CE 确认操作。 `FI_D0` 在控制偏移 `0x300` 处仅支持写入操作，因此其 DDR 主设备的地址为 `0x40000300`。将 `3` 写入该寄存器会翻转下一个完整 DDR 写入操作中的第一个码字中的第 0 位和第 1 位。将 `1` 写入该寄存器会翻转第 0 位。该寄存器在 ECC 编码后提供一个一次性掩码功能。以下写入操作选择目标行。[X3 块体设计](../../../fpga/build/x3_ddr_bd.tcl) · [AMD PG150 寄存器映射](https://docs.amd.com/r/en-US/pg150-ultrascale-memory-ip/AXI4-Lite-Slave-Control/Status-Register-Map) · [AMD PG150 注入技术](https://docs.amd.com/r/en-US/pg150-ultrascale-memory-ip/Fault-Injection)

在测试之前，请检查生成的控制器，以获取准确的诊断信息。PG150 将 `FI_D0` 描述为依赖于故障注入支持的条件。所检查的 X3 DDR4 v2.2 配置已启用 ECC 功能，并且满足 `ECC_TEST=OFF` 条件。其 AXI 控制模块能够解码 `FI_D0`，并具备写入权限，寄存器组在启用 ECC 检查的情况下才允许写入，控制器会将掩码与编码后的写入数据进行异或操作。保持常规的 ECC 编码和校正模式。通过修正后的读取引导码来验证一次性路径是否正确。[AMD PG150 控制接口](https://docs.amd.com/r/en-US/pg150-ultrascale-memory-ip/AXI4-Lite-Slave-Control/Status-Register-Interface-Block)

## X3 程序

1. 使用一个诊断镜像，其中 `frost` 实例与 `L2_PREFETCH=0` 进行交互。固定参数的绑定点位于 `boards/xilinx_frost_subsystem.sv` 中的 `frost` 实例上。在控制器的 AXI 数据端口以及面向 CPU 的 `S00_AXI` 端口上捕获被接受的 AR 和 R 传输，这些传输分别发生在各自的时钟域中。捕获地址、ID、`ARLEN`、`ARSIZE`、`RRESP`、`RLAST` 以及控制状态位 `ECC_STATUS.UE`。每个接口上的响应 ID 必须与该接口的请求相匹配。面向 CPU 的响应 ID 也必须与固件的 `AXI_ERR` ID 一致。
2. 等待校准、ECC 初始化扫描以及一次干净的轮询。使用选定的硬件目标，以 `fpga/load_software/load_software.py x3 x3_ue_each_ddr_read` 加载 BRAM 镜像。应用程序在 `READY a` 处停止。让加载装置准备好最多 60 秒。检查 DDR 主地址 `0x40000008`、`0x40000000` 和 `0x4000000c` 下的 `ECC_ON_OFF=1`、`ECC_STATUS=0` 和 `CE_CNT=0`。在设置掩码并发送数据写入时，应保持 DMA 和其他 DDR 写入器处于空闲状态。
3. 在新的固定装置上，使用单独的引导线 `0x81030000`。写入掩码 `1`，然后以全对齐的方式写入 `a55aa55a` 个字的线路到 DDR 主设备偏移 `0x01030000`。通过 DDR 主设备读取引导信号，并要求返回原始字 `OKAY` 以及该线路的修正错误报告。在准备三条试验线之前，重新初始化夹具并重复步骤 2。
4. 当 CPU 处于 `READY a` 状态时，请准备以下代码行。对于每一行，将 `FI_D0` 表示为一个 32 位寄存器传输。下一次 DDR 写入是一个对齐的 INCR 突发操作，包含 16 个 32 位 `a55aa55a` 字，写入给定的偏移量。等待操作完成后再准备下一个掩码操作。保持 `FI_D1` 和 `FI_ECC` 的值为零。这些行的第一次读取是 CPU 的加载操作。

   | 线路 | CPU 物理地址 | DDR 主时钟偏移 | `FI_D0` |
   | --- | --- | --- | --- |
   | A | `0x81000000` | `0x01000000` | `3` |
   | B | `0x81010000` | `0x01010000` | `3` |
   | C | `0x81020000` | `0x01020000` | `1` |

5. 依次武装并发送 UART 字节 `abc`。固件会在前一个阶段之后读取每个命令，并输出 `READY a`、`READY b` 和 `READY c`。将控制器的 UE 状态设置为 A 和 B 之间的值，并在捕获数据中验证其数值。需要每个传输拍一个 64 字节的请求，并根据需求进行最终的传输拍操作，其中 `SLVERR` 用于 A，`OKAY` 用于 C。每个响应限制在 65,536 个时钟周期内。允许三个轮询周期加上 4,096 个 CPU 时钟周期来完成报告。从 `READY a` 开始，将活跃的审判限制在时钟内，包括 C 读取及其 CE 证据，经过十次轮询周期加上 1,000,000 个 CPU 时钟。在捕获后收集结果行。
6. 将 UART 输出与镜像中的 `x3_ue_load_a` 和 `x3_ue_load_b` 符号以及面向 CPU 的 AXI ID 进行比较。要求 `AXI_RD_ERRS` 从 0 递增到 1 再到 2，并在 C 之后保持为 2。控制器的 sticky UE 状态允许对两个故障进行单次 polling。记录来自控制器 `CE_CNT` 或 ECC 捕获的 CE 证据。在试验结束后重新初始化 DDR，以恢复三条线路上的有效 ECC。

该控制台用链接的加载点 PC 和捕获的 ID 替换了角度括号中的字段。固件的 `<<PASS>>` 涵盖了其自身的观测数据。X3 流程还需要捕获的控制器响应数据。

```text
READY a
READY b
READY c
A mcause=5 mepc=<x3_ue_load_a> mtval=0x81000000 AXI_RD_ERRS=1 ID=<A> RRESP=2
B mcause=5 mepc=<x3_ue_load_b> mtval=0x81010000 AXI_RD_ERRS=2 ID=<B> RRESP=2
UE reports=1 first=0x81000000
C data=0xa55aa55aa55aa55a AXI_RD_ERRS=2
<<PASS>>
```

`test_x3_ue_each_ddr_read` 仿真是一种验证框架验证。其外部 DDR 响应器提供预期的两个 `SLVERR` 响应、一个 `OKAY` 响应以及一个合成的 UE 报告。针对目标的捕获能够确定控制器实际产生的响应。
