# 测试基础设施

本目录的脚本负责运行 FROST 的各类回归测试，包括在 Verilator 下使用 cocotb 仿真 RTL 模块、CPU 和完整程序，将 riscv-arch-test、riscv-tests 和 torture 测试套件的输出与参考结果比对，以及运行 Yosys 综合和 SymbiYosys 形式证明。

下表中的 `test_*.py` 运行器均支持 pytest。使用 `./scripts/frost.py run pytest tests/<file> -v` 运行 `test_vector_reference.py`、`test_fplat_probe.py` 和 `test_yosys_equivalence.py`。表中其余 `test_*.py` 运行器也提供命令行入口。其他测试模块检查仓库脚本和工具，详见[快速检查](#fast-checks)。

在仓库根目录下通过固定版本的 `frost` 镜像运行测试，环境准备步骤见[开发工具](../docs/tooling.md)。AXI 检查器的四态逻辑用例使用[主机上的 Icarus Verilog](#ci-integration)。本机 Vivado 构建和 FPGA 回归测试见 [FPGA 指南](../fpga/README.md#hardware-regression)。

| 测试运行器 | 检查内容 |
|--------|--------|
| [`test_run_cocotb.py`](#test_run_cocotbpy) | 模块级测试平台、定向 CPU 测试和应用程序仿真 |
| [`test_arch_compliance.py`](#test_arch_compliancepy) | 针对 Spike、Sail 和 X3 期望值的架构签名 |
| [`test_riscv_tests.py`](#test_riscv_testspy) | riscv-tests 指令集套件与基准测试 |
| [`test_riscv_vector_tests.py`](#test_riscv_vector_testspy) | 在 Spike 或模拟的内核上生成了自检验的向量指令测试（riscv-vector-tests） |
| [`test_vector_reference.py`](#test_vector_referencepy) | 在 Spike 上以三种向量长度运行向量功能初验程序 |
| [`test_fplat_probe.py`](test_fplat_probe.py) | 在 Spike 上检查标量浮点目标的链接，以及执行吞吐量测试循环前后 LP64D 要求被调用方保存的寄存器 |
| [`test_riscv_torture.py`](#test_riscv_torturepy) | 将随机 RV64IMAFDC 程序的运行结果与 Spike 参考结果比对 |
| [`test_testrig.py`](#test_testrigpy) | 针对 Sail RISC-V 模型的随机指令序列，一次一条指令（TestRIG） |
| [`test_run_yosys.py`](#test_run_yosyspy) | 对可移植版本和 Xilinx 版本进行综合 |
| [`test_yosys_equivalence.py`](#test_yosys_equivalencepy) | 便携性与 Yosys 术语的等价性 |
| [`yosys_slang_equiv.py`](#automatic-frontend-equivalence) | 按实测内存用量分片并限制每个分片的内存，比较变更模块的前端结果，每周执行一次全量比较。 |
| [`test_run_formal.py`](#test_run_formalpy) | 形式验证 |
| [`net10g/`](net10g/README.md) | 独立式以太网 MAC/PCS 仿真与综合 |

cocotb 测试平台、模型和监视器本身都位于 [`verif/`](../verif/README.md) 环境中。

`axil_reg_bridge` 单元测试平台涵盖了在每个选通值下的寄存器写入、整个窗口内的读对对齐、独立的 AW/W 时序、并发的读写操作、响应背压以及复位取消功能。每个字节的偏移量会导致零到三个周期的延迟。 AXI4-Lite 协议会检查不同访问之间以及访问过程中的响应是否已被撤回、已更改或存在重复。当两种响应都被立即接受时，`continuous_writes_allow_pending_read` 会确保一次写入操作成功，等待中的读取操作在第六个周期被接受，并且所有 1,024 次写入操作都已完成。 `soc_axil` 测试平台驱动面向 CPU 的 SoC AXI 端口，以检查两个寄存器组，忽略部分宽存储、错误响应、CPU 背压、读写过程中的子系统复位，以及在指令读取时接受 Debug 模式存储的写地址，且写数据在核心复位清除 Debug 模式后到达时，检查指令镜像一致性。测试平台还会检查无复位的情况，并在 `soc_axil_async_7000` 中运行两种情况的测试，其中使用异步时钟。相同时钟的情况会在 AWVALID 停顿的情况下，将调试模式双向切换。在第一个 AWVALID 周期中，模式决定了存储是否会推送一个镜像，并更新指令副本。在共享和独立的时钟下，测试平台会逐位写入 32 位 MSIP 字的每个比特。它检查另一个别名只返回第 0 位，并且同一位也到达 hart。其公共时钟的 `timer_alias_atomic_rollover` 情况在低字长进位时保持 R 和 B 不变，将加载值与读取捕获时的值进行比较，计算定时器写入脉冲数，并检查在进位时的半写入操作以及高/低/高重试情况。 `soc_axil` 和 `soc_axil_no_cached_tier` 都检查了网卡访问保护机制。`soc_axil_no_cached_tier` 还构建了挂起报告（`ENABLE_HANG_TRIAGE=1`），而 `core_reset_triage_report` 则会在每个字节的首位处复位内核，并检查哪些字节会到达 UART。独立的 `hang_triage` 测试通过 UART 停顿的方式，对两份报告中的每一字节进行了检查，包括保存的计时器字段、PC 字段、实时直方图以及第二次快照之前的延迟时间。 `axi_register_slice` 和 `axil_register_slice` 测试平台会检查所有五个通道上的全速率流传输、停顿以及复位清除情况，而 `soc_ext_plugins` 和 `soc_ext_axil_bram` 则对 `EXT_DMA_PORTS`、`EXTERNAL_MAC` 和 `EXT_AXIL_WINDOW` 在 `soc_top` 上的表现进行测试。两者在复位前都需要进行 CPU 和外部读取地址的握手操作，其中一个握手操作要求所有八个字节都为零，并且在复位后需要成功进行读取回传操作。

`soc_vcu118` 会检查两个网卡窗口、闪存传输以及可执行的 SRAM。它通过 SoC 驱动所有五个中断源，包括每个对共享源 2 的输入，以及一个停顿的 DDR 错误。它检查监督器 APLIC 中的直接声明，在相同的五个活动级别下切换到 MSI，并检查身份、顺序以及选择性重新武装。

`soc_axil` 及其异步变体会检查 CLINT 和本地别名中的字节和半字计时存储、计数和比较时序，以及针对本地寄存器、内存错误寄存器、DMA 寄存器和 NIC 寄存器的窄存储。在常见时钟溢出情况下，时钟也会使调试器在复位时启动，因此较早的镜像完成操作不会泄露到定时器测试中。

相同的目标涵盖了 UART 和 MMIO FIFOs，这些 FIFOs 的内容在复位时仍然保留。`core_reset_input_reads` 和 `core_reset_output_writes` 负责将复位信号一次在一个 SoC 时钟周期内通过 UART、RBR、FCR 和 FIFO 进行传输。在内核复位期间，它们需要稳定的时钟信号，并且在复位后输入的内容应保持为未读取状态。在触发 `rst_core` 的时钟边沿之前进行计数的选通信号必须完成。以 1300 皮秒的时钟频率计算，这包括在时钟进入复位状态之后执行的读取操作。 `core_reset_held_reads` 在 DDR 地址之后阻止了读取操作，在复位结束后每个时钟周期都会释放该阻止，并检查只有复位后发出的读取操作才能获取输入或确认 BREAK 信号。如果采用独立的时钟，则在复位脉冲期间停止 CPU 时钟的情况下，会重复此过程。 `sysreset_keeps_input` 在 SYSRESET 期间检查类型提示功能。`cold_start_strobes` 在第一个时钟边沿之前复位每个选通寄存器。`short_reset_slice_writer` 在分频时钟的每个相位下，通过标记存储队列中的存储操作来触发外部复位，该存储操作位于 DDR 写入操作之后。它在每次复位时释放存储，并且在复位后继续在公共时钟下运行，直到切片写入器重新启动。由复位取消的存储必须返回 SLVERR。其他存储则必须在其操作成功之前完成对指令的复制。

独立的 `axil_checker` 测试平台直接驱动 AXI4-Lite 检查器。它的五个合法轨迹涵盖了独立的 AW 和 W 接受、接受请求后的 B 和 R 背压、停顿的 AR，以及所有五个通道都被保持时的复位情况。单元测试 A 会运行所有五个轨迹。当停顿或断言在接收端翻转一个有效载荷字段时，匹配的断言探测会失败。包装器需要在选定引脚改变后获得来自 `axil_checker.sv` 的精确通道诊断信息。使用这些选项在本地运行合法跟踪和断言探测。

```bash
./scripts/frost.py cocotb axil_checker
./scripts/frost.py run pytest tests/test_frost_signal_visibility.py -k axil_checker -v
```

选择具有节点 ID 如 `tests/test_frost_signal_visibility.py::test_axil_checker_rejects_held_change[aw.addr]` 的单个探测。包装器将 `FROST_AXIL_CHECKER_VIOLATION` 设置为 `channel.field`，并在新的仿真中运行 `axil_checker_violation` 注册表条目。所需的 `negative` CI 作业会运行所有 14 个探测。Fast Python 会检查包装器的诊断匹配情况。

`trap_unit` 检查在交替的 MEIP 和委托的 STI、SSI 以及 LCOFI 下，交替的 SEIP 条件下，MTIP 是否保持稳定。撤回情况则检查提交是否保持关闭状态，以及是否有可能在单个周期重试期间出现中断，导致头异常或 xRET 无法通过。在下一个周期中，他们会检查存活的计时器的原因和处理器计数器，包括通过委托的 SSIP 进行的 MTI。其他情况则会在相反的阶段交替使用更高优先级的级别，在重复重试过程中恢复被撤回的级别，并调整 MTIP 的到达时间，以与武装的 STI 和头部 ECALL 相对比。当 MTIP 首次在 STI 上升时，测试会保持 STIP 处于断言状态，同时 SIE 为清除状态。该测试会检查两个提交保持器以及 S 处理器的 PC 在 STI 之后四个周期时的 MTI 条目。向量化条目测试会针对每个原因检查两个目标，包括低四位地址位的溢出情况。

`mops` 测试平台会执行所有 Zimop 和 Zcmop 变体在 M、S 和 U 模式下的运行，检查依赖的消费者以及未改变的寄存器、CSR 和内存状态，还会检查 `mtval` 中原始压缩编码中预留的邻居节点。它还在不受干扰的情况下运行 LR.D/SC.D 重试循环，每个本地和压缩的 NTL 提示都在 SC 之前立即执行，同时还有 NOP 控制。测试平台将所有 65,536 个输入与规范预言和 Python 预解码镜像进行比较。

`ssstateen_test` 应用程序会检查 M、S 和 U 状态中的所有八个 Smstateen/Ssstateen CSRs，每个 WARL 位，复位状态，所有写入形式，独立的 SE 门，AIA 选择器权限，缺失的 H/高半位以及被拒绝的写入效果。使用 `./scripts/frost.py cocotb ssstateen_test` 来运行该应用程序。 CI 将这一功能纳入了中断处理模块中，涵盖了内存各层级以及 DDR 切换分区。

`cpu_top_writethrough` 中断系列在较早的存储被清除后检查 SSI，在 SRET 或 SIE 启用时保留 SEI 和新的 STI，在排队中的 WFI 或错位 LR.D 之前检查 MSI，以及在 Sstc 定时器翻转时，M 模式计数器溢出优先于 SSI。这些测试会检查已保存的陷入状态、指令退休以及处理器可见的值。

`timer_interrupt_arrival_sweep` 情况在 `cpu_top_writethrough` 中运行。它会在每个周期从前八个状态开始采样 MTIP，直到前驱的指令退休之后继续采样 24 个状态。然后，它要么在触发陷阱时保持 MTIP，要么在两个边缘之后撤销它。未缓存的 SC 情况会保持 LR/ADDI/SC 序列的连续性。加载缓存存储的数据以及破坏性的 MMIO 加载操作导致整个写缓冲区被耗尽，最终空无空位。CSR 写入操作则因一个较早的存储操作而中断。有界存储信用停顿导致积压现象，而所有 AXI 响应仍然处于活动状态。每次运行都会检查由指令退休产生的 `mepc`、计时器 `mcause`、陷入的陷入或撤出进度，以及精确一次的内存和 CSR 效果。

`./scripts/frost.py cocotb cpu_top_vec_ff_irq` 在 VLEN 256 时也会执行这些中断和调试操作。使用 `--testcase` 来选择一种情况，包括其参数后缀或匹配的正则表达式。

| 案例 | 检查项 |
| --- | --- |
| `single_step_vector_store_before_uncached_amo` | 一个阶梯状的向量存储在 ROB 头部以不连续的未缓存 AMO 形式消耗资源。向量互锁机制以及后端处理都出现了阻塞。调试过程中，保存了 AMO 的 PC 值，并且在 DRET 之后，AMO 执行了一次。 |
| `timer_during_uncached_amo` | MTIP 在 AMO 的读取、写入或指令退休过程中到达，可以单独执行，也可以与 haltreq 一起执行。AMO 只会退休一次。同时进行的 halt 操作会获胜，而 pending 计时器会在 DRET 之后开始计时。 |
| `timer_wake_uncached_amo` | MTIP 会唤醒 WFI，并推迟下一次的 AMO 执行。持续不断的请求能够保存 AMO 的 PC 配置。冲刷操作会释放相同的 ROB 条目，但不会发生冲刷现象。 |
| `delegated_interrupt_during_fetch_stall` | 委托的 SEIP 和 STIP 分别保存了第一个 S 模式程序计数器，而 AXI 则保持其取指地址。SRET 在该程序计数器处恢复 S 模式的执行。 |
| `timer_at_full_l1d_store_buffer` | MTIP 指令退休后，存储了所有八条 L1D 存储记录。测试通过排空、十次不同的存储安装以及在 MRET 之后的读取回读来检查指令退休状态。 |

运行 `./scripts/frost.py cocotb control_hazard_storm`，对 `cpu_top` 进行三次 VLEN 为 256 的校验，其中使用了缓存的 DDR 内存，并且处理硬件未对齐的访问情况。

- HPM3 在存储被占用的情况下进行循环计数。当其溢出发生时，主管的 `stimecmp` 写入操作后，LCOFIP 的零到八个循环会被触发。检查两个中断刷新周期、STI 优先级、带有 STIE 掩码下的 LCOFI 回退机制、保存的 PC、向量标志，以及所有四个存储体的连贯读取。
- 一个除法操作会延迟训练有素的循环的执行。统计所有七个活跃的非头部状态中的实际部分冲刷消除情况（操作数检查、掩码读取、移动捕获、活跃掩码、每块捕获、减少和输出）。同时检查较早的标量结果以及错误的路径目标。
- 一个推测性的向量存储会延迟未对齐的加载和存储操作。在辅助进入和分支重定向之前，需要检查 MTIP，并且要丢弃所有推测性访问。前向分支使用静态预测，因此随机的预测器内容无法隐藏重定向操作。陷入状态下的门会等待向量内存被冲刷干净之后，才会开始进行辅助操作。为了通过已经寄存的辅助操作来测试 `S_ORDER`，测试平台仅延迟引擎的完成输入 12 个周期。在此等待期间，MTIP 必须保持待处理状态，直到辅助操作完成。检查返回的 PC 值、每个内存请求以及最后的字节数据。

## 直接外围设备检查

从仓库的根目录运行 `./scripts/frost.py cocotb <key>`。这些命令可以直接编译生产模块，并在没有应用程序的情况下运行。要选择现有固定配置中添加的用例，可以使用 `debug_slice_writer --testcase mixed_write_wrap` 或 `uart_rx_backpressure --testcase frame_timing`。

| 关键 | 边界及所需观测数据 |
| --- | --- |
| `debug_slice_writer` | 在 FIFO 和计数器之间进行混合写入和镜像操作，同时伴随着随机的时钟占用情况。比较每次物理写入操作，并在两次编程操作和两次返回采样之后，检查每个内核端的 `o_all_done` 状态。独立的 4 纳秒和 10.6 纳秒时钟仅执行数字边沿排序操作。硬件仍然需要与相位相关的时钟来操作二进制 `dc_fifo` 指针。 |
| `dma_test_engine_axi` | 通过 AXI4-Lite 配置复制操作。在整行传输和四拍突发传输中分别让 AW 或 W 先到，逐一核对每个选通信号和所选字节。给未使用的读取通道注入干扰值，并轮流覆盖所有 WRAP 起始位置。检查 CTRL、IRQ、已完成的线路、ACK，以及每个 R 位置上的错误是否没有后续请求，还有数据 B 或状态 B。 |
| `uart_rx_backpressure` | 每比特 16 个时钟周期内，将起始相位和比特持续时间调整±1.75%。在同步的停止中点时检查是否有效，避免错误启动和错误停止，并确保在第二个帧中能够保持状态。在正常模式和 BREAK 模式下，在停顿的帧期间进行“准备”和“清除”操作，并进行复位。 |
| `dc_fifo` | 使用时钟深度为 128 的 UART 发送 FIFO 的写入端清除快照。在分频时钟的每个阶段都清除停顿的输出，丢弃任何同时进行的写入操作，并按顺序处理后续的字节。 |
| `uart_tx_min`, `uart_tx` | 在 1 号引脚上执行 8N1 解码，每比特的时钟周期为 699 个时钟周期。从接受过程开始，到停止结束时，连续提供信号、准备信号以及低数据位上的复位，每个周期都需要进行校验。 |
| `jtag_tap` | 在所有 16 种状态下，对 TMS 的所有选项进行复位操作。检查五高复位、指令捕获与安装、所有 32 种操作码、旁路延迟，以及每种状态下每个下降沿之后的 TDO，同时每次数据扫描仅暂停一次并进行一次 DR 更新。 TAP 没有 TDO 输出使能功能，因此共享扫描链上的某个引脚必须增加 1 的值。 |
| `imsic_decode`, `imsic_decode_limits` | 比较每个边缘前后经寄存的 hart、级别和身份。对三个拥有 191 个 ID 的 hart 以及四个拥有 2047 个 ID 的 hart，扫描两种字节顺序和每个 64-ID 边界。拒绝未实现的页面、寄存器以及超出范围的身份。 |

IMSIC 解码器接受合格的字写入操作。其低两位地址位未被使用。通过 SoC 检查访问宽度和对齐方式，使用 `./scripts/frost.py cocotb interrupt_boundaries --testcase imsic_store_lanes` 进行验证。对于互补任意掩码验证以及覆盖运行，使用 `./scripts/frost.py formal --target imsic_priority`。

## 中断与定时器边界

通过 `frost` 的 BRAM 编程端口，`interrupt_boundaries` 测试平台对 RV64 架构的短程序进行加载测试。可以使用 `./scripts/frost.py cocotb interrupt_boundaries` 来运行这些程序，或者选择特定的测试用例使用 `--testcase`。这些测试与 `imsic_csr_test`、`imsic_msi_test`、`imsic_collision_test` 和 `clint_test` 一起，共同构成了完整的测试体系。

| 案例 | 检查项 |
| --- | --- |
| `imsic_page_access_filter` | 存储宽度、错位、AMO 错误以及 M 页和 S 页上的字字节顺序 |
| `imsic_store_lanes` | 每个字节通道、每个半字通道，所有六个未对齐的字偏移量，以及每个特权页面上两种字节顺序的相邻有效存储数据 |
| `imsic_page_read_zero` | 从活跃且未使用的页面中读取零条数据，同时保留所有待处理的记录 |
| `imsic_topei_write_intent` | 注册和即时 CSR 表单、被丢弃的结果以及 U 模式陷入 |
| `imsic_topei_next_access` | 指令退休、文件访问间隔以及请求、清除、禁用或阈值写入之后的下一个获胜者 |
| `imsic_topei_msi_order` | APLIC 源 2 的多个边与 M 和 S 声明相关联，其中包括一个重复的 MSI |
| `imsic_rv64_ireg_exception` | 非法的使用奇数索引的数组选择器、保留的控制项以及缺失的偶数索引元素 |
| `imsic_predecode_producer` | hart 的寄存选择位和 MSI 位图根据它们的二进制输入进行处理 |
| `timer_compare_steps` | 通过循环进行无符号比较、时间重写、受保护的与不受保护的比较更新、已经寄存的 MTIP 以及 hart 的 MIP.MTIP |
| `timer_alias_accesses` | 在半序、符号扩展以及未对齐双字陷入的情况下，对本地和 CLINT 计时器的加载和存储操作 |

`timer_compare_steps_3` 会重新执行比较操作，每次 SoC 边缘触发三次比较，这样即使采样结果未达到相等条件，也能在截止时间内完成比较。除了 `imsic`、`imsic_default` 和 `imsic_limits` 单元测试平台之外，`imsic_predecode_alignment` 还比较了每个级别下 63 个身份的寄存状态、内部解码结果、连续的主机接口、空闲周期以及相关声明。该计划为整个系统的中断和定时器配置提供了 720 秒的时间，而为 IMSIC 对齐测试平台则提供了 45 秒的时间，直到有主机端的测量数据为止。单元测试 C 会执行 IMSIC 对齐和中断边界情况的测试。单元测试 D 则会执行三毫秒定时器情况的测试。

## CPU 错误与调试相关的回归问题

`ma_engine` 检查了一个分割的 SD，其中下层的写入操作成功，而上层的写入操作失败。引擎保持忙碌状态，并报告错误，直到复位为止，无论 hart 是在失败的响应处停止，还是在一个周期后停止，或者继续运行。当两个请求都执行完毕后，两个写入操作都失败时，第一个错误会设置“致命”标志，并保存失败的扇区地址。第二个响应则使两者保持不变。

`cpu_debug_slice_cross_page` 将调试切片放置在 `0x17fe0` 位置。在启用正常缓存功能的情况下，在 `0x17fff` 和 `0x18003` 进行的字节读取必须保留其地址、大小 0 以及缓存位 `0010`。在第二页进行的半字、字和双字读取也需保留其地址和大小，并带有缓存位 `0010`。在默认基础上，`cpu_writethrough_adapter` 会检查在 `0x18003` 处读取的字节是否仍然允许对对齐的 dword 进行填充。`cpu_top_writethrough` 读取最后一个调试字节，并检查向其存储数据是否会导致精确的存储访问错误，同时 `o_fatal_error` 会被清除。要执行第二次调试操作，请运行 `FROST_VERILATOR_EXTRA_ARGS=-DFROST_CPU_DEBUG_BASE=98272 ./scripts/frost.py cocotb cpu_top_writethrough`。

在 `cpu_top_writethrough`、`wfi_wake_before_sc` 和 `wfi_wake_before_amoadd` 中，需要让唤醒定时器中断在排队原子操作之前发生。ADDI 控制也会检查相同的指令退休边界。

<a id="fast-checks"></a>

## 快速检查

[test_smp_order.py](test_smp_order.py) 通过 [SMP Litmus 测试指南](../verif/smp/litmus/README.md) 检查 RVWMO 的Litmus 测试结果以及内存顺序跟踪。

“RVA23 特权属性”的集成测试选择会在两个内存层上分别运行 `rva23_priv_test`、`rva23_vm_test`、[用户空间程序](#rva23u64-userspace-execution)、[`parcel_publish_16_32`](#rva23s64-system-publication)、[`rva23_dma_progress`](#rva23s64-dma-progress)、[`walk_epoch_cross`](#rva23s64-walk-epochs) 和 [`operand_retirement`](#rva23s64-operand-retirement)，并且使用声明的非 H 架构参数。它们的确切结果和覆盖率结果记录在 [`rva23_non_h_tests.json`](../verif/targets/rva23_non_h_tests.json) 中。使用 `./scripts/frost.py cocotb <name>` 运行每个程序。选择具有 `FROST_COCOTB_MEM_CONFIG=ddr` 的 DDR。CSR/陷入情况涵盖了 Sstvecd、Sstvala、Ssu64xl 和 Sscounterenw。地址转换的情况涵盖了 Ssccptr、Svade、Sstvala 和 Svinval 排序，同时使用两层缓存的 DDR 页表。

所测量的权限和转换矩阵涵盖了前两个程序。手动执行的 `x3-vm-ddr` 分片会运行另外两个 X3 测试，分别使用 64 KiB 的 L1I 缓存和 1 GiB 的 DDR 内存模型。这两种情况都会自动选择 DDR 内存。可以通过 `./scripts/frost.py cocotb vm_retry_test` 和 `./scripts/frost.py cocotb rv64ssvnapot_ddr` 分别执行这些测试。 UART 完成标记会触发独立的 [低内存签名检查](../verif/cocotb_tests/vm_signature.py)。目标选择中的 `vm_signature_tests` 部分列出了各个主体。这些测试与上述测量的 CI 矩阵是分开的。

* `vm_retry_test` 是一个 FROST 伴侣。它负责检查 Svade 的修复和重试机制、各级别的连贯操作、所有四个 Svinval 范围、无无效的有限 Svvptc 发布、Svpbmt 别名以及 Ssnpm 权限变更。Supm 覆盖率使用了实际的 U-mode PMLEN 16 方式的向量加载和存储操作。被屏蔽的元素保持未映射状态，完成前缀的更改后，在元素 2 处重新启动。这仅适用于裸机访问行为。Linux 应用程序接口检查仍然保持独立。
* `rv64ssvnapot_ddr` 使用 [RISCV 测试适配器](#test_riscv_testspy)。首先初始化固定的 riscv-tests 子模块及其嵌套环境。

[不含 H 扩展的 RVA23 验证目标检查](../verif/README.md#non-h-rva23-target) 会比较扩展清单、构建默认设置、设备树以及验证配置。即使配置是一致的，已知的覆盖率差距仍然会很明显。

```bash
./scripts/frost.py doctor   # 对 Docker、镜像、子模块以及文件所有权进行只读检查
./scripts/frost.py check    # CI 的 Lint 和 Fast Python 测试任务
```

`check` 会报告两个作业，`--fail-fast` 在第一次失败后会停止。lint 工具可以修改文件，因此之后需要检查工作树。空白修正工具会跳过 `tests/fixtures/*.log` 中的板载 UART 捕获数据，但必须保留其精确的字节数。仅运行快速的 Python 测试：

```bash
./scripts/frost.py run pytest tests fpga/ooc/tests -m "not cocotb and not synthesis and not formal and not slow" -v
```

`test_combinational_reset.py` 读取 `hw/rtl` 的合成视图，但在 `always_ff` 块之外的复位项中会出现错误，而 `combinational_reset_allowlist.txt` 并未列出该复位项，此外，当某个项的术语已消失时，也会出现错误。

`test_prim_twins.py` 对 `hw/rtl` 中的每个 `FROST_XILINX_PRIMS` 块进行 [原始比较注册表](../formal/README.md#primitive-twins) 的校验。所有逻辑块都进行了校验。`NOT_COVERED` 为空，`NON_LOGIC` 记录了属性和内存选择的保护机制。Fast Python 会进行校验，并拒绝无效的条目。运行 `./scripts/frost.py run pytest tests/test_prim_twins.py -m slow` 以在 RTL 的私有副本中测试 LUT 和时钟使能的变异。

`test_smp_model.py` 通过 `g++` 构建 [双 hart 一致性协议模型](../verif/smp/model/README.md)。它遍历所有小型配置的状态，反转每条协议规则，并验证模型中的 README 列表中的结果，同时重新播放合法、重新排序、伪造和损坏的数据包日志。

`test_asic_macro_placement.py` 通过 ASIC 流的源代码、定义、规范化和 Make-expanded 参数来完善 `platform_top`，并在两种 CPU 时钟模式下进行操作。它会检查每个缓存取指数组的 512 个不同行以及 RX 数据包的长度，以便在 ORFS 能够缩小大内存之前完成这些操作。该过程不使用 Yosys 来运行整个流程。请预留几分钟时间进行此检查。当 RAM 封装的内存超过 4,096 位时，如果内存被转换为一个预期包含 SRAM 宏的数组，此时需要指定内存（BTB 的两个 512 行负载镜像及其更新内存列在 [`array_exceptions.txt`](../asic/array_exceptions.txt) 中），当宏的实例数量与 [`asic/README.md`](../asic/README.md#sram-macros) 中的表格不一致时，以及当 [`macro_placement.tcl`](../asic/macro_placement.tcl) 无法选择、放置或容纳该细化过程中发现的所有宏时，该机制就会失效。该脚本中提到了一个数量错误的组，其中使用了旧的四个存储体数据存储器，而不是所需的八个存储体。文中还分别详细描述了归属节点和 L1D 数组以及预测器存储器的情况。该平台测试将钩子的 SRAM 存储内容与 Yosys JSON 层次结构的独立遍历结果进行比较。放置测试以及 PND 后的测试也使用相同的实例进行。这些测试还检查了八个低数据标签、L1D 标签行的顺序，以及对于尺寸过小的低内存和原始回环情况的处理方式，同时还会考虑使用独立的 MAC 时钟的情况。 Post-PDN 的情况包括 L1I 数据列缺失、块名称被重命名或存在重复情况、主块与计数未改变而交换位置、意外出现或缺失的大型包装数组，以及供应绑定错误或缺失。

`test_asic_sram.py` 负责检查宏生成过程，包括信号退出以及完整视图集的发布。`test_asic_flow.py` 则负责检查重试机制、输入和时钟变更、中断的运行过程、报告功能、时钟单位以及路径选择。此外，它还负责检查运行程序是否会拒绝不安全的 NIC FIFO 时钟比率，包括在恢复运行时的处理。它使用小型连接模型来评估 SDC。未命中的 I/O 引用情况包括合并后的寄存器、重命名的寄存器、不同的库引脚名称、双时钟存储器、多个端点、缺失和模糊的端口、空的输入和输出锥体，以及错误的时钟域，其中包括一个宏，其错误的域时钟引脚排序在首位。 Cone 查询强制实施输入/输出方向。所有六个参考端口以及条件复位范围都会与 RTL 进行比对，其中包括单独的 CPU UART 参考。测试包括检查双方向 FIFO 周期限制、NIC 的双向传输、DMI 以及可选的 CPU/SoC 交叉点，还有外部 TAP 复位窗口。复位异常必须同时满足每个选定链中的两个异步控制引脚，不包括具有相同前缀的同级范围。 ASIC 工作流程在合成设计中的固定 OpenROAD 镜像中执行这些查询。查找流程的特定假设记录在 [`asic/README.md`](../asic/README.md#timing-constraints) 中。

<a id="rva23u64-userspace-execution"></a>

### RVA23U64 用户空间执行

四名工作人员在每一层共享该模型。每个程序使用两个 BRAM 引导程序和一个 DDR 引导程序。对于有序签名，将 `FROST_RVA23_EVIDENCE_DIR` 设置为一个新的绝对挂载目录，并为两个层次使用相同的唯一 `FROST_RVA23_RUN_ID`。将目录作为 `--observed` 传递给 `tests/rva23_reference.py`，并附带相应的套件和切片 0。将三个引导目录保持在一起。Replay 会检查层镜像、ELF、工具链、源代码摘要、计时参数、复位身份、有序日志和预测值。一个独立的参考检查仅针对 Spike。启用的向量路径在目标和参考中都有标量 LW 控制。其输入词 `0x9bfee1c4` 必须在 XLEN 消费者中生成 `0xffffffff9bfee1c4`。

| 有序签名 | 记录 | 字节 | 每次启动的循环次数 | Spike 行 |
| --- | ---: | ---: | ---: | ---: |
| rva23_u_state | 19 | 24,632 | 600,000 | 8 |
| rva23_u_mem | 52 | 22,504 | 800,000 | 28 |
| rva23_u_edge | 31 | 13,432 | 1,000,000 | 9 |
| walk_epoch_cross | 15 | 5,280 | 450,000 | 0 |
| parcel_publish_16_32 | 34 | 20,168 | 650,000 | 0 |
| rva23_dma_progress | 8 | 5,544 | 250,000 | 0 |
| operand_retirement | 26 | 22,568 | 500,000 | 0 |

`rva23_u_exec` 用于检查 RV64I 以及由 `VECTOR=1`、`VLEN=256`、`VECTOR_ADVERTISE=1`、`MISALIGNED_HW=1` 和 `ENABLE_CACHED_TIER=1` 定义的 33 个强制扩展。每次运行都使用 64 MiB 的默认 DDR 内存支持。BRAM 映像在复位时启动两次，而 DDR 启动一次。看门狗允许每次启动过程中进行 500,000 次循环操作。其唯一的 `FROST_RVA23_SLICE` 值为 `0`（默认值）。它选择了所有家族及其保护控制。

```bash
./scripts/frost.py cocotb rva23_u_exec
FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb rva23_u_exec
./scripts/frost.py cocotb rva23_cached_memory
./scripts/frost.py run python3 -m pytest tests/test_rva23_u_exec.py tests/test_rva23_linux.py
./scripts/frost.py run python3 tests/rva23_reference.py --suite rva23_u_exec --slice 0 --out /tmp/reference
```

#### 用户陷入并重启检查

在 [`rva23_non_h_tests.json`](../verif/targets/rva23_non_h_tests.json) 中的 `rva23_u_edge` 下的 `bindings` 表将每个家族映射到直接站点，这些站点被称为“伴侣”以及它们所需的观测数据。每个数据应单独收集。BRAM 向量配置文件会检查 X3 所公布的 VLEN 256，包括每个元素宽度上的确切 `vlenb` 和 VLMAX 值。该配置文件使用了 1 GiB 的缓冲区，需要 16 个结果和 12 个非法组。对于 IRQs，要么运行完整的扫描，要么保持两个掩码 `0x038` 和 `0x1c7` 不变。SM 拒绝会导致 Zvksg 部分完成。时间和广泛的向量交叉仍然需要单独的证据。

`rva23_u_edge` 比较每个阶段的第一个陷入点以及两个闭合器。在 `302/3` 中，`vle32ff.v` 加载元素 0–2，并将 `vl` 修剪为 3。检查器验证 FROST 是否保留了 `v8` 中元素 3–7 中的初始值，并独立地拒绝这些元素中的任何一位翻转。 S 校准可以产生多达 16 种不同的计时延迟。只有那些具有部分前缀的加载操作中的计时器，通过毒害源数据进行精确重试，才能完成计时试验。每次启动必须包含 70 次以上的尝试，以原始事件为单位计算。参考检查中仅发现了九种可移植的结果，其中包括两次使用武装半字恢复的操作。

#### 有序的用户内存检查

`rva23_u_mem` 能够区分出 13 个标量辅助重定向情况，这些重定向来自 52 个已保存的 S 陷入和 52 个最终的 M 条目。在 B+29 处的分割 LW 使用了与对齐控制相同的高位字。该检查器会验证所有 64 位结果、所有 18 个选定的 AMO 字、有界 LR/SC 成功情况、缓存控制，以及 SoC 端的两个 DMA 传输和通过一个别名进行的两个 RX 执行。`cpu_top` 的伴随变量 `rva23_cached_memory`、`rva23_parcel_edges`、`rva23_atomic_edges` 和 `rva23_walk_edges` 分别用于选择 X3 的 64 KiB L1I。单独的 `rva23_cached_memory` 选择需要七个通过 DDR 的缓存单元，包括字节干扰检查。这些缓存单元提供外部缓存、DMA、回填和预留功能。

#### 用户执行签名

UART `<<PASS>>` 标记触发对低 BRAM 中 80 条有序记录（22,472 字节）的独立检查，这些记录位于 `0x1c000`。每次启动过程中都必须覆盖尾部数据，执行所需的 ELF 站点及其 U 别名，清除两个插槽中的依赖指令，并传递预期的 S 和 M 异常。该检查器会比较原始结果和受保护的字节，然后针对每个家族注入特定的不匹配情况，再次检查原始数据。对于加载和存储操作，它会检查原始的错位重定向情况、两个已退休的后续处理程序以及全部数据。每个 Zvkt 输入都使用了一个显式的八位掩码，并带有回读功能。选择和拒绝列表存储在 [`userspace_companions`](../verif/targets/rva23_non_h_tests.json) 中。稀疏 DDR 组件通过 DMA 和 AXI 来检查预留干扰、写入顺序、指令发布以及缓存影响。它还逆转了观察到的预留和脏写回结果，以测试外部检查的效果。Spike 命令会在新的输出目录中检查确定性子集。[向量内存情况](#test_riscv_testspy)、[浮点运算检查](#test_vector_referencepy)、[架构测试](#test_arch_compliancepy) 和 [CI 预算](#ci-integration) 描述了互补的覆盖率。功能操作数对会导致延迟、广泛的公开性、进展以及完整的性能参数设定问题。

#### Linux 负载与发现

可选的构建会将一个静态的 rv64gc 启动器、八个负载、它们的对象以及审计信息，以及一个缺失的解释器控制项，以及 `build.json` 写入一个空目录中。默认的 Linux 包和发现程序不会链接这些探测程序。可以使用挂载的输出目录来保存这些文件。

```bash
./scripts/frost.py run python3 tests/rva23_linux.py build --libc musl --out /workspace/build/rva23
```

对于 glibc 根目录，使用 `--libc glibc --prefix <gnu-cross-prefix> --sysroot <matching-root>` 和一个独立的输出目录。将目录复制到一个独立的、匹配的 RV64 Linux 根目录中。如果设备树中缺少引导加载程序版本，则在 `FROST_RVA23_FIRMWARE` 中提供固件标识符。使用在 [`linux/debian_kernel.py`](../linux/debian_kernel.py) 中选定的版本，并启用 V 和 Supm 内核选项。启动器使用 `sha256sum`，即来自 `/proc/config.gz` 或 `/boot/config-$(uname -r)` 的内核配置、CPU 0 及其设备树节点。从复制的目录中在宿主机上运行启动器。

```bash
./frost_rva23_launch --suite rva23_u_exec --manifest ./build.json > run.jsonl
```

将地址转换后的文本放在构建产生的文件旁边，然后运行检查工具。

```bash
./scripts/frost.py run python3 tests/rva23_linux.py verify --suite rva23_u_exec --manifest /workspace/build/rva23/build.json --records /workspace/build/rva23/run.jsonl
```

该检查工具会验证启动程序、可执行文件以及映射库的文件哈希值。对于每个编译器、优化级别和链接形式，该工具需要验证 34 个唯一的行数据以及 C 语言校验和。映射的库必须是构建 sysroot 中的文件，因此，一个包含精简 C 库的根目录，比如打包后的 Buildroot 根目录，需要将这些文件复制到该目录中。

固定内核的默认用户访问策略禁止直接执行 `rdcycle` 和 `rdinstret` 操作，也禁止直接执行 `hpmcounter3` 操作以及 `cbo.inval` 操作。因此，`Zicntr`、`Zihpm` 和 `Zicbom` 行必须在该指令中设置 `SIGILL`，同时内存状态保持不变，`Zicbom` 行则先执行 `cbo.clean` 和 `cbo.flush` 操作。所报告的故障地址必须是指令的偏移量，该偏移量对应于二进制文件中的文件偏移量 0。报告指出这些要求未被满足，而裸机套件则可以从 U 模式运行指令，并获得相应的访问权限。未命中的广告、其他拒绝情况、意外的信号或缺失的加载器证据都使得 Linux 资格认证仍然悬而未决。仅硬件初始化的成功并不能证明 Linux 进程的行为。

使用 `tests/rva23_linux.py verify-campaign --campaign CAMPAIGN.json`（可选与 `--require-full` 一起使用）来验证一个多启动活动，该活动将 `rva23_u_exec` 和 `rva23_u_state` 指令包、摘要、调用方提供的 `boot_id` 标签、非对称密钥、原始数据以及规范化的转录数据唯一性进行关联，同时还会验证非零的已验证记录数量，有关具体的嵌套模式、加载器实时映射规则以及 v1 版本的 `exec` 启动绑定范围，请参见 [`linux/README.md`](../linux/README.md#opt-in-rva23-user-state)。

<a id="rva23s64-system-publication"></a>

### RVA23S64 系统文档

`parcel_publish_16_32` 在相同的计算机体系结构选择、内存层级、复位调度以及 64 MiB 的默认 DDR 内存支持方面，与用户空间程序保持一致。其签名也如上表所示。其机器模式驱动程序会执行 S 和 U 探测，并且每个阶段会记录一条陷入日志条目。 [`rva23_publish.py`](../verif/cocotb_tests/rva23_publish.py) 能够在不使用程序自身计数的情况下，推导出每个结果字以及指令退休的顺序。该程序没有“Spike”行，独立的检查器是其唯一的参考依据。Zifencei 和 Svpbmt 是该程序的主要要求。 Ziccif、Zic64b、Zicbom、Zicboz 和 Zicbop 保留了他们早期的证据，并且只获得了交叉发布的证据以及无副作用的见证数据。[`rva23_non_h_tests.json`](../verif/targets/rva23_non_h_tests.json) 中的 `system_companions` 条目记录了路线、角色、切片、阴性对照以及剩余的空白部分。

Slice 0 涵盖：

- 在存储体的最后一页中，偏移量为 30 和 4094 处有一个对齐的半字，偏移量为 32 和 4092 处有一个对齐的字，位于一个内部页面中。每个位置都被调用了三次。首先通过一个可写的别名将存储体对齐后存储起来，然后设置一个边界，再设置一个局部变量 `FENCE.I`，最后替换第二次调用之前的代码。从对齐的暂存线中获得的连贯直接内存访问副本将在第三个操作之前替换原有数据。每个调用必须恰好在属于自己的地址空间上执行一次，并且链接寄存器、被替换的数据块、其保护块以及暂存的镜像必须与主机模型相匹配。
- 一条跨越两页的两条指令。由于第二页的“执行权限”被移除，取指操作必须在第二页出现页错误，并输出陷入时的数值，而异常指针则出现在第一页。当权限恢复后，重试操作必须成功一次。
- 在页面结束块和内部块中执行冲刷、无效化操作，并将数值置零。对 hart 的读回值、连贯的副本、通过不可缓存的别名进行的读取结果，以及相邻的两个块的值，与脏值模式和基准模式进行比较。别名读取数据通过连贯的入口进入，因此每次操作之后，该数据都会与连贯视图保持一致，包括 `CBO.ZERO` 之后的零值。对 backing 内存的原始写回操作由 `rva23_parcel_edges` 进行验证，其块操作会逐字节比较该内存中的数据。
- 在一个 4 KiB 的叶子节点上，其中一个地址转换的地址经历了从 PMA 到 NC 再到 IO，然后再回到 PMA 的过程，同时也经历了从 IO 到 NC 再到 PMA 的变换。每次变换后，都会将结果与主机字节模型以及物理副本进行比较。一个加载了禁用 PBMT 的负载、一个保留的 PBMT 值、一个位于 NC 内存上的 AMO 以及一个位于 IO 内存上的 LR，必须分别陷入导致原因 13、13、7 和 5 的状态，并且使内存保持不变。
- 一个 U 模式门铃存储在连贯的 RAM 中。在 `fence o,o` 之前有八个有效载荷存储，以及标志存储，其中 `senvcfg` 仅设置为 `FIOM`，这些存储都在 CSR 中，且仅在 `menvcfg` 中。hart 的视图和连贯的 DMA 复制绝不应显示带有旧有效载荷的新标志。
- 在有效的和已撤销的映射上使用 PREFETCH.I、PREFETCH.R 和 PREFETCH.W，而在脏块上使用 PREFETCH.W 时，必须在不引发异常的情况下退休。

`FROST_RVA23_SLICE` 在构建镜像和解析日志时选择程序的切片。CI 仅使用切片 0，没有注册表条目或工作流程设置其他值。切片 1 到 3 是在 DDR 层上的手动运行（`FROST_RVA23_SLICE=n` 与 `FROST_COCOTB_MEM_CONFIG=ddr`），这些操作需要自己的镜像，并且不在 CI 的预算范围内。

- Slice 1 在 U 模式和 S 模式下，在块偏移 0、31、32 和 63 处进行冲刷、无效化操作，并将值置零，其中 `SUM` 被设置为特定值（进行了 32 次试验）。还有九次试验分别通过了 CBZE、CBCFE 和 CBIE，具体在以下三种环境中进行：在 `senvcfg` 模式下采用 U 模式，在 `menvcfg` 模式下采用授予模式，在 `menvcfg` 模式下采用 S 模式，在 `menvcfg` 模式下采用 U 模式，而在 `senvcfg` 模式下仍然采用授予模式。每个操作都陷入了非法指令的陷入，其中指令字被作为陷入值，而脏块保持不变（总共进行了 41 次尝试）。
- Slice 2 在中间级别的 2 MiB 叶子节点和根级别的 1 GiB 叶子节点上分别执行了 PMA、NC、IO、PMA、PMA、IO、NC、PMA 循环（共 16 次试验）。这里未涉及热权限变更的相关内容。
- Slice 3 从 S 模式（组 430）开始启动 DMA 引擎，随后在 `fence w,o` 和 `fence i,r` 之后再次从 U 模式（组 431）开始启动引擎。此时，两个 FIOM 位都处于清空状态，位于 `fence w,w` 和 `fence r,r` 之后，同时设置了 `menvcfg.FIOM`，也位于相同的仅内存边界之后，同时只设置了 `senvcfg.FIOM`，以及位于 `fence iorw,iorw` 两侧的位置（每种模式下共有 4 种变体，总共进行 8 次试验）。只有 U 模式适用 `senvcfg.FIOM`，因此从 S 模式来看，该变体充当了一种控制手段。副本必须等于脏块，而完成屏障必须在引擎报告完成之后才被清除。那些两个 FIOM 位都为 0 的内存仅限读写的操作不会被执行。

```bash
./scripts/frost.py cocotb parcel_publish_16_32
FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb parcel_publish_16_32
FROST_RVA23_SLICE=1 FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb parcel_publish_16_32
./scripts/frost.py run python3 -m pytest tests/test_rva23_publish.py tests/test_rva23_events.py
```

两个测试平台位于普通的 CI 之外，每个测试平台运行一个名为“测试”的程序：

- `./scripts/frost.py cocotb rva23_parcel_edges` 在 `cpu_top` 上运行，使用的是测试平台上的稀疏 AXI 内存。它替换缓存中的数据包，并在 1 GiB 缓存区域的第一个和最后一个字节处对缓存块进行操作，在每次块操作之后，逐字节比较后台内存中的数据：进行冲刷和写回操作，而无效操作和归零操作则保留旧的字节数据，直到后续进行写回操作。它还会检查一个连贯的 RAM 节点是否有门铃指令。默认选择是有边界的。`FROST_RVA23_EDGES_FULL=1` 选择了 38 页，其中包含 988 个包裹竞争操作，以及 50 个块，每个块包含 800 个块操作。那些写入器未在取指窗口内完成的竞争操作会被分组，并单独报告。快速测试会将每个选择结果与预期的页面和块集合进行比较，对每一个偏移量处的每个 parcel 和块操作进行验证，并且对两端的门铃方向也进行验证。
- `./scripts/frost.py cocotb rva23_alias_device` 在 `platform_top` 上运行一个 S 模式程序，使用外部 DDR 存储。对缓存行进行脏读操作后，再对同一缓存行进行 NC 别名读取，结果必须返回存储的双字数据。在机器定时器中断触发时，两个冷别名读取操作被保留在 DDR 从设备处，一个为 NC 类型，另一个为 IO 类型。每次读取都必须退休一次，IO 读取必须到达 DDR 一次，摘要行会说明中断是在请求之前、在窗口内还是在响应之后发生的。然后，DMA 引擎在 START 存储等待被持有的 IO 读取之后，复制被污染的存储。 START 必须在响应之后一次性写入。只有被查询的状态才能从 BUSY 变为 DONE，并且复制的字节数必须等于有序的内存映像。

这些检查会采样物理端口。它们不涵盖多 hart 排序、Linux 或固件发布、无限制的公平服务证明、大叶子节点上的热权限变更，以及超出一个 DMA 通道的别名窗口设备。该内核会大量消耗其存储资源，因此测试表明没有任何东西损坏，也说明不需要使用存储资源。它存储了 FIOM，但没有实际使用它，因此只检查了存储的值以及排序安全性。该程序仅观察连贯的视图。通过冲刷进行原始 DDR 写回，以及 `CBO.ZERO` 在写回之前留在后台内存中的旧字节（实现行为），只有从 M 模式下的 `rva23_parcel_edges` 才能看到。 DMA 启动和 FIOM 门铃检查关注的是已完成的生产者，而不是在启动或标记时刻的存储可见性。IO 和 NC 标量访问并不能仅通过它们的名称来区分，测试平台则确保 IO 读取操作能够成功到达 DDR。在 `FENCE.I` 之前，发布操作总是需要完整的围栏才能完成，因此不存在仅针对 `FENCE.I` 的变体。而且，一旦某个指令执行完毕，就不会再对其进行替换。Spike 没有 DMA 引擎或 PBMT 别名的模型。

<a id="rva23s64-dma-progress"></a>

### RVA23S64 直接内存访问进度

`rva23_dma_progress` 与其他排序后的程序具有相同的陷入机制、内存层级、复位调度以及 64 MiB 的默认 DDR 内存支持，其签名也在上述表格中有所体现。它的机器模式驱动程序会进行探测操作，并且每个阶段会记录一条陷入日志条目。 [`rva23_dma_progress.py`](../verif/cocotb_tests/rva23_dma_progress.py) 能够独立推导出每个结果词、设备事件顺序以及指令退休的顺序，而无需使用程序自身的计数。没有 Spike 行。Sstc 是其主要要求，原子行、预留行和计数器行则保留其原有的记录。 [`rva23_non_h_tests.json`](../verif/targets/rva23_non_h_tests.json) 中的 `system_companions` 条目记录了路线、角色、切片、阴性对照以及剩余的空白区域。

Slice 0 涵盖：

- 一次 DMA 转移。通过虚拟别名来查询一个标志字，该虚拟别名由 hart 从被篡改的页面重新指向新的页面，然后对其进行隔离处理，同时标志字所在扇区中的相邻双字会被破坏。该引擎使用递增模式填充 64 字节，并将一个状态字写入被查询的字段中，一次位于字偏移量 0 处，另一次位于对齐的双字偏移量 4 处。 hart 使用 `AMOOR.W.AQ` 进行轮询，当状态显示时，通过不依赖于该标志的普通加载操作，读取 16 个有效载荷字。负载必须是新的，相邻页面和旧页面保持不变，而且引擎必须在所有数据响应之后，通过其通道一次写入状态。
- 重新启动的 LR。在无效的叶节点上加载的 `LR.W.AQ` 或 `LR.D.AQ` 会导致加载缺页异常。处理程序会映射另一个页面，同样的 LR 会重新启动并再次使用新页面的值。以下 `SC.RL` 成功执行后，旧页面和防护页面保持不变，且故障不会使 LR 退休。
- 中断相遇，分两次重新执行，用于每次延续。该程序将 supervisor 计时器、外部中断以及计数器溢出中断的任务委托给其他组件处理，并通过一个计数的 supervisor 循环来结束 HPM3 的操作。接着，启动一个 DMA 填充操作，其完成会通过 APLIC 和 IMSIC 来触发引擎中断。最后，将 `stimecmp` 置为过去状态，并将所有三个待处理的状态都保留下来，同时将 `SIE` 清零。 `SRET` 然后进入一个被标记的继续流程，一次是从直接的 `stvec` 返回到 S，另一次是从向量化的 `stvec` 返回到 U。这三个中断必须以优先级顺序到达，并且只能在 `SRET` 之后到达。每个处理程序都会一次声明自己的 IMSIC 身份，确认引擎的存在，并判断请求是否失败。处理程序会将 `stimecmp` 写入所有相关位，或者清除 `sip` 位第 13 位，同时让溢出位保持开启状态。这些继续标记每个处理程序都会进行一次声明，而后续的操作则不会倒退。

`FROST_RVA23_SLICE` 在构建镜像和解析日志时选择程序的切片。CI 仅使用切片 0。切片 1 到 3 是需要在 DDR 层上手动运行的任务，这些任务需要自己的镜像，因此不在 CI 的预算范围内。当第一个探测指令在别名处退休时，会执行退休探测，因此，第 1 和第 2 切片（这些切片不执行用户模式探测）会像其他切片一样被检查。DMA 进度和包发布主机测试则检查所选切片的预期值和两个关联布局。

- 传输拍 1 以突发模式重复传输，采用单传输拍进行切换，并在传输结束后进行较为宽松的 `LW` 轮询，随后进行 `FENCE R,R` 轮询（共 4 次尝试）。
- Slice 2 在故障发生与成功尝试之间重新启动 LR，并使用与地址和 ASID 相关的 `SFENCE.VMA` 进行修复操作（共进行 4 次尝试）。
- Slice 3 会延迟 IMSIC 的传递，延长计时器的时间，使用用户延续机制，并运行一个直接 APLIC 双胞胎，该双胞胎通过 `CLAIMI` 方式传递数据，同时 IMSIC 文件为空（进行了 4 次尝试）。

```bash
./scripts/frost.py cocotb rva23_dma_progress
FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb rva23_dma_progress
FROST_RVA23_SLICE=1 FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb rva23_dma_progress
./scripts/frost.py run python3 -m pytest tests/test_rva23_dma_progress.py
./scripts/frost.py cocotb rva23_atomic_edges
```

`rva23_atomic_edges` 不在普通的 CI 范围内，它使用测试平台对 `cpu_top` 进行名为“测试”的操作，同时利用测试平台上的稀疏 AXI 内存。在进行了 Sv39 别名更改之后，它能够将有效载荷和标志在 hart 与一致性对等节点之间双向传输，且传输过程发生在一致性 DDR 的每对对齐双字之间。该标志可以是低字、高字或整个双字，hart 通过 `AMOXOR.RL` 来释放它，或者通过 `AMOOR.AQ` 来读取它。对等方会同步 hart 或等待其完成，并且所有被观察到的对都必须在 Python 枚举的合法历史集合中。它还通过修复的别名运行 `LR.W` 和 `LR.D`，抑制包含 `SC` 的线路，在第一个 `SC` 之前从对端写入一个重叠的字节，并且需要重新尝试一次，在重试时写入一个新字节，成功一次，并且重试次数有限。默认选择是有限制的，`FROST_RVA23_EDGES_FULL=1` 则添加了错开的起始点，日志的结尾处会显示确切的执行次数。

这些检查涵盖了一个 hart 和一个 DMA 引擎。它们并不涵盖多 hart 的排序或公平性、其他引擎模式或长度，以及更宽的中断优先级和阈值组合。缺页异常的修复仅由程序执行，测试平台从已修复的状态开始。 Spike 没有 DMA 引擎、APLIC 或 IMSIC 的模型。

<a id="rva23s64-walk-epochs"></a>

### RVA23S64 代次

`walk_epoch_cross` 与其他 RVA23 程序具有相同的 CI 选择、内存层级、复位调度以及 64 MiB 的默认 DDR 内存支持，其特征在上述表格中有所体现。在每次测试之前，其机器模式驱动程序会重新构建一些小型的 Sv39 表格，执行一次 S 或 U 探测，并记录每个阶段的一个陷入日志条目。 [`rva23_walk_epoch.py`](../verif/cocotb_tests/rva23_walk_epoch.py) 保留了自己对每一个表和代码垫的二进制镜像，通过独立的 Sv39 模型进行地址转换，使用 Svnapot、Svade 和指针掩码技术，模拟每一个陷入的状态更新和返回操作，并检查每一个被标记的探测点的指令退休顺序。该程序自身的文本仅与该结果进行比较。没有“Spike”行，独立的检查器是唯一的参考依据。Ss1p13、Svbare、Sv39、Svade、Ssccptr、Sstvecd、Sstvala、Svinval、Svnapot、Ssnpm 和 Ssu64xl 是其主要要求。 C、Zicsr、V 和 Supm 保留了他们之前的证据。[`rva23_non_h_tests.json`](../verif/targets/rva23_non_h_tests.json) 中的 `system_companions` 条目记录了路线、角色、切片、阴性对照以及剩余的空白部分。

Slice 0 是 CI 使用的默认有限范围，涵盖以下内容：

- Bare、Sv39 根 A、根 B，以及根 B 在根 A 的 ASID 失效后的状态，然后再回到 Bare 的状态。每次进行更改后，第一条指令之后必须执行一次数据读取操作，并且还需要从新的地址转换版本中取指。这三个视图可以通过它们的代码标记和数据来区分。
- MODE 9 和 10 的指令从 Bare 和 Sv39 中取到 `satp` 中，其 PPN 和 ASID 各不相同：没有例外，旧的 `satp` 会保持不变地被读取回来，旧的映射仍然用于取指和数据传输。合法的 MODE 0 和 8 的写入指令会返回带有九个 ASID 位和 44 个 PPN 位的指令。
- 在 `0x401f0000` 处的一个 L0 表的第 496 至 511 个条目中，有一个 64 KiB 的 Svnapot 组，其普通邻居位于下一个表的 `0x40200000` 处。第一个、最后一个以及相邻页面被读取为指令、标量以及四元素向量数据，然后每个子页面被读取（低四位 VPN 位替代 PPN 的八位二进制数）。该组存储在第二次全局无效时和第二次 VA 与 ASID 无效时被替换为第二个区域存储，每次更改时都会进行有序存储，并且每个更改后都会有一个局部的 `FENCE.I` 标记。然后，每个子页面都会被重新读取。这十六个新的条目会与模型进行比较。
- Svade：设置 `menvcfg.ADUE` 时读取的值为零。在所有十六个条目上执行加载操作后存储操作，会导致每个条目的值保持不变，从而产生 13 或 15 的结果。经过一次一致的修复和无效化处理之后，相同的指令再次执行时，只会产生一次效果。
- 用户发生加载错误，出现一个较晚的非法指令（`0xfedcba8b`），并且在两个被委托的陷入之间，M 收到了一个未委托的 ECALL 请求。M 检查 S 陷入的 CSRs，安装一个准备好的替代根地址，然后返回。S 失效后，`SRET` 重新尝试加载操作，此时必须恰好读取一次新的页面。程序首先报告较早的故障，即 ECALL，随后是较晚的陷入，还有哨兵 `0x89abcdef01234567`，以及每次陷入和返回后状态字的信息。
- 一条包含两个部分的指令，其中第二部分的加载权限为无，一条从 M 到 M 的 `MRET` 操作，同时保留 `MPRV`，一条仅由监督程序访问的页面的用户加载操作，发生在两次有效访问之间，以及一次在根更改之后进行的标记加载操作，该操作具有 PMLEN 7，并且进行了掩码处理。

第 1 至第 3 个切片是手动进行的、仅使用 DDR 的运行，这些运行是通过 `FROST_RVA23_SLICE` 选项选定的。它们与第 0 个切片共享程序、检查器以及记录布局，并且不会对普通的 CI 产生任何影响：

- 第 1 个切片（共 13 条记录）。在 ASIDs 0 到 511 的范围内，以及在使用原始 ASIDs `0xfe01` 和 `0x8002` 的情况下，root A、root B 和 root B 会被重新分配，其中，高于 9 的位必须被读取为 0，每个条目后面都跟着一个 `SFENCE.VMA`，这个编号代表了新根节点的 ASID。十个用户加载分别覆盖了正半部分的最后一个双字（`0x3ffffffff8`）、负半部分的第一个双字（`0xffffffc000000000`），以及地址空间的最后一个双字，这些加载通过三级链进行传输，其中两个非规范的邻居地址（`0x4000000000`、`0xffffffbffffffff8`）在忽略符号扩展的情况下可以进行转换，而 VA 0 则位于仅由监督程序管理的千兆页面之下，以及一个 1 GiB 的叶子节点和一个 2 MiB 的叶子节点，两者都进行了对齐处理，同时也进行了未对齐处理。
- Slice 2（17 条记录）。由 16 个操作数组成的 64 KiB Svnapot 替换方案，适用于 Slice 0，其运行范围从区域 A 到 B，再从 B 回到 A，支持八种无效化形式：`SFENCE.VMA`（无操作数）、地址、ASID 以及两者的组合，还有 Svinval 括号形式 `SFENCE.W.INVAL`、`SINVAL.VMA`，它们也支持相同的四种操作数选择，以及 `SFENCE.INVAL.IR`。 Svinval 的词汇以编码形式呈现。在每次验证失败后，第一个、最后一个以及相邻的页面，以及所有十六个子页面都必须来自新的区域。最后一次对哨兵页面的加载，为验证框架提供了处理引导过程所需的指令退休信息。
- Slice 3（24 条记录） 每个标志变体通过 4 KiB 的叶子节点进行一次加载：RSW 1 到 3 被忽略，访问清除操作（属于 Svade 错误），脏清除操作（加载不需要 D 操作），仅写入操作，仅执行操作，没有 U 位，无效，每个保留位 54 到 60 单独使用，PBMT 3，N 在 PPN 上设置，且 PPN 的低四位不是 `0b1000`，支持读写执行和读写执行操作。然后有四个带有标签的加载项，PMLEN 为 7 和 PMLEN 为 16，每个加载项都包含一个全 1 标签和一个交替标签。

这些命令是：

```bash
./scripts/frost.py cocotb walk_epoch_cross
FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb walk_epoch_cross
FROST_RVA23_SLICE=2 FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb walk_epoch_cross
./scripts/frost.py cocotb rva23_walk_edges
./scripts/frost.py run python3 -m pytest tests/test_rva23_walk_epoch.py tests/test_rva23_walk_events.py
```

一个测试平台位于普通 CI 之外，用于运行一个名为 `./scripts/frost.py cocotb rva23_walk_edges` 的测试。该测试在 `cpu_top` 上运行，使用测试平台上的稀疏 AXI 内存，并从 [`rva23_walk_events.py`](../verif/cocotb_tests/integration/rva23_walk_events.py) 获取其程序和所有 oracle。页表项位于 `0x80000000` 和 `0xbffffff8` 处，分别是连贯 DDR 的第一个和最后一个双字，作为根、中间和叶子项。同时，每个取指、标量加载和四元素向量加载都会经过该页表项。在 18 张发布的图片中，hart 使用一个未对齐的脏存储来存储新条目，并且没有进行缓存块操作，就出现了 `SFENCE.VMA` 的情况。因此，页表遍历器 对缓存行中的条目的请求必须返回新的值，而原始数据仍然保留着旧的值，也没有任何数据被写回缓存。在 18 张丢弃的镜像中，一个未解决的分支后面的页面指令路径沿着一条旧而冷的路径继续前进，其填充内容保持不变，根节点在相同的 ASID 下发生变化，`SFENCE.VMA` 丢弃了这条路径，下一次使用必须来自极端入口处的全新路径，以及它自己的响应，另外六次指令尝试在分支页面的第二个位置再次运行第一个端镜像，而最后一个端镜像则使用了无效的旧叶子节点。每个丢弃镜像都是根据旧路径回复返回的时间来分组的，相对于 `satp` 写入操作以及 `SFENCE.VMA`（`late_reply_across_discard`、`reply_after_root_write`、`drained_before_change`）或当分支从未启动该路径时的情况为 `no_wrong_path_walk`。日志最后会显示确切的计数。四个符合目标的反例（存储在地址窗口另一端的新的条目以及没有根变化的无效条目，每种两个）以及捕获观测值的变异副本（被丢弃的响应被标记为新的条目，以及交换的第一和最后一个条目）都必须被拒绝。

该程序未涵盖使用 TVM、TW 和 TSR 的特权 CSR 形式账本、上述标记加载之后的指针掩码矩阵（即陷入的故障的陷入值以及标志扩展位被设置的标签）、存储、取指、SUM 和 MXR 变体的切片 3 标志扫描，也未涵盖较早故障与较晚指令的分配重叠情况。在 `SFENCE.VMA` 已退休后收到的回复被 `rva23_walk_edges` 报告，但实际上并不要求发生。在执行 MODE 9 或 10 写入操作后，未对 TLB 进行保护也是不要求且未被观察到的现象。

<a id="rva23s64-operand-retirement"></a>

### RVA23S64 操作数指令退休

`operand_retirement` 与其他排序后的程序具有相同的 CI 选择、内存层级、复位调度以及 64 MiB 的默认 DDR 支持，其标识也在上述表格中有所体现。机器模式通过 `MRET` 进入每个独立的监督器或用户主体，因此只有在该分支计数器 3 和已退休指令计数器 10 被释放时，已退休的主体才会退休，此时 `MINH` 被设置在其事件字中。然后，它会冻结所有计数器，并记录这些计数器的值、事件字、`scountovf`、待处理位以及返回陷入。 [`rva23_retirement.py`](../verif/cocotb_tests/rva23_retirement.py) 在相同的有序场景中运行自己的两个计数器模型（事件选择、模式过滤器、禁止位、一个传递到 OF 的进位以及单个待处理请求），并要求每个记录的字和每个已退休的程序计数器与模型中的值相匹配。该程序中没有任何关于“Spike”的记录或数据行，独立的校验器是其唯一的参考依据。Sscounterenw 和 Sscofpmf 是其主要要求。Zkt、Zvkt、Zicsr、Zicntr 和 Zihpm 继续保留他们之前的证据，并获得了指令退休的见证支持。 [`rva23_non_h_tests.json`](../verif/targets/rva23_non_h_tests.json) 中的 `system_companions` 条目记录了路线、角色、切片、阴性对照以及剩余的空白区域。

Slice 0（包含 26 条记录，已启动 95 个实体）涵盖：

- 案例 720。`scounteren` 和 `mcounteren` 每次分别写入 1 个 HPM 位（3 到 10 位），然后从 M 中读取，接着用全部为 1、0 和 2 的方式读取 `mcountinhibit`，而 `0x7fd` 则必须用全部为 1 的方式读取。 S 随后从一个隔离的实体中写入 `scounteren`，U 尝试进行同样的写入操作，这必然会在任何读取之前引发非法指令的错误。
- 案例 700，处于 S 阶段（阶段 0）和 U 阶段（阶段 1）。13 轮种子计数器位于其下方 3 位，而计数器 10 则位于其下方 7 位，因此该体的三个分支和七个指令都符合这一规律。这些检查涵盖了以下情况：双重包装，同时设置了 OF 位和待处理位，`scountovf` 在三个 `mcounteren` 掩码下被读取（不符合 U 规范），待处理位通过 `sip` 被清除（不符合 U 规范），在 OF 仍然被设置的情况下发生包装（没有新的请求），仅重写的事件字重新启动其计数器，单计数器发生包装，当事件重写时，两个 OF 位都被清除，而待处理位仍然被设置。计数器 3 在主体模式下被过滤，从而保持其初始值。计数器 3 在 `mcountinhibit` 被选中并被初始化时被抑制，同时计数器 10 达到上限。
- 案例 701。在十六条 NOP 指令之后，S 使能 `SIE`，并在使能后的第一条指令处获取由 `sepc` 表示的委托溢出中断。接着读取 `scause`、`sepc`、`sip` 和 `scountovf`，通过 `sip` 清除待处理位，然后返回，处理器的指令数量在 S 中计算。当 OF 仍然处于开启状态时，该操作是静默的，而重新写入事件字会重新激活计数器，从而再次触发中断。
- 案例 710。`hpmcounter3`、`hpmcounter10`、`hpmcounter11` 和 `scountovf` 分别从 U 组（7 次试验）和 S 组（8 次试验）中读取，这些试验是在 `mcounteren` 和 `scounteren` 的不同组合下进行的。两个计数器都被冻结在已知值，且两个 OF 位都被设置为特定值。 U 需要两个使能位，S 只需要 `mcounteren`、`hpmcounter11` 用于陷入低于 M 的地址，而 `scountovf` 是 S 专用的，并被 `mcounteren` 屏蔽。
- 案例 730，每对依赖关系对应一条记录：`XOR` 接着 `ADD`，`MUL` 接着 `XOR`，`VADD.VV` 接着 `VXOR.VV`，`VMXOR.MM` 接着 `VMOR.MM`（e8, m8, 256 个元素），以及 `VMV.X.S` 接着 `ADD`。每条记录包含十二个窗口。通过 `MRET` 加载并 settles 操作数，然后进入一个包含五条指令的 supervisor 主体：一个标记 `ADDI`，生产者，依赖的消费者，一个尾随标记 `ADDI` 以及一个 `ECALL`。所有计数器都被禁止，也没有中断被启用。对于每对两个数据对（零对全部一，低值对高值独热编码），程序体会运行两个预热窗口，然后依次处理操作数 A、A、B 和 A。检查器会获取提交槽位，并从第一个标记开始计算每个事件的周期数。它只有在公共词相等、校准窗口携带相等操作数，且 A 和 B 在操作数以及两个结果路径上均存在差异时才会进行比较。此时，需要精确匹配 A 与 A、A 与 B 以及 B 与 A 之间的关系。一个独立的整数模型会检查每个窗口的结果。
- 案例 740，运行两次。案例 700 的溢出处理会使待处理位被设置，并且在 supervisor 中断文件中，第 0 阶段通过存储方式将身份 24 提升，在第 1 阶段则通过 MSI 模式下的 supervisor APLIC 领域的软件待处理源来提升。向 S 的传递仍然被隐藏。 M 清除 `mstateen0` 的第 58 位，并将 S 模式从 `CSRRW` 到 `stopei` 的指令陷入到原因 2 中，其指令字位于 `mtval` 中，不执行任何操作，仅将目标地址 `siselect` 保留下来，同时保留文件的待处理、启用、阈值和交付相关字，以及计数器、事件字和 `scountovf` 的原始状态。 M 读取文件而不进行断言，并恢复该位。同样的 `CSRRW` 随后退休一次，返回身份 24 并清除 `SEIP`，下一次读取则返回零。

```bash
./scripts/frost.py cocotb operand_retirement
FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb operand_retirement
./scripts/frost.py run python3 -m pytest tests/test_rva23_retirement.py
```

该程序仅驱动计数器 3 和 10 以及与之相关的已退休分支和已退休指令事件，计数器 4 到 9、周期计数器以及其他事件选择则不被驱动。溢出中断在某个周期结束后被传递到 S。从用户主体发出的指令退休，且 `SIE` 已设置，或者两个计数器在同一周期内溢出的情况并未被观察到，此外，机器模式下计数器的溢出以及与指令退休相关的计数器写入竞争的情况也未被涵盖。这些时序链仅比较每条指令的提交时机和陷入周期。分配、发射、结果广播、向量寄存器写入以及消耗间隔并未被考虑在内，而且具有完全可见性的成对干净启动运行也不属于该程序的范畴。仅驱动两个数据对，即一个生产者与一个消费者首尾相连，以及一次预热操作。该撤销仅涉及 `mstateen0` 的 IMSIC 位在 `stopei` 位置的状态：其他状态使能位以及 `siselect`、`sireg` 和 `stopi` 的访问不会被交叉处理。同时，身份也不会被作为中断来处理，因为数据传递给 S 时仍然处于被屏蔽的状态。在 MSI 模式下，APLIC 路径使用 supervisor 域的一个独立源。Spike 没有这些事件的模型。

<a id="strict-systemverilog-elaboration"></a>

### 严格的 SystemVerilog 推理过程

`load_queue_probe_inval` 以 512 个元素的普通内存 L0 运行。它使得在同一缓存行上另一个探测过程中启动的加载操作失效。两个加载操作都完成了，但只有第二个加载操作的结果填充了 L0。 [形式验证指南](../formal/README.md) 描述了便携式和 FPGA 实现方式之间的互补性比较结果。`lq_state_pins` 则是对便携式与 FPGA 实现方式的进一步对比分析。

快速的 Python 套件在 FROST 的固定 Yosys 环境中执行 [`slang_frontend.py`](slang_frontend.py) 任务，无需嵌套 Docker 容器。专用的 CI 作业和手动钩子使用相同的检查工具。CI 作业会重用共享的 FROST 镜像，并跳过与任务无关的子模块初始化操作。未命中 Yosys 或 `read_slang`，源错误，或任何非零的前端退出都会导致检查失败，不允许存在源错误。每个前端调用都有一个十分钟的看门狗计时，而源投影则有一个两分钟的看门狗计时。可以直接运行检查工具，也可以通过手动钩子来运行检查工具：

```bash
./scripts/frost.py run python3 tests/slang_frontend.py
./scripts/frost.py run pre-commit run slang-frontend --hook-stage manual
./scripts/frost.py run python3 tests/slang_frontend.py --case 'formal/immu_bare/*'
```

`store_completion_cofactor` 视图的断言锥体是从分阶段包装器源生成的，其投影与证明运行器相同。

断言必须位于 **每一个** 引用之前，包括断言/调试代码以及生成代码中的基本实例。请将参数和局部参数按依赖顺序排列。在修复代码时，请保留初始化器、属性和连续赋值操作，切勿在预处理器中移动声明或生成作用域。在仿真和验证代码中也使用相同的规则。

该检查器采用全 `read_slang --ast-compilation-only --error-limit=0` 级详述方式，并具备严格的声明检查功能。它会在所有 `FROST_XILINX_PRIMS` 和 `FROST_SRAM_MACROS` 的组合下，对 `cpu_top` 和 `platform_top` 在 `SYNTHESIS` 下进行检查。已编写的原始数据类型包括 LUT1 至 LUT6、LUT6_2、FDRE、MUXF7/8/9 以及 CARRY8。 SRAM 查看并读取真实的封装文件以及生成的宏模型。另外两种默认顶级情况使用 `--no-proc --best-effort-hierarchy --ignore-initial` 导入 RTLIL 流程，源代码的初始化仍然会进行语义检查，而导入过程中则省略了初始状态以及镜像加载的相关操作。

X3 和可选 VCU118 的 `frost` 视图都启用了向量单元（`VECTOR=1`、`VLEN=256`），并声明了 `misa.V`（`VECTOR_ADVERTISE=1`）。两者都使用了 Xilinx 原语、外部 DDR 端口、BSCAN 调试功能，以及针对未对齐访问的硬件支持。X3 视图选择了一个 64 KiB 的 L1I。 VCU118 视图选择了 32 KiB 的 L1I 缓存、4 MiB 的 L2 缓存、2 GiB 的 DDR 内存以及 1 Gb/s 的以太网接口。仿真案例涵盖了 VLEN 为 128、256 和 512 的情况。所有这些案例都按照与默认配置相同的声明规则来详细描述了向量引擎的功能。他们在不详细了解供应商的 IP 或时钟及收发器封装的情况下，就检查了 FROST 的 RTL 代码。

`scalar-x3` 视图在相同的警告规则下，通过 `VECTOR=0` 和 `VECTOR_ADVERTISE=0` 来扩展 `x3_frost` 板的顶部结构，而 `build.py x3 --no-vector` 则是其通用版本。它读取了板载源文件和 Xilinx 子系统，其中包含了仅用于端口的声明（[`slang/x3_board_ip.sv`](slang/x3_board_ip.sv)），以及用于 Vivado 生成的内核、时钟、收发器和 BSCAN 原语的仿真替代项。

相同的四种仿真变体，不包括 `SYNTHESIS`，会检查完整的顶部节点和 24 个独立的模块根节点，包括加载队列和 L1D。

从顶级 `formal/*.sby` 文件中提取形式验证结果。任务标签、独立的读取命令及其 `FORMAL`/`SYNTHESIS` 默认值、持久化定义、包含路径以及最终-top 参数覆盖信息都被保留下来，并进行了去重处理。次级模块参数的重写、重命名、切点以及求解器命令不在本次检查范围内。由证明程序故意删除的子类型会从其实际模块头中获取接口，而其他未知模块则会出现故障。 `$initstate` 获取了一个类型化的扩展声明，而异步 FIFO 为 `$global_clock` 获取了一个包含的标准全局时钟范围。

所有形式验证的视图和任务都是必需的，包括每一个 hart-cache 维护配置。检查器会清点整个矩阵，没有任何延迟的视图或源错误异常。为了记录每个案例的诊断信息和耗时：

```bash
./scripts/frost.py run python3 tests/slang_frontend.py --report /workspace/slang-results.json
```

综合视图将 `implicit-net`、`port-width-expand`、`port-width-trunc`、`width-trunc`、`inferred-latch`、`case-overlap`、`case-incomplete`、`unconnected-input-port` 和 `shift-count-overflow` 视为错误。仿真和验证视图则保持现有的警告级别：它们的部分端口连接和狭窄的抽象几何结构需要单独的警告审核。嘈杂的信号/算术运算以及故意的空输出警告在整个过程中仍属于建议性的警告。此检查工具可以补充综合和证明执行过程，它并不单独使用 `slang --lint-only`。

## 测试运行器

### `test_run_cocotb.py`

两个分派目标都在单元测试 F 中运行。`./scripts/frost.py cocotb dispatch` 从 RAT 查找中获取 INT 操作数值。`./scripts/frost.py cocotb dispatch_raw_int_rf` 像处理器一样设置 `RAW_INT_RF_VALUES=1`，并从旁路的整数寄存器堆中获取这些值。

测试平台对查找表和寄存器堆输入进行不同的数值测试，以检查四个 INT 读取端口、x0 掩码以及槽 2 的读后写依赖关系。两个槽位都使用 `fmv.d.x` 来检查 FP 站的整数源。槽 2 在 FP 计算发射被保留用于槽 1 时，会检查操作数多路复用器。测试平台会检查与加载相关的两种移动操作形式，包括一个已重命名的较早的源地址以及将移动操作应用于自身的情况。种子运行会变化寄存器地址、生产者以及每个模式下的站点路由，总共涉及 128 个指令包。该日志统计了有向和随机的端口检查，包括分片数据包的准备情况以及已经寄存的修复请求。

使用 `./scripts/frost.py cocotb <target>` 执行标量浮点运算检查。

| 目标 | 检查项 |
| --- | --- |
| [`fp_engine_equiv`](../verif/cocotb_tests/ex_stage/test_fp_engine.py) | 半精度、单精度和双精度下的结果位和标志与 Berkeley SoftFloat 相比，包括精确抵消的 boxed 邻居数据，半精度数值在常态边界两侧均为平局的情况，RV32/RV64 架构下的裁剪、乘法和除法过程中的边界处理及舍入操作。后续的精确数字涵盖了次正常的中点商、精确的二进制平方及其邻近值。另一种情况则针对每次操作的极限值来测量引擎的延迟，并且正常进行 H 到 S、H 到 D 以及 S 到 D 的转换时，需要恰好三个周期。 |
| [`fp_div_equiv`](../verif/cocotb_tests/ex_stage/test_fp_engine.py) | 相同的 SoftFloat 比较和终止检查，通过标量 FDIV 和 FSQRT 路由到统一的 16 进制/8 进制基数 `fp_div_unit` 中，包括根数字的转换、精确根和商的早期返回循环，以及在次正规化过程中的抵消。 |
| [`fp_fma_pipe_equiv`](../verif/cocotb_tests/ex_stage/test_fp_fma_pipe.py) | 半精度、单精度和双精度的加法、减法、乘法以及融合操作通过流水线进行处理。测试平台会检查结果位、标志以及七个周期的时间顺序，同时还会在复位状态下进行两次操作。 |
| [`fp_shim`](../verif/cocotb_tests/tomasulo/fu_shims/test_fp_shim.py) | 快速路径延迟、发射后处理、结果标签、冲刷处理以及每个单元从指令位中获取的格式。 |
| [`fplat_probe`](../sw/apps/fplat_probe) | 依赖链（包括 H/S/D 平方根）、独立流以及指针遍历结果检查、已退休的指令以及全处理器中的最小周期。经寄存的构建在加载、乘法、FMA 运算、依赖性的快速流水线注入、最小值/最大值计算、依赖性的除法运算以及双精度加载到使用方面具有不同的边界。 |

这两种浮点等价目标都会执行 kill 和复位操作，并在启动后更改现场操作码、舍入模式以及操作数。它们会检查每个存活请求中选定单元的一个完成结果，包括在 kill 或复位发生时已经可见的结果。取消扫描在第一个空闲周期启动不同的操作，检查其不同的结果和标志，观察 400 个安静周期，然后重新执行原始请求。另一个生成的流程会选择从 0 到 31 个周期的延迟时间。

以下目标在运行现有扫描任务的同时，也会运行 `test_fp_boundaries`。若只想针对某个目标进行定向处理，请运行 `./scripts/frost.py cocotb vec_fp_lane --testcase test_fp_boundaries`。将 `vec_fp_lane` 替换为表中的任意目标。在命令前设置 `FROST_FP_BOUNDARY_SEED=1729`，以重新排序执行任务。默认值为 `0x5eed`。每个种子都必须接受并检查每一个 [有指向的箱子](../verif/cocotb_tests/fp_boundaries.py)。日志记录了种子信息，并统计了被接受的请求和被拒绝的返回结果。

| 目标 | 额外检查 |
| --- | --- |
| `fp_engine_equiv`, `fp_div_equiv` | 已签名的融合关系及其邻居节点、转换中点以及相邻的源编码、整数裁剪、除法残差以及用于求平方根的平方中点括号。 |
| `fp_fma_pipe_equiv` | 交错排列的 H/S/D 请求跨越对齐间隙、夹紧边缘、取消限制、NaN 负载以及畸形数据框。 |
| `vec_fma16`, `vec_fma32`, `vec_fma64` | 保留了零值、符号值、零、最小值以及溢出值，所有四种符号组合都在最小值附近，舍入后的细微差异，主要的加数以及被忽略的 NaN 值。 |
| `vec_fp_lane` | H/S/D 算术与 NaN 分类、精确与近似除法及平方根计算、有符号与无符号数据转换，以及浮点数值缩小操作，包括舍入到奇数位。 |
| `vec_fp_overlap_v{128,256,512}`, `vec_fp_overlap_reg_v{128,256,512}` | 传输拍的异常、被屏蔽的通道、在转发启动后的复位以及混合宽度的操作数。 |

通道和独立的 FMA 检查也会拒绝结果位损坏或标志不准确的返回副本。重叠检查会分别跟踪每条指令的 NV、UF+NX 和 OF+NX。只有完全未被屏蔽的 FP32/64 操作才能继续执行。被屏蔽的依赖性操作必须等待写回操作完成后再继续。复位会取消所有待处理的传输拍，测试平台会检查 24 个时钟。当消费者发出最后一个传输拍时，生产者会退休。在 VLEN 128 的情况下，两条 FP64 通道共享一个传输拍，因此即使在第一次传输拍之后进行复位，也只会取消消费者的传输拍。

`vec_operand_widths` 检查 EEW=1 的掩码源别名、向量与标量源字段，以及通过扩展乘法累加操作进行旧目标读取的情况，这些操作都是分派系统经寄存的校验所涉及的合法性模块在 `vec_arith_legality` 上进行的操作。其法律控制包括允许扩展添加的上下重叠功能，该功能不会将目标地址视为累加器。`verif/testrig/vector_source_widths_integer.S` 跟踪器通过 `test_testrig.py --trace ../verif/testrig/vector_source_widths_integer.S --vlen 128` 与 `tests/` 中的架构参考进行对比，以检查这些类别。注册表条目设置 `FROST_VECTOR_TEST_FP`，其中包含了浮点运算的相关内容：浮点向量和标量源字段、减少种子以及通过扩展融合操作实现的宽格式目标读取。相应的 `vector_source_widths_fp.S` 跟踪项用于将这些内容与参考值进行比对。 Sail 0.16 在扩展的标量浮点乘累加形式中省略了源宽度重叠检查，因此跟踪操作使用不相交的源数据和累加器，`vec_operand_widths` 和 `vec_fp_test` 覆盖了这些形式的预留重叠区域。

`TEST_REGISTRY` 定义了每一个仿真目标：用于 CPU 和 SoC 模块的测试平台、定向的 CPU 测试，以及来自 `sw/apps/` 的应用程序，这些应用程序由运行器首先进行编译。如果 RTL 断言失败，则仿真也会失败。

`./scripts/frost.py cocotb cpu_top_vector_store_routes` 依次检查了 VLEN 128 级别下的 CPU 级向量存储，包括直接存储、缓冲存储以及直接标量存储的释放情况。它观察较早的存储路径和向量描述符的存储方式，然后检查依赖的加载向量能够看到向量数据、未被修改的尾字，以及较晚的向量覆盖。在栅栏检查之后，加载会再次检查已释放的内容。相同的目标在低 BRAM 末尾以及下表中列出的 Svpbmt BRAM 页面上执行向量内存区域的检查。这也遵循了较早的存储系统自身的流程：其写入操作会到达 L1D，L1D 中的存储计数显示其处于运行状态，随后存储计数和 L1D 中的待处理存储标志被清除，写入缓冲区也报告为空。存储中的队列将标志和缓冲区状态合并到其已提交且为空的输出中，因此测试平台可以直接读取这些数据，以及从标志中派生出的计数。它们中没有任何一个能够显示从向量单元提交到存储的循环过程中存在持续的数据传输现象，直到其描述符被接受为止，而且这种数据传输必须在提交之前完成。

`./scripts/frost.py cocotb x3_wave1_combo` 在 VLEN 为 256 的情况下运行三种情况，采用 64 KiB 的 L1I 缓存、一致性缓存内存以及 64 字节的 L2 缓存行。第一种情况检查页面边界上每个向量通道中的数据，然后执行预取老化操作和重新加载操作。第二个任务会一直处理到最后一个 DDR 缓存行，并检查已接受的 AXI 读取和响应。第三个任务则负责检查连贯的 DMA 操作、标量双字和字节存储、其他缓存行的加载，以及缓存块的维护是否能在 L2 预取和 L1D 写入重叠生效的情况下保持预期的数据状态。 DMA 会重复其写入操作，直到对标志的第一次读取操作完成为止。 屏障指令 会安排存储操作在对该标志的读取操作之前进行。向量复制操作则会在读取操作之后进行。

| 外围设备测试 | 它检查的内容 |
| --- | --- |
| `uart_echo` | 交互式回波测试，然后为有效的 8N1 字节和 10.25 位低电平进行新的测试。测试平台会检查同步的启动和停止样本、一次 FIFO 传输、LSR、IIR、RBR，以及每次测试时一个 APLIC 源 1 中断。有效的帧会输出 `0xa5`，且不会出现错误。这个中断会传递一个零值，同时伴随着 FE 和 BI 信号，释放时不会额外传递任何字节数据。 |
| `uart_mmio_repro` | 定向的 BRAM SoC 会检查 RX 队列是否为空，16550 FIFO 会进行清空操作，同时还会检查中断中断的优先级。在中断被保持的情况下，无论是通过本地 `UART_RX_DATA` 接口进行弹出操作，还是通过 16550 FCR 进行 RX 队列清空操作，都会使中断确认中断失效。当 RX 队列保持为空时，新的中断会在标记后报告线路状态。 |
| `dma_errors` | 读取、数据写入以及状态写入相关的错误，对接受和拒绝的重启操作的处理方式，包括使用 ACK 控制机制来处理中断情况，此外，还支持使用不相交且重叠的缓冲区来保存数据副本。响应方在完成后会将文字内容显示出来。 |
| `dma_torture` | 缓存的 DDR 副本、CPU 一致性、原子操作、完成中断、中止与重用。应用程序在两种传输拍模式下检查字节级填充掩码和保护字节，在存储未命中时执行本地加载操作，并且交替进行存储操作，同时包含缓存替换和 DMA 写入操作。测试平台对原始的 APLIC 源 3 进行了两次测试，没有进行 ACK 操作，并在第二次源数据读取时检查了写入完成情况，同时在两个重叠方向和独立的副本上进行了测试。 |

[`directed_traps`](../verif/cocotb_tests/test_directed_traps.py) 检查 `cpu_tb` 中指定程序的 ECALL、EBREAK 以及非法指令。每个处理程序会读取保存的 PC、原因和陷入值，将 `mepc` 向前推进四位，然后返回到一个唯一的标记点。时钟会每隔一个时钟周期对指令退休端口进行一次采样。他们通过串行化的 `mscratch` 读取来重复加载和算术逻辑单元的操作流，以强制停顿的获取操作，并在背压情况下需要执行 MTIP 注入。下一个未重新使用的 PC，包括 NOP 操作，决定了确切的中断信号 `mepc`。

| 分支预测测试 | 它检查的内容 |
|---|---|
| `ittage_predictor` | 间接目标分配、提供者的信任度、在目标替换过程中的实用性、独立初始化的表副本的查找捕获与融合。 |
| `bpred_probe` | 检查已退休的数量，每个 256 次调用阶段最多出现 32 次误预测。报告槽位 2、跳转表和相关分支的结果。 |
| `tage_predictor`, `tage_predictor_halfword_key` | 在 `(6, 18, 54, 128)` 历史位上进行标签方向哈希处理、双表分配（`ALLOC_MAX=2`）、弱提供者替代计数器更新（`UPDATE_ALT_ON_WEAK=1`）、动态 `use_alt_on_na` 弱提供者覆盖（`USE_ALT_ON_NA=1`、饱和界限、保持稳定性以及重构的原始提供者有用性训练）、64 个元素的双标签循环预测器（在流水线之后）（`LOOP_PRED_EN=1`、固定循环学习） 提交与安全体覆盖、迭代 0 方向翻转、超出限制的复位、错误退出与延迟退出的自我修复、双向逐出、半字隔离、保持稳定性，以及无条件拥有的计数器在延迟提交后的实用性训练，在循环确认和逐出之后，提供者和实用性计数器，在连续不断的培训和表格复制之间的转发。将随机生成的 6,000 个时钟与时钟进行比较，这些时钟来自查找和训练过程。比较使用的是一个标量预测器 [`scalar_tage.py`](../verif/cocotb_tests/scalar_tage.py)，该预测器会逐条指令进行查找，适用于窗口内的所有四个半字。第一个键会清除 `HALFWORD_KEY`，因此一个字的半字部分会共享相同的条目。第二个设置是内核，它使得它们具有独立的条目。 |
| `mispen_probe` | 需要所有 30 行 UART 接口、正循环以及指令计数，并且在不同运行中的条件未命中次数比可预测的运行中更多。 |
| `pd_itt_slot2` | 检查当被终止的 slot-2 JALR 具有已训练的目标时，slot-1 分支否决是否保持其回溯行为。被调用者检查其返回地址和调用次数。 |
| `bpred_trap_pair_test` | 在 `ebreak`、`c.ebreak`、`ecall`、`xret` 中，对取指配对、PD 重定向抑制以及陷入/返回状态进行校验，在 ITTAGE 和 TAGE 命中情况下，对两个槽位以及两种顺序中的陷入 `wfi` 以及保留的压缩和 32 位编码进行处理。 |
| `fefuzz_1`, `fefuzz_4`, `fefuzz_7`, `fefuzz_11`, `fefuzz_13`, `fefuzz_19`, `fefuzz_22`, `fefuzz_23` | 前端模糊测试工具，每个种子生成一个程序：条件分支、直接调用与间接调用、跳转表、返回语句以及循环结构，这些都采用混合编码和对齐方式。UART 种子的信息以及签名必须与所要求的程序相匹配。每次启动至少需要一次被接受的间接目标命中，还需要从方向槽 1、方向槽 2、备用 BTB 以及间接预测中分别取指一次，此外还需要在生成的代码中进行一次早期恢复。复位操作会将这两个 BRAM 计数分开。该生成器不会陷入、中断或执行 FENCE 操作，也不会比较恢复的方向历史记录或返回堆栈内容。 |

在 `directed_traps` 检查第一个已保存的原因以及当定时器变为待处理时，作为 IMSIC 更新退休而进行的向量化目标处理。在 M 模式和 S 模式下，它检查启用传输、降低阈值、启用身份或设置其待处理位是否能够提高外部中断的优先级。在交付完成后，清除或确认身份必须使计时器仍然有效。

同一测试平台在 M 模式和 S 模式下，将 HPM 计数器的溢出与 `stimecmp` 提交进行了对齐。它会在经寄存的比较引发 STIP 时进行检查，然后检查保存的原因、返回 PC 以及向量化的目标。当 STIE 被设置为“STIE 胜”时，STIP 会获胜，而当 STIE 被清除时，LCOFI 会获胜。一次 `stimecmp` 读取、一次 STCE 更改以及一次 `mscratch` 写入，这些操作都能实现单周期中断刷新。

它还检查在较晚的较晚时刻，一个单周期 MTIP 是否唤醒了 WFI，同时较晚的 BEQ 恢复。在这种情况下，复位后 BEQ 的双峰计数器以及 TAGE 表会被清零，因此即使在随机启动的表初始化情况下，BEQ 也无法预测是否会被取走。

[光线追踪测试](raytrace_uart.py) 会在每次运行时检查 CPU 的 UART 写入操作。它期望以选定的尺寸进行写入（默认为 24x12，完整图片则为 76x44），然后按照编号顺序依次处理预览镜像和最终行数据。每组四个 Base64 编码的字符对应一个 RGB 像素。预览样本必须匹配每个 4x4 块的左上角。只有最后几行会贡献到接收到的 CRC-32 值中，该值必须与该尺寸的固定参考值相匹配。客户端还必须报告该校验和并成功通过验证。

[演示测试](test_demo_show.py) 将主机渲染的帧和损坏的流发送给两个接收器。主持人也对流水线、实时显示以及过于狭窄而无法绘制的终端进行了相同的检查。该文档的收尾部分需要最终的统计数据，包括渲染过程中以及 CoreMark®定时循环中的指令执行周期和已退休指令的相关信息。这些循环周期必须等于 CoreMark 的计数。同一个模块会遵循 `hw/rtl/frost.f` 及其嵌套的文件列表，以检查 `hw/rtl/` 之外的输入是否进入 Docker 环境，并到达它们的构建路径。

`wfi_seed_recovery` 会禁用快速-BTB 转向功能，并屏蔽在指令退休过程中发生的反向-BTB 攻击、ITTAGE 攻击以及冷返回现象。它会降低 JAL 的分配时间恢复请求（`jal_launch`）的优先级，从而确保在提交时能够顺利恢复，同时会将指令退休操作延迟到较早的 WFI 阶段。当直接 JAL 及其后续 WFI 都位于 ROB 中时，测试平台会触发外部中断。每次运行都必须确保在提交恢复过程中，较晚的 WFI 处于有效状态，并且该 WFI 会被冲刷掉。中断恢复 PC 必须保持链接的 JAL 目标，直到该目标退休为止。每次运行都有 20,000 个周期的限制。如果测试平台从未唤醒较早的 WFI，则超时报告会显示预期的 ROB 序列，以及所有三个指令的 PC 值。

`vec_vtype_tracker` 检查寄存器和立即数配置分配、延迟的 ROB 执行指示、架构重新加载、完全刷新以及检查点恢复。`vec_vtype_handoff_test_v128/v256/v512` 执行一个寄存器格式，`vsetvl` 紧随其后，`vadd.vv` 来自复位状态 `vill`，并检查是否不会发生任何意外的陷入。通过向量单元，在 `cpu_ooo` 中的仿真检查会比较指令退休时跟踪的九位几何信息与 CSR 几何信息。配置和 CSR 测试会分别检查架构的较高位。

`vec_vstart_reload_test_v128/v256/v512` 检查寄存器/立即数配置，以及 CSR 写入非零的 vstart 值，随后进行向量加载或存储操作，这些操作不会使下一个合法的算术指令触发陷阱。它们使用混合掩码，并重新使用值 1 和 vl-1，同时保留与 CSR 写入相关的延迟控制。一个延迟分支，具有立即或寄存器配置，用于检查加载操作是否清除了 `vstart` 中的目标加法值。当加载操作和变量设置 `vsetvl` 被丢弃时，目标加法陷入 `vstart=1` 状态，而原始配置仍然保留。测试平台在架构重新加载期间也会检查分配情况。`vec_vtype_tracker.sby` 负责检查通过重新加载和检查点恢复后的数据是否仍然有效，而每个周期中都会跟踪 `vtype` 的状态。

`vec_state_test_v128/v256/v512` 通过 `mstatus` 和 `sstatus` 清除 VS，并对所有七个向量 CSRs 以及 `vsetvli` 和 `vmv1r.v` 执行所有六种 CSR 指令形式。它还会检查精确的非法陷入、未改变的目标地址，以及重新启用 VS 后的 CSR 值。

`vec_vsetvl_test_v128/v256/v512` 用于检查预留的配置操作码是否陷入，并保留向量状态以及 `rd`。预留的立即型位在退休时变为零，即 `rd`、`vl` 和 `vstart` 变为零，同时 Dirty VS 也变为零。

`vec_source_eew` 在掩码指令中拒绝 v0 操作数，并检查合法的标量零操作数、未掩码的 v0 源以及掩码目标，这些操作都在不使用向量单元的四类 `vec_lmul_legality` 上进行。 `vec_source_eew_test_v128/v256/v512` 用于检查非法指令原因以及错误指令指针、陷入值、未改变的目标寄存器，`vstart` 和 `mstatus.VS` 用于处理以 v0 作为数据的掩码指令、混合宽度累加器的别名以及具有非零 vs2 的浮点广播指令。 `vec_mem_source_eew_test_v128/v256/v512` 对向量加载和存储也执行相同的操作，这些操作读取一个寄存器，但读取的寄存器宽度是原来的两倍。它们会检查以 v0 为索引的掩码存储操作、以 v0 为索引的掩码索引访问操作，以及数据索引组与索引组在不同宽度下重叠的索引存储操作。每种情况都有合法的邻居元素。加载保留的存储体会保留每个目标寄存器，包括两个段字段，而存储保留的存储体则会保留它们可以写入的整个范围。`verif/testrig/vector_source_widths_memory.S` 跟踪器会将这些编码与架构参考进行比对。 `vec_mem_reserved_forms_test_v128/v256/v512` 详细枚举了所有 32 个 `lumop`/`sumop` 值、所有 8 个 `nf` 值、所有 `mew` 值、四种向量宽度以及两种 `vm` 值的 8,192 个单位步长类 `mop = 00` 向量加载和存储编码。该扫描程序会检查每个保留字对应的故障位置、原因以及 `mtval` 值，并执行所有已定义字的操作。在 e64,m1 模式下启用传输功能时，保留字的数量为 7,722 个，已定义字的数量为 470 个。在其他模式下，保留字的数量为 7,978 个，已定义字的数量为 214 个。所有配置在 `vill = 1` 条件下测试了 256 个整寄存器对齐情况（其中 136 次对齐，120 次不对齐），包括未改变的内存、目标寄存器、`vstart` 和 `mstatus.VS` 在陷入情况下的对齐情况。一个 Spike 负控制会在快速对齐表中强制引发陷入，并且即使诊断重放成功，也需要出现失败情况。在 VLEN 为 256 的情况下，CI 会执行默认模式和仅瓦片模式。其他长度的情况可以通过名称来查询。Spike 和 Sail 在所有三种长度下都使用基础向量编码方式。

在 `vill` 下进行的整寄存器传输，以及以部分字节长度进行的掩码传输，都会检查精确的写入范围、相邻的寄存器以及保护字节。

使用 `./scripts/frost.py cocotb <target>` 执行内存区域检查。

| 目标 | 内存区域检查 |
| --- | --- |
| `cpu_top_writethrough` | Sv39 NC 和 IO 存储采用写 Through 方式，BRAM 在错误响应之前退休。SW 检查 SLVERR。S-mode SD 同时检查 SLVERR 和 DECERR。hart 必须锁定存储的物理地址，并停止操作，无需重试存储操作，也不需要发出后续的加载指令。 |
| `cpu_top_writethrough` | 在 PAs `0x18003` 和 `0x18006` 处，加载的 IO 负载分别发射一次设备读取操作，使用的原始字节或半字大小，以及 `ARCACHE=0000`。 |
| `cpu_top_writethrough` | 在可执行代码末尾的低 BRAM、Bare 和 Sv39 中，取指过程如下：一个压缩的数据段位于 `0x1fffe`，一个字位于 `0x1fffc`，而一个字则分布在 `0x20000` 中，当取指经过该字时，会引发异常，异常编号为 1，且发生在 `mtval=0x20000` 处。 |
| `cpu_top_writethrough` | AMOADD.D 和 LR.D 在 `0x40000` 下方的最后一个双字上进行操作，并在 `0x40000` 处引发 7 和 5 的异常。如果 LW 未对齐，则会在 `0x3fffe` 处引发 4 的异常，在 `0x40001` 处引发 5 的异常。没有错误访问会到达总线。 |
| `cpu_top_writethrough` | 对 BRAM 进行加载一个 NC 字节，并对存储器和存储器进行发射，每次发射时都使用原始的字节地址和大小以及 `AxCACHE=0000` 进行传输。 |
| `cpu_top_vector_store_routes` | 运行在 `0x40000` 之后的 VLE64 和 VSE64 会完成元素 0 和 1 的处理，但会对元素 2 产生故障，其原因是 5 或 7，`vstart=2` 和 `mtval=0x40000` 也会受到影响。 |
| `cpu_top_vector_store_routes` | e32 向量加载和存储到 Svpbmt 的 NC 和 IO 页面中，通过写通方式存储，每个元素发射一次 4 字节的传输，按元素顺序进行，使用 `AxCACHE=0000`。 |
| `ddr_dma_reset` | 两个被围栏住的 S 模式加载项通过 Sv39 NC 或 IO 别名，必须分别到达归属节点。第一个加载项填充 L2 方式 0 中的冷缓存行。第二个加载项无需进行额外的 DDR 读取即可访问该缓存行。 |
| `platform_asic_bram` | 根据 ASIC 的 SRAM 宏设置和默认的平台 RAM 大小，位于 `0x1fff8` 和 `0x20000` 的加载操作必须在终止的 ECALL 之前都返回“OK”。 |
| `platform_no_cached_tier` | 在 `0x80000000` 处，LD（包括发送到该地址的 SD 之后）和 LR.W 出现局部故障，原因是 5。AMOADD.W 出现局部故障，原因是 7。VLE64 在 DECERR 上出现故障，原因是 5。每个陷入事件必须在 `mtval` 中报告导致故障的 PC 地址和 DDR 地址。 |
| `rvfi_no_cached_tier` | 独立的 RVFI 平台必须以默认的内存大小，在 `0x20000` 和 `0x3fff8` 位置返回编程好的双字数据。位于 `0x80000000` 位置的 VLE64 和 VSE64 必须接收 DECERR 指令，且不得返回低内存数据或启用内存写入功能。它们的故障原因分别为 5 和 7。 |

独立的 `frost_cache_errors` 测试平台检查了在没有探测端口的缓存上进行全线无取指安装的情况。它采用了较旧的脏写回技术，检查了同一线路上的替换操作是否等待，并验证了下游总线上两代数据的处理情况。该测试平台通过探测的 CPU 端口来驱动双字存储操作。

Zicbom 程序和集群测试平台可以运行以下案例。

在默认版本中，这些程序将 CBIE 读取为 3，而在仅进行冲刷版本中，则读取为 1。这九次哈希集逐出操作会检查位于偏移 16 处的字，并在成功进行 DDR 写回后重新加载整行数据。

| 注册表项 | 检查项 |
| --- | --- |
| `cbo_mgmt_test`, `cbo_mgmt_test_assert` | 可缓存的 DDR 内存、较低的 BRAM 和设备访问次数、S/U 权限门限、脏行策略、转换错误、与存储相关的排序、原子操作、直接内存访问以及定时器中断。 |
| `svpbmt_cmo_test`, `svpbmt_cmo_test_inval_flush` | 同一物理块的缓存可访问性、非缓存可访问性以及 I/O 映射，在默认和仅冲刷配置下，每次操作都进行 DDR 写入检查。相邻的 CMO/加载对会尝试这两种映射的每一种组合，并让缓存行处于脏状态。九个逐出缓存行的缓存行必须分别将标记过的缓存行写回 DDR。监控器会检查所有脏缓存行，并且在 GrantAck 和缓存行关闭之前，必须成功完成 B 操作。用于清除页面的变体还会检查被逐出的缓存行中的空闲列表指针和零值。 |
| `nic_cmo_loopback` | 在 CPU 清理 DMA 正在读取的数据包块时，八个传输有效载荷和描述符完成。这种情况发生在内存的两个层级上。 |
| `coherence_home`, `coherence_home_equal` | 一个较早的 DMA 填充操作、一个管理请求以及一个较晚的 DMA 读取操作依次完成，每个操作都涉及 64 字节和 32 字节的归属节点。 |
| `coherence_cbo_mgmt`, `coherence_cbo_mgmt_fast_tag` | 归属节点、缓存行、标签相关的脏缓存行、缺失的缓存行、正在进行的 DMA 操作和写回操作，以及默认的、直接的标签启动操作在归属节点中。 |
| `coherence_cbo_mgmt_misses`, `coherence_cbo_mgmt_equal_lines`, `coherence_cbo_mgmt_links` | 对三个未命中端点、32 字节的归属节点线路或已寄存链接进行相同的数据和排序检查。 |

Svpbmt 和 `cbo_zero_pages` 存储体会检查被标记的物理块及其内容，并与程序的存储模式和自由列表地址进行比对。监视器会观察 hart 的 CMO 请求和完成情况，或者 CPU 时钟上的 L2 待替换行选择情况。在 DDR 时钟下，可以以任意顺序对 AW 和 W 进行配对，检查每一字节和每个时钟脉冲，并且在 CMO 完成之前，每个脏的归属节点行都需要通过 ID 验证成功，之后才能关闭被保护的窗口。一个 64 字节的块可能需要两次单独的 32 字节写回操作。

`coherence_endpoints`、`coherence_endpoints_single` 和 `coherence_endpoints_wide` 单元测试了通道布局、延迟授权、身份复用、独立的探测队列、带键的 PutAck 取消、错误以及集群复位功能。宽型情况下，使用 56 位物理地址和 16 位填充身份。这些准入检查涵盖了两个代次中的每一个请求身份和操作码，包括每个 hart 的八个类 3 线客户端身份以及其专用的 Zicbom 身份。`coherence_endpoints_local` 和 `coherence_endpoints_local_wide` 测试平台对具有不同相位占用寄存器的请求端点应用相同的检查。 `test_coherence_endpoint_build.py` 对这些几何结构进行详细分析和综合，检查六位归属节点 ID 的容量限制，排除无效的参数，并检查缓存中的、已禁用缓存的以及已禁用 DMA 的 CPU 构建。所有 CPU 配置都使用一致的接口及其普通的源文件列表。

`imem_predecode_line` 会比较每个 16 位地块的生成的元数据与 RTL 数据，比较过程会在两个半字位置进行。其槽 2 检查排除了原生 SYSTEM 指令，除非 funct3 等于 100，或者属于 MISC-MEM、AMO、FP-compute、OP-V 和 OP-VE 指令类型。Zimop 指令可以引导槽 2 的开始。 `imem_predecode_fast_replica` 和 `imem_predecode_capacity` 启用可选的元数据库，并通过编程写入、库交换和覆盖边界来应用该规则。快速仿真测试平台在第一次仿真步骤之前会保持两个复位状态，并检查该复位是否保留了每一行物理内存数据。

使用 `./scripts/frost.py cocotb <key>` 运行以下无应用程序的基准测试。单元测试 H 会针对每个关键点进行覆盖率测试。每次运行都需要所有列出的 cocotb 函数通过。默认情况下，有向案例会使用种子 `20261219`。日志会报告被接受和检查过的案例。要使用比较器，请将 `FROST_BOUNDARY_NEGATIVE` 设置为最后一列中的控制名称。例如，`FROST_BOUNDARY_NEGATIVE=cdc_reset_sync ./scripts/frost.py cocotb cdc_synchronizers` 必须在 `stopped_clock_release` 中失败。

| 注册表键 | 函数与作用域 | 阴性对照 |
|---|---|---|
| `imem_sideband_scalar_bank` | `scalar_overlay` 针对预解码软件模型，对每奇偶校验的七个谓词进行逐一检查。通过独立的 7 纳秒写入时钟和 11 纳秒读取时钟，它加载一个稀疏镜像，读取所有四行数据，重复检查未命中的情况，检查被禁用的读取操作，并对存储地址和别名地址进行编程。该设备直接驱动之前的响应。父设备保留其与相位相关的时钟。 | `imem_sideband_scalar_bank` |
| `generic_regfile`, `generic_regfile_int`, `generic_regfile_fp` | `register_array` 会检查默认的 2R1W 文件、64 位的 4R2W 整数文件以及 6R2W 浮点文件。在写入操作之前和之后，它都会检查每一个读取端口，同时还会检查所有启用掩码、停顿操作以及最高端口优先级。每个受保护的行零副本必须保持其未指定的初始值。浮点行零是可以被写入的。 | `generic_regfile` |
| `sdp_dist_ram_init_min`, `sdp_dist_ram_init`, `sdp_dist_ram_init_wide` | `image_and_overwrites` 会检查 2×32 大小的 RAM 中的第一行和最后一行，以及 8192×1 和 8192×32 大小的 RAM 中的稀疏镜像。它还会检查初始异步读取、禁用写入、覆盖操作，以及独立的读取和写入地址。镜像中的空洞没有预期的值。 | `sdp_dist_ram_init` |
| `cdc_synchronizers` | `sampled_levels` 通过单个比特转换和同步复位，比较四个独立比特与目标边缘历史。`stopped_clock_release` 检查异步断言、重新启动偏移、早期采样以及释放前的第二个脉冲。仿真中的第 2 至第 5 阶段，包括设计中使用的两种深度。数字仿真不会模拟亚稳态现象。 | `cdc_sync`, `cdc_reset_sync` |

[分布式 RAM 验证](../formal/README.md#distributed-ram-readback) 从其正常的全零启动状态检查 `sdp_dist_ram`。IMEM 和初始化的 RAM 用于驱动写入时钟，并在 HDL 评估前启用空闲状态，以防止随机的初始时钟覆盖原有映像。将 `FROST_RANDOM_START_SEED=3731` 设置为以相同的定向输入进行随机上电操作。

`coherence_dma_ingress` 和 `coherence_dma_ingress_8` 在 G 之前发射所有四个或八个信用点，并检查重新排序的 G/C/U、完全一致性、流提示，并在响应呈现时复位。它们在第一个停顿边缘之前检查停顿，保持一个停顿的 D 直到停顿，并保留其队列中的后续元素不进入 D。当在停止期间，两个写入操作与一次读取操作竞争时，测试会检查所有三个响应的顺序、数据以及错误位。`frost_cluster_memory` 则检查入站节点和归属节点在第一次停止时刻是否接受相同的读取或写入操作。它还检查在读取授权后停止或与写入释放同时发生时是否恰好有一个响应，然后在复位后验证 ID 的重复使用。`coherent_axi_ingress` 测试平台将 AXI 桥与具有独立归属节点的该入口节点相连。他们的成绩比 C 低四分，通过 U 阻塞机制可以获得四到八个学分，同时提出另一个请求。各方检查停顿线、D 和 C 的报价，所有 20 个主要 TIDs，读取来自 G+2 的响应以及 U+1 尚未处理的响应。无论是独立的停顿还是连接的桥梁停顿，都能预测出各个段、字节效果、分配提示以及 AXI 传输的响应资格。每当读取 ID 被占用时，它们都会使 R 停顿，跟踪每个段的最后一个 R 传输中的 ID，并在数据释放后检查是否存在重复项。 `FROST_DDR_MODEL_SEED` 能够可重复地修改这些对等调度，并影响 Python AXI 存储器的复位和多路复用流量。将其设置为未设置则保持每次测试的种子值不变。

连接的且独立的 `axi_coherent_bridge` 测试会预测来自被接受的 AXI 输入的每个有序线段。它们会检查精确的掩码和使能字节、在线接受顺序中的快照读取，并且会检查复位之外的每一个 B 和 R 提议，以与之前的握手进行比对。在复位过程中，主设备会丢弃已收到的响应，并继续输出 BREADY 和 RREADY 信号，以确保已启动的流量调度保持不变。桥接设备对异常信号的处理则有一个独立的错误输入检测机制。`axi_mux` 负责检查已分配的端口、ID 前缀、W 流以及完整的字节镜像。其直接的同级测试还涉及在 AW 之前进行 W 测试、同时进行的 AW/W 测试以及下一周期的反应。

将 `FROST_DDR_MODEL_SEED` 设置为重新传输 Python 对等端的随机调度。没有这个设置的话，每个场景都会有一个固定的种子。多路复用对等端允许有序的 ID 重用，并在不同 ID 之间交错传送数据拍。平台 DMA 复位对等端会在 AW 或 AR 上预留一个桥接 ID，直到收到相应的响应为止。 `line_port_axi_bridge` 系列设备会同时发射相邻的红色和蓝色响应，并同时发出提议，其中蓝色响应被暂停。在 DDR 边界处，`soc_axi_slave` 在没有任何响应之前先发送八次读取和四次写入操作，然后检查重新排序后的 ID、数据以及错误情况，同时蓝色响应在红色传输过程中会停顿。这些调度使用了外部的 cocotb 内存对。L2-line 套件所使用的 SystemVerilog 行为级 DDR 仍然会在同一通道上的响应之间插入一个气泡。

两个显式的 cocotb 目标检查同一时钟下 DDR 别名读取与 BRAM 取指重叠的情形。`cluster_alias_two_fetch_progress` 驱动 `cluster_alias_read_tb`，后者将 `frost_cluster_memory` 的读通道连接到 `soc_axi_slave`。测试平台提供 DDR 和 BRAM 数据，并通过集群的一致性入口送回本地别名读请求。从设备必须在冷填充数据到 DDR 之前接受一到两次数据读取。而一次包含两次数据读取的温读则不需要进一步的填充操作。所有的响应必须一致，并且结构必须完全排空。

`cluster_alias_redirect` 在 `platform_top` 上运行一个 hart。该测试平台迫使冷条件分支预测为“未采取”，通过保持双模态方向较低以及掩盖被标记的预测器命中来实现。当执行重定向到达目标时，它会释放这两个控制。在取指之前，它会先处理 2、4、6、8、10、12、14 和 16 个依赖添加操作，并记录 AXI 握手的结果，以确定填充操作是在第二个目标取指之前还是之后到达 DDR，如果缺少其中任何一个顺序，则会导致失败。在别名拥有本地端口期间，这两个取指操作都必须排队等待。填充、加载、取指以及 UART 字节必须与编程后的映像文件相匹配。使用 `./scripts/frost.py cocotb` 运行指定的目标。

`soc_axi_slave` 单元测试平台尝试了所有 24 种地址顺序，并将本地回复延迟到 DDR 做出响应之后。它还测试了相同 ID 的读取操作在背压、同时出队和替换，以及队列已满时的复位情况。

`coherence_home_array` 及其 BRAM 和打包标签变体能够检查并发的标签决策、明确的行读取以及掩码更新，包括银行式 UltraRAM 形式。它们在每次读取和更新阶段都会跟踪令牌和行数据，并验证 `o_resp_spec` 在阶段 `DATA_READ_LATENCY - 1` 期间保持有效，并在阶段 `DATA_READ_LATENCY` 时清除。它们执行物理行别名、实时待替换行排除、连续读/写争用，并以响应中进行的复位操作。`coherence_array_reset_*` 和 `coherence_home_array_reset_*` 测试平台同时测试了块 RAM 和 UltraRAM 中的复位模式。他们在复位后检查每一组设置和方式，检查每个排除掩码的替换选项，数据 RAM 的保存情况，以及通过复位进行的写入操作，包括一个五周期的数据写入过程。私有数组测试平台会交替处理数据和跳过数据，保存回复信息，并在每个集合中的下一次查找时检查替换选项。它们会检查重复标签优先级、仅修改数据服务、两个跳过标志、维护访问以及排除的匹配方式。检查数据有效且完整的回答，同时还会检查仅标签和数据读取的循环。

`coherence_prefetch` 和 `coherence_prefetch_equal` 将预取代理及其四个端点与归属节点相连，适用于两种线径，且数据传输的最大数量为三个。他们通过 G、C 和 U 来检查缓存行的占用情况，在 C 和 U 被保留的情况下进行查询，在填充内存响应之前检查每个查询的 GrantAck，填充那些由自身完成的缓存行，如果填充失败则不会填充任何内容，处理错误、复位以及致命停止，要求加入缓存行，脏缓存行，接受 PutM 操作的同时处理其缓存行的实时预取操作，标记 DMA 填充操作，每个 hart 都在进展中，每个 DMA 完成槽位也在推进，每个引擎的结果缓冲区以及两个 PutM 控制都处于满状态，而且一行上的指令和数据流也处于满状态，只要身份保持不变，就不会请求重复的行。每个向量行 ID 在连续的 L2 行上进行训练。测试包括重复缓存行、八次读取采样限制、回填后的重新启动、六个重叠的填充操作，其中有两个需求槽位可用、页面转换、缓存的 DDR 限制、脏数据、交错处理的标量流，以及由 DMA 修改的缓存行在暂停状态下的预取操作。未对齐的读取、向量写入以及外部 DMA 读取无法训练该表。传输驱动程序允许在 D 点进行 DMA 操作，并模拟在读取 G 点或写入 U 点之后的输入响应脉冲。生产系统在进入阶段会接受 DMA 请求，这一阶段位于 D 阶段之前，其暂停操作也从这里开始，暂停操作的证明涵盖了生产过程的成本核算。在暂停间隔之后，定向案例仍然保持 DMA C 和 U 的状态：读取操作在响应之后允许预取，而写入操作则暂停预取，直到其完成并收到响应为止。 `coherence_prefetch_contention*` 测试平台报告了对竞争流的需求服务、脏替换、直接内存访问以及脏/直接内存访问组合压力的情况，同时报告了预取功能是否开启或关闭的情况。

`coherence_stream_dirty` 加载了一个失败的 L1D 提示性授权，该授权可以带有或不带有附加的加载或 LR。它会检查错误完成和释放，然后确认需求再次获取了该扇区，并响应自己的授权。

独立的 `cpu_top_vector_store_retry` 和 `cpu_top_vector_store_retry_link1` 情况中，存储了 480 字节的 e8/m8 数据，存储位置为 VLEN 512，在最后一个扇区的 L2 集合中，出现了四次标量缺失。他们检查了所有 15 个缓存行的写入操作以及响应，采用四种不同的方式对相同 ID 的未命中进行重试，同时加载了完整的 512 字节映像，包括未被修改的尾部数据。在 `coherence_cluster_vector_retry` 和 `coherence_cluster_vector_retry_link1` 案例中，模拟了缓存行客户端在出现八个 L1D 错误和八个归属节点未命中时的缓存行到达情况。他们执行了八次回填操作，并增加了 128 个标量加载操作，在争用过程中检查服务状态，然后检查排水和读取回读操作。每个操作都包含一个预定义的控制机制。后缀字母表示选择了其中一个内存链接阶段，而不是零。

`coherence_home_completions`、`coherence_home`、`coherence_home_rowread`、`coherence_home_equal`、`coherence_cluster` 和 `coherent_cut` 负责检查单 hart S/M 控制器、包含情况、待写入数据、原子桥以及 CPU 观测中断，`coherence_home_rowread` 负责运行归属节点功能，而 `PARALLEL_READ=0` 则负责在决策之后进行行读取操作，并提前处理探测回复，`coherence_cluster_misses` 则负责运行集群案例，并设定三个 L1D 请求端点。 `coherence_cluster_misses_link1` 和 `coherence_store_pressure_link1` 分别重复了他们的案例，其中在 L1D 和归属节点之间有一个寄存器阶段（即验证框架中的 `LINK_STAGES`）。在较早的写入者之间，归属节点会保留每个内存填充的内容，检查 waiter 重新进入时的当前数据，对填充内容进行扫描，在并行方式读取一组数据时，进行 put 操作以及脏探测更新，确保 `DMAWrite` 和 Zicbom 的查找不会与 `FAST_TAG_LAUNCH` 的并行方式读取发生冲突，并连续执行跨集合及集合内的查找操作。两次 DMA 读取之间有一个冲刷或无效性检查，以确保后续读取能够继续在填充区域中进行，从而为管理请求腾出空间。流式处理案例会检查方式 0 的未命中放置、缓存行的驻留时间、其他方式的脏 hit，以及当某个固定方式被释放后的进展情况，包括另一种方式的实时预填充操作。在出现新的 hit 并固定方式 0 之后，掩蔽的 DMA 写操作会使用备用方式。重新使用其插槽必须恢复原始的流处理偏好。预取情况会检查为预取保留的完成插槽、无填充标志、预取填充、填充预留以及最后的写回插槽，同时还会处理 PutM 和替换操作，这些操作与实时预取相关。干净与脏的逐出操作、命中次数、无效方式的填充，以及要求逐出的操作，都与以相反顺序返回的延迟写入响应共享同一个窗口。数据和指令流在写入回压后各自保留一个提议，并在收到响应后继续运行。该测试平台通过预取方式运行其代理端口。这些测试在单元 shard 中进行。程序 shards 在两种内存配置下都进行了连贯的层次结构测试。仿真中正在进行整个 L1D 的维护操作。综合测试涵盖了 32 位和 56 位物理宽度的两种缓存行大小。四路 L1D 几何检查对标签 RAM 进行了 32 位、48 位、49 位和 56 位的详细检查。块 RAM 配置还会检查所有四个副本的命中端口。当标签条目从 36 位增加到 37 位时，它会检查从两个打包的存储库变为四个存储库的变化情况。

`coherence_home_progress`、`coherence_home_progress_full` 以及三种陈旧线路复用情况在单元测试 C 中运行。集群压力测试和填充循环情况，以及三种 `ddr_dma_reset*` 测试案例在单元测试 B 中运行。详见 [单元测试平台预算](#unit-bench-shard-budgets) 部分。压力测试包括内存响应顺序和延迟、授予与释放的背压，以及被屏蔽的 CPU 和 DMA 写操作。他们检查每次 DMA 读取是否与 CPU 存储流中已安装的记录边界相匹配，如果存在探测快照的话，则会进行进一步检查。他们还会检查每个缓冲的记录、CPU 加载、存储确认、贡献者计数以及最终扇区数据。集群的加载和存储进度测试不考虑复位过程中的确认、读取回复以及覆盖率事件。输出结果可以保持初始值，直到第一次同步复位时刻。一个 hart 负载可以观察到从写入确认开始的 DMA 写入操作的合并字节数据。在写入操作获得许可之后发出的加载操作必须包含该写入操作，尽管之后可能会有其他加载操作与之重叠。数组的更新发生在接受操作和许可操作之间。释放操作会使 DMA 请求失效。在探测服务和数组更新之后，按照 [缓存 README](../hw/rtl/lib/cache/README.md#coherent-one-hart-cache-path) 中描述的那样，对同一个 32 字节扇区进行 hart 和 DMA 请求的后续排序。

每个固定的存储配置文件在存储流过程中都需要进行 DMA 读取操作，其中包括那些在允许读取的窗口内能够访问到同一存储器的读取操作。在不连续字节阶段结束时，会进行一次掩码 DMA 写入操作，并且需要执行三次 hart 读取操作来读取所写入的双字数据，同时释放存储器的控制权。每个存储配置文件都需要一个在写入许可和释放之间严格发生在同一存储区域上的 hart 读取操作。这些存储配置文件还需要合并的存储、较晚的许可以及从借用端点获得的存储安装。直接映射和宽存储配置文件需要两个同时进行的写入回退操作。这种宽分布的需求也要求 AMO 以及非分配型 DMA 读取。DMA 读取会采样多达八个排队中的标量写入操作，这些写入操作发生在存储设备的安装边界附近，因此它们的接受与授予的窗口与从八条记录缓冲区中释放的存储资源的时间窗口重叠。冷读和随机扇区读取仍然需要处理。该直接映射配置文件保留了 4000 次写入操作，以及七个相同扇区的 DMA 窗口。

一个独立的阶段让 AMO 在相同的字节上执行 DMA 写入操作。无效化操作会安排两次写入的顺序。AMO 的读取和最终的 DMA 读取必须与这个顺序一致。内存请求和 CPU 的读取响应会独立地停顿，且中断时间从零到三个停顿周期。

`coherence_home_store_progress` 使用了一个 hart 的 L1D 和 DMA，以及四路 128 KiB 的 L1D 和四路 2 MiB 的归属节点。它需要所有八个归属节点填充和八个存储记录被占用，同时还需要三个借用的存储端点以及四个脏逐出操作。在加载存储之后，有三个 DMA 读取操作在存储之后进行，而其他 DMA 操作则争夺填充机会。一个正在存储的字必须将其缓冲的写入操作传递给双字的另一个字。当其依赖的掩码写入操作在存储缓冲区已满时合并，而两个字的加载操作则等待写入操作完成。冲刷结束后，测试平台会检查内存中的每一字节，并通过 DMA 方式进行处理，同时在冲刷之后还会检查后备内存中的内容。

| 注册表项 | 种子 | 标量写入 | 配置 |
| --- | ---: | ---: | --- |
| `coherence_cluster_stress` | 1 | 3000 | 三个 L1D 端点以及四个归属节点 |
| `coherence_cluster_stress_direct_mapped` | 11 | 4000 | 三个 L1D 端点以及直接映射的缓存 |
| `coherence_cluster_stress_wide` | 41 | 1500 | 八个 L1D 端点，更大的地址范围，地址映射器以及不分配直接内存访问 |

```sh
./scripts/frost.py cocotb coherence_cluster_stress
FROST_CLUSTER_STRESS_SEEDS=1,2 ./scripts/frost.py cocotb coherence_cluster_stress
./scripts/frost.py cocotb coherence_cluster_fill_cycle_2
./scripts/frost.py cocotb coherence_cluster_fill_cycle_4
./scripts/frost.py cocotb coherence_cluster_fill_cycle_8
./scripts/frost.py cocotb coherence_cluster_completion_reserve
./scripts/frost.py cocotb coherence_full_line_pressure --testcase fence_pair_upper_put_behind_reader
./scripts/frost.py cocotb coherent_zero_c0
./scripts/frost.py cocotb coherent_zero_c0_link1
./scripts/frost.py cocotb fence_pair_drain
./scripts/frost.py cocotb fence_i_pair_drain
./scripts/frost.py cocotb coherence_home_progress
./scripts/frost.py cocotb coherence_home_progress_full
./scripts/frost.py cocotb frost_cluster_memory --testcase streaming_miss_with_dma_ingress
./scripts/frost.py cocotb coherence_home_progress_cpu
./scripts/frost.py cocotb coherence_cluster --testcase stores_combine_behind_a_held_grant
```

`FROST_CLUSTER_STRESS_SEEDS` 选择一组用逗号分隔的种子值，而 `FROST_CLUSTER_STRESS_STORES` 则设置标量写入次数。经寄存的种子值和存储计数必须满足其覆盖率的要求。使用不同的种子或计数进行的探索性运行会在保留数据、所有权和进度检查的同时，发现未命中的情况。 `FROST_CLUSTER_STRESS_TRACE` 在每次上升沿之前将 L1D 状态写入容器内的路径。相对路径从 `tests/` 开始。[读取-转跟踪](fixtures/coherence_cluster_read_turn_trace.txt) 记录种子 1 序列，安装后的加载授权必须在下次存储查找之前释放读取的债务。

这些有向填充操作将较晚的存储权限和 DMA 读取器分配给了这些填充操作：一个较晚的填充操作包含三个 L1D 端点（两个或四个归属节点填充操作），以及三个借用填充操作，这些借用填充操作包含八个 L1D 端点和一个归属节点填充操作。存储系统会获取剩余的填充数据，每个存储单元都会进行排水操作，而坐着的读者则观察较晚的存储单元的数据。在验证框架中，当存在八个 L1D 端点时，归属节点的完成次数是最少的：比 hart 的需求链接的标识数多一个。三个较晚的存储操作占用借用的端点，而七个 DMA 读取器则在其归属节点上竞争剩余的完成机会。与此同时，处于最前面的存储正在等待端点 0。当读取器仍在等待时，处于最前面的存储进入了归属节点，而所有的存储和读取器都耗尽了资源。该集群组合案例包含了一个存储授权，并检查了背后两个存储组合后的性能事件和数据。

这些缓存组件套件可以在没有应用程序的情况下运行。可以通过密钥选择完整的套件。运行工具会检查所有必需的案例是否都运行了，因此可以省略 `--testcase`。

```sh
./scripts/frost.py cocotb frost_cache_sequences_32
./scripts/frost.py cocotb frost_cache_sequences_64
./scripts/frost.py cocotb cache_dma_peer
./scripts/frost.py cocotb lq_coherence_port
```

`frost_cache_sequences_*` 键都使用 `frost_cache_test_harness`，其 L1 缓存行大小为 32 字节，采用直接映射的 L1D 结构，具有两个预取 ID，并且 DDR 响应会进行重新排序（种子值为 3731）。后缀用于指定 L2 缓存行的字节大小。

* `test_cluster_prefetch_reorder` 通过 ID 对并发的 L1D、L1I、寻址、DMA 和预取请求进行校验，并基于字节镜像进行处理。它要求实际进行乱序填充操作，并在使用栅栏机制后检查掩码更新情况。
* `test_maintenance_last_fill` 在其 L2 缓存行的最后一条指令填充之后，保存一个脏的维护写回操作，并随后检查每个扇区。
* `test_hart_dirty_eviction` 在逐出过程中交换了 页表遍历器 和 DMA 探测目标。它检查 页表遍历器 的优先级、脏写回数据以及完成状态、探测确认、释放操作以及请求者 ID。
* `test_dma_line_hold` 使用 DMA 固定装置的缓存行感知加载队列。它将无效化完成的操作延迟 24 个周期，并在 L2 接受之后检查重新播放、LR 取消以及排除匹配的原子操作。

`cache_dma_peer` 将 DMA 序列器直接连接到加载队列、`lq_coherence_port` 和 `sc_pending_unit`。测试平台负责分派任务、探测响应器以及内存管理。`test_dma_atomic_windows` 在另一条线路进行的同时，保留较早的 AMO 或成功的 SC。探测过程会占用探测之前的线路。 `test_dma_admit_inval_release_same_line` 在 DMA 写入能够进入 L2 之前，会检查匹配的 LR 的回填和取消操作是否正确。`test_dma_late_reply` 会检查是否有过期的回复导致 L0 被回填，并且确保新的 LR 或 AMO 能够等待释放。这种配对方式使组件接口能够独立于 CPU 的归属节点一致性路径来运行。

`lq_coherence_port` 单独驱动端口。在其加载队列无效脉冲时，`test_pending_observation` 呈现加载器的第一个观测结果。下一个周期会比较该观测结果仍保留在流水线寄存器中的线路状态。该测试会检查每个标签在完成后对应的标签掩码，同时会检查寄存器和表格中匹配和不匹配的行。

在核心中，L1D 存储了从探测捕获到重放标记过程中的加载队列。这会阻止 L0 命中、存储转发以及正常和推测性读取的启动。没有任何观测数据能够到达无效化脉冲。在比较时刻的实时观测数据已经存储在表中了。干净的接纳完全避免了无效的确认。

`coherence_full_line_pressure` 会延迟一次存储未命中，该未命中将替换一个脏的上级区。原始块中的八个连续存储操作会在借用的端点上同时访问两个区。控制流程会将未命中情况返回到 GrantMZero。读取操作会等待归属节点允许在 GetMZero 之后进行 DMA 读取。被替换的缓存行必须写回，以便上层扇区能够安装。两次安装之后必须分别进行完成和释放操作，并且读取器必须看到所有四个新的上层双字。

单元测试中，程序在 `coherent_zero_c0` 和 `coherent_zero_c0_link1` 节点上运行 `cbo.zero`，而在 `cpu_top` 节点上则使用 128 KiB 的存储空间，通过四路 L1D 协议进行通信，总共涉及 8 个端点。对于两次独立的 DMA 读取和一次侧加载操作，AXI 读取响应出现延迟。DMA 停顿发生在归属节点停顿 GetMZero C0 的同一边缘处，紧接着一个控制运行，该控制运行首先通过单个仲裁选择周期完成 GetMZero C0。缓存行检查了 C 操作的精确传输顺序。控制行则确保 C0 优先执行，并且每次 DMA 读取都按照该顺序完成：这些读取操作涉及不同的缓存行，而 L1D 的页面过滤器可以提前处理第二个快照。两次运行都检查了零释放、脏的上层扇区写回和重新加载、DMA 读取有效载荷，以及返回给 hart 的零数据。

`fence_pair_drain` 和 `fence_i_pair_drain` 在 `cpu_top` 上重新执行两个调度。它们在上层扇区处于待处理状态、存储清除、一次指令退休、八次已退休的加载值以及最终标记 PC 时，检查 ROB 头端的围栏 PC。只有 FENCE.I 在清除操作完成后，以及在同步完成之后，才请求指令缓存同步。这些测试在 FENCE 之前会冲刷 ROB 指令退休通道。I 冲刷了已经寄存的提交总线。

`coherence_cbo_zero_misses` 和 `coherence_cbo_zero_links` 在零和两个链接阶段之间，将一个上层 DMA 读取操作排队，该操作带有待处理的脏逐出操作。在读取器等待期间，W 必须执行传输操作，而读取器在释放后必须返回零值。使用 32 字节的归属节点线路，`coherence_cbo_zero_equal_lines` 将读取操作排队，排在上层记录的单独采集操作之后。该控制设备会先等待逐出和安装操作完成。

`coherence_home_progress` 在两次加载操作之后检查 CleanBlock，并使用 DMA 等待器进行填充。`_full` 变体在返回读取数据之前先填充了六个插槽的主分区。这两种情况都要求在最后一次加载回复后的 1,024 个周期内完成排水操作。这两个读取器测试分别针对普通的 PutM 服务进行验证，测试过程中，W 功能可以自由运行，同时也会在 W 功能被保持的状态下运行，以检查在 GrantAck 之前是否确实已经吸收了待替换行中的脏数据。而单读取器控制测试则会在 W 功能被保持的状态下自由运行，并再次进行该测试，以检查吸收过程是否正常。在每种情况下，干净的数据必须在 GrantAck 之前一直保留。

同样的缓存机制会将命中请求随机分配到路径 0 的两个扇区中，这一过程可能会因流处理 DMA 操作未命中而中断。系统必须重新尝试，在空闲路径上重新分配一次，并在 1,024 个周期内完成释放操作。 `frost_cluster_memory` 对生产 DMA 输入进行重复检查，进行一次未完成的探测，并延迟 24 个周期才得到回复。测试平台从相同的初始数据开始，生成 AXI 缓存行和预期的 32 字节扇区，然后独立于 AXI 写回操作来检查 DMA 的回复。在 WFI 过程中，`coherence_home_progress_cpu` 同时运行 ingress 和 hart。这两种测试分别允许 4,096 次和 6,144 次循环，并且每次请求都会检查一次正确的外部响应。

`coherence_l1d` 检查了当一行数据未命中时，即使 CPU 在响应后立即重新使用每个读取 ID，也仍然会产生八次未命中的情况。`coherence_l1d_stream_3`、`coherence_l1d_stream_4` 和 `coherence_l1d_stream_8` 也分别检查了在加载过程中，当加载操作与填充操作同时发生时，未命中的情况。两个小组重复进行加载操作，并在未命中时插入空闲时间，同时比较加载后的命中次数和未命中次数与发出的请求数量。三种多加载配置还会连续返回两次授权。在指令退休过程中会检查不同的查找结果，在提交时执行相同的查找操作，在复位过程中也会执行相同的操作，并且在每个存活的读取操作中只响应一次。同时，C 和 U 的操作会被延迟。

本地 `coherence_l1d_overlap_races` 测试平台需要在一个空闲的冷读情况下，在接受后等待四个时钟周期，并在背压条件下继续测试。它会在每次命中时检查插槽的重复使用情况，在两次未命中时再次进行读取同一扇区，还会进行竞争性的存储操作，并在每次命中-端口查找的每个阶段进行复位操作。在端点选择之后到达的脏扇区探测会延迟直接的 GetS 操作。该探测必须返回脏字节，加载操作必须完成一次，而无效的扇区必须从归属节点重新获取这些字节。

测试平台使用四个端点以及 `WRITE_OVERLAP=1`。对于成功和失败的情况，必须在 `Update` 处或第一个 `UpdateWait` 周期内进行存储提交，以阻止读取操作。在提交时进行的提交则太晚，无法取消该操作。该测试平台还会在三个写入阶段检查探测器的响应是否干净，处理授权错误和写回信用，检查命中端口以及 `cbo.zero` 联锁情况，并在读取或存储数据转移过程中进行复位。交替修改扇区可以实现环线范围内的数据重用，同一组中可以使用两个不同的标签。在重新使用的存储过程中进行复位操作时，必须处理其存储单元，并排除较晚的存储单元。在晋升边缘进行合并操作时，必须提供最新的存储单元。在该边缘发生致命停止时，必须防止被晋升的存储单元在复位前进行写入操作。使用 `./scripts/frost.py cocotb coherence_l1d_overlap_races` 参数运行测试平台。

`perf_csr_half` 在分派任务时独立于 CSR 的提交进行，以在从禁用状态或分派状态切换到 L1I 访问时检查 HPM3。在 L1I 处于空闲状态时，早期和后期计数器的值必须保持为零。该控制机制会在切换过程中抑制 HPM3 的操作，并确保下一次 L1I 访问的计数正确。

`pmu_accounting` 也从可执行内存中运行 [压缩间接跳转检查](../verif/cocotb_tests/integration/test_cpu_top_pred_fence.py)。在两个对齐的 C.NOP 指令之后，槽 1 看到被保留的 `0x8002`，它实际上是一个 JALR 指令，但必须陷入。测试会检查非法指令导致的陷入、序列化请求，以及活跃的 `PRED_FENCE_INDIRECT` 计数器是否发生变化。这些对策会循环执行，因此合法的 C.JR 控制会在 C.JR 处于 PD 状态时将未处理的分支放入 ID 队列中。ID 具有优先权，会预留一个周期来等待 C.JR 成功完成，然后目标才会报告成功。还有两个案例处于 `0x8002` 状态，或者解码队列中的任何一个 slot 中都存在合法的 C.JR，但对应的分支尚未解决。只有合法的跳转才能让前端停顿。最后一个案例会获取一个 JALR，其上半部分出现错误，并检查是否触发陷阱，同时不会触发计数。

`coherence_l1d` 存储了一个探测回复，用于检查跨授予的单个授予申请、有序读取错误以及以下存储的安装。其探测服务案例在归属节点字节准备就绪后提供 P。它会检查第一次读取以及重复读取的情况，并快速失效被保留的修改副本和降级后的共享副本。当本地 AMO 或两次读取之间的 SC 操作成功时，下一次快照会提供新的字节数据。其存储类会检查重叠的字节掩码、相同扇区的顺序、持有的扇区覆盖率、基于探测的重新获取、冻结的写回冲突以及致命的获取错误。在提示接受过程中，对经寄存的 LR/AMO 取消进行探测，通过 U 完成原子级排空，并检查在多个授予之间使用的或空闲的读取机会。保留的探测回复会保存未使用的信用。这两个、四个和八个端点的情况还比较了特定时钟边沿的授予顺序、冻结的写回槽位以及填充提升。`coherence_l1d_grant_pressure` 测试平台在 16 个不同的集合中初始化待替换行，同时继续存储的借用、探测以及定期的写回确认操作。 `coherence_cluster_lr_credit` 测试平台重复对具有一个归属节点的私有 LR 信用检查，以及一个未解决的放盘操作。组合流测试平台在切割操作超过连接的 LR 响应时，会检查预约抑制情况。无论是通道还是陷入路径的测试，都会跟踪每次加载过程中的 CDB 数据包以及两个指令退休通道。重放必须在加载点处陷入，而不进行指令退休，并在重新发射时读取新的字节数据。 `coherent_cut` 测试平台在连续传输拍中向已接受的存储位置返回不同的传输拍，包括被删除的加载项。它会在接受、确认和安装部分存储的过程中延迟旧的加载响应，然后检查后续的加载项是否无法使用来自 L0 的过时数据。 `hitpath_probe_order` 发射一个无效的探测帧，穿过较早加载的 L1D 命中路径，然后向同一地址发射一个较早的加载指令，该加载指令会读取新的值，而原本读取旧值的较早加载指令则必须重新执行，而不是退出。`hitpath_probe_order_probe_launch` 和 `coherent_stream_order_probe_launch` 重复上述两个验证框架的过程，而 `LQ_PROBE_LAUNCH=1` 则继续这一流程。 `cached_store_burst_test` 会检查被屏蔽的存储操作、机器模式 ECALL、FENCE.I、SC 以及 AMO。每次陷入事件结束后，都会有一个存储操作被执行到新的缓存缓存行上。这些存储操作和 ECALL 共享一个指令缓存行。程序在陷入事件返回后，会检查存储的变量。其 CPU 监控器在 ECALL 期间需要接受存储，FENCE.I 会等待。它会跟踪每个已存储的缓存存储，通过存储队列、写缓冲区和 L1D 记录进行跟踪。它会检查数组接受处的字节，并在记录退休两刻后要求写入完成脉冲。陷入指令退休和原子性准入等待最后一次安装。

`irq_take_latency` 用于测量来自 23 种监督指令组合的委托 STI、LCOFI、SEI 以及嵌套 STI。每次尝试都必须处理一次中断。在 BRAM 模式下，普通模式的限制为 200 个周期。在 DDR 模式下，其限制为 `200 + max(0, R - 80)`，而 `R = DDR_MODEL_LATENCY + DDR_MODEL_LATENCY_JITTER + (DDR_MODEL_REORDER ? 7 : 0)` 则有所不同。这里的 `R` 表示调度前的最大延迟值。即使有作业种子，IRQ 注册表条目仍然保留校准后的 DDR 相位、呈现周期以及仅基于容量的 READY 策略。争用和背压可以提升服务质量。这一额外的许可涵盖了一次已经被接受的指令填充操作，该操作会延迟处理程序在提示陷入后对 `time` 的首次读取。BRAM 从不使用 DDR 资源，因此他们不会获得任何指令填充的许可。

`chase` 和 `mixed` 各自都有独立的 100 周期限制。只有 `st_stream` 使用多存储预算：`ceil(7 * M / 5)`，在单调上包络 `M` 上有一个固定的 40%边际。 `fixtures/irq_take_latency_profile.json` 记录了来自多个启动种子的数据，这些数据包含了 DDR 时钟延迟为 1、38、80、144、154 和 160 时的峰值值，抖动为 0 和 31 时的情况，以及 BRAM 和 DDR 代码中的重新排序情况。每个信封结会在其程序内存层内，针对种子以及所有较低或相等的延迟、抖动和重新排序设置进行最大化。每个结至少包含三个启动种子，变化较大的点会获得额外的样本。对于每条延迟曲线，参考值会选取上述节点上方的最小凹曲线，并向上取整。这个“上壳桥梁”在观察到的峰值之间弯曲，能够在启动种子或编译后的限制值导致峰值移动时，保护附近的设置。 `irq_latency_limits.py` 通过精确计算，以线性方式处理延迟和抖动。当延迟、抖动或重新排序增加时，预算始终不会减少。原始测量值可能会受到缓存、预取和 DDR 延迟阶段的影响而下降，但这些下降不会降低整体性能范围。校准使用的是已确认的数据，而非当前测试运行的结果。自动限制范围包括延迟 1..160，抖动 0..31，其他内存设置则需要明确指定 `STREAM_LIMIT_CYCLES` 进行覆盖。它包括高速 DDR 的控制器缓存行，以及默认 L2 预取器所测量的重叠部分（提前八行，在传输过程中进行三次数据请求），此外还包括头部和预览 L1D 数据获取。对于 16 个 SQ 存储和 4 个 L1D 记录，统计 10 个序列化的 DDR 响应未命中未预取，从而掩盖了这种损失。

陷入的进入会停止指令退休，并等待已提交的 SQ 条目和 L1D 存储记录，冷部分存储可能需要对 DDR 进行填充以取得所有权。并不要求所有脏的缓存行都写回 DDR。该配置文件是默认预取启用配置下，以及程序的四个试验阶段的回归包络，并非架构上的限制。

在每一个 DDR 控制节点处，测量的填充减速检测门槛为 **每次 DDR 读取额外需要 175 个周期** 或更高：80/0/1、154/0/1 和 160/31/1（延迟/抖动/重排序）。该阈值采用了每个种子在四次试验中最差的 `st_stream STI` 延迟值作为参考。该控制机制对服务于存储流区域的每次 DDR 读取操作都增加了相同的延迟，包括预取填充操作，而声明的内存参数保持不变。三种控制种子和三个角落的所有九种组合，其延迟都必须超过其上限至少 2%。这些测量值和种子数据被记录在 `fixtures/irq_take_latency_fill_controls.json` 中。

改变延迟也会改变预取和抖动阶段：+125 的延迟至少比九个上限高出 2%，而+150 的延迟则低于一个上限。最低延迟是指在测试的 25 个周期步骤中，从 100 开始，最小的均匀下降幅度，其测量值以及所有更高的测试步骤都至少比每个上限高出 2%。较高的停顿阶段需要至少经过 300 次检查，而低于最低限度的停顿阶段则只需经过 100 次检查即可。较小的停顿可以在正常启动-种子变化的范围内得到满足，这些限制仍然保持固定的 1.4 倍乘数，适用于单调函数的情况。在预取功能被禁用且预取距离缩短至一行的情况下，这三种控制点也必然会失败。这些是用于该配置的测量回归控制点，并非针对所有工作负载的架构性保证。

该工具会对程序预算和模拟器应用相同的默认设置、种子抽取、注册表引脚以及外部覆盖项。空 `DDR_MODEL_LATENCY` 选项会选择 80 周期默认设置，数值型 Verilog 字面量会被转换为十进制形式。 `EXTRA_CFLAGS` 中的优先运行者拥有的响应预算定义将被替换，而其他标志以及明确的 `LIMIT_CYCLES`、`CHASE_LIMIT_CYCLES`、`MIXED_LIMIT_CYCLES` 和 `STREAM_LIMIT_CYCLES` 的覆盖仍然可用。`LIMIT_CYCLES=0` 表示不强制限制的情况。手动构建默认使用 80/0/0 BRAM 参考配置，经过配置的仿真运行则从运行器获取存储流预算。

`l2_capacity_chase_smoke` 对加载依赖的测量程序进行了测试，使用的缓存行分别为 8 KiB、16 KiB 和 32 KiB，L2 缓存的大小为 4 MiB。为了进行完整的本地测量，需要运行 `FROST_VERILATOR_EXTRA_ARGS=-GL2_CACHE_BYTES=4194304 ./scripts/frost.py cocotb l2_capacity_chase`。检查恰好有四条 `L2CC` 缓存行，其大小依次为 1024 KiB、3072 KiB、4096 KiB 和 5120 KiB，之后是固件的 `<<PASS>>`。该单个 XML 结果无法确认环的大小。`l2_capacity_chase_capacity` 使用 32 KiB 的 L2 缓存和 4 KiB 的私有缓存。每次启动必须在已加热的 8 KiB 环上加载 128 个相关数据，在 128 KiB 环上加载 2,048 个相关数据。在每個環內，只有 DDR 的讀取數才會計算在各自的限額內，最多為四，至少為 256。快速的 Python 測試也會對不合法的尺寸、短循環、錯位指針以及超出範圍的指針進行編譯和執行。本地修改扇区 AMO 和 SC 案例在查找、结果、写入和释放过程中保持每个探测类，准确保留预留和预授权损失，并通过接受的、被吸收的逐出操作来保留已安装的字节数。 `coherence_local_atomics` 和 `coherence_local_atomics_8` 在本地所有权期间保持一个不相关的相同集合许可未安装状态，分别拥有三个和八个端点，以及一个和四个方式。

`coherence_l1d_probe_filter` 作为拥有探测页面过滤器的 L1D 的归属节点（PROBE_FILTER 2）。一旦启用延迟模式，快照和待替换行的回取操作会在捕获后的周期中完成，而标量命中则继续以完整的速率进行，同时伴随着快照流。脏扇区、实时获取操作、等待存储记录、实时放置槽位、冲突的桶、LR 预留资源，线路维护以及 AMO 的收购过程都遵循了完全相同的步骤，并且给出了完全相同的回复，即使页面不存在，执行 ProbeInvalidate 操作时，无论是否启用延迟模式，都会产生相同的错误。一份关于桶计数、饱和度以及 defer 寄存器的 Python 参考文档，能够预测每一个会被跳过、已经跳过的，以及被强制执行的脉冲。 `coherence_l1d_probe_filter_observe` 和 `coherence_l1d_probe_filter_off` 分别运行相同的案例，其中 PROBE_FILTER 的值为 1 和 0 作为时间参考。`coherence_l1d_probe_filter_endpoints` 则使用四个请求端点来运行这些案例，因此加载失败会占用非零端点。`coherence_l1d_probe_filter_saturation` 使用 2 位计数，因此一个包含四个扇区的桶会一直处于强制状态，直到所有 L1D 扇区都失效。

测试平台记录了在脏 DMA 读写过程中被占用的所有 8 个 CPU 读取操作。其无效化处理会延迟完成操作，并检查响应旋转以及字节写入的保留情况。

`debug_test` 执行 JTAG 控制、内存访问以及 BRAM 指令镜像功能。调试器会执行一个对齐的双字补丁中的两个字。它跨过未对齐的 `ld` 和 `sd` 加载数据到 DDR，每次加载都作为一条指令通过未对齐访问引擎处理，并且检查在调试模式下，程序缓冲区中的相同加载操作是否也会引发异常。它还会检查对缺席触发 CSR 的抽象传输、在触发 CSR 读取时的精确程序缓冲区终止，以及单步执行时在探测点及其非法指令陷入处理器的停止。一个正在运行的探测程序会等待较早的缓存存储被清除，而在被压缩的分支路径上分配的探测程序则会使陷入状态保持不变。在 M、S 和 U 中，执行 EBREAK 时，会检查其自身的 `dcsr` 启用状态是否与其他两个启用状态相匹配。只有在 M 中恢复时，才能在断点步骤中保留 MPRV。分为三个独立的测试步骤：从 MRET 到 S，从 SRET 到 U，以及一个需要委托处理的用户指令。每次返回后，都会检查恢复后的权限和状态，然后执行中断处理，此时步进功能被禁用。当匹配位被清除后，步进会在陷入处理程序处停止，停留在第一条指令处，包括在委托的断点处。步进到未映射的页面会将取指错误延迟到下一步。在进入陷阱处理模式的步骤中，针对带有标签的 PC 进行检查，以确保指针掩码不会破坏指令地址、陷入值和处理程序地址。程序缓冲区还会检查 `dcsr` 的写入掩码，并观察在启用和禁用的计数模式下，`mcycle` 和 `minstret` 在 WFI 和 WRS 指令中的变化。单个步骤还会针对每个等待指令检查一次指令退休。

`debug_test` 和 `debug_openocd_test` 中的 OpenOCD 会话在 `park_forever` 处都需要等待一个 WFI，当 HALTREQ 到达时，需要等待该 WFI 之后的四个字节的 PC 数据，然后在恢复后再次等待。无论是否发生复位，UART 故障仍然会导致系统崩溃。

`debug_fence_test` 和 `debug_fence_async` 分别存储着温暖的 BRAM 数据和缓存的 DDR 指令，这两个存储体都执行了相关操作，包括执行 FENCE.I 指令，并在一个命令中调用该存储体中的相关代码。在这两种时钟配置下，BRAM 存储器的响应数据和 fencing 操作都会保持状态，直到两个存储体中的数据都耗尽之后，时钟才会停止。它们还允许在加载器对不同行进行写入时，在存储单元之间产生隔离的开口。相邻的半字存储跨越一个字边界，测试会检查被保留的邻居数据以及恢复后的 `dpc` 在 `c.ebreak` 处的状态。该缓存的 DDR 存储情况检查了 L1I 的升温以及 FENCE.I 中的回填操作。该 L1D 缓存行处于脏状态，且没有 DDR 写入或 BRAM 镜像写入操作。此外，第一次恢复调用时出现了停顿。一个双字的 BRAM 存储操作在其第二个镜像部分出现停顿，而一个较晚的调试存储操作则等待一段时间后才完成。压力测试在时钟空闲的情况下进行了 22 次连续的双字存储操作，而在时钟被占用的情况下则进行了 24 次操作，占用时间为 128 个 SoC 时钟周期，涵盖了第一个 BRAM 存储体中分频时钟的所有四个阶段。异步运行情况下，时钟被占用的时间达到了 16 个 SoC 时钟周期。每个突发操作都会检查每个存储单元，包括镜像字、每个响应、 屏障指令 排序以及新指令的执行过程。Sibling-store sweep 会按照两种不同的顺序，分别写入一个 BRAM 行中的两个部分，同时改变延迟时间，并分别发出零、一或五个存储指令。每次测试都会检查端口 B 的选通信号、每个存储设备中的空闲写入器、端口 A 的 `MirrorRead` 样本和指令写入，以及 FENCE.I 执行后的结果。程序缓冲区存储还会同时显示 AW 和 W 的值，而取指则保留本地端口的状态。向存储器的跳转取决于倒计时归零，从而在循环-分支误预测的情况下保持取指窗口的连续性。在 `dmcontrol.ndmreset` 清除调试模式之前，从设备会同时接受 AW 和 W。该测试会检查地址和数据是否保持缓冲状态，直到本地端口在调试模式结束后接受标记写入。单独的 SoC 测试还会在复位后仅对 AW 进行缓冲，同时对 W 进行测试。这个案例及其无复位控制都需要进行一次镜像推送、更新数据以及执行新的指令。`debug_fence_async` 负责执行补丁操作以及兄弟存储检查，而 `FROST_CPU_PERIOD_PS=7000` 则负责相关操作。 `debug_progbuf` 负责检查抽象寄存器传输，包括自动执行数据的两部分、替换并读取程序字后的自动执行过程、显式与隐式的中断处理、精确的异常情况，以及调试模式下的 CSR 访问。在读取 32 位 GPR 之后，程序会设置、清除并交换 64 位 `ddata` CSR 中的位。该测试会检查每个旧值，并在再次进行传输之前，先通过 DMI 读取这两个字。它还会检查 WFI 是否在没有未处理的中断情况下退休，并检测带有计时中断的中断掩蔽和 MPRV 转换情况。它还通过恢复操作来检查 BRAM 和 DDR 通道，并对停顿的 FIFO 响应进行处理。`debug_progbuf_btb_test` 通过捕获分支来训练 BTB，并确保替换它们的 `addi` 指令能够成功退休一次，即使指令填充有延迟，且写入操作与重写操作有重叠。它还执行从程序缓冲区到 ITTAGE 的间接跳转，并检查在调试模式下是否没有任何 ITTAGE 或 backing-BTB 到达 PD。调试模块测试平台会检查停顿的切片请求以及重叠的程序缓冲区写入操作。该预留站单元在第二次端口发射、双发射、同时分派和发射以及冲刷之后检查容量。其随机冲刷测试将发射的标签和操作数与模型进行比较，包括最后一个分阶段的数据包。

`coherent_cpu_faults` 测试平台在清洁更换后会出现 SC 回填错误。其 `pbmt_io_interrupt_sweep` 将字节寄存器与 Sv39 PBMT=IO 关联起来，通过物理 MMIO、DDR 别名以及低 BRAM 来实现。对于每个映射，它会在每个周期中执行 MSIP 检测，这些周期从不间断 AXI 读取握手之前的 20 个周期开始，一直到加载指令退休之后的 4 个周期结束，每个周期进行一次检测。它检查了保存的 PC 数据、一个已接受的读取操作、一个指令退休，以及 `mret` 之后的原始字节数据。相应的 `pbmt_nc_interrupt_sweep` 检查是，从内存中重新播放的 NC 加载在中断窗口中，而物理设备仍然会进行一次读取。另一个测试则使 DDR 别名响应延迟 500 个周期。IRQ 和调试入口必须在 NC 回复之前出现，并且会在返回时引起第二次读取。对于 IO 操作来说，两者都必须等待指令退休。`pbmt_alias_window_leaf_store_faults` 检查了通过 NC 叶子进行的存储操作，该叶子的 PPN 位于 DDR 别名窗口中，并且该操作会导致 7 的异常，该异常与 `mtval` 中的 VA 有关，没有向窗口发送任何内容，而是让 DDR 字段保持原样不变。 `cpu_top` 没有别名解码，因此测试平台会看到任何传输到窗口的地址。`ptw_walk_cache` 存储了所有三种尺寸下，NC 和 IO 操作的案例。成功的本地原子操作会在每个所有权阶段插入中断和调试请求，检查较新的异常，并在对已修改扇区的 DMA 读取后，比较热扇区、新鲜扇区和 SC 延迟。每个 AMO 操作器都以 W/D 宽度运行，包括字偏移以及所有 aq/rl 编码。

`coherent_cpu_local_contention` 保存来自另一组的较早加载内容，直到较晚的加载有未完成的读取操作。较早的响应使得 SC 能够到达 ROB 的头部。测试平台在 SC 发起请求时提供 DMA 功能，并在 L1D 接受 SC 的请求时返回较晚的读取结果。在中断或调试请求待处理时，相同的授予和 DMA 探测必须保持阻塞在 `Update`、`UpdateWait` 和 `LocalRelease`（第 5、6 和 13 阶段）。CPU 会退休 SC，并在控制进入之前提供其标记的写入操作。

第二个案例也在等待那些需要处理的加载或存储操作排队之后，才会返回较早的读取结果。它会在 `LocalWaitWrite` 中设置一个本地 SC，以阻止 DMA 写入操作生效。当 SC 被激活时，它会释放较晚的读取结果。对齐的加载访问错误或已经寄存的未对齐存储错误会使得第一个 SC 结果插槽无效。无论是否使用机器软件中断（MSIP）机制，该机制都会检查所持有的探测是否与插槽限制重叠，并且确保标记写入在缓存捕获探测并在有限时间内返回 `R` 之前完成。在 MSIP 待处理的情况下，它还会在陷入操作之前，检查 Drain 操作是否与已提交的探测结果以及受保护的 SC 提交操作重叠。

相同的地址控制通过 DMA 方式将操作数写入内存，耗时 256 个时钟周期，并检查 DMA 和 SC 的写入顺序，这些写入操作会基于全扇区读取的结果进行校验。在初始的 LR 门之后获取指令时，包括推测性请求在内的所有指令获取操作都能正常进行。设备读取操作则会提供下一个 PC 值。它会回溯到等待循环，直到 DMA 操作完成，并且第一次的增量值被检查出来。之后，同一个 hart 必须在不同的代码页上完成第二个 LR/SC 循环，并增加第一次循环后读取回的值。

测试平台会检查缓存和未缓存的 SC 的精确地址和 W/D 大小是否匹配，包括每次操作后的存储值。它会检查架构级陷入的原因、EPC 以及虚拟故障地址，无论是否进行转换。回填操作还会检查调试指令是否严格按照选定的写入和释放操作进行。单步执行的情况会在缓存和私有非缓存内存中，在 SC 或 AMO 之前执行 LR 操作。它们会检查已退休的指令、调试 PC、后续原子操作的缺失以及内存是否未发生变化。后续的调试命令通过设备写入操作报告 DPC，并再次暂停。DMA 读取和字节写入在调试暂停和 WFI 期间检查脏行服务。复位操作会延迟待替换行的写入响应，并在请求和 AW 接受时检查所有权。该 stale 响应无法完成复位后的待替换行操作，且情况检查在复位后进行的数据。Tomasulo 一致性机制通过标记写入完成来模拟 CPU 的原子保护以及归属节点的 SC 结果。准入竞争涵盖了探测优先和原子优先的排序方式。 CPU 和缓存测试平台会执行实现这些接口握手功能的防护和归属节点硬件。FENCE.I 程序通过探测来验证脏代码的可见性。`amo_irq_torture_sim` 执行了 256 次每次 64 个 AMO 的探测。2,048 个计数器中的每一个都必须达到 8，并且其填充内容保持不变。 Cocotb 在每次指令退休时都会检查旧值，并需要一个武装中断来覆盖 ROB 头部的未完成 AMO，并持续保持武装状态，直到机器定时器陷入。

```bash
./scripts/frost.py cocotb --list-tests                                        # 每个目标，附有描述
./scripts/frost.py cocotb hello_world                                         # 一个目标
./scripts/frost.py cocotb cdb_arbiter --random-seed 12345                     # 随机生成种子
./scripts/frost.py cocotb cdb_arbiter --testcase test_random_multi_fu_stress  # 一个 Cocotb 测试函数
./scripts/frost.py cocotb cdb_arbiter --seed-sweep 20 --max-workers 4         # 20 颗种子，每次 4 颗
./scripts/frost.py pytest -m "cocotb and cocotb_unit" -v                      # 由 pytest 收集的单位测试平台
./scripts/frost.py pytest -m "cocotb_real_program and not coremark_pro"       # 除 CoreMark-PRO 之外的应用程序
```

`cocotb` 和 `pytest` 快捷方式会先清理 `tests/`。使用 pytest 时，`-k` 和 `-m` 用于选择注册表目标。`--testcase` 在 shell 中引用函数正则表达式，例如 `--testcase '(test_first|test_second)'`。运行器在设置 `COCOTB_TEST_FILTER` 之前会添加 `$`。`--seed-sweep` 接受一个正数，并提取不同的种子。每次运行都会生成一个独立的构建目录。sweep 会为每个失败的种子运行生成一个复制命令，这些命令来自镜像的 `tests/` 目录。从仓库根目录开始，使用 `./scripts/frost.py cocotb <target> --random-seed=<seed>` 命令，并采用与失败运行相同的选项。

一些目标在注册表中设置测试过滤器或随机种子值。提供的设置必须与注册表中的值完全匹配。`--testcase` 在 `$` 之后具有优先权，且优先于 `COCOTB_TEST_FILTER`。`--random-seed` 也优先于 `COCOTB_RANDOM_SEED`。省略冲突的选项或变量，以使用目标的选择。固定种子目标，如 `vec_perf_bench_v128`，在构建程序之前会拒绝 `--seed-sweep`。

对于 AXI，种子会为刺激信号和对等体行为分别选择不同的流。日志会标识每条流，并打印请求和握手过程中的信息。未经过种子处理的运行会保留指定的固定回归序列。`--random-seed` 和每个 `--seed-sweep` 工作器也会为 DDR 进行种子处理，除非任务明确指定了 `FROST_DDR_MODEL_SEED`。在这种情况下，DDR 保持固定状态，而字符串使得扫描种子的列表具有重复性。使用打印出的种子和相同的作业环境进行重放。IRQ 扫描通过每个工作线程各自的预算来构建程序。如果 `FROST_DDR_MODEL_SEED` 被设置，且没有 cocotb 种子，那么 runner 也会从它中派生出 `RANDOM_SEED`。因此，cocotb 种子会从作业的种子中获取 Python 的 `random`，而不是从时间中获取。这些命名的固定序列并不依赖于此。

以下目标包括有指向的操作数情况以及随机访问情况。可以正常运行目标，或者使用 `COCOTB_TEST_FILTER=boundaries` 来选择新的功能。例如，`COCOTB_TEST_FILTER=boundaries ./scripts/frost.py cocotb vec_vmu_v256 --random-seed 173` 会重新执行分割访问操作。有指向的生成器默认使用种子 `20261219`。该种子会更改数据、顺序或服务时间，同时保留所有必需的案例。每个日志都会报告种子、所需的分类、接受的输入以及检查过的输出。缺失、重复或不匹配的传输会导致运行失败。作为负控制，请运行 `FROST_BOUNDARY_NEGATIVE=mask ./scripts/frost.py cocotb vec_mask_unit --testcase mask_word_boundaries`。这会翻转观察结果的最低位，在进行比较之前必须失败。

| 注册表目标 | 定向入口点 | 检查项 |
|---|---|---|
| `vec_vmu_v{128,256,512}` | `split_context_boundaries` | 加载变化的字节，存储排除以及跨扇区、缓存行和页面边界的重新加载 |
| `vec_integer_exec_v{128,256,512}` | `fixed_point_boundaries`, `mask_alias_boundaries` | 在单个启用或禁用的通道上进行传输拍和饱和处理，并在传输拍和寄存器之间进行掩码写入，这些写入的目标地址是不同且存在别名的情况 |
| `vec_mask_unit` | `mask_word_boundaries` | 计数至 512，并列出所有索引，范围至 511，包括空字以及字边界的两边 |
| `vec_vrf`, `vec_vrf_3w` | `row_mask_boundaries` | 连续在同一行进行读写操作，且读写操作的字节数具有互补性和重叠性 |
| `vec_crypto_exec_v{128,256,512}`, `vec_crypto_exec_reg_v{128,256,512}` | `group_boundaries` | 零、一、重复的通道、相等、互补和相反的输入、行走位以及 SHA-2 的携带 |
| `nic_rx_engine`, `nic_tx_engine` | `rx_page_boundaries`, `tx_page_boundaries` | 两种描述符布局方式：在“DONE”状态下立即复用，以及页面边缘使用字节保护机制 |
| `async_fifo`, `dc_fifo` | `async_fifo_boundaries`, `dc_fifo_boundaries` | 在队列已满的情况下复位，停顿的读取操作以及重复的数据负载导致指针超出范围 |
| `sram_macros_*` | `sram_boundaries` | 最后，每个通道中的最后地址，包含行走、倒置和重复的词，禁用写入以及支持的单通道 |

独立的 `load_queue`、`reservation_station` 和 `store_queue` 套件实际上包含了 `test_capacity_rejection_and_recovery`。它提供了一间空置的房间，此外还有单独的床位各一间，如果同时使用两间房间的话，则可以达到满负荷的使用效率。这些优惠措施故意触发了非致命性的警告信号。只有第一对设备中的第 1 个插槽可以接入。在释放了一两行之后，测试会重新加载这些行，但不进行复位操作，并耗尽所有被接受的工作。测试会检查驻留的 ROB 标签、加载请求和完成情况，包括发射通道以及每个存储设备所写入的字节数。测试使用了独立的容量门限。可信的分派配置要求调用者避免分配过多的任务。

单独运行该案例，以检查警告次数。 Transcript 检查会忽略无关的警告。全套案例中的其他案例可能会触发相同的诊断信息。

```bash
set -eo pipefail
for unit in load_queue reservation_station store_queue; do
    ./scripts/frost.py cocotb "$unit" --testcase test_capacity_rejection_and_recovery 2>&1 |
        tee /dev/stderr | python3 tests/check_capacity_warnings.py "$unit"
done
./scripts/frost.py run pytest tests/test_verification_helpers.py -k capacity
```

该 Python 脚本可以删除或更改警告信息。对于每一条被损坏的观测数据，都必须通过检查。同时，该脚本可以覆盖带有被拒绝标签的现有行，并在标签数量仍然为满的情况下继续处理。

仲裁测试通过持续的竞争来提出请求，并在争用过程中或释放后检查交付情况。使用 `./scripts/frost.py cocotb <target>` 重现该情况。在 `frost_cache_errors` 中，冷填充必须至少失败一次仲裁轮次，且最多失败三次进行下写操作，最多失败四次进行下读操作，或者最多失败一次进行排队确认操作。测试平台还要求填充操作在命中流量持续进行的情况下完成。

指令退休和发射测试比较了在单元输入处循环使用标签的流与包含 32 个不同 ROB 标签的单一窗口。只有前者能够使得两条通道在数千个时钟周期内保持繁忙状态。有关指令退休和恢复对运行程序所施加的限制，请参阅 [CDB 仲裁器](../hw/rtl/cpu_and_mem/cpu/tomasulo/cdb_arbiter/README.md) 和 [预留站](../hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/README.md) 文档。

| 争夺 | 目标 |
| --- | --- |
| 缓存填充、共享线路端口、查找与归属节点定位 | `frost_cache_errors`, `line_port_arbiter_fixed`, `coherence_l1d`, `l1d_lookup_cpu`, `coherence_home` |
| 待读取的数据、存储流量以及指令执行流程 | `cpu_uncached_adapter`, `data_mem_request_router`, `cached_tier_adapter`, `walk_request_select` |
| 结果通道、头部平方根进度、年龄优先级高于较低的整数通道，以及保留已发射的数据包 | `cdb_arbiter`, `reservation_station`, `tomasulo_wrapper`, `cpu_cdb_progress` |
| 头部错误、存储条件及老化写入数据 | `load_queue`, `tomasulo_wrapper`, `store_wbuf` |
| 暂停与数据帧 | `nic_pause_tx`, `nic_pause_tx_gmii` |
| 收集读取数据、进行头端和尾端服务以及扇区写回操作 | `vec_vrf_read_arbiter`, `vec_unit_offhead_v128`, `vec_vmu_v128` |
| 固定中断优先级，在隔离的开口中进行镜像复制，并将写入操作排队在镜像之后进行 | `imsic_default`, `imsic_msi_test`, `debug_slice_writer`, `debug_fence_test` |

便携式和 Xilinx `data_mem_response_mux` 测试平台能够确保加载的模块在通过串行化的 SQ 和 AMO 写入操作之后，以及在缓存适配器完成一个未完成的写入操作之后，仍能保持其地址和插槽 ID。随机化流量通过其完成边来持有缓存的 AMO 请求，并需要在 BRAM 上同时启用 `0x0F` 和 `0xF0` AMO.W 脉冲，同时进行缓存写入操作。

`cpu_axi_master` 测试平台在 CPU 复位后检查发射的响应是否仍然有效。在请求需要“排空标记”、空闲的 ID 以及可用的发射槽位时，该测试平台会进行停顿处理。对于被标记的请求，测试平台会分别停顿在 AR、AW 和 W 之后，并在 stale read 仍然未处理的情况下使请求退休。一个过期的 ID 会一直被阻止，直到其响应到达为止。

明确的 `exec_latency_probe` 目标记录了算术问题、单元结果、适配器结果以及 `.exec_latency/baseline.jsonl` 中的 CDB 广播。`FROST_EXECLAT_TRACE` 选择另一条路径，该路径可以是相对于 `tests/` 的，也可以是绝对的。ROB 分配将发射标签映射到程序地址，因为算术问题数据包会省略它们的程序计数器。测试平台会检查程序的完成状态 PC，并在出现失败或超时的情况下终止程序。它会从链接程序中的每条指令范围内获取结果数量和发射间隔，并记录下每个乘法器跟踪阶段的情况。探测在独立乘法流之后会保存依赖结果并进行检查。这样可以避免推测性控制恢复影响到测量结果。整数链在每次乘法操作的延迟后两周期内会检查依赖结果。 64 位 `MUL` 需要 6 个周期（带有 `MUL_LOW_EARLY=0` 时为 8 个周期），而 `MULW` 需要 3 个周期（带有 `MULW_TWO_STAGE=0` 时为 5 个周期）。每个选定的指令的单元、适配器以及 CDB 结果都会与整数或精确双精度向量进行比对，包括标志和异常情况。 `exec_latency_short` 变体选择零、无穷大、NaN 以及取消链，并将结果写入 `.exec_latency/short.jsonl`。这两个目标只运行一次，不会被 pytest 收集到。

在 pytest 运行过程中，目标只有在其构建设置匹配时才会重用已生成的文件，并且失败的 Verilator 构建产生的文件会在下一个目标之前被删除。pytest 会根据 Verilator 参数将应用程序分组，并在每个组内按注册表顺序进行整理，因此每次运行只会构建一次每种配置。

综合仿真以及 FPGA 构建都使用 `riscv_pkg` 中的 CPU 配置，同时默认 `LQ_PROBE_LAUNCH=1` 在 `cpu_ooo`、`frost_hart`、`cpu_top`、`platform_top`、`frost` 和 `frost_rvfi_platform` 中也被使用（通过 `CACHED_TIER_EN` 在 `cpu_ooo` 内进行门控操作，因此每个缓存层 SoC、`cpu_top`、ASIC、FPGA、原生仿真器都适用） 并且 TestRIG 构建在存储-队列探测期间加载缓存的普通负载，而没有缓存层的构建则不会执行此操作。独立的 `load_queue`、`tomasulo_wrapper` 和 `tomasulo_coherent_cut_test_harness` 默认情况下不会启动探测周期。`tomasulo_wrapper_no_early_load` 和 `load_queue_no_prepare_busy` 目标涵盖了早期加载唤醒以及繁忙端口的加载准备过程，这些过程会被关闭。`load_queue_sq_forward` 则会在核心构建过程中运行带有存储到加载转发功能的加载队列测试平台。`load_queue_probe_launch` 会设置 `PROBE_LAUNCH=1`。 `tomasulo_wrapper_probe_launch`、`coherent_stream_order_probe_launch` 和 `hitpath_probe_order_probe_launch` 将 `LQ_PROBE_LAUNCH=1` 设置在它们的顶层模块上。`probe_zero_twin` 加载一个块的顶部扇区，其 `cbo.zero` 等待第二个存储缓冲区记录，`coremark_profile` 使用性能分析计数器运行 CoreMark。`coremark_ddr_stack` 和 `coremark_sv39` 分别用缓存中的 DDR 执行一次代码、数据和堆栈的操作。第二种方式使用用户模式以及 4 KiB 的页面大小。这两种方式都会检查标准的 CRC 校验以及最终的行数据。它们直接选择 DDR 内存，并在 BRAM 轴的 CoreMark shard 中运行一次。

使用 `./scripts/frost.py cocotb <target>` 执行这些无需安装应用程序的后端检查。单元测试 A 执行 `tomasulo_wrapper_split_rs`，单元测试 E 执行 `tomasulo_wrapper_no_perf`，而单元测试 C 执行其余五种配置。

| 目标 | 检查项 |
| --- | --- |
| `dispatch_rs_router`, `dispatch_rs_router_split` | 所有 25 对整数、乘法、内存、浮点以及无站点的目的地，无论是有效位还是恢复保持状态。只有分割路由具有第二个插槽。即使有效位被清除，第一个插槽的意图仍然遵循类型。 |
| `tomasulo_perf_counters` | 每周期快照的复位事件脉冲、保留的索引、四个存储体的复位和捕获时序。 |
| `tomasulo_wrapper_no_perf`, `tomasulo_wrapper_split_rs` | 该封装器分别选择已解码或已分割的有效载荷。相同的停顿头检查被禁用的输出以及实时计数。 |
| `sfence_operand_store`, `reorder_buffer_sfence` | 检查缓存分配优先级以及标签驱动的冲刷和捕获机制。第二个目标是在 ROB 中启用 `SfenceOperands`，并在完全冲刷并重新使用任一分配槽位后，检查即将退出的过滤器。此外，该机制还会在缓存确认边缘取消 FENCE.I 和 SFENCE.VMA 操作。 |

`rob_link_value_ram` 和 `rob_link_value_ram_onehot` 测试平台比较了在分配、分阶段排水和 CDB 冲突情况下，四个参考库之间的共享链接读取结果。`load_queue_writethrough` 则检查了探测时序以及所有四种宽度下独立对齐整数加载的返回值。在捕获后一个周期，由于 SQ 和写缓冲区中存在不连续的存储，会导致加载操作受到影响，在捕获后两个周期，由于缓冲区否决机制的存在，同样会导致加载操作受到影响。无论存储位于何处，只要存在匹配的存储，就会将加载操作转发过去。情况包括未知的存储、部分键别名、PBMT 覆盖、故障、未对齐的加载、冲刷后的一致性切割和标签重用。随机排队和缓冲的传输拍，从加载中获取多个单键位，进行查找。当缓冲区填充后，等待的加载会保留已保存的未命中情况。 `cpu_top_writethrough` 将两个 Sv39 页面映射到一个 DDR 页面。它检查通过别名进行的转发情况，并在一个不连续的传输拍上立即获得 L0 命中。

在 `load_queue_writethrough` 中，一个被拒绝的 Normal SC 会对延迟清除边缘进行冲刷，冲刷后标签会被重新使用，同时还会发生填充和 DMA 无效化操作，此外，保留机制会一直持续到陷入为止。对于快速读取和带有标签的 DDR 读取，测试平台会检查，只有来自所选 SQ 或 Drain 端口的存储区域存在重叠时，才会抑制 L0 填充。加载过程仍然需要完成，并返回相应的数据。

`tomasulo_wrapper_shared_link` 将 CPU 的共享链接库添加到 `tomasulo_wrapper_split_rs` 配置中。当 ALU 结果跨越标签范围时，它会检查两个 CDB 通道，在提前恢复后，会检查 JAL 链接修复和指令退休，在分支退休时，会进行全面的冲刷和恢复。`reservation_station_fp` 使用六个条目和一个发射端口。当部分冲刷与前进的尾随数据字同时发生时，它会检查 FMA 源 3。存活下来的条目可以使用延迟的 CDB 广播，而被丢弃的条目在行重复使用后必须保持为空。

`tomasulo_wrapper` LR.W/SC.W 情况会检查广播时的符号扩展以及指令退休操作，还会处理存储-队列的精确传输。成功的 SC.W 操作会写入一个字。在中间的 SW 操作之后，只有该 SW 可以继续进行写入操作。每个 AMO.W 操作都会检查两个通道、写入宽度、保留的相邻数据以及带符号的旧值。LWU 提供了一个无符号的控制机制。

`store_wbuf` 在加载、字节排序和转发加载转发的同时检查传输拍和队列，而两个传输拍可以等待延迟的完成。在每个周期中，它将其模型与传输拍集合以及加载队列排除检查的否决权进行比较。它的两个提交速率基准测试使得下一周期的确认操作在相同的存储需求下保持相似。`tomasulo_wrapper_wbuf` 启用了提交后的缓冲存储、延迟的 L0 存储写入以及探测周期的启动。它检查加载转发，并使用过期的探测数据进行重试，然后跨 屏障指令、原子操作、Zicbom、CBO.ZERO 和 MMIO 存储保持一个排空响应。在排空前后，它还会加载缓冲存储中的字，并确保加载过程既不等待，也不会让旧传输拍留在 L0 中。该处理程序会检查存储通道的地址、宽度、字节通道和标签，并在确认之前检查完整的 AMOADD.W 写入负载。其排除测试会在较早的存储进入缓冲区的周期中移动加载数据，并检查加载数据可以跳过存储检查的情况。两个随机程序，通过 Sv39 别名，比较每个加载项和最终的内存与程序顺序。安装测试通过缓冲区、更新的存储以及延迟的 L0 更新来保持 L1D 记录的有效性。他们检查是否有不完整的字对、一个截断符以及一个未知的持有者仍然阻塞了加载。如果一个 CBO.ZERO 被另一个扇区接受，则会撤销当前的完成操作，同时匹配的普通持有者仍然处于活动状态。一旦持有者清除，加载就会返回合并后的 L0 值，而零值则仍然处于待处理状态。

`l1d_lookup_cpu` 还能快速访问那些通过连贯的 DMA 写入操作来更新或分配 L0 字节存储器的存储设备，这些存储器的数据被存储在 32 字节的扇区中，从存储的指令退休开始，有些延迟了两个冷线存储点。在 hart 等待 DMA 时，每次加载的数据最多只能改变一次，从旧值或存储值变为 DMA 的值，之后的加载必须与连贯的 DMA 回读结果相匹配。其控制机制会检查存储的数据在后续的 DMA 写入过程中是否会丢失，包括在 `cbo.clean` 或 `cbo.flush` 之后，以及到 `cbo.zero` 时。此外，还会检查 AMO 是否读取了存储的值，并且 SC 是否没有发送任何 L0 脉冲。仅由 CLI 控制的 `l0_cached_store_race` 会针对每个偏移量进行测试，无论 DMA 脉冲是否覆盖了存储数据的字节。

单元测试 H 在存储量为 256 时运行 `l0_cached_store_vector`。它检查了六种标量存储情况、三种访问顺序以及 0、1、3 或 6 条指令的间隔下的 72 种组合情况。在这两个案例中，一个标量存储被两个较早的存储所阻塞，从而被放置到冷线中，这样它的写入操作会等待 L1D 的响应，而向量存储的连贯写入操作则能够打破这种阻塞。向量存储可以位于标量存储之前或之后，或者向量加载可以在标量存储之后复制该存储单元。测试平台在加载前后、复制操作前后、连贯的 DMA 回读操作前后以及 L0 更新和无效化事件前后，都会对标量加载进行检查。

我在 VLEN 为 256 的情况下运行了 `l0_cached_store_aliases` 单元测试，同时启用了未对齐引擎。该测试包含四个案例。每个案例都将每次加载操作与一个连贯的 DMA 回读操作进行比较，并采用字节级精确的顺序模型进行验证。 `l0_store_vs_ma_engine_same_sector` 遵循一个普通的缓存 `sd` 或 `sb`，该缓存会在未对齐的引擎上，通过 0、1、2 和 4 个指令的间隔，使用未对齐的 `ld` 或 `sd` 来更新 L0 dword 0。它还会在加载操作之前运行一个未对齐的 `sd`，同时也会在存储操作之前运行未对齐的向量存储操作。每次尝试都会在围栏前后读取所有四个数据段，并通过连贯的 DMA 机制重新读取该扇区的数据。每个周期都会检查路由器端口上的写入操作是否获得了 L0 存储权限，且这种权限是在一致的切割保护下获得的。`l0_store_vs_svpbmt_nc_io_pa_alias` 启用 Sv39 功能，而 `menvcfg.PBMTE` 则将一个物理扇区标记为缓存区域、非关键区域和输入/输出区域。测试平台充当了 SoC 的别名桥接器：它将每个别名 AXI 传输转换为对实际地址的连贯 DMA 传输。NC 存储和 IO 存储永远不得获得 L0 存储的权限。通过存储的映射进行读取，并且在围栏之后或围绕 `cbo.clean` 和 `cbo.inval` 进行读取时，会返回最新的字节数据。而在未设围栏的情况下进行其他映射的读取，可能会返回旧的或新的 dword 数据，因为 ISA 并没有对它们进行排序。`speculative_l0_hit_probe_inval_branch_flush` 运行了一个速度较慢的 `div`，而 `bne` 则出现了误预测。每次试验都会从新的地址开始，因为预测器会保留其在复位后学到的信息，而那个分支预测仍然正确的试验会再次运行。该操作等待设备读取的结果，只有当内存端口空闲时，处理器才会做出响应，这样在分支跳转时，取指过程就不会延迟探测操作。在错误的路径上，有一个存储操作到某个扇区，还有两次加载 L0 dword 0 的操作，其地址取决于除法操作的结果，最后还有一个跳转回到自身。在冲刷将其消灭之前，加载就已经到达了 L0 阶段。如果没有 DMA 的测试，会在加载或分支之前添加指令，直到在冲刷周期中出现命中情况，然后四种变体中的其中一种会在分支之前再添加两个指令，以便让冲刷能够超过命中点。对 dword 0 进行连贯的 DMA 写入后，将行无效化的时间从冲刷前的三个周期调整至冲刷后的三个周期，每次启动都根据之前测试所测量的无效化时间来修正。 L0 在冲刷过程中会抑制对缓存行的查找操作，因此查找操作、冲刷操作和无效化操作永远不会共享同一个周期。该情况表明，查找操作发生在冲刷操作之前的一个周期，而无效化操作和冲刷操作则共享同一个周期。此外，查找操作和冲刷操作又会在无效化操作之后一个周期发生。 RTL 断言发现了 L0 快速路径上缺失的冲刷门。错误的路径永远不能退休，而所有加载操作都必须是正确的，才能返回 DMA 数据。该情况以 `l1d_lookup_cpu` 存储和 DMA 竞争中的排队变体结束。 `l0_store_drain_during_cut_hold` 在存储一个设备读取的数据，这些数据位于普通缓存的 `sd` 或 `sb` 之前，然后将其写入一个活跃的 L0 双字中。之后，在读取数据返回后，立即开始对相邻字节进行连贯的 DMA 写入操作，从而使存储操作的写入缓冲区的数据落在活跃的连贯数据缓存区域内。它验证的是， Drain 会清除其 warm L0 dword 而不是对其进行更新，在重新加载时会回填合并的字节，并且符合连续的字节模型和连贯的 DMA 回读。

我也运行了 `cpu_top_mov_load_steer`，它会在 `MOV_LOAD_STEER` 的帮助下构建 `cpu_top`。它检查哪些 `mv` 和 `ld` 组合将移动源视为加载的基础，以 32 位和压缩形式表示，并且会检查每个加载的值。另外 11 对程序各自在匹配条件中有一项失败，它们的第二个指令必须保留自己的基址寄存器。有 3 个程序以“被操控对”的形式运行一次，还有 3 个程序使用 NOP 指令来分割对。在第一个例子中，加载操作从写入缓冲区中读取 `sd` 的字节数据。在第二个阶段，一个较晚的 `sb` 会替换那些字节中的一个，而加载操作会在 `sb` 处于存储队列中时等待，这一过程会持续在切换到缓冲区的每个周期中发生，直到缓冲区被清空。在第三个阶段，`sd` 位于 DDR 之下，它会通过缓冲区，因此存储队列会将其转发。一个连贯的 DMA 写入操作会重新启动一个尚未已退休的已完成加载操作，而一次复位则会清除一个停顿对中的读取索引。

`cpu_uncached_adapter` 会替换存储在最老存储的响应边缘上的存储项。它会处理背压下的下一个请求，并区分精确的错误与已退休存储项所引发的致命错误。 `cpu_top_boundary` 和 `cpu_top_writethrough` 在加载、存储和写回过程中会检查 SLVERR 和 DECERR，包括接受加载错误以及成功的写回操作。这两种情况都会改变从 SD 到 AMOADD.D 的另一个内存层中的第一个存储操作的响应周期。在严格的正常配置下，B 相对于 AMO 到达 ROB 头部时的 `-4..+8` 偏移量，在本次扫描中无法到达。SD 在 AMO 能够到达头部之前等待 B 的到来。 `cpu_top_writethrough` 还负责在路由器处检查设备读取的接受性，对正常读取错误进行 L0 填充的抑制，以及精确处理 SC 和 AMO 故障。

`tomasulo_wrapper` 随机测试能够预测从分派操作数和通用数据总线广播中获得的空闲最低插槽。这些测试会检查每个内存和浮点操作的发射情况，以及其预期的周期、ROB 标签和操作数值，还包括与站点插入同时发生的唤醒操作。这两种测试都检查了指令退休前后两个通道上的有效位、顺序、目标地址、处理器计数器和数值。测试独立地提供内存完成信息。浮点流水线计算 `FMADD.D`，测试将每个结果与算术参考值进行比较。在随机工作消耗完资源后，每个测试发射器会等待两个准备好的请求。较晚的那个请求会先完成，两者必须按照程序顺序一起退休。测试会在最终冲刷之前，检查 ROB 和站点是否为空。

`cpu_top_boundary` 在较早分支的错误路径上检查 [支持-BTB 通话](../verif/cocotb_tests/integration/test_cpu_top.py)。该测试使双峰方向保持较低水平，并掩盖了标记预测器的命中情况，因此即使在随机启动表初始化的情况下，条件分支也预测不会执行。指令退休与 PD 释放同时发生，之后会停顿一个周期，或者在停顿后释放 PD。测试平台会延迟对顺序 PC 或调用目标的取指响应，并检查 PC 选择，在正确的后继者处进行一次退休，然后继续退休过程。根据较早的预测，PD 必须进行一次重定向，而调用必须退休。

在冷却的 JAL 后面，测试平台通过两种方式来检查 ROB 开头的计时中断。较早的 BRAM 加载会保留 ROB 中的返回指令，直到冷却的 JAL 启动。这样，当调用分配自己的检查点时，返回指令的 checkpoint 会被占用。该设备提供一个字节，使得较早的分支能够针对预测的方向进行修正。较晚的分支则依赖于另一个设备的读取操作，因此无法从调用中获取恢复端口信息。该读取操作必须在陷入之后进行一次。在正常的早期恢复情况下，调用会绕过未解决的分支，并且不会出现提交未命中的情况。在冲突情况下，测试平台会保持条件预测较低，而早期的 JAL 时段则为空。中断和提交未命中必须同时发生。一次未提交的提交会将指针移动到较晚的条目，因此测试平台会检查陷入的情况是否选择了已退休的堆栈，即使该条目具有相同的快照数据。测试平台必须忽略已释放的检查点、空返回堆栈中的任何数据以及被压缩的推送操作。这两种方法都能恢复调用者的已退休链接，并返回相同的结果。

一个 [在 ECALL 之后返回](../verif/cocotb_tests/integration/test_cpu_top_frontend.py) 在系统调用存根中运行，而 BTB 并未看到这一行为，与此同时，陷入处理程序则调用了自己的存根。在陷入操作之前，没有进行 PD 重定向。PD 将处理程序的内部返回值以及存根返回值分别发送给它们的调用者，且两次调用都没有出现误预测的情况。在 `ColdReturnRedirect` 被清除的构建中，两者在执行时都会得到解决。

测试平台还会在目标清除过程中检查 [方向历史](../verif/cocotb_tests/integration/test_cpu_top_frontend.py) 的值。程序会训练一个跳转操作，然后重新编写代码并运行 FENCE.I。PD 在清除操作到达旧条目之前，会在第 2 个插槽中接收到重新编写的 JAL，且不会发生快速-BTB 命中。JAL 必须在 0 位上发生移位，以使旧目标的第 2 位中的任意一位发生变化。当旧的跳转指令实际上是一个返回指令时，它必须针对最高返回地址的第 2 位中的任意一个值进行执行。

[混合宽度程序](../verif/cocotb_tests/integration/frontend_stream.py) 在 Spike 下运行，并且位于 `cpu_top_boundary` 上。它将在 64 字节的行内，每隔一个半字偏移位置，放置四种相邻宽度组合中的每一个。测试平台会按照程序顺序，通过连续依赖关系来检查提交的程序和整数结果，同时交替使用间接目标和错误路径恢复机制。每个 `instret` 读取操作必须返回其指令索引，因为该 CPU 是从程序的第一个指令开始的。该测试将延迟的 CSR 写入与普通的 ROB 值分开进行验证。

该测试平台预测了由即将退休的 PC 产生的每次双模态更新，以及 Spike 跟踪中先前指令所写入的寄存器值。它评估每个条件分支，并确认生成的 PC 与 Spike 相匹配。第 1 个插槽具有优先权。一个延迟的槽位 2 在一个新的槽位 2 之前，两个即将退出的分支可以替代延迟的更新。测试在取指时检查索引、方向以及有效位，包括没有退出指令的循环。

对于每次对快速分支目标缓冲区的更新，[目标检查器](../verif/cocotb_tests/integration/frontend_targets.py) 会检查指令宽度、跳转和堆栈提示，以及直接分支或跳转的位移。晚更新的内容必须描述在退出程序的程序中出现的 PC 及其后继值。早期恢复可以训练出较晚会被丢弃的指令。检查器应用 retiring calls、returns 和 swaps 操作，并将它们添加到列表中，同时检查已退休的栈的深度和顶部状态。

两个 [有种子循环的循环结构](../verif/cocotb_tests/integration/frontend_random.py) 使用相同的检查机制。它们交替调用两个链接寄存器，重新进入协程，并访问相距 2 KiB 的分支点，这些分支点在一个方向索引上具有相反的结果。生成器在每个循环结束时更新每个寄存器的值，并初始化每个寄存器所读取的数据。

第四个程序在 32 位 LUI 操作及其上半字处进行交替处理，其中上半字包含了压缩后的分支信息。第一个 LUI 操作位于页面边界处。压缩后的分支和原生分支都指向下一个指令。该基于操作数的检查器在 64 字节行中的每个半字偏移处都会执行这两种结果，适用于每种分支宽度。

`cpu_top_writethrough` 在路由器处检查设备读取的接受性。其 [取指测试](../verif/cocotb_tests/test_real_program.py) 驱动 `cpu_top` 的 AXI 端口，并启用正常读取缓存功能。在首页完成之前，它们会返回第二页取指错误，并在分支预测错误后，将短 MRET 窗口与完整窗口进行比较。在分支情况下，测试会保持双模态方向的低值，并屏蔽被标记的预测器命中结果，直到执行恢复将程序指针重定向到分割取指地址。在重试之前，两条路径都必须将指令访问错误保存在 `mepc` 中的分割程序指针和 `mtval` 中的第二个数据包地址中。在短暂的窗口期内，会检查存储是否在下一次地址转换进行之前保留错误信息。如果第二页无效，`split_fetch_interrupt` 会触发 MTIP，同时较早的存储也会被清空。对于 `0x0013` 和 `0x202f` 来说，AMO 屏蔽必须保持清晰状态，计时器必须在消耗资源的情况下获胜，而缺页异常则必须在 MRET 之后发生。

同一组代码将 C.EBREAK 或非法半字 `0x0000` 放入对齐的压缩窗口的任一插槽中，且预测功能被禁用。测试平台会检查下一个 IF 调用、陷入处理以及第一个处理器的退出操作。插槽 1 中的取指操作会立即暂停。对于第 2 个插槽，测试平台需要在 ID 保持之前进行错误路径的排水操作，然后在第三个周期暂停。处理程序必须在所有四种情况下都存储原始的寄存器值。

其 `wfi_wake_before_*` 测试会唤醒一个等待的 WFI，并触发机器定时器中断。处理程序必须以排队中的 ADDI、SC.D 或 AMOADD.D 作为恢复的 PC，同时目标寄存器与内存保持不变。相同的测试平台能够在 SC.D 和 AMOADD.D 之前执行待处理的监督程序中断，同时较早的存储会被清空。在 AMOADD.D 的回填过程中或连续两次 AMOADD.D 指令的第一次指令退休时，计时中断必须精确执行一次更新操作。

单元测试 F 会执行这些有指向性的发射和唤醒回归测试。可以通过 `./scripts/frost.py cocotb <target>` 来运行其中的任何一项测试。

| 目标 | 定向检查 |
| --- | --- |
| `tomasulo_issue_default` | FP 缓冲器条目以及同时回填，修复已完成，两个已经寄存的 CDB 通道，且转发在 FP 背压下被阻塞 |
| `tomasulo_issue_split` | 在 FENCE 标签复用过程中，加载的 LD 能够保持其 VA，而由 SC 完成所持有的加载内容则能够保持其 LQ 预测能力。 |
| `rs_reserve_one` | 在分派双发射存储的情况下，使用 `DISPATCH_STATUS_RESERVE=1` 报告在最后一对存储之后满负荷运行，并在释放一行的存储后接受一个存储。 |

默认情况下，`frost` 构建会暴露顶层端口以及 `hw/sim/frost_cocotb_visibility.vlt` 中的内部信号，传递 Verilator 的 `-fico-change-detect` 标志（要求使用 Verilator 5.052 或更高版本），并省略 `reorder_buffer.sv` 的 `retire_trace.log` 写入器。直接探测未列出的内部信号，以及 `_get_signal`、`_first_signal` 和 `calibration_trace._signal` 辅助函数会生成 `AttributeError`，并命名 `hw/sim/frost_cocotb_visibility.vlt` 和 `FROST_FULL_VISIBILITY=1`，在这些辅助函数之外的原始 `hasattr` 或 `getattr(..., None)` 探测会返回 `False` 或 `None`，而 `tests/test_frost_signal_visibility.py` 会静态地解析每个 `frost` 测试平台路径与 RTL 层次结构和可见性文件之间的关系，在写入操作时需要 `public_flat_rw`，并拒绝无法解析的 f 字符串路径。该文件对每个精确的模块和变量对使用一条指令。`public_flat_rw` 涵盖了读写操作。对于共享模块，测试在解析模块级别的导入和测试定义时，会直接进行 `COCOTB_TOPLEVEL` 比较。该测试还要求每个声明了函数和常量的包都有一个只读常量，因为覆盖率构建只有在包具有公共变量时才会记录包内的函数点。一个测试平台，其所有注册配置都强制使用全 VPI，仍然需要有效的 RTL 路径，但不需要选择性可见性规则。导入的辅助工具仍然需要这些规则。波形测试（`WAVES=1`）中，分支和缓存行的覆盖率（`FROST_COVERAGE=1` 以及 `FROST_COVERAGE_TOGGLE=0`）能够保持对 VPI 的可视性，并且以单线程方式运行，探测测试（`FROST_COVERAGE_TOGGLE=1` 或 `control`）、挂起探测（`FROST_HANG_PROBE`）、`FROST_FULL_VISIBILITY=1`，以及默认的测试平台构建会暴露所有信号（`--public-flat-rw`），并且以单线程方式运行。 `FROST_VERILATOR_THREADS` 选择 Verilator 分区以及用于选择性可见性 `frost` 构建的 worker 数量，此时不会生成波形或覆盖率数据（默认值为 1），上限为 `NUMBER_OF_CPU_CORES`，同时也受限于 Python 可使用的 CPU 数量。当 Python 支持覆盖功能时，该计数会记住 `PYTHON_CPU_COUNT` 的值。在 CI 中，`tests/ci_verilator.py` 将 `verilator_threads` 设置为 `4`，适用于符合条件的不可分割的单线程作业，覆盖 `test-verilator` 行（包括 `Vector programs, CSR ordering` 的 DDR 层），而其覆盖的 BRAM 层则保持在 `1`。此外，`1` 适用于所有多线程作业、覆盖作业、切换覆盖作业以及其他 CI 作业。因为 Verilator 5.054 在 `*_mtask0` 阶段会发出基于 0 的 `Verilated::mtaskId(0)` 信号，而其线程消息队列则会将 `0` 保留用于任何 mtask 之外的调用，在多线程本地构建过程中，当对 `hw/sim/fix_verilator_mtask_ids.py` 进行解析后，`tests/Makefile` 会负责将 0-based 的 mtask IDs 转换为 1-based 的 ID，这一操作是在 C++编译之前进行的，因此，断言 `$stop` 在 `mtask0` 队列中对 `evalEnd()` 的调用能够在主线程中顺利执行，而不会导致死锁。 `FROST_RETIRE_TRACE=1` 编译后，将 `tests/retire_trace.log` 写入 `frost` 中运行。

`int_muldiv_shim`、[`fp_shim_pipe`](../verif/cocotb_tests/tomasulo/fu_shims/test_fp_shim_pipe.py) 和 `coherence_home_array` 测试平台通过隔离脉冲、间隔、三个连续输入以及完全排水，将每个阶段与 Python 队列进行比较。FP 测试平台则检查从发射到前向唤醒、结果循环以及 FIFO 完成的每个 ROB 标签。其部分冲刷机制会覆盖已排队的高速结果和正在执行的高速操作，然后检查每个存活的标签、字以及一组标志。乘数检查使用 `MULHU` 来测试所有四个模块，即使启用了短字操作，每个降低级别的操作也会如此。为了通过选择性 VPI 和两个仿真线程重复这些检查，需要将 [单元探测](../verif/cocotb_tests/pipeline_visibility.vlt) 添加到系统可见性列表中，并覆盖 cocotb 的 `--public-flat-rw` 标志。

```bash
for key in int_muldiv_shim fp_shim_pipe coherence_home_array; do
    FROST_VERILATOR_EXTRA_ARGS='--no-public-flat-rw -fico-change-detect ../hw/sim/frost_cocotb_visibility.vlt ../verif/cocotb_tests/pipeline_visibility.vlt --threads 2 -Wno-UNOPTTHREADS' \
        ./scripts/frost.py cocotb "$key"
done
```

PD 数据包测试将 `inject_nop` 视为唯一的无效状态。在未经复位或清除气泡的情况下进行负载加载或保持操作。测试平台会检查在停顿复位情况下保持的负载，并确认在气泡状态下出现的中毒错误和非法状态不会引发任何错误或实际指令执行错误。在 `formal/check_pd_payload_equivalence.py` 中，所编写的过渡证明会检查向量和标量解码情况。其负面控制包括有效载荷错误、有效性错误、不合格的输出以及缺失的 ITTAGE 调用。

`decoded_bundle_queue` 和 `decoded_bundle_queue_depth2` 测试平台分别运行深度为四和二的 FIFO 记分板。`decoded_bundle_queue_split_stall` 和 `decoded_bundle_queue_split_stall_depth2` 变体则使用不同的早期和晚期停顿输入来为影子控制功能服务。所有四个测试平台还将队列与流水线控制、前端有效性跟踪器以及分派功能相连。在 ID 中持有一个带有标签的指令包后，它们会冲刷一个缓冲的间接跳转或一个已消耗的旁路，检查通过延迟处理的 ROB 分配请求，并要求下一个两槽指令包只能分派一次。

运行 `./scripts/frost.py cocotb <key>` 可以选择其中一个无需安装应用程序的前端测试平台。Unit Tests A 会运行 return stack，G 会运行 `if_stage` 和 `id_stage`，而 H 会运行 `pd_stage`、`fetch_dir_4b`、`instruction_type_decoder` 和 `id_stage_vector`。Unit Tests F 会运行 `if_stage_btb_512`。Unit Tests I 会运行 `if_stage_halfword_key`，以及两个 `_cold_return` 变体和两个 `_slot2_bimodal` 变体。

| 关键 | 检查项 |
| --- | --- |
| `return_address_stack` | 处理待处理的叉号、重播的调用、返回、交换以及空闲周期，在空状态下进行，每个全栈指针都只有一个条目。检查可见的待处理结果，修复受损的顶部部分，按顺序处理每个存活的链接，并在全栈弹出过程中进行复位。 |
| `fetch_dir_4b` | 使用带饱和计数器的模型，比较提交训练前后四种预测结果。One-hot 预测能够区分两种词序，包括最后一行扩展到行零的情况。固定种子流将冲突与无关的写入操作混合在一起。 |
| `instruction_type_decoder` | 检查所有 32,768 种操作码、funct3 和 funct5 组合与原始类表之间的匹配情况。此外，还会考虑原子排序、rs2、CSR 地址以及立即数、特权编码以及返回堆栈提示等额外情况。 |
| `id_stage` | 使用 FS 模式且关闭 VS 模式时，需将所有已经寄存的操作与 Spike 的 `riscv/encoding.h` 中的标量编码进行比对。在关闭“FS”功能的情况下，重新检查已输入的字是否正确。包括固定位数的邻居节点、所有舍入模式，以及所有的 OP 操作和 OP-32 操作对。被拒绝的字不得有操作数、目标地址或内存队列请求。检查函数 3 中携带的加载宽度以及两个槽位中的合法性。保留的 LOAD/111 保留其原始无符号值和加载标志，但无法分配加载队列条目。访问控制和缺页异常处理都会检查错误地址，并在地址循环时验证预测结果是否匹配。 |
| `id_stage_vector` | 检查两个插槽中的 OP-V、OP-VE 和向量内存，与 Spike 的固定字段、打包点积编码以及内存字段表进行比对。关闭 FS 时必须拒绝浮点运算，同时不得禁用向量传输。关闭 VS 时必须拒绝每一个被接受的向量字。 Zvvm 参考模型为活跃配置选择矩阵运算和块传输。这些功能在 VLEN 128 和 256 时默认启用，在 VLEN 512 时禁用。寄存器组、重叠和 vtype 检查则在后续阶段进行。 |
| `if_stage` | 通过部分指令进行复位，当停顿的队列停止取指时再次进行复位。替换流从奇数半字开始，在停顿和内存间隙下测试两种宽度。检查跨越分支是否在同时写入、停顿和释放过程中保持其启动方向。冲刷掉已持有的数据包，取指会看到更新后的计数器。填充、覆盖和清空返回堆栈，使得每个条目的缓存区域位与其返回地址保持一致。有超过 12,000 个随机的时钟在内存的取指、停顿、重定向、错误和训练中等待，每条传递的指令的标记查找相当于标量预测器对其自身 PC 的查找，同时还需要考虑取指时钟的历史和表格。该情况需要每个分支、银行、窗口字以及队列源在这两个插槽中都有未命中的情况，进行未覆盖其字的查找，未命中后进行分配，以及在训练之前丢失的条目。对于插槽 1 和插槽 2 分支的两种大小来说，插槽 2 的双峰位读取结果为 0，尽管其计数器预测会占用资源。该条目会清除 `TAGE_HALFWORD_KEY` 和 `COLD_RETURN`，每组下面的两行分别设置其中一个，并采用内核的设定作为另一个的值。 |
| `if_stage_halfword_key` | 运行包含 `TAGE_HALFWORD_KEY=1` 的 `if_stage` 情况，其中每个半字都有其自己的标记条目。 |
| `if_stage_cold_return` | 使用 `COLD_RETURN=1` 提交 `if_stage` 测试用例，其中测试平台会针对每个跳转操作进行恢复训练。对一个返回点进行超过 100 次访问时，只有第一次需要执行 PD 重定向。每次访问都会提交一个正确的返回结果。其快速 BTB 计数器保持弱状态，而背景 BTB 则不会进入状态。安装程序会保留一个用于记录已被取用的条目的计数器，同时也会记录那些被弱式取用的其他条目。针对另一个 4 GiB 区域的返回或 JAL 操作不会产生任何记录，并且会删除该区域对应的记录。那个冲突的分支位于返回 PC 点附近，距离它只有一快-BTB 表格的跨度。升级后的 JAL 安装功能较弱，保持原有的 BTB 不变，仅对需要调用的函数进行 RAS 处理，而不将其标记为返回函数。 |
| `if_stage_slot2_bimodal` | 使用旁路和队列执行 `SLOT2_BIMODAL=1` 情况下的 `if_stage` 操作。槽位 2 的双峰位遵循其自身半字的计数器，而窗口中的其他三个计数器则预测相反的情况，这种预测在队列为空时和从队列中执行时都是如此。 |
| `pd_stage` | 检查跨越被取引的分支以及地址包装过程中的强制覆盖。对持有的槽-2 背注进行验证，更新前驱的 PC 和返回地址，采用普通跳转作为无推送控制。该条目会清除 `COLD_RETURN`，因此如果没有 BTB 预测，就不会有返回。对于某个分支，所有快速、标记化以及双峰预测的组合，都能给出预期的最终方向和重定向，无论大小还是偏移符号如何。在这个版本中，双峰位的变化并不会产生任何影响。 |
| `pd_stage_cold_return` | 执行包含 `COLD_RETURN=1` 的 `pd_stage` 情况。如果没有 BTB 预测，则会在任一槽的栈快照的槽 1 的顶部进行返回，无论大小如何，并且作为协程交换进行。一个空的堆栈、一个快速的预测、一个大小不同的后备条目、禁用的跳转预测、一个冲刷和一个取指错误，这些都会使该操作停顿。一个停顿会暂停重定向操作，直到它被使用一次为止，而冲刷则会在停顿期间将其移除。 |
| `pd_stage_slot2_bimodal` | 执行所有包含 `SLOT2_BIMODAL=1` 条件的 `pd_stage` 案例。当一个没有获得标签的分支没有命中目标，或者预测到会被取走时，该分支会重定向到其目标位置。而当该分支带有标签且未被取走时，该分支的方向会被覆盖。一个气泡、一个取指错误、另一条指令，或者一个较早的 slot1 重定向，都会阻塞它。停顿会保留重定向操作，直到它被使用一次为止，而冲刷则会在停顿期间将其移除。 |

`if_stage` 的快速 BTB 案例会填充每个条目，找出共享一个标签的字，训练并清除每个银行的最后一行，然后从下一个标签块中获取跨越跳转的上半部分数据。这些操作遵循表格的大小，而 `if_stage_btb_512` 则每 `if_stage` 次运行一次，使用 512 个条目的表格（`FAST_BTB_INDEX_BITS=9`）。 `FROST_VERILATOR_EXTRA_ARGS=-GFAST_BTB_INDEX_BITS=9` 提供了与 `if_fetch_provider` 和 `if_fetch_provider_direct` 相同的取指平台大小，而 `FROST_VERILATOR_EXTRA_ARGS=-DFROST_FAST_BTB_INDEX_BITS=9` 则将其提供给一个程序。

[形式验证指南](../formal/README.md#fetch-and-branch-prediction) 描述了即时证明和目标证明，以及对前者重定向和捕获辅助工具的单独检查。

`fetch_parcel_queue` 测试平台比较了宗地数据、窗口元数据、占用标志以及经寄存的背压与 FIFO 模型的匹配情况。它会检查每一对合法的推/取计数、空状态或部分旁路、延迟到达、指针翻转、满队列，以及带有实时条目的复位或冲刷情况。它实现了准备好的生产-排水接口，独立地改变未使用的到达和排水情况，并检查原始控制投影以及空头部条目的掩蔽。经寄存的形式验证目标还检查了使用 `bmc_raw` 和 `cover_raw` 的默认标量-排水接口。 `if_stage` 测试平台涵盖了与取指验证和指令配对相整合的同一队列。它检查两种指令宽度下的条件分支对、跨窗口的历史选择、延迟的跨越预测、在短暂且被证实为错误的命中之后的恢复机制，以及在分支指令的上半部分等待时进行的重定向操作。

取指实例使用 `PREPARED_DRAIN`：单独的一热解码表示无到达情况，而旁路则表示有到达情况。已经寄存的到达形状会在解码之前选择已完成的包裹更新以及到达选项。默认的标量接口使用 `i_pop_count`。这两种方式都保留了零周期的状态以及部分旁路情况。

运行队列表示形式，并集成 IF 检查：

```bash
./scripts/frost.py run python3 formal/check_fetch_queue_refinement.py --actual --name actual
./scripts/frost.py run python3 formal/check_fetch_queue_refinement.py --integrated --name integrated
./scripts/frost.py run python3 formal/check_fetch_queue_refinement.py --integrated --fast-btb-index-bits 9 --name integrated_btb_512
```

这些操作涉及每个存储的位、复位检查以及每个表示的占用状态和环头发生的任意转换，并在 `sim_build/fetch_queue_refinement/` 下保留源快照和反例。队列的占用范围从 0 到 16，元数据的占用范围从 0 到 8，无法到达的溢出编码则不在这一范围内。集成检查还验证了调用者的头部空间，并比较了 IF 输出和对应的下一个状态。它给双方提供一个快速的 BTB 大小，即 256 个条目，除非 `--fast-btb-index-bits 9` 选择 512 个条目。同时，它不会允许比较两种不同大小的 BTB。原始和原生前端模式、所选的到达形状证明以及负面控制机制在 `formal/README.md` 中有描述。一个具有相同状态编码的提供队列快照，可以通过 `formal/check_fetch_queue_transition.py` 在所有状态和输入上进行比较。使用 `--actual` 时，该检查会从取指阶段读取包裹和元数据宽度，并验证两个独立的队列是否使用相同的宽度。

应用程序默认从低容量的 BRAM 中运行。若要从缓存的 DDR 中运行它们：

```bash
FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb hello_world
```

`32 and 64 KiB L1I` 作业在两层中运行。`ifread_test` 和 `smc_fencei_test` 变体使用 `_l1i32` 用于 VCU118，使用 `_l1i64` 用于 X3。在 X3 的情况下，使用硬件复位扫描。运行 `./scripts/frost.py cocotb l1i_set_test_l1i64_hw_sweep` 以检查所有 512 个集合，包括一个 48 KiB 的温格足迹、每个集合中第四行的数据、集合 389 处的五行冲突，以及物理集合 426 的两个 Sv39 别名。32 KiB 的案例分别是 `l1i_set_test_l1i32` 和 `l1i_set_test_l1i32_hw_sweep`。未加后缀的程序保留了 16 KiB 的默认设置。单元测试中，我检查了使用 `frost_cache_l1i32` 和 `frost_cache_l1i64` 时相同的板卡容量，包括硬件初始化、指令无效处理，以及每个 L1I 通道的数据情况。

块状布局的桌面会忽略此设置，具有固定布局的应用程序也是如此，例如 `opensbi_smoke`。在 DDR 层，pytest 会跳过以下程序：`DDR_TIER_EXCLUDE`：DDR 探测程序（`ddr_*`），这些程序已经针对 DDR 进行了探测，取指程序（`*_fetch_fuzz`），这些程序使用自己的构建方式，`rvfi_memory`、`rvfi_memory_l1i32`、`hart_mixed_page_word1`、`presenter_mixed_page_word1` 和 `split_fetch_stall_test`，这些程序已经从 DDR 运行，`vec_dot4_v256` 和 `vec_dot4_disabled_v256`，这些程序选择自己的布局，`vec_string_<part>_v*` 正确性扫描，这些扫描在 BRAM 层进行， `fencei_jit_bench`，其生成的代码已经在 DDR 中运行，`zfh_test`，其操作仅使用寄存器，而 `vec_perf_bench_v*`、`vec_perf_bench_shapes_v*` 和 `vec_util_matrix`，它们总是将程序存储在缓存的 DDR 中。它还会跳过 `ecc_scrub_test`、`cache_counters_openocd` 和 `hw_debug_check_openocd`，它们的程序在任一存储层中的 BRAM 中运行。`device_shield_test`（与 `SIM_FAST_MAINT=0` 一起）需要其存储设备等待 L2 的复位扫描，位于 DDR 中的程序在扫描结束之前无法启动，因此它仅在 BRAM 层中运行。

`./scripts/frost.py cocotb ddr_walk` 以 256 KiB 的 DDR 模型启动一个 BRAM 程序。其自身的常规 CI 分片保留了其他 DDR 探测的启动样本计数。其启动时间使用 1200 秒的估计值，直到有可用的托管持续时间。仅使用仿真生成的零镜像来提供初始化的内存内容。该程序在写入数据之前会检查所有 4,096 行，每一条边界线会分别检查八位位置的两种极性，然后在冲刷四行数据后，检查 256 个不同的字节标签。测试平台提供干净的 ECC 数据。该模型允许重新排序的回复，并带有延迟抖动，同时禁用预取，因此 L2 重叠计数器必须在出现未命中时自动更新。将 `FROST_DDR_CAPACITY_LOG2_BYTES=31` 设置为在相同的简化模型中测试仅使用 VCU118 标签的路径。测试平台会检查相应的计数结果以及通过标记。完整的行走过程、实际控制器偏移量以及 ECC 检查的内容都在 [FPGA 指南](../fpga/README.md#ddr-walk) 文档中有描述。

`served_window_resteer_fetch_fuzz` 关闭了可选的普通读取缓存，使其循环符合 SoC 的 AXI 指令延迟模型。每次复位运行都必须包含注入的 AXI 延迟和预测的目标取指等待时间，并完成所有 2,000 次迭代，确保计数和总和均正确。由于 AXI 提供程序会保留延迟的请求，因此程序不需要使用“陈旧窗口重定位”功能，`if_stage` 测试平台直接提供陈旧窗口标签，并检查拒绝处理、重试处理以及延迟目标处理。

运行 `c_ext_test` 或 `call_stress` 以检查有序调用记录。前者会检查每个记录的链接 PC，并将压缩的加载和存储与普通访问区分开来。后者则会检查三个调用次数以及两个 printf 函数部分。 `c_ext_test_fetch_fuzz` 和 `call_stress_fetch_fuzz` 条目会进行相同的检查，并且取指延迟是随机的，来自 BRAM。

`hello_world` 用于检查串行引脚上的第一个问候信号。该应用程序具有正常的一秒周期，同时也可作为复位和重新加载测试时的启动镜像。要运行此周期性检查功能，需要使用 `./scripts/frost.py cocotb hello_world_period` 以及所需的存储层。它设定了一个 65,536 个周期的周期，要求 0 和 1 之间的问候信息需要在一个完整的周期报告中进行统计，并且会检查差值以及 UART 写入之间的间隔。报告的差值可能会超过周期，最多达到 4,096 个周期。问候语的间隔可以相差高达 8,192 个周期，以便进行格式设置并发送报告以及第二个问候语，包括冷启动时的数据读取操作。观察者还负责解码发送数据。

`ns16550_test` 和 `ns16550_irq_console_test` 将完整解码的串行数据序列与固定字节进行比较，操作在正常的时钟下进行。第一次测试还检查了 LSR 的时序。中断测试会检查每台机器的外部原因以及 APLIC 的声明，并且要求最终的中断能够清除 IER。

在 BRAM 层级中，默认配置是两次启动，中间进行一次复位。第二次启动是从第一次启动后残留的状态开始的，这些残留状态需要复位才能清除，例如脏的 L1D 和 L2 缓存行、中断使能状态以及待处理的中断、CLINT 比较结果、NIC 或 DMA 测试引擎的设置、带有内存错误日志设置的致命写回操作，还有 FPU 状态。此外，还需要使分支预测器的表得到训练，而这些残留状态是复位无法清除的。 DDR 层默认采用一次启动，因为应用程序在 DDR 阶段会更改其镜像。带有 `rerun_after_reset=False` 的条目在这两个层中都会运行一次。注册表也可以直接设置 `COCOTB_NUM_RUNS=1`，就像设置 `nic_dma_stress` 一样。 `fatal_stop_irq` 和 `fatal_stop_irq_with_engine` 测试在机器外部中断、定时器中断或软件中断发生，并且达到或超过致命停止状态后，会进行一次启动。最后一次启动还会检查在停止后，是否没有停止请求进入调试模式。

`fencei_jit_bench` 在常规 CI 中有独立的分片，仅在 BRAM 层运行一次，使用 `SIM_FAST_MAINT=0`，预算为 1,100 万个周期（约为实测 538 万个周期的两倍）。驱动程序在 BRAM 中运行，生成的代码全部在带缓存的 DDR 中运行，以验证 L1I 在一个周期内清除有效位的功能。将驱动程序移至 DDR 不会增加新的失效场景，因此 DDR 层跳过此项测试。基准测试保留默认的全部测试段和迭代次数。若运行挂起，周期预算会在 CI 作业达到 4 小时时限前终止运行。

`vm_test` 及其存储配置使用三百万个周期预算。`ptw_recovery_test` 则使用一千二百万个周期来完成其分支延迟和丢弃存储器的操作。它们的 SFENCE.VMA 操作会冲刷已分配的存储，使 L1I 失效，并冲刷取指和转换状态。

`sysreset_test` 在内存的两个层级中运行，并检查字和半字复位请求、无效的写入操作、复位状态以及 BRAM 的保留状态。它的标记是加载镜像的一部分，因此加载程序会清除之前调用时的状态，而不会在测试中的复位操作中清除该状态。本地 `sysreset_test_hw_init` 会执行与 `SIM_FAST_MAINT=0` 相同的操作。它在每次外部复位和每次 SYSRESET 写入后都会跟踪 L2 集的遍历过程。在 BRAM 层，SYSRESET 可以中断之前的遍历过程。测试平台会在每次重新加载后等待最终的遍历过程完成。

对于 OpenSBI 和 SYSRESET 情况，执行 `./scripts/frost.py cocotb vcu118_boot_chain`，对于其他五种情况，分别执行 `./scripts/frost.py cocotb vcu118_boot_checks`。在 CI 模式下，这两个作业仅在有人手动启动工作流程且启用 `extended_cocotb` 时才会运行。对 `main` 的推送和拉取操作会跳过这两个作业。

测试从 BRAM 引导 ROM 中的 `frost` 开始。模式 0 的 SPI NOR 接口负责加载由 `fpga/flash/make_flash_image.py` 打包的镜像，其中包括 FSBL、编译后的 VCU118 设备树，以及小型的 OpenSBI 和 U-Boot 替代程序。在每个时钟周期，测试会检查 SPI 启动序列，并将 SCK 时钟与固件分频器和匹配标量或向量设备树中的限制值进行比较。分频器使用每个阶段的记录构建时钟，并且必须允许在开发板约束条件下进行 MISO 往返操作。该测试会检查 ROM 接收到的字节以及两个插槽中的第一个指令退休信息。它会检查每个 FSBL 探测的地址、数据以及字节使能位，然后再检查三个清除范围。该标记占据最后一个 DDR 块，位于探测路径之外以及已清除的区域之外。替代组件通过 CPU 加载来检查镜像，写入标记和已更改的条目字，请求 SYSRESET，并检查重新加载过程。如果缓存冲刷后核心重新加载 U-Boot，监控器会检查其在相同的处理器周期下退休，且不会触发陷阱。在复制之前，必须出现错误开放的 OpenSBI 边界停止。在复制、加围栏和回读之后，必须出现错误 CRC 停止，然后才是 DTB 或 U-Boot 的复制。

在 [test_vcu118_flash.py](test_vcu118_flash.py) 中的快速测试中，比较了测试平台预期的结果与从两个启动阶段进行的 SPI 控制写入操作的结果，以及 FSBL 在第一次清除操作开始时的存储情况，还有 U-Boot 替代程序所写入的标记。该测试在 Spike 环境中运行了编译好的代码。它还会将时钟与 RTL 和设备树进行比对，将原始的探测模式进行引脚分配，并针对链接器布局和闪存容量检查清除范围。

存储将每个字写入 `BOOT_SRAM_DATA_REG`，等待 SRAM 处于忙碌状态后再清除，然后通过 CPU 存储相同的字。在编程之前和复制之后，也会检查 SRAM 是否处于忙碌状态。测试平台需要编程让端口 A 在 CPU 端口 B 之前对每一个字进行写入，并拒绝对重叠字节进行相同边的写入。它会根据请求阶段报告最小的 B 与 A 之间的间隔，其中阶段 0 发生在 `i_clk_div4` 上升沿。一个简短的 FSBL 装置还会为加载器输入中的端口 A 保留一个用于最终字的通道，检查 ROM 的忙碌状态，并在 FENCE.I 之后执行该字。共享时钟的签名检查会在不同启动过程中改变复位释放阶段，以涵盖所有四个请求和 FIFO 接受阶段。

两次较短的测试分别隔离了使用加载器时的 SRAM 副本。两次测试都使用了标量板的时钟周期、UART 设置、32 KiB 的 L1I 缓存区和 4 MiB 的 L2 缓存区。这些测试仅涉及顶层引脚，并检查了四时钟周期的本地响应。

- `./scripts/frost.py cocotb vcu118_boot_sram` 负责检查由 VCU118 使用的共享 CPU 时钟和 SoC 时钟的写入顺序。
- `./scripts/frost.py cocotb vcu118_boot_sram_async` 使用 FROST 的可选独立时钟（周期为 3,000 ps，偏移量为 700 ps），并检查 AXI 时钟交叉处的相同排序。VCU118 包装器将 `ASYNC_CPU_CLOCK` 设置为零。

两个总线上相同的数据无法在物理 RAM 中建立结果。所有三个运行都使用了稀疏的 2 GiB 行为型 DDR，并且两个就绪位都被置位，标量内核也处于就绪状态。整个系统使用仿真缓存大小，并将 `CLK_FREQ_HZ` 设置为 3,686,400，用于计时器和 UART，以确保串行数据传输能在截止时间内完成。时钟发生器 STARTUPE3、真正的 DDR 初始化、时钟偏差以及持续读取或深度掉电模式下的闪存启动过程均不在仿真范围内。

`opensbi_smoke` 使用两千万个周期来启动固件及其 S 模式负载。它需要 SRST 扩展，并且会检查关机操作是否返回 `SBI_ERR_NOT_SUPPORTED`。观察者会对比 DBCN 消息的字节数，而负载则检查返回的字节数。阶段 F 会检查 PMU 事件信息是否接受映射后的原始选择器，并拒绝未映射的选择器。同时，还会检查未对齐的 `FLH` 是否对半字进行 NaN 处理、`FSH` 是否保留相邻字节，以及压缩存储方式在 S 模式和 U 模式下是否保留其保护位。其对 DDR 的未对齐访问使用了未对齐访问引擎。`opensbi_smoke_no_misaligned_hw` 在禁用该引擎时也会执行相同的检查，因此 OpenSBI 会模拟这些访问操作，就像处理低 BRAM 的情况一样。本地 `./scripts/frost.py cocotb opensbi_smoke_vector_v256` 目标还会检查活动字节和掩码字节、存储保护、整寄存器传输，以及在低 BRAM 访问时保持 `vl` 和 `vtype` 的值。

`opensbi_reset_cold` 和 `opensbi_reset_warm` 各自都包含一个仅支持 BRAM 的 CI 分片。使用 `./scripts/frost.py cocotb opensbi_reset_cold` 和 `./scripts/frost.py cocotb opensbi_reset_warm` 在本地运行它们。一个小型的监控程序会检查 SRST 探测情况，拒绝关机/类型/原因请求，并通过 OpenSBI 进行真正的重启。测试平台检查了 64 个周期的请求，成功通过了调试和内存传输，首先处理了已退休的启动指令，以及测试平台对新的 BRAM 和 DDR 预加载的请求，之后才让固件能够再次运行。测试平台在结束只读阶段后直接返回，无需使用普通应用程序的结束处理程序。

这些测试通过包含启动 hart、DDR、256 字节的持久区域、控制台和 SYSRESET 的树状结构来缩短固件设置过程，同时还会调整 DDR 模型的延迟为 1。这些操作会导致四个块的数据被损坏。这些测试平台与 DDR 写通道上的每个哨兵进行匹配，并且在 SYSRESET 上升之前，每个哨兵都需要得到成功的响应。它们使用与 `opensbi_smoke` 相同的固件缓存、受保护的构建规则以及启动消息，更改负载或打包器并不会绕过固件输入检查。复位请求的模拟时间预算为十毫秒。在这种设计中，OpenSBI 会将所有冷启动和热启动的请求都路由到同一个 SYSRESET 寄存器上，因此，这两个测试执行的是相同的硬件复位操作，唯一的区别在于固件需要接受的 SBI 复位类型不同。它们涵盖了复位调用、启动入口以及重装保护。第二次启动 Linux 需要新的镜像。`opensbi_smoke` 保留了完整的设备设置。

`mmu_reach` 是一个手动基准测试，未被纳入 pytest 应用矩阵。该测试在预热遍历后的 1、4、16、20、32 和 64 页处运行依赖数据和指令链，同时还会在固定偏移处进行数据控制。不同的数据链在每个 Sv39 级别使用不同的叶子节点来测量遍历深度。其地址空间切换循环会交替使用两个根节点，将相同的虚拟地址映射到不同的物理数据上。无时间限制的校验会验证每个页面的指针和签名，指令校验则会验证访问计数器和终止的 PC 值。应用程序通过 UART 报告循环次数，并仅运行一次。将 `FROST_MMU_REACH_TRACE` 设置为绝对输出路径，可以将 MMU 演示、已接受的操作、物理地址转换结果、指令退休、取消、无效化、遍历、连贯读取以及 L0 事件以 JSONL 格式捕获。分配身份可以区分重复使用的 ROB 标签。取指事件用于标识页面转换。在容器调用中设置该变量。

`mmu_resident` 也是一个手动基准测试。其每个循环都会加热一个 4 KiB 的工作集，该工作集符合 DTLB 的要求。可选地，会从 16 个超页中加载一次数据，这些数据会被存储在 DTLB 中，并将工作集从 DTLB 中移出。然后，会执行一次 32 KiB 的 DCPerf 风格指针追逐操作，或者对超页进行 1,024 行的扫描，将读取到的每个字存储到 4 KiB 的堆栈页中。因为 S1 缓存的命中会导致 DTLB 的回填，所以这种操作需要花费一些周期时间，如果没有回填操作，那么对被推出的页面的每次访问都会在 S1 中完成，而堆栈页面的存储内容就会失去其初始地址。它检查了 chase 的最终索引和 scan 的计数器，遍历了 UART 的各个阶段，并将每个计时窗口在 `sscratch` 中标记为 `mmu_reach`。

`FROST_PTW_COHERENCE_TRACE` 捕获 PTE 地址和响应、接受的 ReadOncePTW 请求，以及归属节点的探测数据，所有内容都以 JSONL 格式呈现，且不包含应用程序标记。

`freertos_demo` 在 BRAM 中运行两次，以检查其私有链接器脚本和启动代码是否重新初始化了内核、堆以及应用程序状态。每次运行都需要五次成功的队列发送操作，并依次接收 1 到 5 的值。在生产者拥有 UART 互斥锁的情况下，第一次发送会唤醒优先级更高的消费者。消费者必须确保存在竞争，并且所有权锁在整个受保护区域中保持独占状态。仿真预算为三百万个周期。

每次启动 `mret_drain_deadlock` 时，必须在所有 16 个 MRET 之后退休链接的返回目标，每个返回操作需要存储四个缓存的 DDR 数据。至少有一个 MRET 需要等待在 ROB 头部，因为已提交的存储数据仍在释放中。程序会检查最后留下的四个字是否都为零。

`mtimer_stress` 指令退休预算为两百万次循环，适用于其存储和算术逻辑单元循环的 20,000 次迭代。观察者会统计每次迭代中两个存储单元中的存储量。这与机器计时器的陷入次数以及第一次非零值和最后一次被中断的迭代情况相符，这些迭代需要在第 1 至 4,999 次以及 15,000 至 19,999 次中进行处理。每个处理程序必须返回到被中断的 PC 状态。最终的循环索引必须是 19,999，而累加器的值必须是 `0x16f3eb0a`。

`irq_mie_window` 需要在单个 MIE 脉冲的结束处设置一个待处理的定时器陷入，同时需要设置 MPIE。`tick_torture_sim` 则会在第一次 DDR 扫描之后，检查是否有定时器陷入发生在 WFI 之后，即使该扫描已经达到了目标计数。它会重新计算从已完成扫描中预期的减少量。

该表格涵盖了由 pytest 收集的应用程序，这些应用程序因为注册表设置了 `rerun_after_reset=False` 或 `COCOTB_NUM_RUNS=1` 而只运行一次。像 [`cpu_top_memory_errors`](#cpu-memory-error-responses) 这样的独立测试平台会在每种情况下自行复位 CPU。

| 仅运行一次的条目 | 原因 |
| --- | --- |
| `ddr_walk` | 复位操作必须在所有 DDR 写入操作之前进行。CPU 复位会保留首次启动时的模式。 |
| `hart_mixed_page_word1`, `presenter_mixed_page_word1` | 对固定的 DDR 镜像进行一次启动测试，测试包括双向穿越和四个同页面循环。测试平台会逐一检查每个指令退休序列，直到最终触发陷阱。 |
| `split_fetch_stall_test` | 固定 DDR 镜像的一次引导会遍历整个队列，检查 F1 所有者并重新获取 PC，同时需要一次性的 F1 旁路操作。 |
| `vec_arch_test_v256`, `vec_arch_test_v128` | 每个宽度处进行一次 BRAM 签名和定时器扫描。 |
| `vec_util_matrix` | 在 VLEN 256 的情况下，检测向量 HPM 脉冲和有用工作，且 DDR 的缓存是固定的。在 BRAM 轴上运行一次。 |
| `vec_perf_bench_v128`, `vec_perf_bench_v256`, `vec_perf_bench_v512`, `vec_perf_bench_shapes_v128`, `vec_perf_bench_shapes_v256`, `vec_perf_bench_shapes_v512` | 使用经过处理的标量值和向量值进行一次应用程序启动。每个宽度都会强制使用缓存的 DDR 内存，并跳过重复的数据层。 |
| `coremark_pro_loops`, `coremark_pro_nnet`, `fencei_jit_bench`, `fetch_align_probe`, `fplat_probe`, `irq_take_latency`, `ldlat_probe`, `lq_stale_slot_probe`, `vec_stride_test_v256`, `vec_index_test_v256`, `vec_segment_test_v256`, `vec_ff_test_v256`, `vec_vstart_irq_test_v256`, `vec_uncached_test_v256`, `vec_uncached_grant_test_v256`, `vec_crypto_irq_test_v128_sha512`, `vec_crypto_irq_test_v128_aes_sha256`, `vec_crypto_irq_test_v256_sha512`, `vec_crypto_irq_test_v256_aes_sha256`, `vec_device_shield_test_v256`, `vec_csr_order_test_v256`, `vec_page_reuse_test_v256`, `zfh_test` | 运行时间 |
| `opensbi_smoke`, `opensbi_smoke_no_misaligned_hw` | 该垫片拒绝在没有重新预加载的情况下重新进入可变的 OpenSBI 状态。 |
| `opensbi_reset_cold`, `opensbi_reset_warm` | 每个测试平台都会执行自己的 S 模式复位，检查 PC 为零，然后等待重新加载请求。 |
| `amo_irq_torture_sim`, `coremark`, `coremark_link1`, `coremark_ddr_stack`, `coremark_sv39`, `coremark_profile`, `coremark_pro_core`, `coremark_pro_linear_alg`, `coremark_pro_radix2`, `itlb_test`（及其变体）, `pde_return_hazard`, `restore_window_stress`, `sprintf_test`, `tick_torture_sim`, `tomasulo_perf`, `wfi_lost_tick`, `window_skip_repro` | 复位后留下的每种状态，也会被一个运行两次的较短应用程序留下，而 CI 收集覆盖率时，第二次运行不会达到另一个应用程序遗漏的覆盖率点。 |
| `vec_string_<part>_v128`, `vec_string_<part>_v256`, `vec_string_<part>_v512` | 有界字符串正确性程序，每个程序仅运行一次应用程序，其循环次数上限是固定的 |
| `nic_dma_stress` | 该注册表设置了 `COCOTB_NUM_RUNS=1` 以及一个 80 万周期的时间预算。 |
| `sysreset_test` | 该验证框架会重新加载所有三个失效标记处的相同内存，并在每次加载时检查复位宽度。 |

带有 `nic_mac_clocks=False` 的条目在没有 NIC 链接时钟的板上运行：两个 MAC 时钟都不存在，且其时钟状态也较低，因此 NIC 会将 MAC 域保持在复位状态([NIC](../hw/rtl/peripherals/nic/README.md#reset-and-clock-domains))，而仿真会保存 MAC 时钟变化的评估结果。使用此设置的应用程序操作永远不会触及网卡的寄存器、DMA、中断或链接状态。SoC 的仅仿真功能的网卡访问监控器在本地复位后检测寄存器操作，无论是否有缓存层。如果此类应用程序加载或存储到 NIC 的寄存器窗口中，则运行会失败。NIC 的 `opensbi_smoke` 和 `pma_fault_test` 指令负责从 NIC 的窗口中加载数据以检查 PMA 边界，它们会保持时钟的同步。而独立的 `linux_*` 指令模式则会在没有这些指令的情况下进行测试。注册表项默认情况下会保留时钟信息。`FROST_NIC_MAC_CLOCKS=1` 会覆盖无时钟的默认设置以进行比对，`FROST_NIC_MAC_CLOCKS=0` 则明确选择受保护的无时钟模式。

`misprediction_flush_controller` 用于检查所经寄存的冲刷操作与每个边缘上的单独恢复脉冲是否匹配。它结合了早期的陷入、xRETs、本机及转换 屏障指令、复位、一次性槽-2 检查点释放以节省检查点重复使用的机会，以及跨连续双分支提交时解耦的槽-2 BTB 待处理寄存器、早期/提交恢复、完全刷新，以及 `COLD_RETURN` 策略。

`tage_history` 检查路径和方向历史记录的更新（包括 `(6, 18, 54, 128)` 方向历史长度上的增量折叠表索引）、复位、预解码以及提前恢复，以及指令退休的恢复。该文档涵盖了条件分支和 JALR 的保存查找训练、最古老优先的双深度槽 2 训练、FIFO 存储机制（包括相同周期的数据移位、溢出时的尾部替换，以及每个槽的 FTQ 重用无效/压缩），以及释放 JAL 条目。这些提交恢复的情况会导致在冲刷边缘出现未命中的条件或 JAL 未命中。它们会检查恢复后的历史记录，为即将退出的条件进行训练，以及在重复使用被压扁的分支的 ROB 标签后进行训练。推测性指针和第一个新的所有者都在使用即将被移除的行，而提交指针则前进到下一行，包括跨越 63 到 0 的循环。

`tage_history_owners` 形式验证证明了历史模块内部信号的四个 FTQ 所有者以及取指后的读写检查。真正的预解码器和分发器看到的是独立的包。预解码包遵循取指配对规则，其中包括一个带有跳转指令的条件分支。一个符号化的 ROB 窗口为指令退休、提前解决和每个边的指令退休提供标签。六帧的覆盖层包括并发读取、一个包裹的槽 2 写入操作，以及两个阶段的配对条件分支。一个快速测试比较谓词，并启用仿真 RTL。

`early_redirect_completion` 证明连接了较早的重定向控制器和冲刷控制器。被接受的重定向会冲刷取指，而下一个后端冲刷会携带其 ROB 标签，除非较早的完全冲刷会丢弃整个窗口。仿真检查在核心中观察到相同的信号。

`flush_rat_bridge` 形式验证目标从分派开始，检查八个帧的 checkpoint 所有权，直至早期或提交恢复阶段，最终到达 RAT。该验证目标分别检查控制器经寄存的掩码以及其对占用插槽的影响。在掩码到达之前，提交可以释放一条边上的 ID，而该边上的保存操作必须持续有效。该覆盖方案使用相同的循环 ROB 模型，并会到达一个分支，该分支在指令的跳转操作进行重命名时实现了保存操作。快速测试通过 `tomasulo_wrapper` 检查控制器连接，并要求每对安全装置和防护装置之间具有匹配的源、命令和深度。

`ras_flush_checkpoint` 形式验证目标检查：当最新的分派快照被冲刷到仍存活的 ROB 头部时，或者当 ROB 为空时，已退休的堆栈能够恢复状态，同时，检查冲刷是否能够抑制推送和弹出操作的重放，无论检查点负载如何。它涵盖了分配槽、头部标签包装以及已退休的备用方案这两种情况。

`ex_comb_synthesizer` 会检查所选的 BTB 更新和返回堆栈操作，以查找早期的直接或间接跳转、调用、返回或协程交换，以及后期的 BTB 优先级排序（`recovery > slot 1 > slot-2 hold > slot 2`）和非训练性槽位 1 旁路。它还会检查指令长度以及整个链接地址中是否存在推送操作。这笔交易会清除 `COLD_RETURN` 余额，因此收益和 JAL 的记录都不会产生任何影响。在 `COLD_RETURN=1` 状态下，当达到 `ex_comb_synthesizer_cold_return` 时，如果返回结果正确，JAL 就会从第 1 个插槽中加载其快速 BTB 条目，而第 2 个插槽中的内容则会被推迟处理，或者在第 2 个时间段，即在第 1 个时间段训练之后以及每次恢复之后进行训练。而那些不进行返回的 JALR 则仍然不会进行任何训练。 `early_misprediction_recovery` 检查执行时的分支判断和 JALR 恢复机制，以及分配时的 JAL 阶段处理、启动条件，以及回退到提交时的恢复机制。 `cpu_top_early_jal_ras_flush` 通过清除 `EarlyJalrRecovery` 并设置 `EarlyJalRecovery` 来构建 `cpu_top`，并检查在较晚的直接调用启动早期恢复后，较早的加载错误是否能够恢复返回栈。

`debug_fetch_barrier` 在 GO 之前检查无效性，保留目标、请求撤销、无需重放的通知，并在每个请求阶段进行复位。其取指提供者组合会检查在无效性边界到来或之后到达的缓存窗口和旧响应。 `debug_slice_writer` 中断每个镜像阶段，使用一到四个加载器周期。它会检查 BRAM 行中的每一半都至少执行一次指令复制操作，并让数据复制过程独立进行。它会在复位后，对写入器进行复位操作，复位时间为一个时钟周期，以及 32 个时钟周期。这些复位操作是通过分阶段、排队的方式进行的，可以在完成延迟的任何一个阶段进行，或者以格雷码的方式实现。请求和完成操作必须等待，直到被分割的部件已经完成了复位操作。每个案例都会检查八个新程序缓冲字的双份副本，以及所有四个释放阶段的最终计数。在混合流量情况下，还会在写入 255 和 256 时清空队列，以捕捉完成计数中的别名问题。 `dtm_core` 用于检查内核的粘性状态以及存在未处理请求的复位操作，包括同时进行的回复操作和在内核被暂停时排队中的替换操作。在开机复位后进行的第一次 DMI 扫描中，必须在第一次更新之前使地址、数据和状态都为零。测试通过执行一个 NOP 指令来进行，并检查该指令是否发送了任何请求。在失败或未响应的访问中，测试会在复位后重复这一检查，并且每次都会检查 `dtmcs` 中的空闲提示、地址宽度以及版本信息。如果读取成功，则会返回完整的七位地址及其相关数据。该测试还检查了在复位后，无论是否有未处理的事务，所有 41 位的状态。软复位可以保留待处理的读取操作及其结果。 `debug_module` 在激活后、写入实现字和缺失地址后，以及重新激活后，会检查完整的活动 DMI 地址映射。此外，它还会在运行和停止状态下探测每一种不受支持的命令类型，并检查各个错误是否得到清除。进一步的测试包括检查 DMI 的回复、取消待处理的写入操作、程序缓冲区中各个字之间的字节传输、每个程序字的读写自动执行功能，以及在繁忙状态下尝试清除错误、以先前的恢复确认为优先级进行暂停操作，以及在窄读之后进行全宽度 `ddata` 写入操作。当第 23 位被设置时，访问寄存器会在检查 hart 的可用性之前报告 `cmderr=2`。在繁忙期间进行命令写入时，会在程序异常、镜像溢出或同一时钟下的致命停止之前报告 `cmderr=1`。正在运行的 hart 会忽略恢复请求，并且不会为下一次停止排队任何内容。在保持模块激活的写入操作中，`resumereq` 在没有 `haltreq` 的情况下会清除 `resumeack`，即使是在观察到更早的调试模式退出情况的边缘情况也是如此。测试平台会检查每一个恢复阶段，无论是否使用 `ndmreset`，并且会确保 `haltreq` 能够防止清除操作的发生。复位器必须将初始数据存储在固定地址处，并生成适用于所有 32 个通用寄存器正确的指令，无论是否使用程序缓冲区进行执行。经寄存的 GO 测试会检查复位后数据的完成情况、目标状态、确认机制、复位操作以及模块停用情况。第一次暂停等待切片发布。激活模块的写入操作会忽略 `haltreq`、`ndmreset` 和 `resumereq`，重复该操作则会应用这些值。内核复位会取消命令，并继续等待 GO 的接受。在写入后，`ndmreset` 会在时钟周期复位内核，而内核复位会在 1、3 或 9 个时钟周期后发生。在同一写入操作中再次恢复操作也不会触发 GO 状态。在较早的恢复操作完成的时钟周期中，使用 `resumereq` 和 `ndmreset` 进行写入，同时 `haltreq` 置为空，此时 `resumeack` 保持为空状态。仅使用 `ndmreset` 或同时使用 `haltreq` 进行写入时，无论之前的恢复操作是否已经执行或仍待处理，都会保持确认状态。当 hart 在 `ndmreset` 写入后接受该命令时，该命令在复位后会一直执行到完成，而如果一个时钟后再次接受该命令，则之前的命令会被取消。复位、致命停止和停用会导致中断的继续运行在每一个阶段都未被确认。被停用后仍然运行的程序会自行返回到 `dret` 状态，而继续运行的程序则等待下一个指令或执行 GO 操作：此时继续运行的程序会被确认，没有指令会保持待处理状态，后续的停止也不会被继续运行。测试平台还驱动 hart 的致命停止输入，并检查无法使用的 `dmstatus` 和 `haltsum0` 报告：一个被拒绝的命令，带有 `cmderr` 4，一个正在执行的命令，以“忙碌清除”结束，一个正在执行的命令，以无确认结束，以及一个单独的 `resumereq`，它清除确认信号，但什么也不开始。 `debug_conformance` 通过 JTAG 在 `platform_top` 上检查 RISC-V 外部调试 0.13.2 版本，并在 `BOOT_ADDR=0x1000` 处使用 BRAM 程序进行测试。它会在 TAP 复位后检查通用 TAP 的 IDCODE、`dmihardreset` 在系统复位时延迟 DMI 的响应，以及 `dmstatus` 在调试模块处于非活动状态时进行检查。 Hart 检查涵盖了 halt 优先级、狭窄的寄存器读取、对 `abstractcs` 的繁忙访问、`command` 的读回，以及运行中的 hart 上不受支持的选项。连续的 `dmcontrol` 写入脉冲 `ndmreset`，同时 `haltreq` 被保持，这种情况既发生在运行过程中，也发生在注入的故障导致致命停止之后。 hart 在 `BOOT_ADDR` 处与 `dpc` 存储设备并行运行，`havereset` 位保持设置状态直到 `ackhavereset`，首次启动存储设备在恢复后恰好访问一次 BRAM。当 `haltreq` 被清除时，处于暂停状态的 hart 在 `ndmreset` 之后继续运行：它会重复启动存储设备的操作，设置 `havereset`，并将 `resumeack` 保留为未设置状态。 `ndmreset` 可以在同一写操作中取消请求的继续操作，或者在一个仍在等待程序缓冲区字的操作中取消继续操作，在 hart 看到 GO 之前。系统复位（不包括上电复位）会清除保留的 `haltreq`、程序缓冲区和 `data0`，并且在此期间开始的 DMI 读取会在之后返回无效值。运行 `./scripts/frost.py cocotb debug_conformance_async` 以使用独立的 CPU 和 SoC 时钟重复该测试套件。当 hart 将存储的数据写入 `progbuf7` 后，测试会将 DMI 的读取结果与 hart 加载和执行的结果进行比较。一个独立的控制器会在忙碌状态下检查有无数据读取时的倒计时情况。将 `FROST_DMI_TRACE=1` 设置为记录 DMI 的读写操作。复位测试直接记录其原始扫描结果。`debug_fatal_stop` 和 `debug_fatal_stop_with_engine` 通过 JTAG 调试模块对 `memerr_test` 进行测试，分别在没有和存在未对齐访问引擎的情况下。在调试器停止时，有一个 hart 正在运行，但在一个真实的写回错误处停止了。调试器认为 hart 无法使用，`haltreq` 无法进入调试模式，一个抽象命令以 `cmderr` 4 结束，并且处于忙碌状态。在 `ndmreset` 之后，hart 停止工作，此时可以进行寄存器访问。清除并设置 `dmactive` 会使 hart 无法使用，而在停止操作后设置 `resumereq` 可以清除之前恢复操作的确认信号。最后一种情况是，通过强制执行错误操作来提升停止状态，此时 hart 不会进入调试模式，也不会有进一步的步骤完成。 OpenOCD 无法访问位于 `debug_openocd_test` 处的致命停止点，该点的程序并未引发任何内存错误，因此没有任何 OpenOCD 运行能够覆盖该不可用状态。`debug_test` 直接驱动 JTAG 调试模块。它检查了在运行控制过程中，取指停顿、内核复位以及重新停放时程序缓冲区 SYSRESET 的完成情况。当因停用而继续运行的程序通过自己的 `dret` 返回时，而恢复操作仍在等待该存储时，恢复操作会被确认，不会执行 GO 操作，并且后续的中止操作将继续保持暂停状态。此外，还会在每个特权模式下检查精确的中止和恢复操作，并使用缓存的存储、AMO 或设备读取操作来处理这些操作。在回填过程中，测试平台会清除并恢复其已经寄存的有效位，从而延长 DDR 延迟时间，并延迟 FIFO 的响应，同时确保数据的稳定性。在 `ebreak` 等待较早的存储进入调试模式时发出的暂停请求，此时 `dpc` 位于 `ebreak` 位置，下一次恢复操作会报告断点。当设备读取的回复需要更长时间时，`dmstatus` 的轮询仍然会完成，并报告 hart 正在运行，一旦收到回复，hart 就会停止运行。在较早的加载-故障情况下，会检查被陷入的较晚间接调用的返回堆栈以及架构状态。该分支跳转测试会监控 ROB 分配和指令退休端口，以检测配对算术、加载、存储以及非法指令的情况。它会同时检查这两种结果，并对具有较晚存储的分支进行步骤处理。 `debug_openocd_test` 通过 `remote_bitbang` 运行 OpenOCD 和 GDB 会话，`cache_counters_openocd` 通过 `fpga/debug/cache_counters.py` 读取缓存性能分析计数器，而 `hw_debug_check_openocd` 则在模拟的内核上执行 `hw_regression.py` 的调试端口检查与确认操作（`fpga/debug/hw_debug_check.tcl`：暂停、恢复以及单独的运行状态确认）。测试平台会抑制一个原始的 DMI 回复脉冲，以保持请求处于未处理状态，即 `dmihardreset`。它还会检查第二次复位时 DMI 是否处于空闲状态。两次复位都要求清除捕获数据，并且 `hartinfo` 的读取操作必须成功。如果缺少 OpenOCD，cocotb 会在 XML 中标记每个受影响的会话为被跳过。未命中的 `${RISCV_PREFIX}gdb` 仅跳过 GDB 会话。CLI 和 pytest 在每次选定的会话都跳过时都会报告跳过情况。CI 将 `FROST_REQUIRE_OPENOCD=1` 设置为在工具缺失时失败，并需要 `debug_openocd_test` 的两个会话。GDB 会检查寄存器、内存、软件断点以及通过 OpenOCD 进行单步调试。 OpenOCD 的仿真配置使用 60 秒的 RISC-V 命令截止时间来进行程序缓存区的维护。在完全覆盖的情况下，`debug_openocd_test` 允许该命令运行 240 秒，停止等待时间为 8 或 20 秒，GDB 服务器启动和远程回复时间为 480 秒，GDB 会话时间为 7,200 秒。[内存反应测试](../verif/cocotb_tests/cpu_ooo/memory/README.md) 则用于覆盖加载-数据复用器的便携式和 Xilinx 版本。

`dmmu` 和 `dmmu_1g` 存储检查机制会针对独立的内存映射参考，检查命中结果、响应行为以及存储中的提前存储查找操作。设备案例涵盖了 MMIO、APLIC 和完整的 IMSIC 窗口，还包括它们的边界页、权限、原子访问错误以及超页偏移量。温缓冲检查涵盖了一次加载/存储/SC/LR/AMO 的路由、连续的标签和负载、LQ 预测、权限变更、无效化和重新映射。部分冲刷会与较早的旁路一起进行，以完成 S1 的解决过程。对于冲刷操作，读取加载值会使得同一页面上的后续加载或存储操作等待自己的冲刷操作，而直接读取存储值则可以解决该操作。 `ptw_leaf_change` 通过 `PTW` 以及较小的 L1/L2 缓存来构建 `cpu_top`，并检查 Sv39 过程中出现错误路径的页表遍历，这些页表的叶节点 PTE 被 `sd` 覆盖，并被目标 `sfence.vma va, asid` 使无效，这一过程发生在架构重新加载之前。每个子运行都会禁用分支预测，并将双模态方向保持为低值，同时掩盖被标记的预测器命中情况， sehingga 即使在随机启动的表初始化情况下，前向分支也能在执行时恢复。它减少了内存控制器和 PTW 响应延迟，使得在无效之前、无效期间以及无效之后，4 KiB 页面、2 MiB 超级页面以及跨页面指令获取过程中，旧的接受和响应能够更早地生效。而普通的分支恢复操作则不会改变映射，从而保持数据的清晰状态。

单元测试 H 分别在没有硬件辅助和有硬件辅助的情况下运行 `cpu_top_misaligned_no_assist` 和 `cpu_top_misaligned_assist`。每个测试都会检查 `mcause`、`mepc` 和 `mtval` 中是否存在未对齐的 `lw`、`sw`、`lr.w`、`sc.w` 和 `amoswap.w`。未映射的物理地址在裸模式下会引发访问错误，而通过读写 Sv39 映射则可以避免这种情况。仅执行功能的 Sv39 映射则必须先引发缺页异常。测试平台还会检查是否有任何事务处理尝试访问该未映射的地址。

使用 `./scripts/frost.py run bash -ec 'cd tests && make clean && pytest -v test_pmap.py'` 执行独立的 Sv39 物理地址映射检查。这个包装程序以及手动执行的 `cpu-pmap` 操作，会分别使用 1 GiB 的 DDR 内存和通用区域解码功能，来运行 `cpu_top_pmap_32`、`cpu_top_pmap_55` 和 `cpu_top_pmap_56`。该矩阵会检查取指、加载以及 S1 缓存 DTLB 回填时实现的最高 PPN 位，较窄映射中的多余位，以及第一个保留的 PTE 位。32 位架构还将在 `0x8010_0000` 处为 2 MiB 和 1 GiB 的叶子节点分配映射空间。它检查了在温暖的 DTLB 访问过程中缓存的服务和未映射半故障，对于设备 1 的 MMIO，使用禁用的位 30 别名、权限故障优先级，以及对于在冷端和后续遍历过程中与 DDR 重叠的 NC/IO 映射的访问故障拒绝功能。

<a id="cpu-memory-error-responses"></a>

#### CPU 内存错误响应

使用 `./scripts/frost.py cocotb cpu_top_memory_errors --random-seed 1` 运行 [独立式 AXI 测试平台](../verif/cocotb_tests/integration/test_cpu_top_memory_errors.py)。单元测试 F 使用 `VECTOR=1` 和 `MISALIGNED_HW=1` 来配置 `cpu_top_writethrough`，以实现该目标。AXI 从设备会在选定的地址返回 SLVERR 错误。被拒绝的写入操作会被保留在 RAM 中。缓存访问操作对 32 字节的扇区使用 64 字节的缓存行填充方式。

以下记录显示了从每次复位开始计算的循环次数。测试平台会独立于循环次数来检查事件和数据。对于被接受的普通 SC，回读必须使用由 SC.D 分配的条目，或由 SC.W 更新的条目。在 `0x30000` 时刻，唯一的 AXI 读取操作是周期 50 时的 LR.D 数据，以及周期 45 和 80 时的 LD 和 LR.W 数据。被拒绝的写入操作必须在 SQ 故障脉冲之后的一周期内，通过端口 2 发出一个清除信号。测试是为了确认这个陷入是否遵循了规定的流程，而操作者则没有触发 L0 阶段。

| 指令与失败响应 | 观测到的痕迹 | 预期结果 |
| --- | --- | --- |
| `0x30000` 处的正常 SC.D | 地址为 127 时，发生 SQ 错误，在 130 处，L0 清除操作在 131 处执行，原因码为 7，在 133 处，没有 L0 处理程序命中，最终读取请求在 165 处。 | 读取未改变的 RAM 值 `0x1122334400000055` |
| SC.W 在预填充的 dword 上 | 地址 155 处发生 B 中断，地址 158 处发生 SQ 错误，地址 159 处完成 L0 级清除操作，地址 161 处为原因项 7，未出现 L0 级处理程序命中情况，最终读取请求发生在地址 195。 | 读取同一个未改变的字节码 |
| `vlseg2e32ff.v` 位于 `0x80000038` 处，第 1 段，第 0 字段 | 前两个扇区的回复分别出现在 152 和 179，R 出现在 219，退休出现在 232 | 以 `vl=1` 退休，第 1 个片段的两个字段保持不变 |
| 相同的加载，段 0，字段 0 | 第 129 行：陷入，第 143 行： | 在 `0x80000038` 处，由 `vstart=0` 引起原因 5 |
| `vlseg2e32ff.v` 位于 `0x80000034` 处，第 1 段，第 1 字段 | 字段 0 在 211 时回复，R 在 244 时回复，退休在 257 时 | 以 `vl=1` 退休，保留段 1 的字段 0 |
| `vlseg2e32ff.v` 位于 `0x8000003b` 处，第 0 段，第 1 字段分布在多行中 | 上 R 在 189，陷入在 204 | 在 `0x80000040` 处，由 `vstart=0` 引起原因 5，保留字段 0 |
| `vluxei32.v` 位于 `0x8000003c` 处，偏移量为 0 和 4 | 第 234 行：陷入，第 248 行： | 在 `0x80000040` 处，由 `vstart=1` 引起的原因 5 |
| 在 `0x8000003b` 处为 `vluxei32.v`，元素 1 分布在多行中 | 上 R 在 239，陷入在 254 | 在 `0x80000040` 处，由 `vstart=1` 引起的原因 5 |
| 在 `0x8000003f` 处为 `vle32ff.v`，第 0 个元素分散在几行中 | 上 R 在 135，陷入在 158 | 在 `0x80000040` 处，由 `vstart=0` 引起的原因 5 |
| 在 `0x8000003b` 处为 `vle32ff.v`，元素 1 分布在多行中 | 上 R 在 194，退休在 208 | 以 `vl=1` 退休 |
| 在 `0x80000ff4` 处为 `vsoxseg2ei32.v` 或 `vsuxseg2ei32.v`，偏移量为 0、8 和 16 | 第 1 个段落的字段 1 出现故障，陷入错误，错误代码为 342 | 在 `0x80001000` 处，由 `vstart=1` 引发事件 7，没有存储到存储区 2 中 |
| SD 位于 `0x8000003c` 位置，分配资源较少 | 在 66 和 67 处接受 ID 0 和 1。ID 0 在 101 处失败，致命名称为 `0x80000020`，出现在 102 处。ID 1 首先成功，ID 0 在 181 处失败，相同的地址在 182 处被锁定。 | 停止使用 `o_fatal_addr=0x80000020` |
| Sv39 SD 处于 `0x200ffc` 状态，分配资源较少 | ID 0 在 391 或 471 时失败。两种顺序中，`0x80000fe0` 的名称在下一个周期后变为致命错误。 | 停止使用 `o_fatal_addr=0x80000fe0` |

在每次加载之前，向量加载案例会初始化 `v8` 和 `v9`，并在指令退休或陷入处理程序中读取这两个寄存器和 `vl` 的值。此外，还会在出现故障时检查 VMU 字节的启用状态。在分割访问的情况下，失败的字段仍然保留其原始字节，同一段中的 earlier 字段也保持写入状态。测试平台会重复执行 `vle32ff.v`、`vlseg2e32ff.v` 和 `vluxei32.v` 分割操作，其中 `0x80000fff` 开始的加载操作会继续进行。成功的加载操作会以 `vl=2` 结束。在高层陷入中，对于仅发生故障的加载，使用 `mtval=0x80001000` 和 `vstart=0`，对于索引加载，使用 `vstart=1`。这两种索引存储方式都能保留已完成的第一段数据。分割存储的地址由 `cpu_top` 输出表示。软件没有致命地址的 CSR。测试平台会检查成功的传输情况，以及因 Bare 和 Sv39 寻址方式导致的失败扇区的物理基础。在 Sv39 的页面上，失败的地址被标记为 `0x80005000`，包括当较低的写入操作首先成功的情况。当两次写入操作都失败时，第一个地址会一直保持锁定状态，直到第二次错误发生。相邻的 Sv39 存储设备在第一个存储设备退休后，会重新使用相同的扇区 ID。致命地址标识了第二个存储设备的故障扇区。`ma_engine` 测试平台会将其参考模型中的物理扇区基础进行验证，并在发生本地致命错误和 hart 停止后，报告迟来的写入错误。

<a id="random-power-up-state"></a>

#### 随机通电状态

`FROST_RANDOM_START_SEED` 用于启用 SoC 和单元仿真的随机上电状态。其值为一个种子字符串，每次运行都会打印该字符串以及由此生成的 Verilator 种子。重复该字符串可以重现相同编译后的设计的上电过程。由于 Verilator 的初始化过程依赖于已编译的变量集，`WAVES=1`、`FROST_HANG_PROBE`、`FROST_COVERAGE=1`、`FROST_COVERAGE_TOGGLE` 和 `FROST_FULL_VISIBILITY=1` 的值会直接影响绘制的结果，通过重现使用相同模型设置和 `FROST_VERILATOR_THREADS` 的运行时，可以观察到具体的变化。启动时的绘制结果与 DDR 的时序无关。为了在保持 DDR 不变的情况下改变 cocotb 的刺激参数，在使用 `--seed-sweep` 时，需要显式设置 `FROST_DDR_MODEL_SEED`。

`vec_perf_bench_v128`、`vec_perf_bench_v256`、`vec_perf_bench_v512` 以及相应的 `vec_perf_bench_shapes_v*` 条目，再加上 `vec_util_matrix`，它们分别负责引脚的默认初始化和固定内存设置，这些设置适用于相同的周期计数。它们的注册设置会覆盖作业的随机化设置。

该向量和 FP 形状验证器还接受以 `tests/vector_perf.py check-log` 和 `tests/vector_perf_shapes.py check-log` 标记的保存的 UART 输出。将程序输出通过最后的 `<<PASS>>` 行传递。最后一行是可选的。这两种检查都会拒绝混合或重复的判定结果、后续的输出，以及固件摘要中任何非零的失败次数。

```bash
FROST_RANDOM_START_SEED=1 ./scripts/frost.py cocotb hello_world
FROST_RANDOM_START_SEED=1 FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb hello_world
```

在测试平台上复位每个顶级输入，包括空闲输入。在随机启动的情况下，没有声明默认值的未复位输入可以接受一个随机种子值。`start_clock_low` 辅助功能在第一次 HDL 评估之前使用 `Immediate` 来复位时钟和复位信号，然后以低电平启动时钟。一个无复位的测试平台可以以相同的方式保持其写入和清除使能功能处于非活动状态。在第一次时钟边沿之后，当复位被激活时，会输出样本结果。

该模式使用 `--x-initial unique`、`--x-assign unique`、`--x-initial-edge` 以及 Verilator 的随机复位信号。初始边沿会触发异步复位，使得复位信号在时钟停止时开始生效，从而触发其被复位的部分。`FROST_RANDOM_START` 用于为硬件声明初始化器选择未知的值。 Verilator 将这些未知数转化为随机比特。RAM 封装、实时值表以及存储队列转发数组将每一行填充以随机生成的字，包括所有宽度的条目中的每一位。断言历史初始化器和程序映像加载能够正常执行，包括指令预解码元数据。由父数组加载的数组会跳过随机填充操作，以及拥有自己映像文件的数组。指令映像填充在每一个打包的副本中都是零，与生成的银行映像相匹配。这些断言在 HDL 初始化之前设定了空闲的编程时钟，然后在第一次 HDL 评估之后执行上电复位。即使输入的任意初始值较高，这种断言边也会传递给异步复位逻辑。这两种模式都使用这个脉冲以及普通的系统复位序列。温复位会保持传输握手功能不变。仅更改种子参数即可重新使用已编译的模型，启用或禁用该模式则会使模型重新构建。

该测试平台在复位状态下，能够支持八个 SoC 时钟边沿和至少四个 CPU 时钟边的复位操作。在等待慢速或延迟的 CPU 时钟时，分频时钟生成仍然继续。系统复位会在该等待期间保持有效状态。 FPGA 封装的系统和编程复比特流水线在两种模式下都开始生效。它们在 `platform_top` 边界处提供复位信号，且位于 ASIC 设计的外部。随机启动模式会为该边界内的寄存器和存储器提供初始状态，包括其复比特流水线。

在测试平台中，共享的 SoC 在十八个时钟周期后加载程序镜像，同时系统复位被保持。内存控制器已经完成了冷复位，编程写入操作也已经完成。在加载过程中，指令编程必须处于空闲状态。加载包括指令字、预解码元数据、数据 BRAM、数据 SRAM 以及行为型 DDR。指令库使用 `sw/common/generate_imem_predecode_init.py` 中的打包功能，包括标量元数据副本和 SRAM 块。在复位后，加载操作不会重复。

Cocotb 的 Makefile 在每一个顶层目录下都会向 Verilator 传递 `--assert`。只有 `frost` 在第一次 HDL 评估之前启用了运行时断言的禁用功能（`+verilator+noassert`）。共享的测试平台在十八个 SoC 时钟周期以及驱动冷复位脉冲的四个 CPU 周期之后才会启用这些断言。断言也涵盖了缓慢或延迟的时钟。本地复位寄存器的随机初始值无法使检查生效。运行时 `$error` 诊断是立即执行的断言操作，因此它们遵循相同的模拟器控制方式。静态参数检查从时间零点起就一直有效。在综合和形式验证中，控制结构和诊断结构是不存在的。

依赖于复位状态和功能覆盖点的一致性检查，也需要其本地复位历史记录。缓存一致性、加载队列、存储队列、解码包队列、取指提供者、hart 启动地址、L0 以及 CPU 与内存接口检查都使用本地复位历史记录来进行组合式及时钟相关的断言。AXI 响应检查则需要 CPU 和传输复位历史记录。 NIC 引擎、描述符以及 DMA 前端检查需要复位以及其 AXI 传输历史的支持。传输历史通过仅支持仿真的端口传递到 NIC 检查中。在 `FORMAL` 模式下，这些端口是不存在的。在 `FORMAL` 条件下，仿真复位历史门始终为真，而在综合过程中则不存在。参数检查和无状态组合恒等式不需要复位历史。加载-队列存储以及选择辅助组件通过仅适用于仿真的端口来观察队列的复位情况。在普通仿真和随机启动仿真中，这些检查是激活的。在带有电源复位功能的全板仿真中，配置初始化器被使用，但不会激活 DTM 所有权断言。传输验证需要电源复位脉冲。

在仿真过程中，对独立评估的逻辑样本进行仿真一致性检查，检查每个时钟上升沿上已确定的输入和输出结果是否一致。他们的 `FORMAL` 分支保留了原始的 `always_comb` 检查，包括空闲状态下进行的检查，没有添加任何谓词、复位门或输入假设。没有功能时钟的帮助器有一个仅用于仿真的 `i_clk` 端口，该端口连接到调用者的时钟。在 `SYNTHESIS` 和 `FORMAL` 下，该端口及其连接缺失。独立的分支分辨率和 EX 组合测试平台在每次输入更新完成后都会对其进行脉冲处理。与另一个时钟驱动的过程共享的参考计算仍然属于组合型。前端验证和架构启动测试平台能够将一个已检查的输入状态通过上升沿传递，包括复位前的状态。

在 `always_comb` 中的即时检查可以观察到来自其他组合过程的中间值。覆盖率工具在授予选择器中暴露了这一点，当非零端点的信用变得可用时。在 Verilator 5.054 中，`assert final` 在结算之前仍然会评估这种情况，因此它并不被用作边缘采样的替代方案。形式验证继续为每个输入估值在 2、4 和 8 个端点的情况下证明所有五个授权恒等式。有关已审核的位置以及仍需进行的检查，请参阅 [组合式断言审计](../docs/combinational_assertions.md) 文档。

在整个 SoC 测试平台上，通过初始的 HDL 评估，时钟会被保持较低水平。生产寄存器会保持它们的初始状态，直到复位信号到达它们为止。在多次复位过程中，运行时断言仍然会被启用，在这些复位过程中，它们的本地复位条件会生效。测试平台在启用断言的情况下开始运行，并在模块边界处进行复位。系统测试平台在启动时需要复位请求，并在冷复位后验证每个 NIC 响应检查器都观察到了复位，包括可选的第二个 NIC 和 RVFI 平台。在最初的 1 ps 稳定之后，当时钟值较低时，测试平台会清除每个 NIC 前端仅用于仿真的复位历史记录。因此，复位后的后置条件需要来自驱动复位的证据，而不是初始的调度边沿。

CI 使得 Cocotb 中的系统模型、物理地址处理以及标量 TestRIG 作业能够使用 `FROST_STARTUP_SWEEP=1` 向量。而 Cocotb 单元分片、物理地址 `Unit boundaries` 分片、向量性能项以及独立的标量 TestRIG WFI 步骤则会关闭此功能。默认的 TestRIG 构建版本提供了 WFI 分片的实现方式。在启用扫描功能后成功进行仿真之后，运行程序会重新使用系统模型来进行简短的启动检查。共享同一可执行文件、DDR 时序和启动基础的程序会共享其已完成的检查结果。默认情况下，规划器会将大约 180 秒的工作预算分配到不同的配置中。它使用了有效的构建设置，包括上限化的 Verilator 线程数，以及运行时 DDR 时序和启动基础参数。在检查运行之前，会修复种子数的问题。显式的启动覆盖值必须严格等于 `1`，才能将构建内容包含到分配中。缓存计划比较会使用每个作业自己的环境，并在评估该作业之前清除旧的临时计划。SRAM 和大型缓存模型会使用它们自己的种子成本估算。混合作业则从 cocotb 构建中获取种子数量。仅使用本地环境的作业在种子选择时会使用相同的几何估计值。据报告，每次本地启动，包括控制流程在内，每个模型、种子基础以及运行时 DDR 加参数设置，都会增加 0.25 秒的时间。在混合环境中，该估计值可能会超过种子分配的时间。该累计限制适用于两个后端。每个缓存层模型都会运行三个控制项：两个断言案例，这些断言在复位后必须失败，并附带原始的诊断信息，还有一个控制项，必须完成，同时故意延迟武器的激活。在分配种子之前，会先预留 Cocotb 控制项。在报告的估算中包含了原生控件。BRAM 级模型不会运行任何控件。运行程序会累计作业模型中各种操作的执行时间，包括与其他构建和仿真过程竞争所花费的时间。由于没有明确的种子数量限制，也没有超时复位选项，每个活跃工作线程的硬限制为 300 秒，最高可达 1200 秒。所有工作线程都共享这一限制。`tests/ci_parallel.py` 将活跃线程的数量输出到 `FROST_PARALLEL_WORKERS` 中。用于选择种子的 180 秒估计时间在每个工作线程数量下保持不变。每个进程最多只能运行 120 秒，或者直到任务剩余时间结束，以较短的时间为准。超时会导致检查失败，并标识出已到期的限制。

为了成功启动 cocotb，即使将包含断言的控制语句暂时搁置，新的模拟器报告必须显示 `startup_smoke` 作为唯一执行的案例。即使日志中包含通过标记，跳过或不相关的案例也无法满足检查条件。

每个种子都来自 `random.Random(f"{base}:startup:{index}")`，抽取的范围是从 1 到 2**31 - 1。基础值是 `FROST_RANDOM_START_SEED`，如果某个变量不存在，则基础值为 `frost-startup`。CI 会将任务的基础值保留在 `FROST_STARTUP_SEED_BASE` 中，这包括那些需要自身程序种子进行注册测试的场合。因此，CI 会将其种子集与其作业的种子进行轮换，而本地运行则会重复这些操作。日志会打印出基础值、索引值以及 Verilator 种子值，如果运行出现失败，系统会打印出该操作的精确命令。`FROST_STARTUP_SEEDS=201` 会在同一 CI 检查中选中整个扫描过程。从 1 到 201 的明确计数设定了一个 1800 秒的估算预算，其中包括各项控制因素。这些运行的串行累积限制默认为 1800 秒。`FROST_STARTUP_TIMEOUT_SEC` 则设定了串行限制。当设置了种子计数或超时时间时，运行器会将串行限制乘以 `1.00`、`1.35`、`1.75` 或 `2.10`，适用于 1 到 4 个 worker，并向上取整至整秒。对于拥有超过 4 个 worker 的作业，将使用 4 个 worker 的乘数。 `FROST_STARTUP_TIMEOUT_SEC=300` 为四个工作线程的任务提供了 630 秒的共享时间限制。如果选定的数据集无法容纳一个种子及其控制参数，或者无法完成所需的完整扫描过程，则任务会在开始采样之前失败。请限制所选的构建方式，或者直接运行一个编译好的模型来完成超出任务分配时间的完整扫描过程。

在设置 `FROST_RANDOM_START_SEED` 后，直接运行相同的检查：

```bash
./scripts/frost.py run python3 tests/random_start_sweep.py \
    --test hello_world --count 201
```

使用生成该模型的注册表条目和环境。`--seed N` 选择一个明确的 Verilator 种子。检查会写入具有一致指令元数据的自循环镜像。每个进程都会驱动空闲的外部输入，启动 CPU 和 NIC 的时钟，执行复位操作，安装循环入口，并在 SoC（`platform_top`）、`FROST_RVFI_DII`（`u_rvfi_dii` 带有空的注入流）和 `FROST_RVFI_MEMORY`（`instruction_memory` 带有取指元数据）模型中运行 300 个系统周期。普通的种子必须在该间隔内两次离开内核复位，并复位 PC 0 处的入口跳转。空的 DII 流必须通过 PC 0 和 2 处的压缩 NOP 来推进。种子是运行时参数。一次传递还需要断言武装、完成标记以及一份新的传递 Cocotb 报告。每颗种子的日志、XML 报告、可执行摘要、失败情况及耗时情况均记录于 `tests/startup_sweep/` 中（可通过 `--output` 进行覆盖）。`--baseline` 则用于从模型首次评估开始就进行带检查的模式下的模型评估。

在预选赛结束后，缓存层的 cocotb 断言故意违反了 NIC AXI 单次传输拍的响应检查，以及 NIC 复位身份断言，这些操作是在不同的进程中进行的，保持 `+verilator+noassert` 的状态，因此只有在复位后，断言才会生效，就像那些初始化的启动过程一样。每个断言都需要一个匹配的 `+frost_startup_assertion_control=bridge` 或 `+frost_startup_assertion_control=nic_reset` 参数，一个匹配的 `FROST_STARTUP_ASSERTION_CONTROL` 环境值，以及在断言激活和复位后，对仿真专用探测进行写入操作。普通的启动过程会省略这些断言。通过的过程、超时，或不同的诊断结果都会使该断言失败。 `--baseline` 会跳过它们。第三个过程使用桥接违规，并额外使用 `+frost_startup_withhold_assertions=1` 加参数和匹配的 `FROST_STARTUP_WITHHOLD_ASSERTIONS=1` 环境值。测试平台在复位后以及注入的违规之后，会暂停武装操作并读取被禁用的模拟器开关的状态。该过程必须以通过의 cocotb 报告结束，且不应出现断言诊断错误。两种方向都在模拟器中运行，Python 单元测试也使用模拟的结果来检查故障分类。

复位操作使 TX 和 RX MAC 时钟与两个时钟输入均正常时保持一致。对于每种缓存层原生配置，在初始稳定后，会清除 NIC DMA 前端的复位历史记录，并且需要在复位释放之前满足 `reset_seen_q` 条件。在复位后的 300 个周期中，任何一次陷入都会使检查失败，即使执行返回到 PC 零值也是如此。扫描会执行相同的两个探测，并使用第一个种子来保留桥接控制。在每次武装注入后，它会检查原始的 RTL 错误。在断言被禁用的情况下，必须完成所有 300 个周期的运行，并两次执行进入跳转。原生摘要和控制记录将保存到 `tests/startup_sweep/` 中。经过校准的向量运行则使用 `RANDOM_START=0`，并跳过启动扫描过程。

TestRIG 第 3 个分片需要提供断言失败情况的总结，以及种子基础和当前配置中被搁置的武装完成情况的总结。如果任何控制缺失，即使没有运行启动样本，最终的控制步骤也会失败。该总结会被打印出来，并包含在作业摘要中。此需求使用分片的编译模型，并且不需要任何构建或持续集成作业。

这是一个双态上电测试。它并不模拟亚稳态、复位恢复或移除时序、SRAM 的模拟行为，也不涉及电源域的排序。稀疏外部内存模型在缺少键位的情况下会返回其定义的默认值。

<a id="adding-a-target"></a>

#### 添加目标

在 `TEST_REGISTRY` 注册一个测试平台：

```python
"new_feature": CocotbRunConfig(
    python_test_module="cocotb_tests.path.test_new_feature",
    hdl_toplevel_module="new_feature",
    description="New feature unit tests",
),
```

为每个拼写分配一个 [注册表所有者](#cocotb-registry-ownership)，包括带有 `include_in_pytest=False` 的条目。对于命名的 CI 测试，将 `required_cases` 设置为过滤和参数扩展后的通过 XML 名称的完整列表。在作业预算中包括其冷启动费用。

使用 `./scripts/frost.py cocotb --list-tests` 进行测试发现，然后运行 `./scripts/frost.py cocotb new_feature`。如果有一个 `frost` 级别的测试平台读取或驱动内部 RTL 信号，则将其记录在 `hw/sim/frost_cocotb_visibility.vlt` 中，并运行 `pytest tests/test_frost_signal_visibility.py`。一个在每次注册时强制使用 `FROST_FULL_VISIBILITY=1` 的测试平台，不需要为其自身文件设置选择性规则，同样的检查仍然会验证其 RTL 路径和导入的辅助函数。对 RTL 进行的修改，使得一个包同时包含函数和常量，那么就需要为其中一个常量添加 `public_flat_rd` 规则。

<a id="network-block-tests"></a>

#### 网络模块测试

这些无需安装应用程序的目标会导致其端口出现生产问题。从仓库根目录运行 `./scripts/frost.py cocotb <target>`。数据生成器默认使用种子 20261219。使用 `--random-seed` 来重新执行不同的种子。若要在比较前翻转一个观测到的比特位，将 `FROST_BOUNDARY_NEGATIVE` 设置为控制名称。当您运行 `FROST_BOUNDARY_NEGATIVE=pcs_tx ./scripts/frost.py cocotb eth10g_pcs_tx` 时，TX 块比较必须失败。

| 目标 | 控制 | 检查项 |
| --- | --- | --- |
| `eth10g_pcs_rx` | `pcs_rx` | 候选者出现了 64 个头部错误，这是第 16 个无效的头部错误，且持续出现在多个锁定窗口中，涉及两个完整的 BER 窗口，还包括本地故障、错误、终止预测以及恢复操作。 |
| `eth10g_pcs_tx` | `pcs_tx` | 每个第 49 条表格格式、随机数据以及通过停顿产生的非法字符。串行扰码器在接收到每个合法字符时前进一次。 |
| `nic_desc_fetch` | `desc_fetch` | 在 36 位端口上的两种描述符布局，后期发布，两个实时缓存插槽，环形包装，读取错误重试，无效处理以及因读取操作未完成而重新启动 |
| `nic_pause_rx` | `pause_rx` | 提交时间目标、暂停间隔和事件时间、中断的传输以及停顿下的精确先入先出顺序 |
| `nic_pause_tx`, `nic_pause_tx_gmii` | `pause_tx` | 数据接收，以每量子 8 或 64 个标记的时间间隔接收，包括因刷新导致的停顿请求、站点变更以及一次零量子释放 |

接收过滤器从 MAC 获取目标决策信息。测试平台在提交时生成两个标签位，并且可以在交付前更改实时地址。短的无标签前缀会在 MAC 的正常长度保证之外进行转发。复位在传输拍之后但在最终传输拍之前中断了传输。线路观察器在 `nic_pause_rx_wire` 中拥有自己的帧结构和 CRC 校验。

运行 `./scripts/frost.py formal --target nic_tx_beat_merge` 用于字节流保存，运行 `./scripts/frost.py formal --target nic_reset_split_equiv` 用于两个复位控制器。每个命令都会执行感应和可达性操作。[形式验证指南](../formal/README.md#peripherals) 列出了它们的假设条件。

目标包括 `nic_engine`、`nic_tx_segment`、`nic_rx_fifo_limit`、`nic_top_rx_fifo`、`nic_pause_gmii`、`nic_pause_10g` 和 `nic_pause_rx_wire`，以及引擎和整个 NIC 测试平台。`nic_rx_engine` 通过环包裹方式检查写入顺序状态。它检查了缓冲通道中的字节通道，并保留了两种校验和布局中的描述符字段，包括在失败尝试时的状态地址和掩码，以及它们的重试情况。RX 和 TX 速率检查会验证六个 1514 字节的数据负载，以及在每个内存延迟下它们的完成情况，然后再计算每周期的字节数。在短缓冲情况下，页面结束前会多保留 1、7 或 31 个字节的数据。容量和长度以一个字节为界限，正好在那个位置或者再往前一个字节的位置。“零”并不是一个合适的描述词，因此应该不会产生任何数据请求。测试平台会停顿每个最终数据请求和状态信息，持续四个周期，并在成功收到状态回复之前，重新写入每个可重复使用的字段，该字段的标记为“DONE”。测试平台会比较页面边界两侧的记录、完整的环形结构、完成标志以及长度信息，还有 TX 流。其他已经寄存的测试包括分段头、FIFO 容量、暂停穿越、独立域重启、拥塞期间线路端的 PAUSE 验证，以及背压下的取消操作。 `nic_engine` 会检查 PARAM 的生命周期、IPv4 分段元数据以及 TX 完成计数器，同时对比描述符状态、中断处理以及输出流。它通过 TX_BASE 重新启动开放的 TX 链路，并确保在停顿的分割链路传输失败或 TX 域 READY 信号丢失后能够传输新的帧。同时，还会检查外部 MAC 载波。`nic_dma_front` 在 4,096 个周期的时间内双向检查标记过的请求。该端口每 3、5、7 或 11 个周期接受请求，或者按照 31 个周期的安排进行操作：先连续 8 次发送准备信号，间隔 3 个周期，然后间隔 10 个周期。敌对端口会优先支持对方，直到达到 64 个周期的截止时间，之后则接受任何提供的提议。这些测试从等待引擎获得优先权时开始测量服务情况。`nic_mac_cdc` 会停止正在处理的 MAC 时钟，复位子系统，并调整第一个返回的边相对于时钟状态。它检查新的应用程序、复位状态、READY 状态、空的 FIFO、事件总数以及每路的一个新的标记传输。它还会在时钟状态良好、FIFO 需求高以及接收到 0xffff 间隔时，将 RX 端口置位，无论是否启用内核时钟。它在每个命令时都会中断邮箱的恢复操作。 `nic_top_unrelated_clocks` 通过保持两个 MAC 时钟以及引脚仍然为高电平的方式，检查时钟和中断的变化。独立的 `integration` 和 `integration_sram_macros` 则会在长时间帧的静默停止期间，对经过协调和解码后的线路数据流中的远程故障进行检查。这两个 MAC 级 PAUSE 测试平台分别测量了在加载状态下，繁忙发射器之后的间隔、PAUSE 接收之后的最后启动时间，以及刷新 FCS 结束时的间隔。这些测试在三种速度下都使用了启用的 GMII 字节，并且在通道偏移的情况下使用了启用的 XGMII 字。接收测试包括传输后的完整间隔、空闲状态下的即时计数、帧期间零量子释放，以及缓冲数据包的启动截止时间。即使最后一个数据包是在帧间间隔期间填充了最后一个缓冲区，本地请求、刷新和释放操作仍然必须传递排队的数据。刷新测试会处理短间隔的间隙，并检查记录中的最小间隔，该间隔包括两个完整的缓冲区和一个大容量缓冲区。他们使用 `pause_ready.vlt` 来保持 MAC READY 状态为八个传输拍。这些测试平台还会检查传输拍期间的 TX 重传情况，以及实时站点的写入操作。在传输拍停顿或 RX 帧排队的情况下，这些测试平台会启用新的阈值。 `nic_top` 将计数器 18 与 promiscuous DMA 进行比较，并在 RX_FIFO_LIMIT 传输拍的过程中写入 PAUSE_HIGH_WATER 和 PAUSE_CTRL。`nic_top_rx_fifo` 还会通过 AXI-Lite 改变 MAC_LO，同时 PAUSE 传输拍处于停顿状态。这两种 MAC PAUSE 模式都需要 RX 锁和 TX 链路状态的支持。在接收到一个巨型帧的部分内容后，系统会检查时钟丢失情况下的发送准备状态，并在两个域都恢复后发送一个新的帧。`nic_mac_gmii` 会检查帧中间的信号丢失情况，包括有无后续帧的接收恢复情况。 `nic_top` 和 `nic_top_unrelated_clocks` 检查已归零的 10G 诊断插槽以及缺乏描述符的 MAC 溢出情况。无关的时钟测试平台还会在复位时检查 LINK 及其中断，同时时钟处于停止状态，且只有时钟正常时才显示低电平。`nic_top_gmii_diag` 则检查相同寄存器偏移处的 GMII 和 PHY 事件计数。 `nic_cmo_loopback`、`nic_sg_loopback` 和 `nic_rate` 是同时存在于两个内存层中的寄存真实程序。有关目标列表，请参阅 [网卡验证表](../hw/rtl/peripherals/nic/README.md#verification)。`nic_bench` 也同时存在于两个内存层，与 `NIC_BENCH_QUICK` 一起使用：八项元素的环结构、重复的生产者环绕机制、短帧和巨型帧，以及原始的 MAC 环回机制。这种模式负责检查描述符的补充和错误报告，其打印出的速率并非性能测量指标。CI 在 NIC 压力测试场景中选择该模式。 `test_frost_net10g_driver.py` 负责检查打包方式和描述符 ABI，并针对 C 语言接口编译选定的驱动辅助程序，以实现 DMA 操作的清理、重新配置、GSO 回退、RX 数据片段大小、复制断点边界以及同步排序等功能。其寄存器模型在这两个端口上都会重现 READY 丢失的情况，同时描述符布局也会出现类似问题，包括稳定的载波状态、链路变化、延迟的 RX 配置确认、载波下降时的静默恢复，以及在重试过程中出现的关闭情况。内核执行和页面池引用计数需要单独进行测试。

### 合规与折磨型运行器

该架构、riscv-tests 的指令集架构和基准测试，以及 riscv-torture 程序都不使用 NIC。这些测试平台默认使用 `FROST_NIC_MAC_CLOCKS=0`，并使用应用程序测试平台的寄存器窗口保护机制。如果模拟器出现故障，即使签名匹配，测试也会失败。`FROST_NIC_MAC_CLOCKS=1` 则使用 MAC 时钟来运行相同的程序。

对于每个 riscv-tests 或 riscv-torture 测试案例，测试平台需要生成一个零模拟器退出结果、一份显示 `test_real_program` 已运行并通过的新的 XML 报告，以及一份所选应用程序的 UART 捕获记录。测试平台在检查完成后将捕获记录写入一个私有的 JSON 文件中。模拟器的日志仅用于诊断目的。客端必须以一行 `<<PASS>>` 结尾。捕获过程中任何地方的 `<<FAIL>>` 都会导致该情况失败。

以下的 ISA 运行程序共享应用程序和模拟器构建目录。每次只运行一个程序，使用默认的 `--parallel 1` 参数，并且在每次运行之前清理 `tests/` 目录：

```bash
./scripts/frost.py run make -C tests clean
./scripts/frost.py run python3 tests/test_arch_compliance.py --all
```

以下示例未包含清理步骤。每个运行器的 pytest 入口点标记为 `slow`:

```bash
./scripts/frost.py run bash -c 'cd tests && make clean && exec pytest test_riscv_tests.py -v -m slow'
```

### `test_arch_compliance.py`

运行选定的 riscv-arch-test 程序以及两个本地辅助程序。大多数签名在 `sw/apps/arch_test/references/` 下使用已提交的 Spike 引用，这与套件的目录布局相呼应。八项 DDR 不对齐测试与 Sail 进行比较。Sv39 和 FLI.H 测试在 `sw/apps/arch_test/target_reference.py` 下使用独立的 X3 预期。在测试结束时，`RVMODEL_HALT`（`sw/apps/arch_test/model_test.h`）通过 UART 输出 `<<PASS>>`，然后测试平台从低 BRAM 的数据副本中读取签名。`bram` 和 `icache` 层则继续保留该签名。 `ddr` 层将其存储在 DDR 中，位于写回的 L1D 和 L2 之后，因此 `RVMODEL_HALT` 首先将其复制到低 BRAM 的顶部，并进行普通的加载和存储操作。在标记之前设置一道屏障，直到所有存储操作都完成后再进行下一步操作。每个测试都会运行一次，应用程序作业包括复位和重新运行 BRAM 层。两个启动 stub 都会初始化 `a4`，而固定的套件中的 `RVTEST_INIT_GPRS` 则省略了这部分内容，但其提示签名被记录下来。这样，初始状态就能与 Spike 匹配，而无需在复位时假设 GPRs 已经清除。这些扩展包括：I、M、A、F、D、C、B（包括 Zbc）、K（Zbkb 和 Zbkx）、Zicond、Zifencei、privilege、D_Zcd、hints、CMO（`cbo.zero`）、F_Zfa、D_Zfa、Zfh 以及 Zimop，Zcf 仅存在于 RV32 架构中。大多数测试来自套件的 `rv64i_m` 目录，F 和 D 还会运行与 RV64 兼容的测试，这些测试直接保存在 `rv32i_m/F/src` 和 `rv32i_m/D/src` 目录下。 Zfh 从两个目录中运行 82 个与 RV64 兼容的文件：所有的移动、加载、存储、符号注入、FCLASS 操作，以及将文件转换为半精度或不同格式的操作，还包括其他操作中的特殊值和舍入操作。每个测试都在 XLEN=64 和 FLEN=64 的条件下进行。下面描述了另外三个 DDR 选择器。

`tests/architecture_manifest.json` 列出了相对于已固定的 `riscv-test-suite` 和 `isa` 目录的源文件。`local/` 路径是相对于 `sw/apps/arch_test` 的。该清单涵盖了 ACT 的 RV64 树、所有在 `rv32i_m` 下的 RV64 声明程序、两个本地辅助程序，以及所有 riscv-tests 的 RV64 指令集源文件。该工具在两份验证框架中记录了 2,817 条 ACT 路径，在三份 ISA 路径中记录了 197 条 ISA 路径，并且每条排除路径都附有明确的理由。这些验证框架的名称结合了内存层、M-mode 验证框架或 p/v ISA 环境。用 `python3 tests/suite_guard.py --inventory expected.jsonl` 来表示已审核的选项和排除理由。经过审核的 BRAM 溢出处理必须传递给链接器，并报告具体的跳过操作。CI 作业会使用 `--outcomes architecture.jsonl` 来比较实际执行的文件与其分配的配置文件和分片。在将结果文件下载到不同的子目录后，覆盖率报告作业会使用 `python3 tests/suite_guard.py --reconcile architecture-outcomes` 来检查完整的联合结果。未命中、多余的、重复的记录、错误的层级或引用、意外的跳过以及缺失的实体证据都会导致检查失败。这些 ACT 选择中的每一份签名都必须与其链接镜像中的初始数据不同。

使用以下命令运行图片中的三个 DDR 选择项。每个 cocotb 快捷方式在启动 runner 之前都会清理模拟器的构建文件。

```bash
./scripts/frost.py cocotb arch_compliance --extensions b15 vm_sv39 --mem-config ddr --outcomes scalar.jsonl
./scripts/frost.py cocotb arch_compliance --extensions Zfa_H --mem-config ddr --outcomes half.jsonl
./scripts/frost.py run python3 sw/apps/arch_test/generate_references.py --extensions b15 --parallel 1
./scripts/frost.py run pytest tests/test_suite_guard.py tests/test_arch_compliance.py tests/test_riscv_tests.py -m "not slow"
```

* `b15` 在嵌套目录中发现了 200 个单精度程序和 532 个双精度程序。DDR 示例每次操作都运行一个完整的文件，包括零、次正常和大型操作数。所有固定的文件都使用了动态 RNE。本地配套程序为所有五种舍入模式下的精度情况，增加了带符号的零、无穷大、NaN、中间值、下溢和上溢等情况的处理。Spike 负责提供结果，而 FCSR 则负责处理相关字位。参考路径则保留在子目录中。
* `vm_sv39` 运行了 36 个程序中的 16 个。`sw/apps/arch_test/sv39` 中的目标头将代码映射到其链接地址，并使用固定的 PTE 标志、级别、加载、存储、跳转以及 CSR 序列。M 记录了每一个陷入事件，包括返回的 ECALL 调用。该检查器会验证规范地址、无效且非叶级页表项、保留的 RWX、MPRV 和 MXR 的陷入值、返回地址以及签名数据，同时还会检查 S 模式和 TVM 的 SUM 以及 satp 访问。该检查器使用 X3 的九位 ASID 位。即使那些没有 `inst_` 标签的文件，在分片时至少也需要一个单位。
* `Zfa_H` 在 VLEN 为 256 时启用 V。它会检查所有 32 个被 NaN 包裹的 FLI.H 常量、标志、FS 更新、VS 关闭、使用预留的舍入模式进行执行，以及 FS 关闭和预留编码导致的非法陷入情况。

```bash
./scripts/frost.py run python3 tests/test_arch_compliance.py --extensions I M A
./scripts/frost.py run python3 tests/test_arch_compliance.py --test rv64i_m/I/src/addw-01.S
./scripts/frost.py run python3 tests/test_arch_compliance.py --test rv32i_m/F/src/fadd_b1-01.S
./scripts/frost.py run python3 tests/test_arch_compliance.py --extensions I --mem-config icache
./scripts/frost.py run python3 tests/test_arch_compliance.py --extensions F D --mem-config bram --shard 1/3
```

| 内存层级 | 代码 | 数据和签名 |
|-------------|------|--------------------|
| `ddr`（默认） | DDR | DDR |
| `bram` | BRAM | BRAM |
| `icache`（诊断） | DDR | BRAM |

pytest 的入口点从 `FROST_ARCH_MEM_CONFIG` 中读取层级信息。除非通过了 `--no-sim-filter`，否则扩展运行会跳过包含超过 5,000 个案例的测试（`SIM_MAX_TEST_CASES`）。`--test` 会运行任何一个测试。如果在 `bram` 或 `icache` 级别的测试中，因 BRAM 内存不足（95 KiB 的代码、1 KiB 用于调试，以及 160 KiB 的数据和堆栈）而报告“SKIP”，则在单独的运行中选择 `--mem-config ddr`。在 `--shard K/N` 运行中，将执行每个选定扩展的 K 部分，并通过案例数量来平衡各个部分。一个未经审核的入选测试会失败。请在 frost 镜像中运行 `sw/apps/arch_test/generate_references.py` 以生成 Spike 参考。Sv39 和 FLI.H 的 X3 参考模型使用链接的指令地址，并分别指定了独立的结果和陷入流。

在 `ddr` 层级中，陷入的访问引擎会执行未对齐的加载和存储操作，而固定的 Spike 无法模拟这些操作，同时低 BRAM 级别仍然会导致陷入这种状态。因此，加载和存储地址错位的陷入现象所涉及的八个特权测试（`misalign-lh` 至 `misalign-sd`、`DDR_MISALIGNED_TESTS`），需要使用该层中的第二个引用，位于 `sw/apps/arch_test/references_ddr/` 之下，该引用是根据镜像的 Sail 模型生成的：即 TestRIG 配置（`verif/testrig/sail_frost.json`），其中在 DDR 区域支持错位加载和存储操作（`generate_references.py --ddr-misaligned`，`--all` 同时支持这两组操作）。 `bram` 和 `icache` 层的数据存储在较低的 BRAM 中，将它们与记录陷入情况的 Spike 参考数据进行对比。

在 `rv32i_m/Zvk` 版本的向量加密测试中，也声明了 RV64 架构的支持。该存储库在 VLEN 为 128 的情况下，包含了 32 个 Spike 签名。这五条指导方针是由“ ShangMi”自行制定的，因此不会被纳入选择或参考过程中。这 27 个选定的测试涵盖了位操作、无进位乘法、AES、SHA-2 以及 GHASH 等功能。使用 `--test rv32i_m/Zvk/src/<name>.S --mem-config ddr` 对基于 `FROST_VERILATOR_EXTRA_ARGS='-GVECTOR=1 -GVLEN=128'` 构建的内核进行操作。默认的标量矩阵排除了该目录。五项上游测试没有特定的特征：`vandn.vx`、`vrol.vx` 和 `vror.vx` 会覆盖它们的数据指针，而 `vsha2ch-e32` 和 `vsha2cl-e32` 则使用预留的重叠寄存器。该测试套件会跳过那些 AVL 时间超过 VLEN 的情况。这个保护机制会在 VLEN 为 128 时，跳过三个 e64 SHA 文件中的全部 17 种情况。每个模块还有一个在 VLEN 256 时可达的目标重叠区域。对于 SHA-512，使用单独的 [向量剖面检查](#vector-profile-checks)。

在常规手动 CI 中启用 `arch_zvk`，以在 VLEN 为 128、256 和 512 的情况下运行被计数的 DDR 分片。这些分片会应用局部操作数修正，使用宽度匹配的 Spike 引用，并检查指令退休情况。VLEN 为 128 的 SHA-512 填充控制要求没有指令退休，并且签名保持不变。

常规 CI 将 717 个文件分配给 BRAM，将 422 个文件分配给 DDR，其中包括 b15、Sv39 和 FLI.H 中的 26 个案例。普通的存储无法访问独立的指令 BRAM，因此 CI 在 DDR 中运行 Zifencei。运行程序在 BRAM 中报告 Zifencei 为 SKIP，因此 `--all --mem-config bram` 通过。三个 BRAM 任务通过 `--shard K/3` 共享 F 和 D 资源。它们尝试处理案例限制内的所有 322 个文件。其中，308 个文件满足要求，而 `FD_BRAM_OVERFLOW` 中的 14 个文件可能会因为链接器溢出而跳过。其他 F/D BRAM 溢出情况则会导致 CI 失败。I B C BRAM 组负责收集行覆盖率和分支覆盖率以及覆盖点信息。 `icache` 层级在本地运行。

在常规的手动 CI 运行过程中启用 `arch_ddr`，以检查超过案例限制（`FD_LONG`）的十二个文件以及 DDR 中的所有十四个 BRAM 溢出情况。总体而言，BRAM 和可选的 DDR 分片涵盖了所有支持的 334 个 F/D 文件。现有的三个 DDR 任务各自会增加一个 `FD_DDR_SHARDS` 选项。因此，总共有 448 个 DDR 文件需要处理，其中包括 26 个 DDR 样本。这些碎片每个都有四长条状的结构，其平衡是通过精确的计时过程来实现的。所有被命名的文件都必须通过对其完整 Spike 签名的验证。A SKIP 操作失败了，无法完成分片处理。在本地运行相同的选择

```bash
set -e
for shard in 1/3 2/3 3/3; do
    ./scripts/frost.py run make -C tests clean
    ./scripts/frost.py run python3 tests/test_arch_compliance.py --mem-config ddr --fd-ddr-shard "$shard"
done
```

常规 CI 允许每次仿真使用 1,200 秒。可选的步骤使用 `FROST_ARCH_SIM_TIMEOUT_SEC=3600`，这是一个包含 10,000,000 个周期的看门狗机制，并且在一个 315 分钟的任务中，步骤限制为 195 分钟。同时启用 `arch_ddr` 和 `arch_zvk` 则可以让每个 DDR 任务拥有 360 分钟的时间限制。该依赖作业会针对固定的套件检查扩展名、分片以及源分配信息。Fast Python 则会检查手动选择的路径，并排除缺失或重复的路径、被跳过或标签错误的结果，以及 `test_ci_result_guards.py` 中的无效签名。如果请求支持的扩展没有通过任何测试，那么该扩展组就会失败。

在许多固定的 F 和 D 源代码中，大多数 `NAN_BOXED` 数据常量都包含预期的十六进制值以及其自身的十进制数字，但第一个数字会被省略：`0x7f7fffff` 以 `0x7f7fffff139095039` 的形式出现。汇编器会在出现这种情况时发出警告，并截断每个数字，因此这些情况下加载的操作数会不同于注释中指定的操作数。 `sw/apps/arch_test/repair_constants.py` 会恢复预期的值。FROST 版本和 `generate_references.py` 都会编译修复后的副本，因此提交的引用也来自该副本。

### `test_riscv_tests.py`

执行自检测试，包括 riscv 测试、ISA 套件测试以及基准测试等。测试结果显示，通过 UART 传输的测试结果应为 `<<PASS>>` 或 `<<FAIL>>`。`--list` 选项会同时运行所有的测试套件和基准测试，`--all` 选项则只会运行某一特定的 ISA 测试套件，`--all-benchmarks` 选项则只会进行某一特定的基准测试。`--list` 和 `--all` 会根据所选的层级和环境进行调整。

DDR p 还会在共享的 CI 列表中之外选择 `rv64ssvnapot/napot`。使用 `--test rv64ssvnapot/napot --mem-config ddr --env p` 或 `--suites rv64ssvnapot --mem-config ddr --env p`。[适配器](../sw/apps/riscv_tests/napot_ddr.S) 包含固定的源地址，拒绝其可选的存储故障退出方式，要求在偏移 `0x1010` 处为 42，在 `0x8010` 处为零，然后尝试使用预留的 N 编码方式。只有最后一个存储单元可能会发生故障。会检查其原因、PC、VA 以及未改变的数据。适配器还需要新的 passing cocotb XML 文件，以及已完成的 guest 的 UART 结果。当它与 CI 套件一起运行时，`--outcomes` 会记录共享的 CI 选择，而适配器会单独报告其签名。

ISA 运行程序在最后一次调用时捕获 TESTNUM，并检查 guest UART 终端行上的数字。每个浮点测试都必须达到预期的最终状态。分页环境会拒绝非法的 FSSR 调用，而不是将缺失的 FP 视为成功。在 M 模式 `scall` 测试中，`do_scall` 处的 ECALL 会触发上游原因检查，并在单独的结果 ECALL 之前进行 EPC 检查。`rv64uzfh` 套件涵盖了 Zfh。可以物理运行该套件，或者在 Sv39 寻呼机下运行。

```bash
./scripts/frost.py cocotb riscv_tests --suites rv64uzfh --mem-config ddr --env p
./scripts/frost.py cocotb riscv_tests --suites rv64uzfh --mem-config ddr --env v
```

每次仿真都有一个包含模型构建的时钟限制：ISA 测试为两小时，基准测试为一小时，而 `mm` 测试为 220 分钟。 CI 仿真任务允许 70 分钟完成小型基准测试，以及 240 分钟完成 `mm` 任务，是测量到的最慢任务时间的 1.8 倍。因此，在设置时间内，任务的完成时间始终高于其仿真的完成时间。

物理测试环境在加载地址和运行地址不同时，会复制初始化数据。DDR 镜像会将数据放置在运行地址处，并跳过该复制过程，BRAM 镜像则保留 ROM 到 RAM 的复制数据。

```bash
./scripts/frost.py run python3 tests/test_riscv_tests.py --suites rv64ui rv64um
./scripts/frost.py run python3 tests/test_riscv_tests.py --test rv64ui/add
./scripts/frost.py run python3 tests/test_riscv_tests.py --all --mem-config ddr
./scripts/frost.py run python3 tests/test_riscv_tests.py --suites rv64ui --mem-config ddr --env v
```

`--mem-config bram` 是默认设置。`--env p` 运行物理变体，没有内核，每个测试都按照其 RVTEST 宏所选择的模式进行（对于 `rv64u*` 则是用户模式）。`--env v` 在 `sw/apps/riscv_tests/env_v/` 中，通过按需分页的 Sv39 监督器来运行用户级程序。虚拟环境需要内存资源，它会从缺页异常中设置页表 A 和 D 位（Svade）。

`ISA_SKIP_TESTS` 排除需要调试触发器的 `breakpoint` 和需要 PMP 的 `pmpaddr`。在 BRAM 配置中，`ISA_SKIP_TESTS_BRAM` 还会排除 `fence_i`、`icache-alias` 和 `dirty`，因为它们的指令存储或页表需要 DDR。它也会排除 `ma_data`，因为低地址 BRAM 会引发地址非对齐异常。在 DDR 中，`ma_data` 可以在两种环境中运行。而在 `--env v` 环境下，它的访问会跨越需要分页的 Sv39 页面。

该 DDR 物理套件包含 `rv64si/dirty`。图片链接位于固定测试的 `0x80000000` 的 `DRAM_BASE` 位置。该验证框架需要存储具有 SUM 清除、D 清除，以及畸形超页的情况下的故障。固定的处理程序在软件中设置 D，执行 `SFENCE.VMA`，然后在测试损坏的超级页面之前重新尝试第二次存储操作。要单独运行它，请使用 `--test rv64si/dirty --mem-config ddr --env p`。

`vec_order_test_v128`、`vec_order_test_v256` 和 `vec_order_test_v512` 程序在取指、页表遍历以及 SoC DMA START 寄存器操作之前，会检查向量存储。它们的观察者通过线路回复、VRF 写入以及所有者释放来跟踪已退休的向量内存。它每周期都会检查指令退休、停顿、同步和指令退休，并统计共享线路和独立线路上重叠的向量/DMA 请求，以及平衡完成情况。它能够区分向量加载/存储与 DMA 读取/写入之间的每一对请求。 DMA 写入操作中的向量加载必须返回完整的旧或新扇区镜像，在这种情况下，观察者需要同时访问共享扇区。反向传输会清空 DMA 源扇区，启动 DMA，然后发射向量存储，中间没有使用栅栏，并检查是否已完成对旧或新的 DMA 扇区的处理。 START 操作在存储操作之前进行，因为标量 NC/IO 访问需要等待较早的向量内存所有者，如果将 START 操作放在存储操作之后，则会导致竞争行为序列化。观察者需要针对两种竞争方向都具备共享扇区的重叠性。它会根据客户端间隔和归属节点的访问顺序来检查每个扇区。单独的比赛要求向量和 DMA 写入器在具有不同模式的共享扇区上重叠。当两个写入器都完成操作后，向量回读会检查每个扇区的最后一个写入器的字节。在 Vector 程序中，使用 VLEN 256 内存和排序程序，这些程序在 Vector 程序和内存以及 strides CI 分片中运行。 `FROST_VEC_ORDER_CHECK_WAITS=0` 仅禁用观察者的等待断言以进行负面测试，程序仍然会检查所有三个架构结果。

`vec_vmu_v*` 线程负责计时来自空闲单元的第一个请求。在接收到请求后，需要等待两个周期，才能继续处理下一个请求。这些请求指的是那些加载大小为 16 或 32 字节的连续数据，且数据掩码不为空，这些数据从元素零开始，位于 16 字节的边界处，并且始终位于一个扇区内。在定向情况下，短尾处理、重启、扇区交叉或页面交叉仍然需要四个周期。字节模型还会检查回复。

`vec_vmu_v*` 和 `vec_head_mmu_v*` 单元检查扇区字节掩码、响应排序、背压、停顿的 VRF 读取授权、可选的掩码读取抑制、已退休和部分范围时的致命错误、两页转换、跨扇区、缓存行、缓存字段错误及部分错误描述符 包括一个启用的后缀，其第一个元素位于发生故障的页面上。对于连续访问、索引访问和分段访问，他们会检查描述符顺序（每个被检查的扇区、单个缓存元素或分段字段各一个）、索引读取、包含故障元素 `vstart` 和故障部件地址的精确故障信息、指针掩码以及 VS 脏态报告。 `FROST_VEC_STRIDE_SPAN=1` 将部分连续运行操作转换为跨运行操作，具体说明如下。

`test_unit_stride_pm_span_and_straddle`、`test_ff_trim_with_pointer_masking`、`test_uncached_fallback_with_pointer_masking` 和 `test_pm_tagged_irq_resume` 在 `pm_mode` 2（PMLEN 7，标签 `0x5A`）和 3（PMLEN 16，标签 `0xBEEF`）的情况下，重复了单位步长、仅处理故障、无缓存以及中断恢复形式，且采用带有标签的基址。Sv39 的低页和上半页将位 `63 - PMLEN` 进行符号扩展，而 Bare 则将其进行零扩展。这些测试包括检查页码、描述信息以及 VMT 范围信息，还有第一页的 `xtval` 字段，属于第二页内容，且不属于标准规范范围内的错误，具体包括 PMLEN 的 7 位中的第 56 到 48 位。他们还会检查加载的传输拍的修剪点以及 `vstart`，检查仅传输拍加载时的故障情况，以及被屏蔽和转换的未缓存传输拍地址及其中间的故障，还有从相同的标记基础地址和 `vstart` 中断恢复的情况。

`test_fault_only_first_runs` 检查了八个字段的 e16,mf4 段，如果第七个字段出现缺页异常或缓存读取错误，则会导致陷入。第一个活跃的段在索引零处陷入，并且会在稍后的索引处修剪 `vl`，即使所有之前的段都被屏蔽或位于 `vstart` 之前。空的掩码则跳过该段。对于同步陷入情况，缓存的线性访问、索引访问、分段访问以及仅故障的情况能够区分缺页异常（原因 13 和 15）与延迟数据访问故障（原因 5 和 7），并同时检查故障地址和重启索引。

`test_line_stride_read_routing` 检查来自连续四行每行 64 字节的加载内容。只有缓存中的 DDR 才能产生能够训练 L2 的 VMU 描述符。BRAM、设备和 Svpbmt NC/IO 读取的是精确宽度的未缓存传输拍。 `test_uncached_all_forms_and_widths` 和 `test_uncached_faults_svpbmt_and_irq` 涵盖了跨宽度的单位步长、整寄存器、掩码、步长传输、索引以及混合的缓存/未缓存段传输拍。它们在每个传输拍之前都需要周期中的 `i_unc_port_ready`，并检查对齐情况、PMA、Svpbmt NC/IO 以及总线错误故障，这些故障的校验值分别为 `xtval` 和 `vstart`。此外，还需要进行仅故障时的修剪操作，以及待处理的头故障标志（`o_vmem_head_fault`）和运行中中断的边界（`vstart == last_beat_elem + 1`）。 `test_segment_device_replay` 用于检查是否存在地址转换错误、权限问题或后续字段的对齐问题，这些问题可能导致该段的所有传输操作都无法进行。它还模拟了一个设备在接受第一个字段信息后，第二个字段出现故障时的情况。在报告的 `vstart` 时刻重新启动存储，会重复一次 FIFO 写入操作，而在仅发生故障的第一次修剪之后，会继续进行 FIFO 读取操作。当设置 `vill` 时，测试平台会检查最后一个整寄存器元素，并验证在有效长度或超出有效长度的情况下，没有发生任何跳转或传输操作。 `test_mask_and_whole_store_restart` 在未映射的前缀之后重新启动 `vsm.v` 和 `vs2r.v`。它检查剩余的两个字节、存储错误时的字节索引和地址，以及在有效长度处的空重启。`test_checked_stride_to_svpbmt_io` 则从一个页面的最后一个缓存扇区执行一个掩码式的八步加载操作，将数据加载到 Svpbmt IO 页面中。它通过一次传输拍来停顿未缓存的指令退休过程，并检查两个活跃的 IO 字的地址、宽度、寄存器字节以及顺序。每个未缓存的传输拍的 NC/IO 位（`o_unc_req_pbmt`）必须与其所在页面的叶子节点相匹配。 `test_segment_beats_follow_their_page_type` 会在那些存储字段位于不同 PBMT 类型的低 BRAM 页面之间的加载和存储操作中进行检查。 `test_walk_fault_cause_and_latency` 检查页面/访问错误的优先级、加载/存储的原因、`xtval`、`vstart`，以及在任一页面上经寄存的操作员响应之后的单个决策边缘，包括跨元素和部分执行。它涵盖了被行走器拒绝的叶子、权限、PPN 范围以及非 PMA 的 PBMT 故障，同时还涵盖了成功的 U/S、SUM、MXR 和 D 控制。`test_run_interrupt_boundaries` 在仅故障加载的前两个元素完成后，从 `HM_RUN_TRIM` 接收一个中断。在加载过程中发生中断，系统会留下 `vl=4` 并报告 `vstart=2`，且未出现同步故障。在元素 2 处重新启动后，系统会留下 `vl=2`。测试平台 `vec_vmu_v*` 会保持最初的响应状态，直到九个后续扇区在两个上下文中完成加载。它检查 ID 的重复使用以及每个寄存器字节的状态，当剩余的槽位进行写回操作时。它还通过两种上下文对共享寄存器和扇区进行随机的加载和存储操作，每次执行一个命令，并随机延迟后响应请求，且这些响应是按随机顺序进行的。每个被接受的存储区域必须与其命令的下一个地址、方向、字节使能以及使能的存储数据相匹配。最后的比较涵盖了所有寄存器以及完整的稀疏内存映射，包括部分存储区域和页面边界处的保护区域。串行命令必须单独运行。该测试平台需要同时执行两个命令：一个存储操作，该操作在等待确认时释放其源寄存器，另一个命令则会在已存储的存储操作之后执行。那些存储缓存行与加载操作顺序一致的缓存行，其寄存器被分在两个加载扇区中。在这种情况下，存储缓存行的操作必须在另一个寄存器的加载操作尚未完成之前进行，同时仍需保持与加载操作的顺序一致。从 `v0` 开始，当页面偏移量不是 32 的倍数时，其第一个扇区窗口会位于 `v0` 的第一个字节之下。因此，窗口测试会比较负的基数，它们必须能够向前推进并匹配。该有向 VMU 程序模拟了被裁剪的前缀或被禁用的后缀，并在第一个元素处恢复。在 EEW 8 中，跨度可以跨越元素之间的边界。在 EEW 16、32 和 64 中，分别进行了内部字节的拆分。这两个加载操作使用不同的目标地址，但相同的活动字节。在采样每个较早的读取操作后，存储设备会更改那些字节，从而将较早的回复延迟至少 80 个周期。需要存储这些数据到存储设备中，并且后续的重新加载操作必须等待冲突的流量。VMU 在这里接收经过地址转换的描述符。故障检测本身则在前端处理单元中进行。该测试平台还取消了冲刷、行走和保持阶段中对头部/配置/权限/中断/冲刷变化的未发布准备工作。它会在取消操作时延迟过时回复的发送，在地址转换之前检查存储中的数据，并保留准备好的错误信息和未缓存/部分回退方案，直到较早的后端资源耗尽为止。与此同时，一个无错误的缓存版本则被保留在旁边。重复的普通跨度操作会进行保留解码、配置更改和取消操作。更改基址和向量寄存器可以确保热路径能够读取新的操作数，并注册新的地址。在指令退休和指令录取的信用准备就绪后，一个单页的 Bare span 需要三个周期来寄存其地址，并且需要八个周期来完成退休操作。另一个重复的 Span 则需要两个和七个周期来完成操作，这些周期都是从其第一个操作数等待时间开始计算的。该测试在背压和部分冲刷条件下，对连续标量结果的传递进行了检查。组合单元测试则检查了在加载操作仍在进行时，存储结果是否会被清除，并在第一个空闲周期开始执行加载操作。 VMU 和内存顺序程序 benches 都能预测指令流中每个命令的存储段设置和活跃字节数。它们会检查停顿的提议、ID 所有权、已发布的存储冲突，以及写回操作完成后正确的 VMT 生成的完成情况。 `vec_unit_memorder_v*` 测试平台运行已退休的程序，这些程序涉及向量加载、存储和算术运算，操作在共享寄存器上进行。请求和响应会在随机延迟后以随机顺序返回。同时，会将每个存储的字节与一个顺序引用进行比较。他们根据双边握手历史、停顿原因之间的优先级以及打包点子集，来检查 PMU 的加载和存储脉冲。在 LMUL 8 中，具有立即响应的加载操作针对的是打包加法运算中的最后两个源寄存器，这些寄存器包含进位和符号扩展信息。每次加载之后的存储必须保留从较早的操作数计算出的算术结果。普通驱动器和 tile 驱动器还会将单个 `vmv.v.x` 提交到一个空闲单元中。预边缘空闲指示不包括该边缘上的提交操作。两个驱动程序都等待向量内存的清空，并通过 `vmv.x.s` 检查该值。在这两个驱动程序中，程序最后边缘上的表释放操作必须保持可用，以便下一个程序能够使用。测试在向量内存的表项清空后，检查所有四个表项的值。这些测试平台需要独立的乘法加法电路来在加载过程中发射数据，同时需要让加载操作开始进行，而较早的算术运算则在其他寄存器中进行。同时，内存单元中还需要有两个独立的加载操作。此外，一旦存储操作捕获了源寄存器，就需要进行算术运算来覆盖存储器的源寄存器，并将一个循环加载到前一个存储位置旁边开始，同时加载刚刚存储的扇区的内容，以及同一程序中每个扇区的两个存储内容。一个独立的结果范围会保留已加载的版本。混合流包括步长加载和仅故障加载。标量操作数端口会在下一个周期返回所需的寄存器，而定向线客户端测试则会触发最早的响应边缘。整数流通过独立的乘加运算和减运算、重复的累加器读取、单次传输拍、掩码和种子依赖关系，以及在已退休状态下进行的冲刷操作，来持续处理发射。 Crypto 程序会比较两个操作数集的发射和写回周期，同时测试独立和依赖的流、三个向量源端口、较早的目标中的标量密钥、内存和整数依赖关系，以及在写回过程中进行冲刷。一种无进位乘法流检查机制，确保长度为零或处于 `vstart == vl` 状态的空分支不会产生依赖关系，而真正的生产者则强制实现十周期间隔。较早的加载操作传递给乘法操作时，其基础值会在较晚的分支重定向过程中保持不变，但在配置发生变化时，该基础值会被再次读取。

一个延迟响应的测试会填充两个内存上下文，并发射第三个加载项。当一个加载项仍在等待时，另一个不兼容的寄存器加法会立即发射。存储会检查来自第二个加法的结果以及从第二个加法中读取的加载项的总和。 `vredsum`、`vwredsum`、`vfredosum` 和 `viota.m` 也以随机流的方式运行。有指向性的对子在完全冲刷之前退休。较晚的加载操作会针对种子寄存器、掩码寄存器或最后一个源寄存器，或者存储操作会捕获结果。该测试平台需要在一个冲刷过程中对内存进行封锁，并会检查每个写入的元素、保存的寄存器以及内存。在一个 FP 除法案例中，存储在两个内存上下文之间，冲刷操作会检查所有待处理的 CSR，并通过标志脉冲进行验证，同时还会验证已存储的数据的捕获字节以及后续的 FP 结果。一个延迟响应的案例会同时填充两个执行上下文和已退休的描述符条目，清除较晚的加载操作，并确保队列中的存储操作保持所有权，同时加载的源字节在完成操作后仍然保留。一个致命的故障导致等待加载的进程无法响应，而另一个加载进程被接受，并且检查该进程以失败扇区的地址停止，同时不再尝试请求被丢弃的加载进程的扇区。仅处理已检查的错误，并且按照“两步加载”的方式处理队列中的任务，这些任务会执行算术运算和存储操作，内存顺序测试会检查四个偏移位置处的确切扇区请求数量。取消操作涉及描述符的传递、队列中的请求、待处理的响应以及第一次写入操作。在取消后已退休的 span 会等待被检查的响应完成，包括对该被丢弃的响应的错误处理，然后发布所有预期的字节以及一次 VMT 发布。在另一个案例中，一个被取消的加载操作重新使用了该加载的 ROB 标签和 VMT 索引，而旧的响应仍在处理中。测试平台返回旧的错误，然后检查新的数据，在指令退休时完成一次加载和一次 VMT 释放。 VMU 和各个主管岗位负责处理各个 VLEN 区间的扇区映射、掩码设置、重启操作、特殊类型的聚集方式、权限边界问题，以及未缓存数据的回退机制等问题。

构建选项 `FROST_VEC_STRIDE_SPAN` 将未屏蔽的 stride-8 字加载操作在单个页面中执行，其结果为 [一段距离](../hw/rtl/cpu_and_mem/cpu/vector/README.md#stride-8-word-loads-as-spans)。默认情况下，该选项处于启用状态，而运行程序仅接受明确的零或一值。CI 使用默认设置。这些选择器涵盖了 VLEN 为 128、256 和 512 的情况下的该选项：

* `vec_head_mmu_stride_span_v*` 和 `vec_vmu_stride_span_v*` 用于设置模块参数，并运行两个单元测试平台的每项测试。`test_stride_span` 用于比较每个扇区中单个元素到整个寄存器组的负载的描述符、范围和故障情况，以及页面结束时的状况。掩码、其他加载操作、存储、非零的 `vstart`、半字基数、第二页以及设备页必须保持元素的运行。`test_stride_spans` 用于比较内存和寄存器的顺序执行，同时处理其他加载和存储操作。
* `vec_unit_memorder_v*` 以及相关程序会采用构建选项。例如，运行 `FROST_VEC_STRIDE_SPAN=1 ./scripts/frost.py cocotb vec_stride_test_v256`。

这些测试平台需要根据构建方式来设置跨度或长度。`vec_unit_memorder_v*` 的取消情况以及 `vec_head_controls_v*` 的长度情况需要检查，因此当处于“stride-8”加载模式时，加载会跨越页面或在元素 1 处重新开始。`vec_head_controls_v*` 将选项视为 `FROST_VERILATOR_EXTRA_ARGS=-GSTRIDE_SPAN=1`，即其顶层模块的参数。该选项还使得 `stride2_i32_n64` 在 VLEN 为 512 时比其标量对应版本更快，因此 `known_slower.json` 不再列出该对应版本。

`cpu_top_vec_ff_irq` 会执行上述的中断和调试操作，而在 VLEN 为 256 时，`vle32ff.v` 会被屏蔽。第二个缓存的 DDR 扇区会收到一个 AXI 读取错误，同时机器定时器中断也在屏蔽状态下等待处理。该测试会检查修剪操作是否首先执行，测试平台会读取后续地址 `vl=10` 和 `vstart=0`，并确认所有 16 个目标地址的值都符合预期，包括整个故障扇区的数据。作业 D 使用 1,440 秒的等待时间以及 9.0 GB 的预留空间来运行该测试平台。在本机从干净的构建目录以 4 个并行编译任务运行掩码加载的翻转覆盖率测试，耗时 646.75 秒，峰值内存为 8.34 GB。作业 E 运行 `nic_pause_gmii`，作业 D 还运行 `coherence_home_progress_full`，作业 E 还运行 `vec_integer_exec_v256`。

`cpu_top_debug_vector` 在 VLEN 256 时通过 `cpu_top` 来检测向量单元中的调试模式。测试平台负责执行调试模块：它会一直保持 `haltreq` 状态，直到 hart 停止运行为止，使用 GO 指令执行程序缓冲区中的指令，并从 `DRET` 字符开始继续执行程序，并且每次暂停都会将指令退休流和 `dpc` 与程序顺序进行比较。 `halt_and_step_during_vmem_head_shield` 会在两页的 `vle32.v` 结构内部使 `haltreq` 状态保持有效，这种状态会持续四到六个周期，无论 DDR 的延迟如何，以及所谓的 `vlse32.v` 模式下的表现如何，其元素运行机制使得护盾能够在 89 个周期内保持激活状态，而每次读取数据所需的周期数为 40 个。调试模式绝不应在屏蔽器开启的情况下启动，`vstart` 与第一个加载的元素必须匹配，而 `v8` 到 `v15` 在 `DRET` 之后必须完全一致。然后，相同的程序会依次处理 `vadd.vv` 和 `vse32.v`。在 `halt_during_fp_and_vxsat_drain` 停止后，接着是 `vfdiv.vv`（存在不准确的通道和除以零的情况），然后是 `vsadd.vv` 退休。在 `fflags` 和 `vxsat` 脉冲的循环过程中，以及之后，`fcsr`、`fflags` 和 `vxsat` 从程序缓冲区读取数据时，必须显示已退休操作的标志，并且恢复的程序也必须读取相同的值。 `halt_during_active_ov_state_q` 在 `OV_CHK`、`OV_CAP_MV` 和 `OV_OUT` 处停止，在 `vmv.x.s` 处停留在 `OV_CHK`、`OV_RD0`、`OV_ST1`、`OV_ST2`、`OV_REDUCE` 和 `OV_OUT` 处，对于被屏蔽的 `vcpop.m` 也是如此。该单元必须保持闲置状态，不得出现延迟完成的情况，`x5` 和 `x6` 必须保持它们原来的数值或最终结果，并且每个结果只存储一次。 `progbuf_vector_exec_and_csr_rw` 读取 `vl`、`vtype` 和 `vlenb`，往返传输 `vstart`、`vxsat`、`vxrm` 和 `vcsr`。检查只有 `mstatus.VS` 从初始状态写入到脏状态，然后运行 `vsetvli`、`vadd.vv` 和 `vmv.x.s` 从程序缓冲区中读取数据，之后恢复 `vtype`、`vl`、`vstart` 和 `x5` 以继续处理。 `ndmreset_with_live_vmu_line_client_misses` 复位 CPU（AXI 侧保持激活状态），而 `vle64.v` 的六个扇区等待 DDR 资源，在复位期间及之后传递旧的回复信息，并确保在新的启动过程中，新的内存内容能够以相同的地址和新地址进行访问，且没有任何插槽、回复或向量单元处于繁忙状态。使用干净的标准容器构建并运行四个编译作业需要 213 秒（其中 62 秒用于仿真），而使用 `FROST_RANDOM_START=1` 则需要 210 秒，峰值内存使用量为 9.16GB。作业 I 在 469 秒的等待时间内运行了这个测试平台。

在 `vec_debug_partial` 的 hart 中，向量程序、内存以及步长 CI 在 BRAM 和 DDR 层中都存在。它会在调试模式下检查，当发生缺页异常时，部分单元步长和向量加载操作会写入已完成的元素，之后 hart 会重新启动，`mstatus.VS` 会被标记为“脏状态”。

字符串的正确性在常规 CI 中表现为 `vec_string_<part>_v128`、`vec_string_<part>_v256` 和 `vec_string_<part>_v512`。这些条目共同构成了 `sw/apps/vec_string_sweep`，其汇编层头和头文件包含了共享的 `sw/apps/vec_string` 例程，而无需复制它们的实现代码。 [字符串分区表](fixtures/vector_string_shards.json) 用于选择某个例程、长度范围，以及进行密集前缀比较时的源地址和方向。每个条目都会由一个模拟器线程执行，并输出其段周期、检查次数、案例计数以及案例签名。局部案例输入种子使得在合并的参考扫描中以及独立构建的案例中，案例保持相同。`test_string_shards_preserve_every_case` 在 Spike 上运行这两种形式，并且需要一种没有重复项的精确划分方式。

`VT_QUICK` 网格涵盖了所有七个内存填充值，每个 memmove 位移的长度为 63、64 和 65，并且涵盖了所有前缀长度、对齐方式、早期匹配和不匹配情况，直至 80。普通缓冲区保留在 BRAM 中，跨页和页末缓冲区则保留在缓存内存中。设置过程会初始化每个源字节和需要检查的目标数据。

仅基于 CLI 的点积扫描保留了原始的看门狗限制。在 VLEN 为 128/256/512 时，规划运行使用的匹配 ISA 指令数量是最大值的十倍，舍入后达到一千万次循环。这些计数方式早于全宽度整数输入、独立的条形检查以及融合的半参考机制。

| 程序 | 原始最大参考指令数 | 周期上限 |
|---|---:|---:|
| vec_dot_int | 8,604,058 | 90,000,000 |
| vec_dot_fp | 5,229,393 | 60,000,000 |

这些是规划上限，字符串正确性的限制取决于测量的 RTL 周期数，而相应的性能程序则针对每种向量长度使用单独的测量上限。

字符串循环上限保留了已确定的测量值。新的或修订后的上限规定，在三个宽度范围内，最大观测到的完整程序计数应达到 2.2 倍，舍入后最多为 10,000 个循环。每次执行过程中，所使用的程序构建规模是最大观测到的 2.2 倍，并且整个执行过程在三个维度上持续了 30 秒左右。这些观测结果包括了由运行触发的任何模拟器模型构建过程。 `build-sim-models` 作业每次为一个宽度构建一个模型，每个字符串作业负责下载并恢复这些模型。每个 CI 作业预留了 600 秒用于设置，这包括了下载过程。

<!-- vector-string-ci-table -->

| 覆盖类别 | 每种宽度的分片数 | 周期上限最大值 | 最大时限（秒） |
|---|---:|---:|---:|
| memcpy | 2 | 2,490,000 | 1440 |
| 对齐的副本 | 1 | 510,000 | 330 |
| memmove 指令 | 7 | 2,040,000 | 1710 |
| 内存设置 | 1 | 1,780,000 | 1020 |
| memcmp | 2 | 2,180,000 | 1410 |
| strlen, strchr, strcpy | 2 | 2,580,000 | 1890 |
| 页面结束字符串 | 1 | 360,000 | 210 |
| 标量前缀边界 | 421 | 6,930,000 | 1890 |
| 跨页面目的地 | 2 | 2,060,000 | 1380 |
| 可调用条目与分派 | 7 | 4,390,000 | 840 |

在覆盖率分别为 128、256 和 512 的情况下，15 个 BRAM 作业分别运行了全部 446 个部件，共处理了 1,338 个案例，且在这些案例中启用了覆盖率收集功能。每个作业运行四个工作线程。规划器按照部件的可分配性降序排列部件，并将所有三种宽度都包含在内的部件安排在第一个合适的作业中。该算法对每個案例都应用了 1.15 的争用因子，并将四個工作线程的時間限制设定为 9,300 秒。包括設置時間在内，每個計劃的總時間都控制在 10,000 秒以內。

每个作业在其实例中共享一个启动资源和一个 DDR 基础资源。启动资源的扫描操作会针对三种模型各运行 18 个样本，并同时进行断言测试。

| CI 工作 | 部件 | 并行执行计划 | 设置秒数 | 超时时间（分钟） |
|---|---:|---:|---:|---:|
| 向量字符串 001 | 6 | 9,289 | 600 | 300 |
| 向量字符串 002 | 9 | 9,289 | 600 | 300 |
| 向量字符串 003 | 11 | 9,289 | 600 | 300 |
| 向量字符串 004 | 14 | 9,289 | 600 | 300 |
| 向量字符串 005 | 17 | 9,289 | 600 | 300 |
| 向量字符串 006 | 20 | 9,289 | 600 | 300 |
| 向量字符串 007 | 23 | 9,289 | 600 | 300 |
| 向量字符串 008 | 26 | 9,289 | 600 | 300 |
| 向量字符串 009 | 30 | 9,289 | 600 | 300 |
| 向量字符串 010 | 34 | 9,289 | 600 | 300 |
| 向量字符串 011 | 37 | 9,289 | 600 | 300 |
| 向量字符串 012 | 41 | 9,211 | 600 | 300 |
| 向量字符串 013 | 48 | 9,289 | 600 | 300 |
| 向量字符串 014 | 60 | 9,289 | 600 | 300 |
| 向量字符串 015 | 70 | 8,564 | 600 | 300 |

<!-- /vector-string-ci-table -->

`vec_page_reuse` 测试平台使用有向序列和随机流量来驱动待替换行的头部地址转换复用辅助功能，这些功能针对其两个入口的循环模型进行测试，同时还会考虑每页查找记录和待替换行的情况。保留下来的代次会比被移除的条目更持久，无效化会优先于同一周期的补充，而代次变更则不会与任何内容产生匹配。测试平台会检查成功的缓存路径是否填充了标准化的 4 KiB 帧，这些帧属于 2 MiB 的叶子节点，同时，会检查在 `HM_WALK_EVAL_P0` 时间范围内评估的 Svpbmt NC 叶子节点是否从未填充过数据，此外，还会检查当指令执行结束时，相关条目是否会被删除。每个被地址转换的测试平台中，对每一个待替换行中的案例进行逐一比较，将它们的行为与模型进行比较，该模型将第 1 页视为第 0 页，从而跟踪待替换行的状态。这些案例涵盖一页、两页和三页的内容，适用于所有索引宽度。第三个元素会在第一页填充时驱逐提供第二页保存框架的条目。每次启动时，必须使用自上次无效化以来已响应的页面，并为其使用独立的框架。在更多的案例中，每个 4 KiB 大小的页面都会被分配到一个独立的帧中，而整个 2 MiB 的叶子节点则包含多个这样的帧，位于非标准第一页或第二页的故障，其 27 位页码已在表中列出，在每次页面 0 被访问时，都会进行验证操作，在页面 0 发生访问错误之前，以及在处理相关事务之前，都需要进行验证。

`vec_vmt` 测试平台按顺序进行指令退休操作，并检查在已退休边缘下，有无冲刷的情况下所有六种不同的完成对。它还会检查边缘分配情况、生成结束、随机生命周期流量，以及带有已退休条目和待冲刷的单个边缘复位情况。该形式验证使用了双生产者完成合并机制，其丢弃的完成操作必须产生一个安全反例。

向量性能目标是指在每个支持的 VLEN 下，每个内核都严格优于标量处理方式。`vec_perf_bench_v128`、`vec_perf_bench_v256` 和 `vec_perf_bench_v512` 对比了 81 个使用编译器生成的 `-O2` 标量代码的 `PAIR` 工作负载以及 79 种替代方法，其中包括字复制库基线。关于输入、数值约定和测量边界，请参阅 [基准测试指南](../sw/apps/vec_perf_bench/README.md) 文档。程序会打印出向量/标量比率，实际测试平台会检查成功完成后精确的循环次数。相等并不意味着胜利，而且舍入后的比率永远无法决定最终的结果。

在 16/32/64 字节的探测中，还有 9 个额外的 memcpy、memmove 和 memset 探测，这些探测报告的测量结果没有对性能提出要求。最初的 3 个提前退出的工作负载以及所有 24 个被允许的短字符串工作负载仍然遵循严格的标准。传输拍中测量的探测结果无法出现在异常列表中，也无法替代被认可的工作负载。未列出的普通损失或平局会失败，已列出的损失如果传输拍低于标量值，则也会失败，直到被移除为止。缓存更新的 3 号基准测试从 96 对数据开始（在 VLEN 为 128/256/512 的情况下，分别为 36/31/29 对），共涉及 77 个工作负载，所有数据的总数为 231 个。这些数据的测量采用了预热后的数据，因此预测器和缓存状态的数据都来自实际运行中的内核。列表中包含 24 个异常值（12/7/5）。在分配阶段开始加载短对齐的数据，可以在 VLEN 128 时恢复 `dot_f32_ord_n64` 和 `dot_f32_fma_n64`，在 VLEN 256 时恢复 `dot_i32_vwmacc_n64`。默认情况下，启用提前已退休的加载、单跨度 8 字加载以及更快的 VMU 上下文切换，可以从之前的 48 对数据中恢复出 14 对数据（18/17/13）。连续的整数乘法和减法操作在 VLEN 128 和 256 时分别恢复 `dot_i32_wrap_n64` 和 `dot_i32_vmacc_n64`。全寄存器突发操作在 VLEN 512 时恢复 `layernorm_f32_n64`。对对齐的操作数和重叠的操作重新使用普通的解码操作，从而在 VLEN 128 时恢复 `dot_i8_n64`，在 VLEN 512 时恢复 `dot_f32_ord_n64`。 512 位 `saxpy_f32_n64` 的覆盖率仍然优于标量方式。经过检查的缓存扇区运行方式消除了在每次访问 VLEN 时出现的 255 字节的 strlen、strcpy 和 strchr 未命中/最后一次命中的情况。之前使用的单次预热方案 2 已经不再适用，但能够保留完整的工作负载覆盖率。 [已知较慢的列表](../sw/apps/vec_perf_bench/known_slower.json) 仅相对于那个基准值进行缩小。没有新的工作负载能够引发普通的异常。单独添加的异常文件是被禁止的。那四种分组的方法都没有异常发生。 `VARIANT` 行仍然单独可见，需要完整的覆盖率、有效的比率和正确的结果，另外五种替代方案也保留了严格的性能检查。其余 74 行属于探索性数据，无法替代那些需要严格处理的行。

`test_vector_perf.py` 将账本与 `FROST_VEC_PERF_BASE` 进行比较（即 CI 中的推送前身，`origin/main` 在本地），在代次范围内保留历史测量数据和工作负载覆盖率。如果历史数据缺失，则会导致失败，而不是跳过此检查。阴性控制项涵盖了未命中的探测、普通关联、恢复结果、舍入后的比率、缺失/重复的行、错误的宽度、不正确的结果、缺失的清单、重新分配的类别以及重新添加的异常值。

向量 `vec_perf_bench_shapes_v128`、`_v256` 和 `_v512` 用于测试两种保留的浮点软件方法（`gemm_f32_8x8x8_tile4` 和 `softmax_poly6_f32_n64_group16`），这两种方法还通过 `.vstr_early.fp` 作为 `vec_perf_bench` 向量的实现，并且使用相同的标量源和测量包装器。 GEMM 覆盖了四行（`m2` 位于 VLEN128 处，`m1` 位于 VLEN256/512 处），softmax 将 Horner 常数提升到 16 个逻辑元素（`m4`/`m2`/`m1`）之上。它们各自的 CI 分片各自运行一次，但在 BRAM 矩阵轴上没有覆盖率，这迫使数据被缓存到 DDR 中。该伴侣能够检查任意的浮点输入、所有五种舍入模式以及尾部处理，同时还能处理配对的 n64 结果。GEMM 在针对标量运算时具有位精确性，而 softmax 则保留了现有的 `1e-5 * (1 + abs(reference))` 容差。`vector_perf_shapes.py` 会应用现有的配对门操作，对于伴侣行来说没有任何例外。有关方法描述、数值检查、镜像身份以及 CI 预留空间的信息，请参阅 [FP 形状笔记](../sw/apps/vec_perf_bench/SHAPES.md) 文档。

在向量程序中，所有三个原始程序的宽度都适用于向量比较。这个片段会一次性选择 BRAM 矩阵轴，强制使用缓存的 DDR 数据，并跳过重复的 DDR 轴操作。这些配置将 DDR 的延迟/抖动/重排序参数分别设定为 80/0/0，同时确保了时序的兼容性以及各阶段的稳定性，使用 cocotb 种子的第 1 个参数，并默认设置零寄存器初始化值，以匹配存档中的样本数据。同时，禁用启动阶段的扫描操作，并且需要遵守 2.2 倍的测量周期限制（`_VECTOR_PERF_CYCLE_LIMITS`）。因为每个宽度都与其对应的 `vec_perf_bench_shapes_v*` 分片共享 4 线程的默认初始化、覆盖率较低的 Verilator 配置，所以 `build-sim-models` 分片会一次性构建或从缓存中恢复所有三个模型。而 `Vector programs, scalar comparisons` 分片以及其他分片则会在本地构建这些模型。普通的分片计划在 8,000 秒的规划时间内，为四小时的任务预留了 7,526 秒（包括 1,980 秒、2,346 秒、2,700 秒以及 500 秒的任务开销），该计划被省略在可选的切换覆盖率矩阵中。这些宽度预留量至少能支持 2.2 次全新的本地容器运行（包括模拟器构建），一旦可用，就会从托管测量数据中更新这些数据。CSV 格式的数据捕获是可选的，默认是关闭的。该利用率矩阵采用了 VLEN 256 模型，并使用其自有的单工作线程作业，该作业处于禁用状态，具有 6,600,000 个周期的限制，并且只有一个启动点。[测量指南](../sw/apps/vec_util_matrix/README.md) 描述了三次迭代、结果检查、槽位权重以及 80%的阈值。 Cocotb 检查器会拒绝不完整的输出结果，并重新从计数器处计算成绩。

FP 配套条目在数值检查中采用了 1200 万周期的上限，并且每个宽度对应的任务也是分开处理的，这一点在 FP 形状说明中有明确记载。

`vec_hold_rows` 和 `vec_hold_rows_direct` 单元测试平台分别使用加载和存储队列地址接口。它们的参考模型在冲刷时回滚 ROB 标签，保持已退休的向量内存条目处于活动状态直到完成，并在清理阶段释放冲刷后的表项。这两个 bench 都需要一个在清理过程中保持未持有的重叠标量条目，在清理边缘进行标量分配，并在后续边缘重复使用已清理的表索引。

`vec_page_reuse_test_v128`、`vec_page_reuse_test_v256` 和 `vec_page_reuse_test_v512` 程序都是采用逐位传输的方式运行的，索引化和分段化的加载与存储操作，其元素可以重复利用之前的页面地址转换内容，在 MPRV 下，当 MPP 等于 S 时，并通过标量访问来检查每一个加载的元素以及存储的字节：一个、两个、三个页面，每个元素一个页面，每个索引的宽度都不同，第三个元素，其第一页替换了第二页所读取的条目，一个 2 MiB 的叶子节点，一个无效的 PTE，通过存储操作使其变得有效，但并未使用围栏机制，然后从 `vstart` 重新尝试存储操作，一个在写入权限被移除后的存储操作（该操作会导致错误并产生无效果的结果），这些元素与低 BRAM 中的 Svpbmt NC 页面交替出现，以及一个跨越到非标准 `0x40_0000_0000` 的元素，它位于 `0xffff_ffc0_0000_0010` 处，具有相同的 27 位页面号。然后，他们打印出每五种连续指令的循环，这些指令都是关于相同页面的，并且已经地址转换完毕。在 VLEN 256 的情况下，程序还会在低 Sv39 规范边界处执行 S 模式仅故障优先、步长加载、索引加载、整寄存器加载以及掩码加载操作。这些检查包括 `vl` 修剪、故障前加载的数据，以及 M 模式处理程序中的 `mepc`、`mcause`、`mtval` 和 `vstart`。`vec_mem_test_v256` 检查裸 `x0` 步长、窄索引的零扩展，以及低 BRAM 末端四字段段的故障地址和对齐情况。 `vec_mem_test` 变体在每个元素宽度下检查了掩码对齐的 16 字节和 32 字节的加载操作，包括来自扇区上半部分的 16 字节加载操作。空掩码、全掩码、稀疏掩码以及最后元素掩码分别用于检查已加载的元素、不活跃的元素以及尾部元素与标量值的比较。

`vec_stride_test_v128`、`vec_stride_test_v256`，而 `vec_stride_test_v512` 程序则负责检查向量加载和存储操作：每个元素的宽度，以及使用 EMUL 进行加载和存储的情况，包括正数、负数、零等情况，在扇区、缓存行边界之间出现错位且大小不一的缓存行，面具、`vstart` 以及尾部元素，在 BRAM 值较低的情况下，某个元素会出现故障，在 Sv39 页面中，也会发生部分缺页异常，在加载过程中，采用负步长，在 `vstart`、`mtval` 处进行故障前的执行和 `vstart` 处的恢复，在两侧的元素地址上进行标量加载、存储、AMO 以及 LR/SC 操作，在 MPRV 下使用 MPP = U 的指针掩码，在 Bare 和 Sv39 中，非法形式，以及在长时间元素运行期间的时间中断。 Zero stride 同时使用 `rs2=x0` 和一个包含零值的非零寄存器。头部 MMU 测试平台会检查每个活动的元素描述符，包括后者情况下所需的访问操作。最后一部分以加载 32 位元素的方式进行处理，这些元素之间相隔 8 个字节，且不需要使用掩码。这些元素从存储扇区中的多个偏移位置获取，并且在每个 LMUL 之间进行处理，直到页面末尾为止。这些元素来自较早和较晚的存储位置，存储位置相同，存储位置位于低 BRAM 区域，并且在 Sv39 条件下处理缺页异常和标记指针。无论 `FROST_VEC_STRIDE_SPAN` 取什么值，它都能正常工作。

`vec_index_test_v128`、`vec_index_test_v256` 和 `vec_index_test_v512` 程序能够检查索引向量加载和存储操作，无论是有序还是无序：数据范围为 SEW 8 至 64，适用于所有合法的索引宽度，包括反向、分散、跨页面以及重复偏移的情况，还支持掩码操作以及 `vstart`。寄存器在目标组和索引组之间的重叠范围，符合规范允许的范围以及规范保留的范围，在 BRAM 较低级别的元素出现错误时，以及 Sv39 缺页异常时，可以中途恢复操作，元素地址的标量排序，指针掩码处理，非法形式的处理，长时间聚合操作期间的定时器中断。以及一个集合，其目的地是其自身索引组，在定时器中断下执行，在元素边界处进行中断验证，同时设置 `vstart`，并在无需重新读取已覆盖的索引的情况下继续执行。每个偏移模式都同时适用于两种排序方式。在索引排序的存储中，最后一个活跃的写入者必须获胜。FROST 也保证了索引无序和线性排序的存储同样如此。

`vec_segment_test_v128`、`vec_segment_test_v256` 和 `vec_segment_test_v512` 程序会检查以单元步长、步长寻址和索引寻址进行的段加载和存储操作：每个 EEW 中最多可存储 2 到 8 个字段，存储字段可以是一个或多个寄存器，字段的顺序可以不同，存储段可以跨越页面边界，还可以处理掩码和 `vstart`，Sv39 会在跨越段或步长寻址的存储过程中产生错误，在故障段的任何字段之前，带有恢复功能，以及预留的字段组布局。每条指令都是从运行时构建的小型代码缓冲区中执行的，因此每个编码过程都由一个例程来负责。

`vec_ff_test_v128`、`vec_ff_test_v256` 和 `vec_ff_test_v512` 程序会检查仅针对故障的加载情况，这些加载是针对被映射的 Sv39 页面进行的，以及针对未被映射的页面进行的加载情况：当元素 k > 0 出现故障时，会将 `vl` 设置为 k，且不会陷入任何异常，同时加载元素 0 到 k - 1，且适用于所有元素宽度和段形式，当元素 0 出现故障时，会陷入异常，并使 `vl` 保持当前值。当 `vstart` = k 时，没有任何内容被加载，`vl` 变为 k，未映射页面上的一个被屏蔽的元素保留 `vl`，而 `csrr vl`、未被干扰的 `vadd.vi`、`vsetvli x0, x0` 以及位于加载内容后面的 `vcpop.m` 都能看到被裁剪的 `vl`。该运行程序为寄存器和元素计数提供了预期的 `VEC_VLEN` 值。检查涵盖了从 v8 到 v15 的所有元素，包括启动前和禁用元素，并在每个 e8,m8 寄存器边界之前、期间和之后立即进行修剪。从故障段开始进行精确的修剪和保留，这属于 FROST 政策。

`vec_vstart_irq_test_v128`、`vec_vstart_irq_test_v256` 和 `vec_vstart_irq_test_v512` 程序在长时间连续、索引式、仅存储或仅故障的加载和存储过程中，会在机器和委托监督器定时器中断执行过程中中断程序运行。处理程序会验证 `mepc`/`sepc`、`0 < vstart < vl`、`mstatus.VS` 是否处于脏状态，中断时间是否低于不间断运行的半时间，各个元素的完成时间是否低于 `vstart`，预启动位置是否被污染，因此恢复操作无法重新写入这些位置，恢复后仅进行故障处理，并且同一指令的同步缺页异常情况是否一致。中断程序会测量一个空指令（`vl = 0`），以将跳转到向量体的操作和定时唤醒操作分开，并在从 S 模式返回之前记录完成状态。较短的单中断向量体会在测量到的向量体长度的一半处进行唤醒操作，而不是四分之一处。多中断情况还测量了从 `mtimecmp` 重新武装到 `mret` 的空（`vl = 0`）M 模式陷入路径，并将该额外开销加到每次重新武装的间隔中，这样较短的机体在连续交付之间前进 `vstart`。 `vec_debug_partial` 还会在加载和存储过程中断言 JTAG `haltreq`，包括按段、索引、仅故障优先的加载和存储操作，同时检查 `dpc`、`dcsr.cause`、`vstart`、`mstatus.VS` 的预启动保存情况，以及 `dret` 之后的完成情况。此外，还会对多元素按段加载和存储操作进行单步调试，以验证整个指令在停止之前已经完成。在每次加载时，测试会采样索引为 0 和 `vstart` - 1 的预启动元素：当 `vstart` 为 1 时，采样一个元素（此时两个索引均为 0），否则，采样两个元素。它会用存储的值的补码来“毒害”每个被采样的元素：对于加载操作，用源字节的值的补码，对于存储操作，用目标字节的值的补码。重新执行的运行过程再次移动一个采样元素时，无法在任何停止点恢复预期的字节数据。仅出现故障的情况下，只初始化故障点下方的元素，并在每次初始化后比较映射帧上方的页面中的哨兵元素。 `DEBUG_HALT` 日志行记录了每个案例的不间断运行时间、暂停延迟以及它们之间的差距。在第九个也是最后一个活跃元素上，一个 e32 m2 的 FP 加法操作跨越了寄存器边界。该步骤会检查下一个 PC 值、该元素中的无效标志、保留的除以零标志，以及所有 16 个目标字，其中包括七个尾字。

`vec_uncached_test_v128`、`vec_uncached_test_v256` 和 `vec_uncached_test_v512` 程序对每一种向量加载和存储形式（单位步长、掩码、整寄存器、步长式、有序和无序索引、段式以及仅用于故障处理的格式）进行了测试，这些测试是针对低 BRAM 级别的，并且对 MMIO 设备（`FIFO0`、`FIFO1`、`MTIME`）以及 Svpbmt NC/IO 页面产生了副作用。他们检查元素顺序的一致性，避免重复或推测性设备出现，处理带有标量 MMIO 的程序顺序，确保低 BRAM 的 L0 一致性以及 LR/SC 的无效性，处理对齐/PMA/权限错误，包括 `vstart` 情况，处理缓存与未缓存数据的混合情况，以及在未缓存运行期间的中断。 `vec_uncached_grant_test_v128`、`vec_uncached_grant_test_v256` 和 `vec_uncached_grant_test_v512` 程序将缓冲的标量低-BRAM 存储直接放置在未缓存的向量加载和存储之前，无论其形式或宽度如何（因此，已经寄存的未缓存端口许可必须等待正在进行的缓冲写入操作），并将未对齐的标量缓存-DDR 访问直接放置在正在退出的向量内存操作之后。

### `test_riscv_vector_tests.py`

向量联盟的 riscv-vector-tests 生成器可以编写在 VLEN 为 128、256 或 512 的汇编代码。该工具集的修补版 Spike 记录了预期值，而其合并版本则将这些检查内容写入程序中。默认情况下，完成的程序可以在 Spike 上运行。`/opt/riscv-vector-tests` 中提供了固定的工具。[上游套件](https://github.com/chipsalliance/riscv-vector-tests)

`--rtl` 选择内核中向量指令集支持的扩展（`V`、`Zvfhmin`、`Zvfh`、`Zvbb`、`Zvbc`、`Zvkg`、`Zvkned` 和 `Zvknha`，生成器省略了 `Zvknhb`）。每个向量长度在 665 种指令形式中会产生 3,017 个生成的文件。这些类别分别为 `float`（1,243）、`integer`（1,043）、`load-store`（487）、`mask-permute-reduce`（163）、`bitmanip`（63）和 `crypto`（18）。Spike 选择还包括 upstream bfloat16 和 SM3/SM4 配置。缩小和扩大浮点转换都包含来自 V 和 Zvfhmin 的原始操作数。每次额外的转换都从 RNE 开始，此时标志位被清除，目标地址中的字节模式也各不相同。程序会检查这两个寄存器中的操作数，并明确检查 `fflags` 的值。安静的 NaN 和精确的宽度扩展不会引发任何问题。微小的不精确缩小则会引发 UF 和 NX 问题。

生成器为每种指令形式启动一个独立的进程。每种形式都会启动自己的 TestFloat 操作数序列，因此单独选择某种形式所得到的数据，与在整个运行过程中选择该形式所得到的数据是相同的。两代完整的 VLEN 128 架构，使用固定的套件，在 665 种指令形式下，所有 3,017 个文件的汇编代码都完全一致。

每次测试都会将整个寄存器与 Spike 进行比较。合法的选择，例如掩码结果的尾部位，或者对于 AVL 来说，在 VLMAX 与两倍 VLMAX 之间的 `vl`，都可能影响这些比较结果。生成的内存测试包括仅用于故障处理的指令。定向测试还会模拟故障、`vstart` 以及寄存器重叠的情况。

无序的浮点数值 `vfredusum.vs` 和 `vfwredusum.vs`，可以将种子元素和活跃元素沿任意二叉树进行相加，并且每个节点的计算结果都采用至少与目标格式相同的范围和精度进行舍入。任意操作数都可能产生多种合法的结果。 Spike 增加了元素顺序，而 FROST 则增加了一棵树的结构。在 Spike 记录结果之前，[`rvv_sum_operands.py`](rvv_sum_operands.py) 用一组操作数替换了 `vl > 0` 的操作数，这些操作数能够产生一个结果，并且会在缩减树中设置相应的标志。这些案例涉及精确的和数，微小的和半 ulp 加数，溢出，无穷大，NaN，带符号的零以及次正规数。使用活跃元素来扩展范围末端的和会导致 NX。当向种子的符号方向进行舍入时，它们还会导致 OF。不活跃和尾部槽位存储信号值 NaN，包括 `vl = 0` 处的源组。每次求和都会检查 `fflags`。`pytest tests/test_riscv_vector_tests.py -k sum_` 负责枚举小型树状结构，并采样较大的树状结构，包括折叠结构，以达到目标精度。它还检查操作数的约束条件以实现更高的精度，并且会检查 Spike 相关的标志。

```bash
# 在原生 RTL 模拟器中完整运行一个类。
./scripts/frost.py run python3 tests/test_riscv_vector_tests.py \
    --rtl --simulator native --vlen 128 --class bitmanip --rtl-jobs 2

# 使用默认的 cocotb 后端，对每种指令格式进行单次执行。
./scripts/frost.py run python3 tests/test_riscv_vector_tests.py \
    --rtl --vlen 256 --one-per-form --results-jsonl results-256.jsonl

# 在 512 的 VLEN 下运行 20 个分片中的第 3 个分片。
./scripts/frost.py run python3 tests/test_riscv_vector_tests.py \
    --rtl --simulator native --vlen 512 --shard 3/20 --results-jsonl shard-3.jsonl
```

`--pattern` 与虚线指令名称匹配，例如 `--pattern '^vadd\.vv$'`。`--list` 打印选定的名称。选择过程首先应用类和模式。`--one-per-form` 使用表单的校验和以及向量长度来选择一个编号的分割点。分割顺序遵循生成器的寄存器组扫描方式。 `--shard K/N` 将剩余的最昂贵的分割任务分配给分配任务最少的分片。默认估计包括设置行和由 Spike 检查的寄存器字。要使用测量的周期数，请为每个分片分配相同的 `--cycle-profile previous.jsonl`。在请求的 VLEN 范围内传递记录，提供精确的权重，并对其他分割进行校准估计。

主要 CI 和整个活动使用 `--shard-profile`，程序执行时间以毫秒为单位进行测量。每个选择都有其自己的配置。详见 [在 CI 中生成的向量程序](#generated-vector-programs-in-ci)。

每个结果都记录了精确配置字节的 SHA-256 值（仅估计值时输入为空），以及分片前完整选择的 SHA-256 值。后者是对包含 VLEN 数量和排序后的测试名称的紧凑 JSON 数组进行哈希运算的结果。使用以下命令，可以将来自同一 VLEN 和模拟器的文件合并在一起。它验证了这两个身份，排除了重复的名称，并确认并集包含了所有的选择项。完整的合并操作会保留失败的测试结果，并且如果有任何测试失败，则会以非零状态退出。

```bash
./scripts/frost.py run python3 tests/test_riscv_vector_tests.py \
    --merge-results part-*.jsonl --results-jsonl complete.jsonl
```

独立的 DDR 内存测试平台也使用 `FROST_DDR_MODEL_SEED` 来表示地址顺序和数据。

两种 RTL 后端都在选定的 VLEN 处构建内核，在复位后使用缓存的 DDR 和 arm RTL 断言。模拟的 DDR 默认设置为 8 MiB，基础延迟为 80 个周期。`--ddr-bytes`（或 `DDR_MODEL_BYTES`）用于调整模型和链接器区域的尺寸，包括零初始化数据和堆。使用 DDR 线大小的正数倍（默认值为 64 字节）。密集阵列可以处理非 2 的幂次方容量，但在超过其边界进行读写操作时会导致仿真失败。`--jobs` 用于控制参考生成和并行镜像构建。每个 `--rtl-jobs` 工作线程在自己的进程中运行一个程序。 `--workdir DIR` 用于保存镜像、每次测试的记录以及模拟器的构建文件。每个并发调用应使用独立的目录进行存储。

Cocotb 会依次检查判决标记，并继续监控另外 10,000 个 CPU 周期，以检测是否存在延迟故障或超出行尾的额外输出。

预构建作业可以在每个 VLEN 期间生成一次可移植的本地可执行文件。将可执行文件及其相邻的 `.json` 文件传输到每个分片，保留其执行权限，并使用相同的 RTL 版本和模型设置。

```bash
./scripts/frost.py run python3 tests/test_riscv_vector_tests.py \
    --rtl --simulator native --vlen 256 --build-sim models/v256/frost-native
./scripts/frost.py run python3 tests/test_riscv_vector_tests.py \
    --rtl --simulator native --vlen 256 --prebuilt-sim models/v256/frost-native \
    --rtl-jobs 2 --one-per-form --shard 1/8 --results-jsonl part-1.jsonl
```

`--sim-threads` 在构建时选择每个原生模型的线程数（默认值为 1）。预构建检查会对比可执行文件的 SHA-256 哈希值、模型设置、Verilator 版本以及工作源代码树与构建清单是否一致。树状结构的 SHA-256 算法涵盖了 `hw` 下的相对路径和文件内容，包括未提交编辑内容。该算法会跳过 Markdown 格式以及原生 Makefile 生成的 `hw/sim/native/sim_build` 目录。`hw/rtl` 下的 RTL 文件列表会由 `hw/sim/ddr_line_monitor.sv` 进行补充，用于进行 DDR 请求检查。该清单还列出了原生 Makefile 中的各个哈希值：`main.cpp`、`coremark_report.h`、`frost_native.vlt`，`hw/sim/sim_assertions.cpp` 是 DPI 相关的配置项，`hw/sim/fix_verilator_mtask_ids.py` 则是 DDR 相关的监控项。在固定的霜图环境中构建并使用相关工件。`FROST_DDR_MODEL_SEED` 则用于选择可重复的延迟、抖动以及两种后端启动时的重新排序问题。本地的 RVV 版本可以支持不同的种子。显式的 `DDR_MODEL_LATENCY` 还会设置编译后的默认值，因此必须在版本与使用之间保持一致。只有 cocotb 会使用额外的通道相位、停顿以及响应调度功能。本地的仿真则使用同步时钟和复位操作。

通过标记器进行本地计数，并在限期内观察到另外 32 个周期，以捕捉即时故障。一次通过需要一个新的二进制 CPU UART 捕获结果，其中必须包含精确的 `<<PASS>>` 以及 guest 的换行符，还需要一个成功的标记摘要，其中包含积极的进展和正确的断言，最后还需要一个干净的退出结果。有关 [原生运行器](../hw/sim/native/README.md) 的问候语和 CoreMark 性能对比，请参见相关文档。

`--results-jsonl` 在每次测试完成后写入一行数据。每行数据包含三个内存文件的名称、类别、VLEN、模拟器、SHA-256 哈希值、测试结果、程序执行周期、处理时间以及观察到的断言状态。哈希值按 `sw.mem`、`sw64.mem` 和 `sw_ddr.mem` 的顺序进行覆盖，每个文件的字节长度以八字节大端整数形式前置。循环次数从复位时开始计算，并包括最后的 UART 标记。在构建或模拟器出现故障时无法访问的字段则被置为空。失败或空运行会产生非零退出结果。

生成的程序在最后一次检查后必须打印出通过标记。

<a id="generated-vector-programs-in-ci"></a>

#### 在 CI 中生成的向量程序

一个主要的推送涵盖了 1,995 个单独的程序，每个 VLEN 有 665 个。其 24 个向量作业共享一个包含 20 个运行器的池，并且至少需要进行两波操作。一个分片，其输入保持不变为 [再次使用最后一次传递的内容](#reusing-simulation-results)，并且上传那些通过的活动检查档案。

主要的、完整的运行过程会首先将最长的程序分配给最轻的 shard。在选定的 VLEN 处，至少需要进行一次时间消耗情况的测量。对于在该 VLEN 处未命中的每个程序，运行程序会使用测量到的最大时间作为宽度，并在标准错误输出中打印一条警告信息，注明程序的名称。

| 主 VLEN | 乔布斯 | 内部截止日期（分钟） | 步长（最小值） | 工作限制（最小值） |
| ---: | ---: | ---: | ---: | ---: |
| 128 | 4 | 92 | 95 | 147 |
| 256 | 7 | 92 | 95 | 147 |
| 512 | 13 | 96 | 99 | 151 |

要更新主配置文件，请从校准运行中下载向量工件，并验证其发布的 SHA-256、修订版本、原生调用、VLEN 和 DDR 种子值。对于每个一次性程序，从完成该程序的每次运行中提取其断言通过的行。在两次运行使用相同程序的情况下，检查镜像的 SHA-256 哈希值。将 `wall_seconds` 向上取整到整数毫秒，并将这两个观测值分别写入 `main_ms` 和 `complete_ms` 中，且按照名称顺序进行排列。将不可用的观测值留空。每个程序使用其较大的可用测量值。一个经过处理的本地运行程序可以提供一个临时的 `main_ms` 值，该值以整毫秒为单位，并向上取整。当该值可用时，将其替换为托管程序在其运行中获得的测量值。参见 [主运行](https://github.com/twosigma/frost/actions/runs/44695684644)、[完整运行](https://github.com/twosigma/frost/actions/runs/44655272352) 和 [主要运行时间曲线](fixtures/rvv_ci_form_times.csv)。

模型构建时间从向量步骤开始到其模拟器清单的发布为止。客户准备阶段使用的是模型构建和程序在已完成的部分上执行后剩余的最大步骤时间。每个宽度使用两个舍入后的最大值，另外每个宽度还需要两秒钟用于伪影时间戳的解析。该布局使用的分片数量最少，且每个宽度的模拟内部时间保持在 54 分钟以内。每个宽度的内部倒计时时间为其最长建模时间长度的 1.8 倍，计算结果舍入后保留到整分钟。向量步骤在容器启动以及保存部分结果时，额外获得了三分钟的时间。作业限制是向量步骤限制加上 47 分钟，用于五个设置步骤（分别为 5 分钟、2 分钟、5 分钟、30 分钟和 5 分钟），以及 5 分钟的总结时间和文件上传时间。实际时间取决于运行者和 DDR 种子。

整个活动将全部 9,051 个程序分配给 44 个向量任务。每周进行的手动活动每次最多运行九个分片，因此账户中的 20 个运行槽中有 11 个可用于推动任务和其他任务。记录的分片使用情况估计，处理该矩阵大约需要 14 小时。每个分片允许 55 分钟的设置和报告时间，这样在 24 小时的队列窗口内，当插槽可用时，完成最后一个分片的启动需要 18 小时 30 分钟，而开始最后一个分片的设置则需要 14 小时 50 分钟。

| 完整 VLEN | 乔布斯 | 内部截止日期（分钟） | 步长（最小值） | 工作限制（最小值） |
| ---: | ---: | ---: | ---: | ---: |
| 128 | 7 | 297 | 300 | 352 |
| 256 | 11 | 296 | 299 | 351 |
| 512 | 26 | 304 | 307 | 359 |

完整的配置文件通过每个程序的进程执行时间来加权。每个宽度使用其测量到的最大模型构建。访客准备使用测量到的最长准备时间和每个程序测量到的最高准备时间中的较大值，再乘以新布局中最大的批次。这两种安排都包含了两秒的时间戳解析时间。布局采用了最少的工作量，以确保建模后的内部时间不超过 180 分钟，而工作量的上限保持在 360 分钟以内。与主要方案相同的截止日期、步骤和工作量规则，可以确保每个建模的分片时间不超过其内部截止日期的 60%。

要更新完整的配置文件，请检查完整运行的工件和调用情况，就像针对 main 一样。请检查每个 VLEN 的选定名称摘要以及每个选定名称的断言支持的通过记录。将每个 `wall_seconds` 向上取整到 `complete_ms` 毫秒，保留 `main_ms` 为空，并按数值的 VLEN 和名称进行排序。通过本地本地运行可以提供一个临时 `complete_ms` 值，该值需向上取整至整数毫秒。在刷新布局时，更新测量总数、构建和准备输入以及限制条件。过时的数据可能会导致分片不平衡。请参阅 [完整的运行时间曲线](fixtures/rvv_ci_complete_times.csv)。

在 `.github/workflows/ci.yml` 中，`SLICES_PER_MAIN_RUN` 被设置为 20，这选择了上述的完全每表单布局。数值 N 从 1 到 19，表示每个切片在三个向量作业中连续运行 N 次。第一个基于零的切片是 `(main_run * N) % 20`，在切片 19 之后结束。除了标记为 [`[no-rtl]`](#landing-without-rtl) 的那些计数外，其他计数会持续进行，如果缓存的计数丢失或已过时，计数会复位为 0。如果计数器没有提供任何计数，工作流程将使用其运行编号。

在拉取请求中添加 `run-ci` 标签时，会将其作为切片，并对其进行模 20 运算得到对应的请求编号。常规的手动持续集成过程使用工作流程运行编号进行模 20 运算，其中 `integer_corners` 被禁用，`campaign` 被设置为 `rotation`，而 `slice` 为空。每个切片会在三个作业中运行 99 到 102 个程序。这 20 个切片根据源权重对每次选择进行划分。

每次运行的标记性 PR 任务还会为每个宽度选择一个固定的加密分片。这些分片各自运行八个 `.vv` 形式，即使旋转切片已经包含一个分片也是如此。它们涵盖了 AES 加密中间阶段、所有三种 SHA-256 操作、GHASH、GMUL、CLMUL 以及右旋操作。每个分割部分在生成的汇编代码中都需要一个非零的 AVL 结构、未被屏蔽的目标指令以及合并的 Spike 比较，此外还需要一个启用断言的 RTL 阶段。要重新执行固定的分割部分，可以使用 `./scripts/frost.py run python3 tests/rvv_ci.py run 256 crypto all`，并将其宽度设置为 128、256 或 512。SHA-512 使用专用的性能测试。

在常规的手动 CI 过程中选择 `reprove` 会强制进行新的形式验证和综合检查。

要重新运行一个切片，保持 `rotation` 不变，并将 `slice` 设置为 0 到 19。只有镜像构建和三个向量片段会运行。要运行所有 9,051 个程序，选择 `complete`，并将 `slice` 留空。镜像构建、每个宽度一个模拟器构建、完整的向量片段以及活动报告都会运行。为了比较有向整数角落与 Spike 的算法，需要启用 `integer_corners`，同时使 `campaign` 为空，`rotation` 和 `slice` 也保持为空。在 VLEN 为 128、256 和 512 的情况下，分别运行四个 DDR 分片，并使用新的 Verilator 版本进行构建。每个分片都会运行其指令所需的完整程序以及部分程序，然后会翻转一个预期值，并要求客户机通过该检查。

* 平均减法运行了八个 `vasub` 和 `vasubu` 程序。
* 签署的裁剪运行了六个 `vnclip.wi`、`vnclip.wv` 和 `vnclip.wx` 程序。
* 无符号饱和运行了十个 `vsaddu.vi`、`vsaddu.vv`、`vsaddu.vx`、`vssubu.vv` 和 `vssubu.vx` 程序。
* 分数乘法和算术右移操作运行了十个 `vsmul.vv`、`vsmul.vx`、`vssra.vi`、`vssra.vv` 和 `vssra.vx` 程序。

在图中，运行 `pytest tests/test_riscv_vector_tests.py -k integer_corner_multiply_shift` 以检查每个乘法和移位程序中所有 96 个 Spike 结果，并与精确的有符号算术进行比较。这涵盖了最小时间、极端移位以及 e64,m1 和 e8,mf8 下的所有四种舍入模式。使用 `-k integer_corner_unsigned_saturation` 进行相应的无符号检查。

每个手动分派的向量任务都会拥有自己的并发组，并且会跳过常规的集成测试工作，包括代码检查、快速的 Python 测试等，无论是形式验证还是综合，即使选择了 `reprove` 也是如此。每个分派任务都会从其运行 ID 中抽取一个 DDR 种子。重新运行失败的任务会重复执行相同的操作。完整的运行会将共享镜像、共享向量模拟器以及分片工件保留 14 天，这样在最后一次分片运行完成后，报告和重新运行的操作就可以使用相同的镜像。其他运行则只会将共享镜像保留一天。在有效期结束后，查看已提交的提交，并运行 shard 摘要中的命令。

[每周工作流程](../.github/workflows/rvv-weekly.yml) 每周六 UTC 时间 03:17 请求相同的完整活动。一次运行必须涵盖所有 9,051 种不同的宽度和分割对。收集器会检查合并后的姓名和资料摘要，以与完整的墙时间资料进行对比。在每种宽度下，需要全部 665 个推箱子组件，以及该选择之外的 1,146 个浮点拆分组件，使得浮点组件的总数达到 1,243 个。

每个单独的形式、切片、加密或完整活动分片都使用了一个四线程模拟器。相同宽度的分片共享一个构建文件。单个分片在本地构建。每个分片都会检查可执行文件和源清单，并一次只运行一个程序。在分片之前，断言必须包含每个宽度下每个表单的 665 个程序，固定加密选择的 8 个程序，或者整个套件的 3,017 个程序。如果分片为空、未命中结果或没有进行断言检查，则任务将失败。每个程序的运行时间上限为 20,000,000 个周期，进程超时时间为 7,200 秒。主要运行和完整运行均遵循上述表格中的限制。切片回放、旋转操作以及加密分片的处理任务具有 90 分钟的内部截止时间、100 分钟的步骤时间，以及 152 分钟的任务运行时间上限。整数角分片具有 60 分钟的步长，并且每个任务的限制时间为 112 分钟。每个任务会预留时间来发布部分结果。

对于每次执行一次、分片并完整运行整个活动的场景，分片摘要会提供 DDR 种子值和本地命令。在镜像失效后，请查看已提交的提交并运行该命令。每个失败或未完成的程序都有一个命令，其 `--test NAME` 表示具体的分割点。

成功的运行会写入 `manifest.json`，其中包含摘要、选定名称、结果、模拟器清单以及套件日志的宽度、模式、部分、DDR 种子以及 SHA-256 哈希值。CI 在将这些文件打包成 `rvv-v<width>-<job-index>.zip` 之前，会先检查种子值以及这些文件的内容。失败的或中断的仿真会保留其结果，并发布可用的诊断信息，包括故障日志。对于每一个未被取消的作业，仍需进行上传操作。

[上传操作](../.github/actions/rvv-upload/index.js) 会将其 SHA-256 哈希值与已提交固定的 `actions/upload-artifact` 分发版本进行比对。客户端下载允许有六次 20 秒的尝试机会，在临时失败的情况下，每次尝试之间可以分别间隔 5 秒、10 秒、20 秒、40 秒和 80 秒。如果校验和不符，则立即失败。这个十分钟的步骤还允许每次上传尝试最多持续 140 秒，这样客户端就可以使用自己的 HTTP 重试机制。它会直接发送 ZIP 文件，并在识别出网络错误后重复一次传输过程。每次尝试之前，都会对 ZIP 文件进行校验。 CI 需要一个工件 ID，以及一个与原始 ZIP 文件匹配的返回摘要。修复的 PR 加密分片使用相同的清单和上传检查。主战役和完整战役都会检查下载的摘要、每个分片的清单以及所有部件。在主要任务中标记为 `rvv-forms` 的工件，以及在计划或手动分派的任务中标记为 `rvv-complete` 的工件，会合并每个宽度的结果，拒绝重复、缺失或不一致的程序标识，并记录提交信息、工具以及模拟器的输入。 A rotation 会将其选定的权重与 `fixtures/rvv_ci_profile.csv` 中的源权重进行比对。

快速的 Python 测试在 VLEN 为 128 和 256 时运行 Spike 样本。所需的参考作业会检查完整的库存、每种形式的源权重以及所有在 VLEN 为 128、256 和 512 时的旋转切片。本地 cocotb 样本需要 `FROST_RVV_TESTS_RTL=1`。`FROST_RVV_TESTS_VLEN` 选择其向量长度。


原始的浮点执行方式采用每个指令组模式和一个生成器进程，以及 VLEN。这些结果描述了该生成的操作数数据。在 `-split=1000` 时刻，cocotb 为每个宽度下的 101 种浮点形式分别运行了一个完整的程序。在具有活跃元素的分割中，第一个分割的位长为 128 位，中间的分割位长为 256 位，最后一个分割的位长为 512 位。在该套件的普通 `-split=10000` 模式下，cocotb 运行了由指令组选择的 50 个程序，其中 30 个程序的位长为 128 位，而位长为 256 位和 512 位的程序各为 10 个。这些组涵盖了算术运算、融合运算、除法与平方根计算、估计值处理、最小/最大值处理、符号注入、比较、分类、合并与移动操作，以及包括 FP16 在内的各种转换、简化与扩展算术操作。两个选项中都排除了 bfloat16。

##### 重新生成循环曲线

对于使用 `--cycle-profile` 进行独立运行的情况，仓库中包含了一个经过 [循环剖面](fixtures/rvv_ci_profile.csv) 校准的版本，该版本是基于一个已部署的 [单次执行](https://github.com/twosigma/frost/actions/runs/44490257076) 版本生成的。要重新生成该版本，需要从一次成功的完整运行中提取 `rvv-v*` 相关文件。同时，需要分别保存每个分片的 `results.jsonl` 版本，以便计算其运行速率。使用运行的修订版本和匹配的霜镜像，为每个 VLEN 生成源目录。

```bash
for vlen in 128 256 512; do
    ./scripts/frost.py run python3 tests/test_riscv_vector_tests.py \
        --rtl --list --vlen "$vlen" --workdir "profile-v$vlen" > /dev/null
done
```

对于每个程序，从 `tests/test_riscv_vector_tests.py` 中的 `cycle_weight(path, vlen)` 获取其源权重，其中 `path` 指向 `profile-v<VLEN>/stage1/<name>.S`。

对于仅源数据更新的情况，根据当前版本生成汇编文件，并附带相应的霜冻镜像。重新计算受影响的一行数据的 `source_weight` 值。经过校准的列会记录所承载的测量数据。

1. 每个表单和 VLEN 使用一个断言式的托管结果。对于每个分片，`shard_rate` 是 `cycles` 之和除以 `wall_seconds` 之和。对于每个结果，让 `u` 成为 Python 的 `round(wall_seconds * shard_rate)`。按照以下列顺序编写其 VLEN、名称、测量周期、`115 * u`、`150 * u` 以及源权重。
2. 带有空 `form_weight` 存储的行存储了原始的 `cycles`，用于额外的测量分割。要刷新这些计数，请使用托管运行的 `FROST_DDR_MODEL_SEED` 以及 `--rtl --simulator native --vlen VLEN`、`--test NAME` 和 `--results-jsonl FILE`。对于每一个通过断言检查的分割，找到相同 VLEN 的托管行，并生成其名称（最终连字符前的名称）。记录该分割的 VLEN、名称以及测量的周期数。其 `shard_weight` 是 `host.form_weight * split_source_weight // host.source_weight` 和 `host.shard_weight * split_cycles // host.cycles` 中较大的一个。最后两列保持为空。
3. 将 `tests/fixtures/rvv_ci_profile.csv` 按照列标题和 LF 行结束格式进行编写。先按数值型 VLEN 排序，然后按程序名称排序。在刷新校准信息时，需从托管行中验证每个宽度的 `selection_sha256` 值以及循环总和，之后再将这些值更新到 `tests/test_rvv_ci.py::test_ci_profile_matches_hosted_selection` 中。

该套件在读取程序的权重之前就选择程序名称。已记录的名称即使执行时间发生变化，其权重仍然保持不变，因此过时的配置可能会产生不均匀的作业结果。过时的名称则不会被纳入选择范围。如果没有行，则使用该形式的规模作为 VLEN 的值。如果拆分操作既没有行级规模也没有表单级规模，则分片操作会失败。零字节配置文件对每次拆分操作都使用源估算值。

### `test_vector_reference.py`

在 `sw/apps/vec_*` 中构建用于 Spike 的向量上升程序，并运行它们：每个程序包含 128、256 和 512 位，而 128 位的构建则适用于 256 和 512 位的 Spike，此外还有不包含 Zvfh 的 `vec_dot_fp`。每个程序都会自我检查，并输出 `<<PASS>>`。同样的程序也会为 FROST 构建相应的向量上升程序，并输出其普通的 `Makefile`。在 Spike 上出错的程序问题出在核心部分，而不是向量处理部分，因此这个程序可以在 Fast Python 任务中运行，不需要使用向量处理硬件。

```bash
./scripts/frost.py run pytest tests/test_vector_reference.py -v
```

该注册表会在每个向量长度上运行向量程序，例如 `vec_<program>_v<VLEN>`、`./scripts/frost.py cocotb vec_smoke_v128`（`VLEN` 128、256 或 512）。`vec_smoke` 和 `vec_vsetvl_test` 会检查 `vlenb` 并从经寄存的宽度计算出预期结果。该烟雾测试仅允许陷入在其明确的非法指令下，并在重新配置后检查 `vl`、`vtype`、`vstart` 以及可写的目标。配置扫描则分别检查三次写回操作。其监控程序需要立即分派任务，同时让即时源准备好，直到 x19 生成器完成且仍处于 ROB 状态。

`vec_smoke`、`vec_ldst`、`vec_string`、`vec_dot_int`、`vec_dot_fp`、`vec_crypto` 和 `vec_zvbb` 是命令行输入项。扩展的 Cocotb 通过 BRAM 运行 `vec_smoke_v128` 和 `vec_zvbb_v128`。完整的字符串扫描使用了上述列出的常规 CI 分区，包括 `./scripts/frost.py cocotb vec_string_aligned_copy_v512`。向量加载和存储操作在低 BRAM、设备窗口、Svpbmt NC/IO 页面以及缓存的 DDR 中执行，因此需要像标量访问一样，在缓存的 DDR 之外进行自然对齐。由于 `vec_ldst` 在其静态数据和堆栈缓冲区中进行了未对齐的向量访问操作，因此 `vec_ldst_ddr_v128`、`vec_ldst_ddr_v256` 和 `vec_ldst_ddr_v512` 会在 DDR 层上运行 `vec_ldst`。使用向量扩展构建的程序会将其静态数据和堆栈数据都缓存到 DDR 内存中。

`vec_engine_v128` 和 `vec_engine_v256` 测试平台各自发射 600 条整数指令。在每次发射之前，引擎必须处于空闲状态，并且在 500 个时钟周期内恢复到空闲状态。之后，测试平台会将所有 32 个向量寄存器与参考模型进行比较。

向量程序在 BRAM 轴上会一次选择 `vec_dot4_v256` 和 `vec_dot4_disabled_v256`。其算术和加密组会同时处理这两个变量。而 `vec_dot4_v128` 和 `vec_dot4_v512` 的变体则仅适用于 CLI 环境。所有启用的测试都会将整个寄存器镜像缓存在 DDR 中。他们检查了 `Zvdot4a8i` 打包字节点积的所有七种编码方式（以前称为 `Zvqdotq`），包括混合符号 vv 的两种源顺序、所有 e32 组、掩码和尾部策略、环绕处理、`vstart` 以及精确的非法陷入情况。手动计算得出的和则涵盖了字节的极端值、通道顺序以及 m2 处的累加器溢出情况。每种编码还必须以 SEW 8、16 或 64 陷入，同时设置 `vill`，在 VLMAX 处重新启动，并且 `mstatus.VS` 处于关闭状态，这样 `vstart` 和目的地保持不变。未对齐的 m2、m4 和 m8 组也会陷入。将 v0 作为源地址的掩码指令会陷入，而未被掩码处理的指令则能够成功执行。一个空的向量会清除 `vstart` 而不进行写入操作，一个点表示向量状态为脏态，而集合 `vxsat` 则保持设定状态。在 m1 和 m4 处，累加器可以别名向量源或两者。对 v0 的未屏蔽写入操作必须成功。陷入点指令时，掩码写入操作必须陷入点指令，并保持整个目标组不变。对于 m8 中的 `vdot4a.vv` 和 `vdot4aus.vx`，机器计时器扫描必须记录点指令以及后续指令中的 `mepc`。该测试确保进入时 `vstart` 为零，返回后每个字都会累积一次。单独的 `csrw vstart` 情况从元素 1 开始，一个元素进入第二个寄存器，最后一个元素以及 `vl`。空情况使用 `vl = VLMAX - 1`，因为从 VLMAX 开始陷入。每个案例都会检查预启动和尾随哨兵、活动总和以及已清除的 `vstart`。`vec_dot4_disabled_v256` 使用带有 `FROST_VECTOR_DOT4=0` 的 BRAM 进行检查，并确认所有七种编码都未触发陷阱。所有四个测试都拒绝了保留的无符号/有符号 vv 字。在启用 VS 且 `VECTOR=0`、`id_stage` 的情况下，无论使用哪种掩码设置，这些词都会在这两个位置被拒绝。`vec_mul_lane` 检查固定的延迟以及每种符号组合下的所有 65,536 个字节对。`vec_operand_widths` 则涵盖了向量配置所能产生的范围之外的所有 v 类型和长度。 `vec_unit_memorder_v*` 测试包括依赖点累积以及冲刷操作，同时还会在提交工作耗尽时执行冲刷操作。

`vec_dot4_q4_bench_v256` 仅适用于 CLI 环境。该固件还支持 512 字节的 VLEN，并选择在该宽度下使用的 32 输出共享面板内核。已经寄存的 256 字节 VLEN 情况下，系统会使用缓存的 DDR 内存来运行两个 [4 位打包内核](../sw/README.md#packed-4-bit-kernels)，并将它们与某个标量参考值进行比较，然后打印出它们的循环次数。无需固定的循环次数。使用 `FROST_Q4_KERNEL=both` 可以比较两者：如果 `auto` 选定的内核在任一时间矩阵上花费的时间超过了其他内核的 17/16，则比较失败。`FROST_DOT_FP_PAIR` 选择硬件架构，而 `FROST_Q4_KERNEL` 则选择要测试的内核。

`vec_dot_macs_v256` 和 `vec_dot_macs_v512` 仅用于 CLI 环境。它们会报告 [每周期可用的 MAC 地址数](../sw/README.md#useful-macs-per-cycle) 对于 Q4_0 和 Q8_0 的情况，以及 Q8_0 的激活状态。同一个程序在两种宽度下都能正常运行。代码存储在 BRAM 中，而矩阵和结果则存储在缓存的 DDR 中。每次调用都会将每个输出结果与一个标量引用进行比对，并验证乘法操作和打包点的计数是否正确。不存在速度阈值限制。

`vec_integer_test_v128`、`vec_integer_test_v256` 和 `vec_integer_test_v512` 条目分别分派了 149 种整数、定点、掩码和排列指令形式，这些指令形式不涉及向量内存，通过标量移动来读取寄存器镜像，并且保留了某些指令形式，其中一种指令形式紧接在合法指令形式之后，因此分派系统可以自行判断其合法性。每个被保留的表单都必须在自己的处理器上陷入。常见的 `vmv.s.x` 情况需要在任何非零重启时进行一次精确的陷入操作，并检查每个目标字。`test_vector_reference.py` 则检查在 Spike 上所有三种长度下的预期镜像。在 VLEN 为 128 时，它还会翻转一个预期位，并要求程序失败。整数和浮点程序都保留其原始镜像，并添加在每个寄存器中变化的输入，适用于那些不会改变所有字和标志的情况。每个格式至少需要一个区分结果或标志。新的镜像能够检查寄存器状态，并采用整数计算方法来获得精确的结果，包括累加器的初始值在内。Spike 控制机制省略了整数平均值的计算，并增加了 FP 加法操作，以确保这些检查能够检测到被跳过的操作。

使用 `./scripts/frost.py cocotb <key>` 运行以下无应用程序的基准测试。每个键都需要其命名的参数来生成 XML 报告。单元测试 F 会进行全部六次测试，且覆盖率符合要求。

| 关键 | 直接检查 |
| --- | --- |
| `vec_cfg_unit_v128`, `vec_cfg_unit_v256`, `vec_cfg_unit_v512` | 所有三种 vset 形式、`vtype` 的 256 个低字节、所有保留位、所有立即型 AVL 以及从零到两倍 VLMAX 的所有寄存器 AVL，再加上高位的探测。在 CSR 文件处理 `rd=x0` 之前，需要检查 `vill`、类型、x0 选择、VLMAX 以及 VL。 |
| `vec_fixed_lane` | 在 SEW 8 中，每种二进制运算的每种 `vxrm` 模式下，共有 65,536 对字节数据。同时考虑了进位和借位设置。剪辑使用的是双发射度源数据。更广泛的边界包括所有有效的缩放和裁剪偏移、半邻居、有符号限制、乘法饱和以及扩展。在发布后，需要检查每个完整结果以及时钟后的第四个饱和位，包括流中的间隙。 |
| `vec_div_lane` | 在 SEW 中实现了带有扩展操作数的有符号和无符号除法及余数运算，操作数范围从 8 到 64。同时考虑了精确的变量基数-4、2 的幂次方特性以及快速路径的延迟时间，还考虑了 SEW 最坏情况下的循环时间限制、67 位的高除数阈值、所有状态下都能进行的中途复位功能，以及即时重用功能。 |
| `vec_ordered_sum` | 交替使用原生 FP16、FP32 和 FP64，并实现 FP16 到 FP32 以及 FP32 到 FP64 的求和运算。同时，在每个宽度上连续循环进行相同宽度的加法运算，检查溢出情况，并在运算过程中立即复位结果。将每一步运算结果与 SoftFloat 进行比对，涵盖所有五种舍入模式，包括有符号零、NaN 以及相等的情况。在启动之间暂停，反馈每个观察到的结果，并检查返回的标志的状态。扩展请求会保留其操作数，直到它们返回，而相同宽度的请求则会在启动后立即更改操作数。浮点运算执行器会检查最终的硬件标志状态。 |

将 `FROST_VECTOR_NEGATIVE_CONTROL=1` 设置为相同命令，以要求故意的不匹配。这些设备会翻转预留类型的 verdict、饱和位或扩展无效标志，或者提前报告除一循环。每次这样的运行都应失败其比较。[零前导证明](../formal/fp_pipe_lzc.sby) 的运行与 `./scripts/frost.py formal --target fp_pipe_lzc` 分开进行。

直接的 `vcompress.vm` 情况涉及两次完整的寄存器写入操作，其中目标地址与掩码源或数据源共享，且 v0 作为目标地址。这些操作会检查两个写入地址、字节掩码以及每个寄存器。

`vec_integer_exec_v*` 引擎测试平台比较了使用相反向量、掩码和标量操作数的基础向量形式以及 Zvkt 所涵盖的 Zvbb 形式的完成时间。他们分别针对 SEW、LMUL 和舍入模式，对所有寄存器、尾随位、非活动元素以及饱和度等指标进行了比较，并将这些指标与元素模型进行了对比。在 `integer_families` 中，有八种情况会经过一个减少的种子值，操作数在 `v31` 中作为掩码输入或掩码目标。这些操作数在 LMUL 2 时仍然占用一个寄存器。常规求和和扩展求和的起始值都是 5，并且在寄存器边界处分别增加 7 和 11。对于缩放移位和缩小剪辑，有向情况使用源宽度 `w`，以寄存器形式存储 0、1、2、w−1、w、w+1 和 2w−1 这些计数，以及适合五位数的直接形式子集。他们会检查所有保留的奇偶性、连等式以及相邻的可表示余数、有符号和无符号的剪辑限制，还会检查每个 `vxrm` 对应的 `vxsat` 的饱和贡献。一次一位的移位只允许余数为零或一。饱和加法和减法通过 SEW 64 处理极限的双侧情况，包括那些不可能缩小的宽度。`div_pool_4x` 情况会检查带符号的最小除法以及以−1 为余数的除法，使用向量和标量除数，适用于 e64，包括 VLEN 128。 `packed_carry_and_extension` 测试会检查所有 84 种编码方式、掩码模式以及不同元素宽度组合下的结果。其中，每个 VLEN 组合都会被逐一进行测试。该工具可以检查精确的写入次数、空闲周期数、字节启用状态，以及所有寄存器的值。此外，该工具还会在 v0 中生成掩码结果，并且能够识别那些与结果高端部分重叠的窄输入数据。 `fixed_beat_stream` 测试比较了打包操作的传输拍数、活动字节数、每传输拍的饱和情况以及最终寄存器内容。它包括了空体和重新启动体、源重叠、掩码饱和，以及一个短移位操作之后进行的分数乘法操作。 `vec_unit_memorder_v*` 程序还会检查打包的饱和值、寄存器收集、加载、存储、浮点运算以及加密操作之间的依赖关系。

在 `vec_unit_memorder_v*` 中，`test_integer_write_order` 会检查已排队的配置，每个启用的字节以及每次写入时的饱和标志，这些都会与 Python 整数模型进行比对。长时间的等待会使单元处于忙碌状态，同时有七条指令进入发射队列，这是在当前背压条件下最可行的解决方案。后续指令会重用目标地址，因此仅通过最终的寄存器转储可能无法发现错误的结果。该测试会检查这些情况。

- 进位与借位指令在单次写入操作中更新从位 0 到位 64 的各位。最后一个字节必须保留其前七位。将 127 和 128 进行进位运算后，必须将原始的进位位写回 `v0` 中。后续的三元素操作仅写入低字节。
- 第二次发射是在第一次发射的结束阶段进行的。三次连续的扫描分别产生了 63、64 和 65 个元素的压缩数据，然后进行一次滑动和收集操作，以读取最后一个元素。
- 该乘法操作会写入 `v30` 和 `v31`。在进行比较之前，必须使用 `v31` 中的新种子值，之后才能将那一行转换为打包掩码。
- 每次额外的传输拍都能使第一次读取的数据比之前的数据更接近目标值。一个 e8 产品可以更新 e64 累加器中的七个字节。在 VLEN 为 512 的情况下，测试涵盖了转发过程中的第十个时钟周期，以及第十一个时钟周期时的第一次寄存器堆读取操作。
- 所有 16 种 OP-VE 形式都会依次写入相同的目标地址。打包的点、完整移动以及加密操作也以非零状态重新开始。
- 定点运算情况会使用所有在四种尾位和掩码策略下都支持的 SEW 和 LMUL 组合。交替掩码会禁用奇数元素。双元素组使用不同的长度来暴露被掩码的元素和尾位。FROST 即使在策略允许更改的情况下，也能保留不活动的字节。四个传输拍的剪辑产生了相同的字节，且饱和标志交替出现。在分数乘法之前插入一个最小值，使得饱和出现在最后一个传输拍上。通过减少一个元素来缩短相同的操作，就可以消除这个饱和标志。

`test_integer_reset` 中断了十一种在复位时同时发生的活动。其中包括繁忙的通道、四个同时产生的余数结果、最后一次掩码比较、饱和的分数乘积、点累积、 Reduction 操作、Gather 操作、部分压缩的行、前缀和、部分组装的进位掩码以及 SHA-512 算法。复位后的三位进位掩码必须丢弃之前的数据字节。该测试会检查复位后发生的意外写入、完成操作以及 CSR 效应，然后重新使用标签和目的地。寄存器堆本身没有复位功能。

`test_integer_restarts` 会遍历每个支持容量下的活跃起始索引，适用于整体移动、打包点、无进位乘积以及 OP-VE 操作。OP-VE 位置的排列是四个元素的倍数。该遍历过程会在每个位置改变操作方式。对于每个有效的全移动操作，它使用该索引之上最小的合法 LMUL 值，同时要求 VLMAX 也大于该索引。该移动操作仍然必须到达其寄存器组的末尾。所有全移动操作涵盖了每一对合法 SEW 和 LMUL 组合下的所有四种策略。该测试还检查了空的身体情况，包括那些 `vl` 大于传输长度的完整动作。在 VLEN 为 128、256 和 512 的情况下，共有 3,954 个有效起始点，以及 172 个空的情况。

同样的测试会检查 `vcpop.m` 和 `vfirst.m` 在 e8,m8 的最大长度下的状态。掩码可以选择寄存器的第 63 位、第 64 位，或者最后一位。对于 `vmv.x.s`，当 `vl` 为零时，其低位元素仍然决定了有符号结果。该测试在每次移动时交替使用不同的符号，每个元素宽度都进行一次检查。这三种宽度共检查了 2,016 个标量结果。

`test_integer_spike` 将混合整数规划与项目镜像中的 Spike 库进行比较。它会打乱所有 22 对 SEW 和 LMUL 元素，并插入依赖项、掩码操作、排列、简化以及加密操作。在每种情况下，进位或借位掩码都会替换 `v0` 或源代码的低寄存器。一个依赖指令会读取结果。这些组指令也可以多次读取前面的结果，广播其中的一个寄存器或覆盖它，具体取决于每个操作码所允许的情况。每条指令都明确指定了向量边界和舍入模式。该参考机制允许对以非零起始值接受的形式进行算术重启。它在每条指令之前清除 `vxsat`，以隔离该指令的标记。

每条指令执行后，Python 模型和 Spike 必须就所有 32 个向量寄存器 `vl`、`vtype`、`vstart` 和 `vxsat` 达成一致。该单元已启用的写入操作会与 Spike 的结果进行比对，同时还会检查相应写入操作的饱和情况。存储操作则用于验证最终的寄存器状态。活动日志统计了来自预指令掩码的输入元素。`empty`、`full` 和 `mixed` 的计数分别描述了没有启用元素的预定义体、所有元素都启用的体，以及部分元素被启用的体。进位和借位输入则分别进行统计。差分程序使用未受干扰的策略。定向测试会使用所有四种策略，并分别检查打包点扩展功能。

默认的程序种子为 `0xf057 + VLEN`。要重新执行一个或多个种子，请提供用逗号分隔的十进制数或带前缀的整数列表。这样可以独立于模拟器初始化种子来选择输入数据和指令。

```bash
FROST_VEC_INT_SEEDS=0x1270000,0x1270001 ./scripts/frost.py cocotb vec_unit_memorder_v256 --testcase test_integer_spike
```

对于全部 46 种乘法、MAC 运算、打包点运算以及简化形式，各个单元测试平台会检查连续的通道启动、标记写入地址以及字节使能，包括分数组、重启边界以及合法重叠情况。这些分池案例引发了四次连续的发射，每次发射的步长都是连续的，且步长以 4 为基数进行计算。它们需要所有四个通道在相同的周期内返回，从启动通道开始，记录每个结果，直到被选为缓冲区的元素被清空为止，然后将所有寄存器与元素模型进行比较。 `mask_unit_64b_stream` 比较每个已经寄存的写入地址和打包掩码前缀的字节使能位，`viota.m` 和 `vid.v` 则负责处理被屏蔽的传输拍、部分传输拍以及寄存器交叉的情况。在第一个空闲周期中，从全一掩码 `viota.m` 开始，将零掩码 `viota.m` 设置为初始状态，然后检查这对目标地址之后的状态。 `reset_before_arithmetic_write` 通过复位该池来清除其中存储的一到四个结果，然后取消一个饱和产品。它负责处理一种经过掩码处理的 narrowing 操作，以及一种就地进行分数乘法运算的操作。-257 这个数值在每种舍入模式下都会变成-128。只有 RDN 和 ROD 能够实现饱和状态。

`vec_vrf` 和 `vec_vrf_3w` 子板以 `unwritten_reads` 开始。在 HDL 评估之前，时钟和写入使能引脚被设置为低电平，以确保这些行在定向写入之前不会被写入任何数据。每两个或更多读取器组成的子集会在一个周期内处理同一个未被写入的数据项。期望值来源于子集中最编号较低的端口进行的单独读取。最后的一字节冲突检查了写入端和下一个端的可见性，而所有其他字节仍然未被写入。

`vec_engine_split_v*` 发射的测试会覆盖下一条指令的设置，并进行比较写回操作，同时检查较早目标与掩码依赖关系。`reduction_handoffs` 会针对所有 16 对元素宽度，对较早的减少操作进行最后的读取操作，或者针对每个新的宽度，对乘法操作进行最后的读取操作。它会检查精确的写入周期、启用的字节以及带有部分掩码和空掩码的值。在测试平台填充寄存器堆之前，`first_equal_reads` 会检查寄存器的 `vxor`、`vsub` 和 `vssub` 与自身之间的比较结果，包括饱和输出情况。它确保 `vfsgnjx` 清除所有符号，`vmflt` 清除所有活跃的掩码位，而 `vclmul` 则保持所有奇数位不变。它还使内存端的写入端口处于空闲状态，并检查启动过程中该写入器存储内容的副本是否一致。另外两例表明，对于 `vnmsac.vx`，该旧地址相当于 `vs2`，其乘数为一，而对于 `vghsh.vv`，该地址则相当于 `vs1`。两者的乘积必须等于零。运行 `FROST_RANDOM_START_SEED=12345 ./scripts/frost.py cocotb vec_engine_split_v256 --testcase first_equal_reads` 以测试独立的功率上升数值。

掩码寄存器逻辑指令每周期处理 64 位打包数据。引擎测试会针对所有八种操作，以及 `vmmv`、`vmclr`、`vmset` 和 `vmnot` 的别名，在每次 VLEN 操作时与位运算真值表模型进行比对。它们涵盖了源/目标重叠部分（`v0`）、每个传输拍的重新启动和结束边界、空体、部分字节以及随机间隔和操作数。对于非空体，完成周期必须等于传输拍的数量加上一个固定的开销。 `vstart` 之前的位以及尾部位会被保留。根据目标地址的“始终不区分尾部位”策略，无论 `vta` 的值如何，保留尾部位都是允许的。

`first_mask_logic` 检查内存端的写入器在启动后是否能够继续工作。在测试平台加载任何寄存器值之前，它会检查 `vmset.m v0` 的活跃字节以及针对不同源数据的全长度相等源操作。每个操作需要四个周期，再加上每个 64 位传输拍的一个周期。要以固定的功率提升状态进行重放，请运行 `FROST_RANDOM_START_SEED=12345 ./scripts/frost.py cocotb vec_integer_exec_v256 --testcase first_mask_logic`。

`vec_mask_unit` 和 `vec_red_unit` 将运行结果与标量模型进行比较。`mask_unit_reset_midstream` 和 `red_unit_reset_midstream` 会插入无效步骤，这些步骤具有不同的操作以及设置了第一步标志，然后以继续运行的模式进行复位。它们通过复位以及新指令的结果来检查输出的有效性。

`vec_fp_test_v128`、`vec_fp_test_v256` 和 `vec_fp_test_v512` 分别针对 SEW 16、32 和 64 架构进行了 100 种寄存器镜像情况的测试。每一行测试都会选择一个不同的 vtype。程序通过标量转移来读取寄存器镜像，并在每条指令执行后检查 `fflags` 的值。有向情况涵盖了 f-寄存器标量操作数、`vfmv.f.s` 的封装、`vstart`、仅激活的标志以及它们相对于 `fflags` 的清除、VS 的污染、`vfmv.f.s`、FS 的更新、由提升的向量标志引起的 FS 更新，以及保留的宽度和几何结构。他们还检查了以下情况：当向量再次引发 NV 时，向量会污染 Clean FS，而精确加法则能保持 Clean FS 和 sticky NV 的完整性。标量 FP CSR 的读取会保留 Initial 和 Clean 状态。即使数值没有发生变化，写入操作仍会污染 Dirty 状态。 `test_vector_reference.py` 会检查在 Spike 上，所有三种长度下的预期镜像、标志以及文件系统状态。它还要求在 VLEN 为 128 时发生失败，且有一个预期位出错。被屏蔽的 `vmfne.vv` 和 `vmflt.vv` 会将其各自的谓词 `v0` 写入，并附带一个部分的最终掩码字节。这些案例检查了活跃的静默值 NaN、被禁用的信号 NaN、未改变的掩码位，以及 FROST 对相邻尾位位的保留。

在 VLEN 256 的情况下，有四个明确的 cocotb 选择器用于检查指令内部的 FP 预取操作。使用 `FROST_VEC_FP_ROLLING=0` 执行一次操作，然后使用 `FROST_VEC_FP_ROLLING=1` 再执行一次操作。默认设置为 `1`（在标量或非 256 位向量内核上自动关闭门控）。在调用 Verilator 之前，运行器会拒绝空值、无数据、冲突的数据以及非数字设置。`test_vec_fp_rolling.py` 会检查这些被拒绝的设置。它还详细介绍了 `cpu_ooo` 内核的默认设置情况，以及显式预读、端口共享以及针对没有相应硬件的内核的 BF16 预读覆盖机制。默认情况下，需要采用干净的自动门控机制，而每次显式覆盖则会产生一个错误。

* `vec_fp_random` 负责检查 SoftFloat 的结果、写入脉冲、归还所有权、保留掩码和尾部信息、确定启动日期以及设置完成标志。它会处理分数组和整数组、边界长度、交替的空对、首次和最后一次活动的掩码，并在执行接口处重新启动。预期的通道延迟包括接口寄存器。原生 FP16/32/64 类型的乘加操作需要九个时钟周期，而扩展操作则需要十一个时钟周期。检查器在最终传输拍时跟随源代码的发布，此时求和单元已启用。即使较晚的结果超过了某个数值，它仍然与所有者的写入内容相匹配，然后按顺序检查完成情况。
* `vec_fp_roll_stall` 通过其匹配的发射来降低通道的就绪状态，并检查最后一对数据的取消和保留。第一对数据在接受后会发出四个时钟。双对数据的预读还需要一个时钟来进行提取。当短组需要下一个数据时，会出现停顿，这迫使系统重新分配地址。该测试会检查传输拍的重新启动以及连续通道的启动情况。四通道重叠测试平台则会测试一段简短的 FP64 加法操作，随后是独立的 FP32 和 FP64 最小、最大、符号及类别运算。
* `vec_fp_refill_identity` 仅在消耗数据时才会扰动响应，并检查否决权、新读取、有序求和以及依赖性减少。使用独立的求和单元时，取指下一个寄存器会与反馈过程重叠。将 `FROST_VEC_SUM_UNIT=0` 设置为检查串行路径。
* `vec_fp_roll_unit` 使用已提交的向量队列和物理 VRF 来检查在重定向过程中完成的寄存器掩码、最终写入操作以及标志。另外还有四个种子单元，每个单元可以退休 1,024 次混合浮点运算和 128 次延迟加载操作。检查器按照发射顺序、源值、每个元素的结果、标志、字节写入、待处理状态和队列清空来进行处理。

在 CPU 和 Spike 的比较中，`vec_fp_transcript_v256` 在 VLEN 为 256 时运行 `sw/apps/vec_fp_transcript`。程序记录了每次掩蔽操作后的完整目标组，`fcsr` 和 `vstart`。第二次迭代时，种子值设为 DZ，并运行相同的三条指令，但不使用屏障。 `test_vector_reference.py` 中的 Spike 测试会检查在 VLEN 为 128、256 和 512 时的通过情况。

在 VLEN 为 256 的情况下，还有四个选择器在 `vec_unit` 上运行 `test_vec_dot_fp_pair`。`vec_dot_fp_pair` 允许打包点、浮点运算和组形式共享寄存器堆端口，同时禁用浮点预取和 BF16 操作。`vec_dot_fp_all` 则启用端口共享，允许进行普通的浮点预取和 BF16 操作，同时禁用 BF16 预取。CI 在单元测试 J 中同时运行这两种操作。本地 `vec_dot_fp_serial` 控制器运行与 `vec_dot_fp_pair` 相同的程序，但使用独占端口。`vec_dot_fp_pair_sum` 则使用 `vec_dot_fp_pair` 参数，并添加 `-DFROST_VEC_SUM_UNIT=1` 作为独立的求和写入所有者。按顺序执行发射操作，为每个浮点指令寄存、存储相关数据以及设置标志位，使用 SoftFloat 来处理浮点结果，并采用精确整数模型来处理 BF16 数据。

- 十四个有指向的程序每次只会引发一个寄存器冲突或一次重新启动。每个程序会运行两次。在成对构建中，第二次运行会清除十个程序中可能合并的活跃对。这些检查会识别出那些会合并或发射指令的指令。
- FP 指令在活跃的对齐后面等待，一次使用不同的寄存器，两次使用存在冲突的寄存器。事件 0x029 必须计算最后两种情况下的等待时间，而不是第一种情况。
- 在陷入的期间，较晚的指令会被处理，而浮点运算结果则会在等待写入端口的过程中等待。程序随后会在非零的 `vstart` 处重新启动一个点，该点必须在不共享的情况下运行。
- 九个程序使 FP 指令的时钟延迟了与周围点相对应的时钟时间。它们遇到了被保留的点、在 32 时钟限制时发出的点，以及在该限制被保留时开始的加载操作。至少有一个已完成的写入操作必须进入队列，且最多只有两个操作可以等待。
- 单个点会阻塞第一次发射，持续 15 个时钟周期。FP 指令可以在 2 到 14 的偏移位置进行连接。测试平台会清除这 13 个偏移位置，以及两个单独的控制点。如果启用了预读功能，那么一个乘法操作之后紧接着的 FP 操作将无法在 5 到 14 的偏移位置进行连接。在第二个点或加载指令的位置上，它必须连接所有十个偏移量。
- 第一个 FP 操作在+4 处启动。转换过程使用了 16 个双通道传输拍。这两种传输形式在 VLEN 为 256 的情况下，使用了八条通道的传输拍。如果不进行提前读取，那么三次回填每次都需要三个时钟的时间，而扩大空间则需要四个时钟的时间。一个依赖的跟随者会等待写回操作，需要额外增加十个时钟周期进行转换，九个时钟周期用于 FP32 乘法累加操作，或者十一个时钟周期用于扩展乘法操作。一个连接的指令则始终会回填并保留该对数据，直到写回操作完成以及任何标志脉冲的产生。测试平台还会检查前两个连接偏移的丢失读取许可。
- 在 `vec_dot_fp_all`、`vfwmul.vf` 中，`vfmacc.vv` 会提前读取数据，而 BF16 操作会在每个点之后进行累加，无论是否存在依赖关系，并且需要进行完全冲刷。`vfwmul.vf` 或 `vfmacc.vv` 会在第一个点出现时加入该点数据。而 BF16 操作则永远不会加入该点数据。
- 四十个随机程序将不同的存储形式与其他算术操作、加载、存储和冲刷操作混合在一起。如果它们没有在一条实时浮点指令旁边遇到一个连接、一个点和一个组形式，同时也没有遇到一个延迟的浮点写入、该延迟的限制、一个内存命令和一个冲刷操作，那么这些程序就会失败。当这些功能被启用时，BF16 会参与其中。

在 Yosys 仿真中，`test_vec_unit_four_state.py` 运行 `vec_unit`，在复位后每个寄存器都是未知的。单字写入会留下未知的数据字节，而打包的点位会累积到那些没有指令写入的寄存器中。对写入端口 0 的校验必须能够接受这些未知的数据字节。使用普通相等关系的支票的副本必须失败，这表明程序能够生成这样的支票。CI 在综合检查的情况下运行了这项测试：

```bash
./scripts/frost.py run pytest tests/test_vec_unit_four_state.py -m synthesis -v
```

独立的停顿和响应控制仅针对测试适配器进行编译。例如，运行 `FROST_VEC_FP_ROLLING=1 ./scripts/frost.py cocotb vec_fp_refill_identity`。

`vec_unit_memorder_v*`、`vec_unit_offhead_v*` 和 `vec_fp_vmu_v*` 这些寄存器用于检查已退休的向量加载操作，其中 `FROST_VEC_EARLY_LOAD=0` 和 `FROST_VEC_EARLY_LOAD=1` 为默认设置。它们从设计中读取相关设置。当该选项启用时，`test_early_load_write_order` 要求较晚的加载操作必须先被处理，然后再进行写入操作。 `test_write_hold_survives_younger_flush` 和 `test_response_error_while_write_held` 会保留在较晚的冲刷和响应错误期间保持的加载器的写入状态。运行器会执行与 `FROST_VEC_FP_ROLLING` 相同的数值检查。对于 `vec_vmu_v*` bench，使用 `FROST_VERILATOR_EXTRA_ARGS=-GEARLY_LOAD=1` 设置单位的参数。他们还会延迟对随机加载内容的寄存器写入操作，而 `test_overlapping_loads_of_different_widths` 则需要一个较晚的加载内容，该内容属于另一个元素宽度，以便在共享寄存器的较早加载内容之前进行写入。

`vec_fp_exec_v*` 引擎测试平台会将所有浮点运算形式、宽度以及舍入模式与 SoftFloat 进行比较，包括寄存器、尾部元素、非活动元素，仅从活动元素中获取标志位，每条指令会触发一个标志位，而不会触发其他标志位。他们还检查同时进行的两条通道传输、连续的传输拍、每个活跃传输拍进行一次打包写入（在通道非空时，还会进行一次最终写入，用于流式比较和最小/最大缩减操作）、无需通道事务的寄存器范围广播、合法的扩展和缩小别名、求和缩减等操作，并使用实时元素进行复位，随后执行新的指令，同时读取两个 VRF 配置。定向求和涵盖了所有舍入模式、有符号的特殊值、抵消、对齐、平局、次正常数、溢出以及所有不活跃的信号-NaN 种子。在每次有序和无序形式检查过程中进行复位，以确保没有任何部分结果或标志残留在系统中。对于随机比较和最小/最大测试，长度遵循所选的 SEW 和 LMUL。有向比较也会将信号 NaNs 放在非零值之前或掩码之下。对于有限的操作数，需要使无效标志保持为清晰状态。

传输拍数、操作数以及时钟的计数，以及传输拍数和操作数的完成情况，都是独立进行的。当操作数准备就绪时，对于 FP16、FP32 或 FP64 来说，完整的迭代必须间隔 14、21 或 35 个时钟才开始。另外，还有两种特殊情况，它们之间的传输拍数间隔为 4 个时钟。在其他情况下，传输拍中同时处理下溢、上溢和不精确标志，而另一通道则继续处理。交替的掩码检查每个通道的传输拍间隔，这些传输拍是不连续的。较晚的较晚除法操作会在不精确除法完成之前结束，然后等待下一个传输拍请求其通道。该测试会针对每个标签的更新与 SoftFloat 进行比对，并通过两个实时标签进行复位，其中包括一个较晚保存的结果。

在四通道的 VLEN 256 配置中，采用寄存读取方式时，`bf16_narrow_read_ahead` 会检查在 LMUL 1、2 和 4 处的三次连续转换过程中的启动、写入和标记周期。它还会检查被屏蔽的尾部、就地转换以及目标端以 v31 为终点的情况。

在每个 VLEN 阶段，`bf16_context_reuse` 会穿过一个变窄的通道，并采用一个独立的标量-向量扩展 MAC 操作，然后接收两个结果。它会检查通道和指令标志、两种方向上的合法寄存器重叠情况，以及六种操作过程中掩蔽元素和尾部元素的保留情况。

在默认的单位下，当操作数准备就绪时，依赖相同宽度的有序加法在 FP16、FP32 或 FP64 时，每次操作之间的时间间隔为 3、4 或 5 个时钟周期。两个元素的有序扩展加法在两次执行之间的时间间隔为 7 和 8 个时钟周期，其中包括 2 个用于转换，1 个用于重新执行。对于无序求和，在检查任何操作数或掩码之前，引用结构会先构建树结构。它根据寄存器读取顺序、源和目标宽度以及 `vl` 的值来推导结果，从种子值开始。它使用 SoftFloat 算法计算每个节点，或者复制其唯一的活体输入数据。该测试平台会比较操作数序列、写周期、目标地址以及标志位，包括那些仅在掩码上有所不同且结果为零的对。使用 `FROST_VEC_SUM_UNIT=0` 时，两种形式都遵循串行参考方式。而 `vec_fp_exec_sum_v*` 可以显式设置 `SUM_UNIT=1`，并且可以通过名称来运行该测试平台。

每种配置会运行 13,300 个参考案例、900 个有向求和案例、两个 LMUL=8 的扩展求和案例（其中 v15 的最后一个通道中只有一个信号值为 NaN），以及 180 个有向扩展案例，这些案例中目的地组的最高寄存器被 `vs1` 或 `vs2` 占据。这共产生了 86,292 个案例，涉及六种配置，此外每种配置还有 574 个特殊情况。在乘法和累加吞吐量检查中，每个完整的活动组必须连续进行传输拍操作。所有六种执行器配置都支持 RTL 断言，并且会在集成测试环境中运行全部生成的代码。它们会处理法律指令格式、宽度、LMUL 以及舍入模式。边界情况会测试样本长度、掩码、寄存器重叠情况，并以由 VLEN 确定的种子值重新开始处理。

VLEN 256 种子值在 `vfmacc.vf` 中执行半精度舍入边界处理。v8 中的第 10 个元素用于计算 `0x0001 * 0xf003 + 0x0001`。使用 RNE 时，精确值为-8215 × 2⁻²⁴，而使用 NX 时，最接近的结果为 `0x9003`。两种 VLEN 256 执行器的运行都需要参考寄存器的值和标志。名为 `vec_fma16` 的用例检查了相同的输入以及独立 FP16 内核中的完全相同的结果周期。

内核程序还会检查陷入的 OPFVF 异常，这些异常表示 FS 关闭、VS 关闭以及 `vstart` 不为零的情况。在 `vl` 为零或为正的情况下，保留的 `frm` 值 5 到 7 会在 `vfadd.vv` 和 `vfrec7.v` 处引发异常。静态转换、精确扩展、移动、滑动、比较、符号注入、最小化操作，以及类结构和 rsqrt7 的计算，在 RNE 环境下运行时会产生相同的结果和标志。动态情况以及预留的二元和标量提取编码情况会检查一个非法指令陷入情况、`mtval` 中的指令字，并保留目标地址和标志。二元和标量提取情况也会执行合法的邻近编码。常见的 `vfmv.s.f` 检查包括非零重启陷入、零启动插入、空结构体以及保留整个尾部。这两个程序都会检查保存的重启值。在 FROST 中，FP 程序还会在预留和合法舍入模式下比较固定操作和精确操作。所有 17 个处于保留模式的探测装置上，陷入的“Spike 陷入”仍然存在，包括那些移动中的以及已固定的探测装置。同样的指令适用于这两个目标。对于每一个预期的陷入情况，程序都会检查保存的 PC 值、指令、重启值、未更改的标志以及目标地址。其针对特定实现的广播操作会将三个独立的光标溢出值写入 `vstart`，验证截断至 `clog2(VLEN)` 位，并在修改目标或标志之前检查每个非零存储的重新启动陷入情况。这些操作在 VLEN 为 128、256 和 512 的情况下执行。 Spike 省略了 FROST 特定的掩码尾部、CSR 截断以及算术重新启动检查。`vec_ordered_add32` 和 `vec_ordered_add64` 将专用加法流水线与独立的参考 FMA 加法操作与 SoftFloat 进行比较。有方向的带符号特殊值、所有五种舍入模式、每一种相关的对齐距离、舍入平局时保留偶数和奇数最低有效位、两种对齐操作数顺序、两种取消符号顺序，以及从有限到无限的舍入边界补数，每种格式有 60,000 对随机组合。该测试平台在每一个时钟周期内都会检查形式验证的有效性，包括处于待处理状态的气泡和复位操作。`vec_fp_stream` 形式验证目标会检查生产向量形式验证执行器中目标地址和标志的所有权，该执行器具有独立的除法返回功能和有序的指令退休机制。其无限制的证明和二十种可达性覆盖方法，都伴随着 VRF 读取延迟。这些方法包括不相交的启动、较早的较晚结果、从保存的槽位中退出、三个标签、带有两个标签的复位、双槽位写入、缩小转换、合并、两种标量滑动以及累加器转发。另外两项覆盖任务也达到了一个包含 32 个元素的目标环。证明还表明，一次只有一个加法操作在进行中，该操作以之前活跃元素的舍入结果作为输入。它们补充了算术参考案例，通道和加法器的抽象并没有替代它们的舍入、异常或启动间隔检查。这六个流式任务总共有 2,280 秒的可用时间。 `vec_fd_fma` 比较了共享的 F/D 适配器与 SoftFloat 在混合格式、舍入模式、异常值、气泡以及复位方面的表现。其 1,160 个有向案例涵盖了被否定的零乘积、被忽略的操作数中的 NaN 值、每个输入上的所有四个 FP32 上半部分边界模式，以及非对称的七对一 FP32/64 格式运行。 `vec_fp_lane` 结合了算术运算、转换以及流水线式处理下的固定延迟 6 次估算返回，其中包括扩展的算术重入机制，并且在所有三个浮点精度范围内都提供了专用的除法和平方根运算返回。它能够预测返回周期、就绪信号以及下一个就绪信号，还能提供精确的结果和标志。它检查连续的发射，并在每次迭代返回后的第一个周期发出一个 FMA 指令。所有九种扩展操作都在实际操作数宽度处获取其输入和累加器，并且每个操作都在源宽度和所有舍入模式下进行发射。转换过程中，通道和操作数都包含 8 位整数。`vec_fma16`、`vec_fma32` 和 `vec_fma64` 各自进行了 60,000 次通用的 SoftFloat 比较。这三个内核都是独立的引用：没有向量通道来实例化它们，因为每个通道都在 `vec_fd_fma` 中计算 FP16、FP32 和 FP64。 FP32 和 FP64 内核也作为有序加法的参考。15 个分别命名为 FP16 的 `vfmacc` 案例，在每个舍入模式下，都会检查结果以及所有五个标志，以进行精确的有理和值的舍入操作。

这三个测试平台中的每一个，包括共享的 `vec_fd_fma` 适配器以及标量 `fp_fma_pipe_equiv` 测试平台，都会针对 Berkeley SoftFloat 标准，分别检查 120 种定向 FMAs 和 6,000 种随机 FMAs。有向输入会结合乘积和加数符号，所有五种舍入模式，以及加数为一和三个最小子范数的情况，其乘积会达到最小范数的 1 倍、4 倍和 8 倍。随机输入会改变次正态因子的前导零位，并通过调整其他因子的指数来保持乘积接近正态边界，同时使加数保持次正态状态。

`vec_fp_contexts` 和 `vec_fp_vmu_v*` 寄存器在第一次 HDL 评估之前，会将时钟设置为低电平，并断言同步复位。这样可以避免随机的初始时钟边沿触发未初始化的 FP 状态的断言。

`vec_fp_contexts` 用于检查寄存器冲突、有保证的转发、待处理的写入操作、最终写入时的所有者重用，以及按照指令顺序完成操作，所有这些操作都是基于队列模型进行的。`vec_fp_overlap_v*` 和 `vec_fp_overlap_reg_v*` 测试则分别针对两个活跃的所有者、RAW/WAW/WAR 停顿，以及一次半加运算后进行的扩展转换操作。在指令中出现的信号 NaN 会检查标志隔离的两种方向。每种情况都会检查被阻塞的启动、连续通道结果、启用的写入字节以及单个无效脉冲的时钟。这些基准测试还会检查掩码处理、寄存器组的扩展、混合返回延迟、相互竞争的广播操作与算术写入操作，以及精确的标志设置和复位操作。无论是默认的基准测试还是显式的 `vec_fp_overlap_sum_v*` 变体，都使用了专用的求和单元。在 `FROST_VEC_SUM_UNIT=0` 模式下，FP32 和 FP64 类型的求和操作，包括扩展形式，需要等待较早的 FP 计算完成，然后才能执行较晚的 FP 计算操作。当该单元启用时，求和操作必须与独立的 FP 计算操作重叠。对求和结果的读取和写入操作，需要等待该结果被写入之后才能进行。配备求和单元的测试平台还会检查，当元素被读取后，求和结果会释放其来源，并对其进行掩码处理。他们从生产者处转发元素和种子，将某个数值的结果通过通道传输，并进行广播写入操作，执行随机的冲突处理，并在每次时钟的乘法操作中复位，同时更新其总和和较晚的加法结果。在 LMUL 8 中，FP16 传输拍会检查按中断顺序进行的求和操作，而当 32 个传输拍的队列阻塞了源数据时，或者在最后一个传输拍时，当组无法填充队列时，就会进行无序求和操作。这种即时掩码无序求和操作会重新使用寄存器，改变结果的宽度，并对平局结果进行舍入处理。只有被取消的操作才会产生活跃的 NaN 信号。 `vec_fp_vmu_sum_v*` 重复以下关于该单元的存储冲突的说明，其中浮点指令仅会加载数据，直到读取到其来源的数据为止。向量化的依赖链扫描算法采用 FP32/64 算术、向量和标量形式进行运算，支持所有舍入模式、异常值处理、标量 NaN 封装、源别名处理以及重复的目标地址重用功能。准备好的候选者会检查传输拍的重复性、舍入后的返回距离、替换、改变的几何结构、撤回以及中间的写入操作。当消费者能够立即捕获舍入后的返回值时，24 个操作链会以不同的时钟间隔进行启动。在四个通道的配置下，传输 4 个传输拍才能完成对 VLEN 为 512 的 FP32 寄存器的完整传输。在两个通道的配置下，则需要传输 8 个传输拍。从第三次操作开始，对同一目标的写入操作会使之前准备的读取操作失效。传输八个传输拍后，设置需要四个时钟时间，而第一个传输拍会间隔十二个时钟时间。不完整的生产者、不匹配的元素宽度，以及更长的、被屏蔽的或重新启动的消费者，都会检查依赖关系是否可靠。定向多生产者案例将缩小后的写入器检查集中到一个寄存器，接着是一个中等长度的消费者，该消费者通过 VRF 刷新和循环转发来读取两个目标。在 VLEN 512 的情况下，较晚的 FP32 发射器会传输三到四个通道，七个或八个通道则传输两个通道。消费者在较早的发射器最后一次传输时进行发射，除了在八个传输拍的情况，最后一次传输会将数据延迟一个时钟周期。 `vec_fp_overlap_reg_v*` 配置在 CPU 的 `REGISTERED_HAZARD=1` 和 `PREDECODED_OVERLAP=1` 模式下构建 `vec_fp_exec`，驱动 `i_next_a`/`i_next_b` 队列头接口，并实现快速和转发式的接入。 `vec_fp_vmu_v*` 测试平台检查独立的进度以及相互冲突的加载/存储掩码，同时还有一个标量读取操作正在等待其浮点运算结果，而与之无关的浮点运算则继续进行。一个有向序列会覆盖一个提升 NV 的 FMA、一个无标志的广播以及一个提升 OF/NX 的 FMA，同时会检查有序完成、CSR 待处理覆盖情况以及排水后的释放情况。另外一些有向 WAR 情况是指加载到目标中的数据，这些数据针对的是实时 FP 上下文的只读源，包括一种 LMUL-4 扩展 FMA 加 `vfmin.vv` 序列，其中延迟的较晚的源读取会暴露出缺失的读取预留，从而导致架构数据损坏。这些复合检查在 VLEN 为 128、256 和 512 的情况下运行。相同的模型会检查 BF16 扩展以及多寄存器的乘法累加操作，包括启动掩码和每个目标字节。除了默认的宽度外，`vec_fp_vmu_two_v256` 和 `vec_fp_vmu_two_v512` 还需要执行器处有两个浮点通道。在 VLEN 为 256 的情况下，两种变体都会检查哪个预读路径会取得优势。综合测试 `test_vec_fma_normalizing_shift` 会针对有符号整数运算，对 native Yosys 网表的第 9 阶段右移量进行验证，涉及 FP16、FP32 和 FP64 的计算。它明确检查了零头值，并证明了每个头值的限制条件，包括负饱和边界。使用 `./scripts/frost.py run pytest tests/test_yosys_equivalence.py -k vec_fma_normalizing_shift -v` 运行该程序。 `vec_fp_estimate16`、`vec_fp_estimate32` 和 `vec_fp_estimate64` 在每次循环（固定延迟为 4 个周期）中连续驱动 `vec_fp_estimate_multi`，覆盖所有倒数估计表索引、正常和次正常指数边界（`L=1..3`）、混合格式的交错 `o_fmt`、特殊值、标志、所有五种舍入模式以及飞行中的流水线复位。 `vec_fdivsqrt16`、`vec_fdivsqrt32` 和 `vec_fdivsqrt64` 分别针对 SoftFloat 进行除法和平方根运算，在忙碌时改变输入值，在首次就绪时重新启动运算，在第二次返回边缘时复位状态，并在规定的延迟时间内检查新的结果。

`vec_alloc_fault_test_v128/v256/v512` 程序通过 BRAM 或 DDR 实现向量分配异常的处理，包括复位状态下的 `vill`、非零状态的 `vstart`、SEW 8 以及保留状态的 `frm=5` 等多种情况。十六种情况涵盖了整数运算、加密运算、浮点运算，以及 `vmv.x.s`、`vcpop.m`、`vfirst.m` 和 `vfmv.f.s` 等状态。每个案例都会检查其设置，并且只会触发一次非法指令陷入，包括 `mcause=2`、`mtval`、`mepc` 以及入口 `vstart`。第二组队列会处理 e8、m8 的除法操作，然后由 `fdiv` 生成一个浮点标量值。它会检查陷入的陷入情况，包括 widening、slide 和 compare 指令，同时会考虑保留的几何形状、VS 或 FS 关闭状态、保留的 `frm`、非零的 `vstart` 或 vill，还包括 `vl=0` 的情况。它还会检查目标地址、重启状态、标志以及较早的除法结果。法律滑动指令和比较控制使用由 `fdiv` 产生的标量。复位后，BRAM 会再次运行，DDR 会运行一次，因为其内存在复位后仍然保留。VLEN 256 属于向量程序 CI 分片。

`vec_crypto_exec_test_v*` 程序通过内核运行加密功能。它们通过缓存内存传输寄存器镜像，并检查已知答案、部分组陷入、重启以及标量操作数。一个 `vsetivli`，一个 `csrw vstart` 或者一个仅发生故障时才执行的加载操作，该操作在元素组指令之前直接对 vl 进行修剪，必须根据新值来判断 ROB 的头部。 AES、GHASH 以及那些目标组别名源组的密钥-计划形式，必须在不同副本上使用相同的指令，并且向量加法应直接位于这些指令之后。五种 SM3 和 SM4 形式在指令字为 `mtval` 时会陷入异常状态，同时会在 e32、m2 和 `vl=8` 位置保留它们的目标值。在相同配置下，AES 轮零指令会退休并写入其结果。`test_vector_reference.py` 会检查在 Spike 上的三个向量长度对应的寄存器镜像。 VLEN 128 和 256 程序与 CI 中的其他向量程序一起运行，VLEN 128 是唯一具有两个寄存器上的 SHA-512 分组，且元素分组也过于宽泛以至于无法适用于某些合法寄存器组的长度。VLEN 512 程序则只能通过命令行进行运行。

`vec_unit_offhead_v128`、`vec_unit_offhead_v256` 和 `vec_unit_offhead_v512` 测试平台还会检查存在分配错误的加密指令的完成情况。其 CDB 结果必须能够承受背压的影响，并且在较早的队列执行完成后才能被处理。分块传输会产生队列压力：后续的算术运算头会等待，而出现故障的加密和标量运算头则不会。出现故障的指令绝不能进入 VIQ。一个加载操作在已退休的第二个描述符条目中退休，该条目后面有一个存储操作正在等待一个较早的加载操作。该加载操作必须保持其寄存器中的较晚的非头部 `vmv.x.s` 值，直到加载操作将其写入目标位置，该移动操作必须返回加载的值。在加载操作进行中时，第二个条目中的存储设备，在等待一个较早的加载操作进入同一寄存器的情况下，必须保持下一个指令的页表遍历操作，直到加载操作的写入操作被确认为止。

`vec_crypto_exec_v128`、`vec_crypto_exec_v256` 和 `vec_crypto_exec_v512` 实验分别比较了无进位乘法、AES 算法、SHA-2 算法以及 GHASH 算法在独立元素和群模型下的性能。每对实验都使用相同的配置设置，但使用不同的数据，同时会检查寄存器映像和完成时间。每个法律组边界都作为重启和尾部在支持的 LMUL 寄存器组中发挥作用。内部边界还结合了非零重启、活动主体以及尾部，包括 SHA-512 以及无进位乘法两种形式。 GHASH 和 GMUL 使用不同的寄存器来存储零值和字段身份键，其乘子不为零，且乘积是明确的。这些测试平台会检查每个写入地址和字节使能：一个加密组会写入一次，而 SHA-512 在 VLEN 为 128 时会写入两次 128 位的传输拍。对于 AES `.vs` 版本，测试平台会检查首次读取时的关键地址，以及之后的停放端口。未使用的字、预启动元素和尾部不得进行写入操作。`vec_crypto_exec_reg_v*` 版本则通过引擎的额外 VRF 输出寄存器重复这些检查。每个案例都会检查其活跃组的数量对应的确切延迟时间，包括空体、被屏蔽的元素以及分拆的 SHA-512 传输过程。`stream_bypass_hazards` 会执行依赖的 AES 轮次、初始密钥 XOR 操作，以及相距两位的两种密钥调度方式，还包括重复链的处理。较早和较早的版本还会进行距离三和共享敲击的测试。队列测试则验证，一个较早的全宽生产者能够分别在发射偏移量为 0、2 和 4 的情况下，提供不同的半音。执行器会检查距离四到九的非分割 SHA 生产者，以及距离八到十一的分割 SHA-512 生产者。一个交替的 `vsha2cl`、`vsha2ch`、`vsha2cl` 链会读取距离四处的先前结果，以及距离八处的其他状态寄存器。单个 SHA-256 组在每个活动周期中进行复位和重新使用。`reset_group_writes` 在每次重新启动的操作中中断 SHA-512、GHASH、AES 以及无掩码进位乘法操作。它检查在复位时刻可见的写入数据，并立即重新使用目标地址进行下一次广播 AES 轮次操作，使用新的密钥。在分体引擎测试中，依赖性的加密操作和算术逻辑单元操作会在这些写入操作之后立即进行。 `stream_bypass_hazards` 使用独立的模型来比较重叠的 AES、GHASH、无进位乘法以及 SHA 操作。它在两个时钟周期后对同一寄存器进行两次写入操作。当第二次写入仅覆盖寄存器的部分内容时，测试会确保后续的读取操作使用的是每个部分的最新值。它还检查在 8 到 11 个时钟间隔内发出的依赖性分割 SHA-512 操作。在直接-VRF 情况下，需要检查寄存器映像，并且要求流准备状态保持较低。这些测试平台是用断言来构建的，因此引擎的元素组边界和键寄存检查会针对每一种情况进行运行，而且这三种检查都会在持续集成过程中进行。

`vec_crypto_irq_test_v*` 程序会在每个周期中，从加密指令之前到该指令最后一次写入之后，触发机器计时器中断。因此，该中断会在中断服务程序处理 ROB 头部数据时，以及在该指令在引擎中执行的每个周期中触发。该处理器器记录 `mepc`、vl、vtype 和 vstart，保存并覆盖向量寄存器，修改 vl 和 vtype，然后恢复所有内容。它保存的寄存器在 `mepc` 位于或位于该指令之前时，必须是该指令的源数据，在 `mepc` 位于该指令之后时，则必须是该指令的完整结果。处理程序之后的结果 vl、vtype 和 vstart 必须等于一个连续的运行结果。程序会针对 AES 轮次密钥的 XOR 运算、固定的无进位乘积运算以及 SHA 哈希结果进行验证，包括那些保持不变的尾部数据。这些情况分别是 `vaesz.vs`、`vaesz.vs`，紧跟在 `csrw vstart`、`vclmul.vv` 和 `vsha2ms/ch/cl` 之后，位于 e32/m2 和 e64/m2 处。对于每一个 SHA-512 形式，仿真监控器需要在两个操作数传输拍之间，以及两个结果传输拍之间，在 VLEN 128 时，设置一个被接受的定时器中断。这些情况还会以相反的顺序冲刷所观察到的交叉点，改变探测历史以覆盖那些缓存指令取指可以跳过的读取间隙。在每次 VLEN 期间，还需要一个计时中断、一个 ECALL 以及一个冲刷操作，同时每个 SHA 形式在两种元素宽度下都处于活动状态。该程序会调整较晚的 ECALL 距离，包括紧接着的 ECALL，并将处理程序的状态快照和最终结果与不间断的运行结果进行比较。此外，还会使用 FENCE 操作清除较早的存储内容，然后在每个 SHA 形式之前保留一个较早的 WFI，再加上四个全宽度 NOP 指令和一个 ECALL。仅仅依靠相邻的 ECALL 或软件延迟并不能保证重叠：较短的单一组 SHA-256 执行器可能会在较晚的陷入被接受之前完成。测试平台等待所有六个较晚的操作指令都被分配完毕，并且五个标量指令也完成，包括 ECALL 的异常处理之后，才会发出一个全局屏蔽的软件中断来唤醒 WFI。加密指令在其 ROB 头部执行其通常的操作数处理和合法性检查。因此，取指停顿会在加密指令退休之前结束，准备好的 NOP 指令会将 ECALL 接受操作放在其执行器中。监控器需要这种重叠，每次针对表单和元素宽度进行一次，检查导致故障的 PC 值和原因，并保留所有计时器、传输拍和距离扫描需求。该架构程序会检查所有 156 个预期的 ECALL 请求。远程计时器允许独立执行，测试平台超时则会拒绝缺少的软件唤醒或异常完成的情况。 `vec_crypto_irq_gate_v256` 仅处理这六种有门限的情况，用于进行重点检查和异常变异控制，它被排除在默认的程序分片之外。它在 SHA-256 之后读取 v16 数据，在 SHA-512 之后读取 v17 数据，中间没有读取向量 CSR 数据。 VLEN 128 和 256 程序在专用的 CI 分片中运行，该分片被划分为两个不相交的情况掩码，每个宽度对应一个（`vec_crypto_irq_test_v{128,256}_sha512` 对应 `0x038`，`vec_crypto_irq_test_v{128,256}_aes_sha256` 对应 `0x1c7`，还有 `0x1ff` 的联合），因此所有四个部分同时在运行者的四个核心上并行运行，同时保持每两个传输拍、ECALL 门以及距离扫描检查的完整性。完整的单次运行 `vec_crypto_irq_test_v{128,256,512}` 目标仍被注册为独立本地运行。测试平台将引擎分为两部分，`i_crypto_valid` 用于 ALU 生产者与依赖的 ALU/整数消费者之间，每次运行后都会检查所有寄存器。

独立的 `vec_crypto_irq_test_v{128,256,512}_grant_{vsha2ms,vsha2ch,vsha2cl,vghsh}` 变体在 `grant.c` 中使用单独的通道。两个相关的标量加法会延迟加密头，直到较晚的整数运算能够请求两个通道。在加密结果等待在 6 号插槽期间，两个 CDB 通道都必须处于忙碌状态。定时器扫描涵盖了被拒绝的指令退休、已完成的注册请求、指令退休以及寄存器写入操作，然后在标签重复使用时再次进行扫描。处理程序读取向量 CSRs 和目的地，并存储完整的活动组。观察者将两张镜像与群体参考进行对比，每次试验中恰好提交一次指令退休和一次执行。在触发陷阱之后，重播必须赢得第 6 个插槽，并广播自己的完成结果，包括它获得了原始 ROB 标签的情况。 Hart 复位会清除扫描操作，并释放由监视器强制执行的任何定时器中断。已经寄存的变体完成一次启动过程。监视器在每次启动过程中都需要每个计时阶段，因此，更改争用调度可能会导致手动重复报告 `undecided`。

独立的 `vec_cfg_recovery_test` 在 VLEN 为 128 的情况下运行。较早的 `vsetvli` 在 CDB 通道都繁忙时等待第 5 个通道。两种配置之间的分支预测错误导致较晚的 `vsetvl` 在 ROB 循环中被中断。已经寄存的分支提供较早的标签为 30，分支标签为 31，较晚的标签为 0。位置取决于启动指令计数除以 32 的余数。取指槽位 2 忽略双模态方向计数器（`Slot2BimodalFallback` 为 0）。 TAGE 能够在随机启动匹配或训练之后预测所取分支，因此仿真会屏蔽分支取指窗口中的 TAGE 元数据。监视器会检查标签以及分配时的跳转预测，如果任一前提条件失败，则报告 `undecided`。在 hart 复位后，观察者收集新的覆盖率。这需要进行一次广播、指令退休以及 CSR 更新，然后由正确路径的消费者重新使用被丢弃的标签。程序会检查两个目标：消费者 `vl`、`vtype`、`vstart` 以及 VS 脏度。

`vec_device_shield_test_v*` 程序会加载操作数，并触发陷阱，然后在指令序列中启动计时器，从而填充向量发射队列。其中一个 `vdivu.vv` 在 e8/m8 处运行，而六个相关的除法队列则在其之后运行。该序列以 FIFO0 的推送或弹出操作结束，随后是一个包含四个字节的分支，该分支用于存储中断恢复时的程序计数器。处理程序会跳过这个分支。程序会检查 FIFO0 以及每一个子队列元素。监控器会检查每个阶段的所有七个队列的进入、发射和完成情况。在指令退休、第一处理程序退休以及第一处理程序 CSR 退休时，需要六个等待分割点和一个繁忙的引擎。由于提交流水线预留了两个插槽，因此这六个条目达到了压力阈值。每个陷入事件都与中断激活同时发生，第一个处理程序指令和 CSR 在 256 个周期内被撤销。在设备读取屏蔽被清除后，中断可能会变为待处理状态。`device_shield_test` 和 `device_shield_stall_probe` 在屏蔽激活期间会进行延迟处理。CI 运行 VLEN 256。 VLEN 128 和 512 也被寄存了。此命令将构建标志传递到映像中，使所有七个除数都保持为长整数。

```bash
EXTRA_CFLAGS=-DVDS_LONG_DIVIDES=7 ./scripts/frost.py cocotb vec_device_shield_test_v256
```

`vec_csr_order_test_v*` 在队列饱和、浮点除法结果为零、重新启动整寄存器移动以及配置调整后的结果进行检查。它涵盖了 `vxsat`、`vcsr`、`fflags`、`fcsr`、`mstatus` 和 `sstatus` 的 FS/VS/SD 操作，`vstart`、`vl`、`vtype`、`vxrm` 和 `frm` 的操作，包括向量完成过程中的独立 CSR 访问、写后清除、分数乘法以及缩小饱和度的操作，同时还提供了两种舍入模式的快照。状态转换检查从“清理”开始，并且只使用不相关的状态位写入操作。在 VLMAX 处进行的 e8、m8 加法操作仅在其最后一个元素上达到饱和。程序会检查立即的 CSR 读取和清除操作、ecall 入口处的标志，以及在经过统计的分支误预测之后清除标志，从而丢弃该加法操作。一种掩码 FP 缩小转换在其最后一个活跃元素处引发 NX 错误。立即返回 `csrrw` 可以获取带有 NX 标志的种子标志，并清除 `fflags` 以准备下一次读取。控制机制会屏蔽所有不精确的输入。CI 的运行长度为 256。[排序与写入器审计](../docs/vector-retirement.md) 表示哪些效果需要等待。

<a id="vector-memory-context-turnaround"></a>

### 向量内存上下文切换

构建选项 `FROST_VEC_FAST_TURN` 允许使用向量内存单元 [释放一个加载的寄存器，并在一个周期后重新使用一个上下文寄存器](../hw/rtl/cpu_and_mem/cpu/vector/README.md#faster-memory-context-turnaround)。默认值为 1，而运行程序仅接受明确的 0 或 1。CI 使用默认选项。这些选择器涵盖了 VLEN 为 128、256 和 512 时的选项：

* `vec_vmu_fast_turn_v*` 设置模块参数，并运行测试平台中内存单元的每个测试。
* `vec_unit_memorder_v*`、`vec_unit_offhead_v*`、`vec_fp_vmu_v*`，程序会接受构建选项。例如，运行 `FROST_VEC_FAST_TURN=1 ./scripts/frost.py cocotb vec_unit_memorder_v256`。

三项测试用于读取设计中的设置，并检查等待指令在哪个周期开始。`memory_hazards` 用于处理单个加载操作之后的浮点指令。`test_load_drains_with_store` 则允许一个加载操作和一次存储操作在同一周期完成，这样加载操作会在存储操作之后完成。在选项开启的情况下，加载操作完成后的发射仍然会在下一个周期发生。`test_load_reuses_released_register` 会在该加载操作之后再次加载同一个寄存器。在选项开启的情况下，发射必须在第一次加载操作尚未完成时就开始。

<a id="vector-profile-checks"></a>

### 向量剖面检查

`test-verilator` CI 矩阵在 BRAM 的 **真实程序（向量轮廓检查）** 分片中运行 `vec_arch_test_v128` 和 `vec_arch_test_v256`。其 BRAM 和 DDR 的 **真实程序（向量加密中断）** 分片会在每个宽度上运行两种中断情况掩码，并将计算出的加密结果与固件的已知答案进行比较。这些配置文件使用了带有 BRAM 代码、签名存储以及向量操作数的加密中断程序，并且操作数被缓存在 DDR 中。在运行检查之前，这两种构建方式都会对三个 16 字输入镜像进行初始化处理。该签名参考模型能够重建每个镜像的前八个字符，适用于双组重启的情况。若要在本地重新播放某一宽度，请运行相应的命令。

```bash
./scripts/frost.py cocotb vec_arch_test_v256
./scripts/frost.py cocotb vec_arch_test_v128
```

第一个选项选择了所声明的 X3 向量参数和 1 GiB 的 DDR 内存容量。第二个选项将 VLEN 设置为 128，用于跨寄存器组操作。程序记录了 `misa.V`、`vlenb` 以及 LMUL=1 时的 VLMAX 值，分别对应 e8/e16/e32/e64 架构。 X3 检查器需要 32 字节的内存空间，具有 32/16/8/4 的容量。它能够独立检查 Zvl32b、Zvl64b、Zvl128b 和 Zvl256b 这些下限值。在 `test_arch_compliance.py` 环境中进行的快速 Python 测试会使用宽度较小的测试工具，并会破坏个别的容量和签名字。

每个测试运行都需要对 16 个结果进行验证，这些结果需要与向量单元基准测试中的 Python 模型以及标量位运算进行比对。Fast Python 能够从固件种子、生成器和镜像布局中重构操作数，并将其与预期结果进行比较。它还比较了固件的固定 CLMUL 和 SHA-2 答案与参考模型的实际结果，并确保 CI 分片同时选择两种配置文件宽度以及所有四种普通中断片段。Zvkn 的功能覆盖率要求同时考虑 AES、ANDN、ROR 以及 SHA-256 和 SHA-512 MS、CH 和 CL。 Zvknc 添加了 CLMUL 和 CLMULH 函数。Zvkng 还添加了 GHASH 和 GMUL 操作。整个内核的 Zvkt 时序仍然是独立的。这些都是位于两个固定 ISA 套件之外的 FROST 伴侣设备。

对于 SHA-512，独立的比较包括计时器使用的连续镜像以及较晚的 ECALL 扫描，其频率分别为 256/m1 和 128/m2。这三种形式都检查了短组、未对齐的重新启动，以及目标与精确陷入状态之间的重叠情况，以及保留的数据。在 128 处，e64/m1 也必须以 vl=0 陷入。每种形式都会检查一个空的重启，并在第四个元素处为活跃的重启加倍 LMUL，同时保留未更改的前缀。程序会检查 vstart、vcsr 以及浮点标志。计时器监控器需要传输拍中断、ECALL 以及冲刷事件，每个表单都需要这两个传输拍间隔，均为 128。普通中断条目保持其原始的 m2 几何结构。

### `test_riscv_torture.py`

运行一组固定的随机 RV64IMAFDC 程序。完整运行需要每个源代码有一个 Spike 引用，并会排除孤立的引用。如果没有引用，则运行失败。如果编译或 Spike 操作失败，系统会保留旧的引用对。每个 UART 捕获数据必须包含一个完整的签名，后面跟着传递标记。运行程序会将签名与程序的 Spike 参考数据进行对比。

```bash
./scripts/frost.py run python3 tests/test_riscv_torture.py --all
./scripts/frost.py run python3 tests/test_riscv_torture.py --test test_001
./scripts/frost.py run python3 tests/test_riscv_torture.py --all --mem-config ddr --paged
```

`bram` 是默认层级。`--paged` 需要 DDR，并且在 Sv39 模式下以 S 模式运行。在 `0x18000` 层级加载时，即使物理 BRAM 地址为零，仍需读取 `0x80018000` 处的标记。该程序和设备保持相同的身份映射，探测在寄存器初始化之前运行，因此所有层都使用相同的 Spike 引用。

每个 UART 签名包含 387 个小端格式的 32 位字。第 0 至 63 个字存储 GPRs，其中包括原始的 `x5`，第 64 至 127 个字存储 FPRs。只有 `sp`、`gp`、`x30` 和 `x31` 被排除在外，因为它们是依赖于布局的地址。第 128 个字存储最终的 FCSR。第 129 和 130 行在精确除法后检查了干净的标志，而在融合运算后则有一个粘性的除以零标志。第 131 至 386 行涵盖了整个 1 KiB 的可变数据块。

使用固定的编译器和 Spike 来重新生成语料库和参考文献（已提交的语料库使用种子值 20260803）：

```bash
./scripts/frost.py run python3 sw/apps/riscv_torture/generate_tests.py --generate --count 20 --seed 20260803
```

### `test_testrig.py`

运行 [TestRIG](../verif/testrig/README.md)：QuickCheckVEngine 向 Sail RISC-V 模型以及通过 RVFI-DII 模拟的 SoC 发送随机指令序列，并比较每个已退休指令的目标寄存器、存储位置、下一个程序计数器、陷入情况以及权限模式。测试注册表中的 `rvfi_dii` 条目使用仅仿真验证框架来构建 SoC，该验证框架包含了 Sail 和引擎。DII 禁用了快速 BTB 转向功能，屏蔽了反向 BTB 命中、ITTAGE 命中以及 PD 中的冷返回情况，并省略了缓存的指令提供者。双模态和标记方向预测仍然可以通过 PD 进行重定向。这些比较会检查指令退休和恢复情况。单独的 `rvfi_memory` cocotb 条目运行与 `clint_test` 在真实 DDR 设备中的相同计时器别名和中断程序，且预测功能已启用。需要选定的 64 缓存行直接提供程序，非零的缓存填充和命中次数，以及提供程序和 L1I 几何结构的报告。`rvfi_memory_l1i32` 以 32 KiB 的 L1I 重复该检查。两种烟雾配置都使用 4 KiB 的 L1D 和 16 KiB 的共享缓存，以限制设置成本。他们强制使用完整的 VPI 可见性来检查固定装置的几何结构以及取指活动。两者都使用 JTAG 来修补上层字，然后通过 Sv39 NC 叶片来修补 BRAM 双字中的两个字。物理读取和单步测试用于验证数据以及指令镜像的正确性。一个存储数据的程序缓冲器会检查调试模块的副本。该存储机制会禁用响应错误报告功能，生产提供者和内存错误测试则遵循这一策略。

`presenter_mixed_page_word1` 在真实内存设备上运行一个 Sv39 程序。`hart_mixed_page_word1` 也在生产环境中的 hart 设备上运行相同的程序。两者都检查 BRAM 和 DDR 之间每方向的分割指令字节数，并在混合边界处计算每个相同页面循环的八次迭代次数。每种配置都在 CI 的 BRAM 轴上进行一次运行，并且使用固定的 DDR 驱动程序。`split_fetch_stall_test` 也跨越了同样的边界，并且有一个完整的取指队列，这使得 F0 在收到两个回复后，能够启动页面的最后一个窗口。除非被重定向，否则每次分发的测试平台必须得到其经寄存的 F1 所有者确认，或者在同一 PC 上重新获取。测试平台会执行这两种情况，并统计在 F0 有效分发后的单所有者 F1 绕过情况。在带有断言的完整 hart 仿真过程中，`frost_hart.sv` 中的仿真断言会检查 `fetch_owner_lead` 在复位之外的六个内核级假设。

```bash
./scripts/frost.py run make -C tests clean
./scripts/frost.py run python3 tests/test_testrig.py
./scripts/frost.py run python3 tests/test_testrig.py --include '^(mem|pte)$' --tests 500
./scripts/frost.py run python3 tests/test_testrig.py --trace tests/testrig_failures/failure-<time>.S
./scripts/frost.py run python3 tests/test_testrig.py --trace-dir verif/testrig/traces
./scripts/frost.py run python3 tests/test_testrig.py --sscofpmf
./scripts/frost.py run python3 tests/test_testrig.py --crypto 50
./scripts/frost.py run python3 tests/test_testrig.py --vector 12 \
  --vector-source-widths --vector-directed --seed 42 --vlen 256
./scripts/frost.py run python3 tests/test_testrig.py --atomics 200
./scripts/frost.py run python3 tests/test_testrig.py --fp-ext 60 --test-length 250
./scripts/frost.py run python3 tests/test_testrig.py --zcb 50
./scripts/frost.py run python3 tests/test_testrig.py --misaligned
./scripts/frost.py run python3 tests/test_testrig.py --page-transitions
./scripts/frost.py run python3 tests/test_testrig.py --page-transition-controls
./scripts/frost.py run python3 tests/test_testrig.py --wfi
```

`--vector N` 重新播放了来自 `verif/testrig/vector.py` 的向量轨迹，这两种实现都配置为适用于 `--vlen`（128、256 或 512），并同时显示 `misa.V=1` 的信息。`--vector-source-widths` 包含了有向整数、浮点数和内存源宽度的轨迹。 `--vector-directed` 包括 `misa.V`、向量 CSR、标量结果、分数 LMUL、基础浮点运算、`fli.h`、融合乘加运算、浮点比较、浮点转换、缓存的 DDR 加载和存储、未对齐的 DDR、单元步长内存、步长内存、索引内存、仅发生故障时的加载、非零的 `vstart` 恢复、未缓存的内存，在缓存的向量存储之后进行标量 NC/IO 排序，在未经 fence 的加载操作之前发布向量 PTE，页面存储的重复利用，已发布的存储排序，整数比较，整数的扩展与缩小，定点数运算，单宽度浮点数运算，整寄存器内存，浮点数的扩展，排列，简化，进位/借位，掩码寄存器，整数乘加运算以及整数标量/合并追踪。 `--vector-segments` 会重新播放来自 `verif/testrig/vector_segments.py` 的五个已生成的段追踪数据（这些数据在 CI 时生成，且 SHA-256 摘要已存储在 `tests/test_testrig_vector.py` 中），同时还会包含来自 `verif/testrig/vector_segment.S` 的数据，涵盖 `nf = 2..8` 以及 8/16/32/64 位宽度的所有 252 个基础 V 段加载和存储操作，且这些操作与 `SEW` 无关。 `--vector-ext` 重新执行所有八个有向 RVA23 向量扩展轨迹（`vector_zvfhmin.S`、`vector_zvbb.S`、`vector_zvbc_zvkned_zvkg.S`、`vector_zvknhb.S`、`vector_zvfh_arith_fma.S`、`vector_zvfh_cmp_misc_red.S`、`vector_zvfh_widen.S` 和 `vector_zvfh_cvt.S`），涵盖了所有三十七个非基 V 编码插槽以及所有 101 种 FP16 操作模式。向量存储轨迹会检查陷入或验证存储的字节。存储后的排序记录允许在检查字节之前先执行下一个内存操作。在原子情况下，AMO 和 LR 结果会显示原始的字，而标量加载则在 AMO 和 SC 之后检查最终的内容。CI 会比较每个长度下的 `core`、`segment` 和 `ext` 分片。 VLEN 128 分片会在每个控制重放中注入一个错误值，并要求 TestRIG 报告每个不匹配的情况。

`--atomics` 从 `verif/testrig/atomics.py` 中随机复制 A-扩展测试，以替代引擎的模板，这些测试是从运行器打印出的种子开始的。`tests/testrig_failures/` 中，不匹配的情况被缩小为简短的反例，然后 `--trace` 会重新复制这些反例，相关的日志和引擎的覆盖率表则被保存到 `tests/testrig_logs/` 中。 pytest 的入口点会重新执行保存在 `verif/testrig/traces/` 中的反例。 `--misaligned` 重新执行来自 `verif/testrig/misaligned.py` 的五个有方向的跟踪记录，这些记录涵盖了缓存中的 DDR 内存中出现的硬件未对齐的加载和存储操作，这些操作可能发生在各种宽度、未对齐的偏移量，以及 8 字节、32 字节、64 字节和 4 KiB 的页面边界处。此外，还涵盖了第二页的故障以及区域陷入情况。 `--page-transitions` 会重新播放四条有方向的 Sv39 轨迹，这些轨迹会重新映射、拒绝并恢复已使用的地址转换，并对比双方的所有回复与预期值。`--page-transition-controls` 会修改五个副本中的每一个副本中的一个回复，并且只有在所有回复都被拒绝时才会继续操作。详见 [页面切换](../verif/testrig/README.md#page-transitions)。 `--wfi` 重新执行了陷入、唤醒和陷入情况的仿真，仅使用仿真方式设置唤醒超时，并将结果与 Sail 的标准化 WFI 回复进行比较。参见 [WFI 检查与限制](../verif/testrig/README.md#wfi)。每个成功的会话以 `TestRIG PASS: compared <traces> traces and <instructions> instructions` 结束，随后是所需的最小计数和日志目录。复位后，计算器统计指令请求以及两个对等方的 RVFI 回复数量，但需排除版本协商、停止令牌和复位前导码。已完成的 QuickCheck 零大小情况也计入记录中，会话中必须至少比较一条指令。引擎的输出被保存在 `tests/testrig_logs/engine.log` 中。非暂停执行数据包的计数与 RVFI `valid` 字节中的任意值相匹配，这与引擎对接收记录的使用方式一致。

未命中的情况下，程序会以非零退出状态失败，并且会显示一条包含预期与实际工作情况的 `TestRIG FAIL` 行。如果目录缺失、目录中没有 `.S` 文件、没有指令的回放文件、模板选择为空、生成器输出较短，以及缺少指令回复，程序也会失败。所有明确的计数和指令限制必须为正值。回放需要每个输入指令以及每个请求的跟踪数据，生成的运行则需要按照选定的模板执行所需的测试。上述示例中的路径都是从仓库的根目录开始的。从 `tests/` 直接调用时，会使用 `python3 test_testrig.py --trace-dir ../verif/testrig/traces`。

参考内存映射包括 MMIO、APLIC 以及完整的 2 MiB IMSIC 窗口，这些窗口由验证框架的设备 RAM 提供支持。在这些窗口内进行的加载和存储操作能够成功执行，而 AMO、LR 和 SC 则可能出现故障。保存的 IMSC 跟踪信息会检查该窗口内进行的对齐双字加载操作。

### `test_run_yosys.py`

将 `platform_top`（CPU 芯片、SoC 内存系统和 NIC，来自 `hw/rtl/frost.f`）与可移植的粗略综合（`generic`）以及完整的 Xilinx UltraScale+综合相结合进行综合。但在未解决的模块或锁存器问题上，这两种方法均会失败。sv2v 首先将 NIC、MAC、PCS 以及 BF16 矩阵对的源代码转换为 Yosys 可使用的格式。在 `vec_matrix_bf16_pair` 中，对打包结构体的索引数组进行本地字段选择时，可能会导致两个通道的乘积元数据无法得到驱动。综合后的 `check -assert` 对这种情况进行了处理。综合过程不检查设备映射或时序问题。每次 Xilinx 综合运行的超时时间为三小时，但 `FROST_YOSYS_XILINX_TIMEOUT_SEC` 将其改为了更短的时间，CI 则给每个分区分配了两小时的超时时间。

Pytest 在分区中运行 Xilinx 目标，`test_xilinx_partition[<name>]`，每个分区都有自己的通过标记。Yosys 的 LUT 映射（`abc9`）会处理每个模块，并且处理时间会随着所运行设计的大小而增加，分区可以将设计规模保持在较小范围内。每个分区都从 `platform_top` 开始逐步构建整个设计，因此每个模块都有完整的芯片参数。然后，该分区会合成其根模块以及其下方的所有模块，而其他分区的部分则被视为黑盒。 `synth_xilinx` 将每个模块分别映射出来（它不会将设计扁平化处理），因此一个模块在运行整个目标时，会经历与一次运行相同的步骤。其网表仍可能存在一些差异：一个分区的最上层会包含 I/O 缓冲区，全局时钟缓冲区会跟随时钟加载，而 ABC 对 LUT 的选择则遵循网表的顺序，这一顺序取决于综合在整个设计过程中生成的名称。除了 `platform_top` 之外，根必须精化到恰好一个模块，否则其分区会失败。`XILINX_PARTITIONS` 列出了这些模块：

| 分区 | 根节点 | 综合 |
| --- | --- | --- |
| `top` | `platform_top` | `platform_top`、`soc_top` 不包括 NIC，而 `cpu_top` 和 `frost_hart` 不包括下方的根节点 |
| `nic_engine` | `nic_engine` | 内核域网卡引擎（CSRs、IRQs、RX/TX DMA 引擎、AXI 桥接） |
| `nic_mac` | `nic_mac_10g` | 10GBASE-R MAC/PCS 及其 CDC 交叉外壳 |
| `cluster_memory` | `frost_cluster_memory` | 归属节点、预取代理和 CPU 内存结构 |
| `hart_cache` | `coherent_hart_cache` | hart 的缓存和 L1 数据缓存 |
| `core` | `cpu_ooo` | 无乱序后端的内核 |
| `core_backend` | `tomasulo_wrapper` | 后端：预留站、重排序缓冲区、加载和存储队列、寄存器别名表以及功能单元 |

所有低于 `platform_top` 的模块都会被映射到其上方最近的根节点的分区上。快速检查 `test_xilinx_partitions_cover_the_design` 会构建每个分区的脚本，而无需运行 Yosys，并验证这些脚本能够读取整个目标脚本中的所有源文件。每个脚本仅包含该分区中的命令，经过处理后，每个模块都只是个黑盒，只有作为另一个分区的根节点时才是黑盒，因此每个分区中都没有模块是黑盒。 `test_xilinx_partition_gaps_are_found` 会检查是否有相同的函数报告了某个分区不读取的源、某个分区未映射的模块，以及违反这些规则的脚本。综合测试 `test_every_module_maps_in_a_xilinx_partition` 对设计进行了一次验证，并使用 Yosys 软件检查了各个模块的分区映射情况，确保每个综合结果中的模块都与其他模块有映射关系，并且每个分区只映射一个模块，没有其他模块与之映射。 `test_synthesis_jobs_select_each_test_once` 用于检查 CI 的综合作业是否每个综合测试都运行一次，被添加到 `XILINX_PARTITIONS` 的分割也会被纳入其中一个作业的 `pytest_filter` 中。

```bash
./scripts/frost.py synthesis                    # 两个目标，每次运行一个
./scripts/frost.py synthesis --target generic   # 仅支持综合
./scripts/frost.py synthesis --partition core   # 一个 Xilinx 分区
```

`test_read_verilog_element_selects`，也标记为 `synthesis`，使用 Yosys 自带的 SystemVerilog 读取器（`read_verilog`）以及 yosys-语言来处理小型模块，并通过 SAT 算法证明这两个网表是相等的：包括在模块作用域或函数中声明的打包数组的元素选择，以及仅在端口连接中使用的多维数组在生成块中的使用，以及在一个生成的块中的平面向量，该向量是通过对每个元素进行部分选择来选定的。它还检查了 `read_verilog` 的读取方式不正确：在生成块中声明并赋值的多维打包数组中的元素选择可能会引发错误，而当数组的类型是通过 typedef 定义的时，选择操作可能会变成对扁平化向量的简单选择操作。快速检查 `test_rtl_generate_blocks_have_no_multidimensional_packed_arrays` 会读取 `hw/rtl` 中的文本，并标记生成块中每个具有两个或更多打包维度的声明。这些声明包括在同一文件中声明的 typedef，或者该文件所导入或声明的包中的 typedef，以及具有自身打包维度的命名类型。它匹配了源文本，但并不是一个完整的 SystemVerilog 解析器。

Yosys 0.70 还可以拒绝未命名的过程性块中的多维打包局部操作数。整数执行器在模块范围内声明了其三个乘法操作数视图。Fast Python Tests 在项目映像中运行 `test_yosys_native_read.py`。它使用 `read_verilog -sv -DSYNTHESIS` 来读取两个向量执行器、它们的直接执行单元以及默认平台层次结构之外的选定系统级模块。其源代码检查涵盖了在字面量、命名变量和通用表达式宽度之前的非分组一元运算符。首先将演员分组，例如为 `~(Bits'(1))`，这样原生读取器就可以补充掩码。否则，它也可以补充宽度。源检查还可以防止在向量发射队列、浮点执行器和浮点求和流水线中出现打包的结构体或联合体的数组。当进行索引时，打包的字会保持完整的条目宽度和深度。读者可以将打包的结构体数组折叠成单个条目，并将字段的写入视为对隐式一位宽线的赋值。

`test_vec_engine_byte_enables` 和 `test_axi_bridge_read_ids`，以及标记为 `synthesis` 的变量，分别用于计算由循环变量索引的两种选择。类型转换会保留操作数的符号，因此从 `int` 进行的索引转换，在其最高位被设置后会变为负数，导致该选择超出范围，并读取到 `x` 的值。 Verilator 没有 `x`，并且会包裹索引，因此仿真不会显示出差异。这两种测试都使用 `read_verilog` 来详细分析真实模块，并使用 yosys-术语在 Yosys 中进行评估，而 Yosys 会保留 `x`。第一个步骤是检查向量引擎在 VLEN 128、256 和 512 时，针对每个元素宽度，是否启用了字节写入功能。第二个步骤是检查 DMA 读取在 AXI 桥中的行 ID，针对每一组繁忙 ID 以及每一个起始 ID，都要进行这样的检查：

```bash
./scripts/frost.py run pytest tests/test_run_yosys.py -k "byte_enables or read_ids" -v
```

快速检查 `test_vector_rtl_has_no_whole_unpacked_array_assignments` 需要在向量单元中进行显式的元素复制，包括子数组的每个解包维度。当 `pm` 具有两个解包维度时，原生 `read_verilog` 会拒绝像 `pm[0] <= m_comb` 这样的赋值。该检查会识别声明中书写的维度，包括用逗号分隔的名称，并会检查块、非块以及连续赋值语句的两边。它会忽略注释和字符串，被解包的类型定义中隐藏的维度则不在该源文本检查的范围内。其回归案例包括乘数的操作数以及乘积流水线的副本及其元素级替换。

独立的以太网 MAC/PCS 拥有自己的 [仿真与综合检查](net10g/README.md)。

### `test_yosys_equivalence.py`

“Generic and checks”综合分片在 `hw/rtl/frost.f` 的通用 `SYNTHESIS` 视图上比较可移植流程（`read_verilog`，对 NIC、MAC 和 BF16 组合使用 sv2v）和 `read_slang`。原生读取流程将展开工作推迟到 `hierarchy`，由它构建可达的参数化实例。 `test_run_yosys.py` 中的详细内容涵盖了该层次结构之外的模块，以及通过参数覆盖实例化的模块的默认设置。两个前端都详细阐述了默认的 `platform_top` 设置。在加载编译结果之前，每个案例都会检查相应的 Verilog-2005 和 SLANG 前端执行头文件。这些案例涵盖了 `soc_top`、`tage_history`、`dmmu`、`branch_jump_unit`、`axi_mux`、`fetch_btb_2w`、`lq_coherence_port`、`store_queue`、`coherence_home_completions`、`cpu_ooo`、`coherence_l1d`、`load_queue` 和 `coherence_home`。每个案例都会从该层次结构中选择一个实例来使用其指定的参数。比较过程包括所选模块的逻辑结构及其与直接子模块的连接关系。子模块的输出成为共享输入，而子模块的输入则成为比较输出。俚语中用类型化的黑色盒子来表示加载镜像的儿童 `axi_behavioral_memory`、`imem_predecode` 和 `tdp_bram_dc_byte_en`。

Yosys 将所选模块的存储器映射到寄存器以及使用 `memory_map -keepdc` 进行读写操作的逻辑单元。超出范围的读取地址会使用未定义的数据，而映射过程中可能会遗漏一些未被驱动的分支。 SAT miter 会检查可观测输出以及针对任意定义的输入、匹配的寄存器和内存内容所对应的下一状态数据。术语参考中定义的位必须匹配，未定义的位则不予考虑。验证过程会检查每对位之间的初始化情况。未初始化的内容从任意匹配值开始。miter 比较时钟和异步复位控制。同步复位是下一个状态逻辑的一部分，复位输入保持空闲状态。未配对的触发器位是两个模型的独立任意输入。对于这些位的每一个值，都必须保持相同的输出和对应的下一状态检查。Yosys 会在 ABC 减少布尔表达式之前，用 `xprop` 对未定义位的检查进行编码，然后 SAT 验证该断言。

带缓冲的标量数组 `fetch_btb_2w.btb_valid` 需要一个明确的状态别名：`read_verilog` 将其映射到 256 个标量字，而口语表达则将其映射到两个 128 位字。对于其升序解包后的维度，原生字 `bank * 128 + entry` 对应于口语表达中的字 `bank`，以及位 `127 - entry`。该测试通过映射出的字来计算入口数量，并在公共银行/入口顺序中添加一条公共线路，以检查每个位是否都处于不同的触发状态。这将所有 256 个有效位进行配对，并比较它们的初始化、控制功能以及下一状态功能，同时不会改变任何电路结构，也不会对输入进行限制。小型内存加固外壳通过非对称初始化来验证这种映射关系，并且需要出现错误才能对内存行/列的读取、写入数据、复位值和初始内容进行更改。

```bash
./scripts/frost.py run pytest tests/test_yosys_equivalence.py -m synthesis -v
```

运行者负责编写 Yosys 脚本、完整的日志文件以及任何用于 pytest 临时目录的 SAT 见证文件。将 `FROST_YOSYS_EQUIV_DIR` 设置为一个空目录，以便将文件保存在选定的路径上。CI 会从通用分片上传脚本、日志文件以及见证文件。每个前端有 900 秒的时间来处理这些文件。每次内存降低需要 180 秒，每次验证需要 420 秒。

<a id="automatic-frontend-equivalence"></a>

### 自动前端等价性

独立的 [前端等价工作流程](../.github/workflows/yosys-equivalence.yml) 在技术映射之前会比较 `read_verilog -sv` 和 `read_slang`。在 `CI` 工作流程完成后，它会在 `main` 上运行（无论 `CI` 是否通过，但如果 `CI` 被取消则不会执行），适用于标记为 `run-ci` 的拉取请求，以及手动派遣的情况。一个单独的 [每周工作流程](../.github/workflows/yosys-equivalence-weekly.yml) 在每周日 04:23 UTC 时开始整个流程。在 `CI` 提交 `CI` 的运行后触发主运行，该运行会提交内容并与工作流缓存的最后一个通过 `main` 的提交进行比较（如果没有缓存通过的祖先，则选择完整的库存），拉取请求则与其基线的合并祖先进行比较。该检查器会选中被触碰的模块、它们的子模块以及集成祖先模块，包括所有被细化的参数变体。包、接口、包含文件、文件列表、ASIC 配置、镜像、读取器、共享辅助工具以及比较工作流程的更改会选中所有五个视图。如果 RTL 源不在视图选择中，系统会选择其完整的库存。手动和定时运行总是会选择完整的库存。在导出矩阵之前，工作流程会检查每个库存，并重新计算选择结果，同时考虑读取器的输出。在成功对比或对特定祖先进行验证的 `no-relevant-change` 决策后，可以推进一个主要的基线，例如仅进行文档修改的变更。如果跳过对比，则无法满足一个非空的计划要求。

在 `main` 上，CI 触发和手动运行的任务共享一个队列：一个已开始的任务完成后，最多只有一个等待中的任务仍留在队列中。较新的待处理任务会替换较旧的待处理任务。被取消的 CI 事件会分别在不同的队列中处理，而不会挤占等待中的主要任务。拉取请求会保留同一标签下的一个运行记录，并取消该标签下之前的运行。

所有普通运行都共享一个整个仓库范围内的执行组，该组与分支、拉取请求编号、标签或手动引用无关。一个无需运行调用的作业会保留该组在整个 [可重复使用的流水线](../.github/workflows/yosys-equivalence-run.yml) 期间的使用权：包括镜像构建、准备、证明矩阵、镜像清理以及基线记录。每次只有一条普通的流水线在执行，其证明视图中包含 `max-parallel: 6`。每周的工作流程拥有一个独立的执行组，并使用 `max-parallel: 2`。其预定的流程不能被普通任务干扰。设置、清理和记录在每次矩阵执行前后都是顺序进行的。每个阶段组合中，前端总使用量最多为六名加上两名运行者，因此还有十二名标准运行者可供其他工作流程使用。此外，还有额外的拉取请求和手动运行任务在等待，这些任务不会占用运行者的资源。

GitHub 支持 [在可复用的工作流调用任务上实现并发](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#supported-keywords-for-jobs-that-call-a-reusable-workflow)。两个执行组都使用 [禁用取消功能的并发 `queue: max`](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)：一个活跃的流水线以及最多 100 个待处理的条目，而不会替换较早的待处理条目。超过该平台限制的请求将被取消。普通流量无法使用每周的队列资源。上述主要政策和拉取请求政策同样适用于普通执行组之外的情况。

每周安排两个队列，为常规工作保留六个小时，同时将总限制保持在八个小时。在 2026-12-12 这一天，[运行 48935664500](https://github.com/twosigma/frost/actions/runs/48935664500) 在 8.01 小时的耗时内使用了 34.82 个运行小时。在之前的限制下，有 96 次常规等价尝试耗时达到 180 秒，而 32 次字级 SAT 尝试则耗时达到 600 秒。如果所有系统都使用全额增加量，那么额外的允许量就是 `96 * (400 - 180) + 32 * (1260 - 600) = 42,240 s`，即 11.73 个运行小时。根据观测到的运行时间，这一数值为 42,231 秒。在保持工作负载、分片打包及其他成本不变的情况下，参考上限约为 46.55 个运行小时。

使用下一个完整托管周期的实际作业持续时间和队列等待时间来更新预测。被纳入执行组的任务的估计时间，假设其运行槽是可用的。之前被排队的工作以及来自其他工作流程的竞争会增加等待时间。在选取的 13 次主要提交操作中，有 9 次选择了完整的流程。在该样本中，最后三次由 CI 触发的操作缺乏有效的基线数据。仅针对文档进行筛选并选择具有有效基线的操作，在提交后大约需要 0.065 个运行小时和 3.9 分钟的时间。标记和清理任务各自都有一个未测量的十秒预估时间。

1.7 GB 大小的 `frontend-frost-image` 具有 35 天的保留期限，涵盖 GitHub 的 [最大工作流生命周期，包括等待时间](https://docs.github.com/en/actions/reference/limits)。使用 Image-Job 进行预检查时，如果某个仓库的保留期限低于 35 天，则会拒绝上传，否则，上传操作会缩短请求的保留期限。 `cleanup` 任务依赖于镜像构建、准备工作以及整个证明矩阵，同时包含 `always()` 条件来处理失败和取消情况。通过提交标记需要成功完成清理操作。清理操作会在最后一个消费者之后删除镜像，同时仍然保持执行门的状态。因此，普通存储最多只包含两个正在运行的流水线的数据（约 3.4GB），不会累积已完成日常运行的数据。

清理操作使用了一个不读取任何 `token` 输入的 [已标记删除操作](https://github.com/GeekyEggo/delete-artifact/blob/176a747ab7e287e3ff4787bf8a148716375ca118/src/index.ts)。该任务没有仓库令牌权限（`permissions: {}`）。其工件客户端使用当前运行的运行时凭据，`useGlob: false` 仅选择字面上的 `frontend-frost-image` 名称。它无法选择另一次运行或删除所选内容、详细说明或证据。删除错误无法被修复。如果强制停止或服务故障导致无法修复，那么 35 天的有效期将成为最后的备选方案。清理完成后，使用 **重新运行所有任务** 构建新的镜像，仅重新运行失败的分片无法恢复已删除的镜像。较小的设计/选择成果和证据仍然遵循现有的七天政策。

`tests/yosys_slang_equiv.py` 针对每个视图重复执行 `platform_top` 两次：

| 查看 | 定义及顶级参数 |
| --- | --- |
| 综合 | `SYNTHESIS`，默认参数 |
| 最宽的综合地址窗口 | 使用 `FROST_DDR_CAPACITY_LOG2_BYTES=37` 的通用视图，与 PA 宽度综合作业相匹配 |
| Xilinx 综合 | `SYNTHESIS`, `FROST_XILINX_PRIMS`, `ENABLE_CACHED_TIER=1`, `USE_BEHAVIORAL_DDR=0` |
| ASIC 综合 | `SYNTHESIS`, `FROST_SRAM_MACROS`, `ENABLE_CACHED_TIER=1`, `USE_BEHAVIORAL_DDR=0`, `L2_CACHE_BYTES=262144`, `MEM_SIZE_BYTES=262144`, `MAC_CLOCKS_SHARED=0`, `RAW_LOOPBACK=0` |
| 向量综合 | `SYNTHESIS`, `VECTOR=1`, `VLEN=256`; 每个向量通道包含一个共享的 FP16、FP32 和 FP64 乘法-加法流水线（`vec_fd_fma`） |

两位读者看到的都是 `YOSYS`，因为原生 `read_verilog` 会隐式地定义它。原生路径使用生产中的 sv2v 转换来处理 NIC、MAC 以及 BF16 矩阵对。该转换接收 `SYNTHESIS` 以及视图的定义，而不使用 `YOSYS`。而 Slang 则使用原始的 SystemVerilog 来读取，其中 `YOSYS` 被定义。原生 Xilinx 读取器使用 Yosys 的原始库作为不透明单元，其他设备则使用类型化接口。SRAM 宏引脚来自两种读取器的 ASIC 流程中的 Liberty 文件，它们的行为仿真模型被排除在外。每个不透明单元格的有效参数，包括 LUT 初始化，必须在每个实例上保持一致。Slang 仅在三个 RAM 包装器的 `$readmemh` 文件名参数处接收到明确的 `string'` 转换信息：其导入器会拒绝没有该转换信息的打包文件名参数。初始的块和电路表达式在比较中保持不变。源文件指令保留了原始文件标识。层次化元数据中的相对源路径是根据编辑器的工作目录来解析的，与用于分类源文件的项目根目录无关。绝对源路径不会重新定位。

该准备工作能够保存完整的 RTLIL 设计、层次结构元数据以及原生参数记录。它会同时处理多个实例图，拒绝添加、缺失或类型不同的子节点，并仅选择每个可达的模块对。证明作业复制了那些完全相同的专业领域，并暴露了每个直接子节点的端口。完全相同的子路径首先匹配。不同的路径在去除未索引的匿名 `genblkN` 范围组件后可能会匹配，因为读者的不同嵌套方式需要生成连锁的 `else if` 分支。循环索引和实例名称保持不变，未命中或模糊匹配的情况则会被忽略。规范化路径还必须避免与已通过精确路径匹配的兄弟节点之间的规范路径冲突。库存记录中的每个单元格名称都会进行重命名，这一操作在暴露子端口之前进行。模块身份、有效参数以及每一个子连接仍在进行检查。供应商的原语和 SRAM 库单元属于外部边界，它们的接口正在被对比。综合空 AXI 协议监控器在两种设计中都不包含任何单元或进程，且仅具有输入端口。由于这些监控器没有综合后的行为，因此它们的实例在父证明中被省略了。其他黑盒则无法完成准备工作。

名称、尺寸、端口语义以及初始内容相同的内存仍然是符号化的。它们读取的字节数据成为共享的任意输入，每个读取的地址、控制指令、写入地址、数据、掩码以及时钟都成为比较的输出来。禁用写入会屏蔽数据和地址信息，异步端口上的时钟会被忽略。活跃的同步时钟则始终会被进行比较。匹配初始内容可以建立内存关系，而匹配的事务则能保持这一关系。这样可以避免将大型 FIFO 或缓存数组扩展为单独的状态位。`memory_share -nosat -nowiden` 可以合并重复的读取操作和兼容的写入操作，同时保留数组的维度。 Slang 可以将二维未打包的数组存储为一个字，每个外部索引对应一个字，通过 `$bmux` 读取每个元素，并通过 `$demux` 进行写入，而原生语法中的 `read_verilog` 则可以将每个元素表示为一个字。在第一个 `check` 之前，这样的内存会保持原生的布局，每个端口的数据和存储状态都不会改变。`fetch_provider` 的直接映射数组每个字包含 256 个元素，而检查过程的循环分析与端口宽度呈二次方关系。一个时钟设置均为恒定零值的写端口永远不会进行写入操作，在比较端口的语义之前，会先移除该端口及其优先级、透明性和冲突关系，除非该端口是宽写操作的一部分，而宽写操作的部分内容会从第一个时钟获取地址。原生 `read_verilog` 将这样的写入操作视为自己的端口，并为其分配一个未定义的地址，而方言则将其合并到活动端口中。原生 `read_verilog` 同样从索引表达式中获取地址端口的地址，并从数组深度中获取方言的地址，两者都被扩展为零宽，从而能够保留所有的地址值。这些更改适用于副本：未被抽象化的内存会映射到具有自己端口的内存。当没有优先级、转发、冲突或宽端口关系需要重新排序时，独立端口才会通过共享地址或时钟名称进行对齐。一个没有共享名称的地址位，比如另一个内存的读取数据，仍然会将其端口与常量地址端口区分开来。当名称无法区分端口或无法将它们配对时，那些对于信号输入的每个值都保持常数的地址位就会起到相应的作用。常量 `$mul` 的银行偏移被合并，并通过 `$add` 求和独立地传播，与单元顺序无关。一个变量银行乘以一个常量步长时，其不变位也保持不变，包含两个变量操作数的乘积则保持未知状态。这只匹配不变的位模式，而不会推断数组的边界或一般的地址关系。只有当有足够的位来区分端口时，非 2 的幂次步长才成立：步长为 5，再加上一个 3 位的内部索引，在 5 位的地址中就不会有常数位留给第 2 和第 3 个存储体了。一个奇数步长乘以一个全宽度变量组同样可能不会产生恒定的比特数。如果没有特定的匹配共享名称或比特签名，端口会保持原来的顺序。这些提示仅用于选择端口对，整个事务仍需证明它们是相等的。 `fetch_provider` 的 `direct_data_q` 和 `direct_sb_q` 的地址位在两种读取器中都具有相同的名称。Slang 的拆包布局将每个读取器的存储体放在固定的位上，而本地的 `read_verilog` 会将存储体的偏移量添加到行索引中，因此总和的高位部分就代表了存储体。那些仍然无法区分的端口则保持其原有的顺序。任何订单都是有效的，因为每对地址的启用和写入数据都会进行比较。但是，读取器可以以不同的方式列出这些端口：使用俚语可以列出 `fetch_parcel_queue` 的行，然后逐行读取数据，而使用原生 `read_verilog` 语句则可以逐条读取数据。当反例打破了那些端口未对齐的内存之间的比较时，证明会再次进行，此时该内存被映射到显式状态中，而此时距离第一次尝试的时间已经过去了。在任一读取器进行重试操作之前，检查器会估计每个剩余内存的成本，以 `SIZE * (WIDTH + total read-data width + total write-data width)` 表示，单位为状态/复用位。每个读取器的总成本必须不超过 **262,144**。这还包括了已经预留用于映射的其他布局，因此多个较小的数组无法绕过预算限制。超过预算时，系统会立即失败，并报告所有超出预算的读者及其总费用。每位读者的诊断结果都会指出超出限制的内存区域、其尺寸、端口宽度，以及估计的映射原因：选择进行重试的未对齐端口、不同的内存布局，或不同的端口语义。第一次尝试的日志和反例仍保存在 `.abstracted` 目录中。在重试之前，需要调整端口或分割内存。根据估算，映射的 65,536 位 `direct_data_q` 接口，进行八次读取和八次写入操作，会消耗 1,114,112 的成本，并且会耗尽 16 GiB 的内存资源。该限制允许不到四分之一的扩展空间，为读者、未定义位编码和 SAT 算法留出了空间，这是一个保守的工作预算，并不能保证求解器的内存需求得到满足。该保护规则仅适用于重试操作：具有对齐端口的大型存储器仍然具有符号性，并且保持相同的证明模型。读取和写入路由的变异会验证这种对齐情况。不同的布局使用显式内存映射，包括不能使用上述元素端口归一化的非 2 的幂次打包内部维度，以及上述描述的银行式标量别名。别名也用于描述通过特定方式打包到更宽字长中的升序解包数组，同时保留每个元素内部的位信息。一个被赋值为整数的数组可以是一个向量，在任一读取器中，其元素 0 位于最高有效位上：SLANG 将 `async_fifo` 的二维数组作为一个寄存器，而原生 `read_verilog` 则每个元素对应一个寄存器。那些因优化而移除的固有扁平化词汇，由于无法被读取，导致编号中出现空缺，剩下的词汇则具有相关性。这些别名提出了一个状态关系，其初始值以及完整的下一状态函数仍需保持一致。降序打包内部维度可以产生相反的布局：原生格式将 `store_wbuf` 数据存储为四个 256 位字，而方言格式则使用十六个 64 位字。这种关系遵循标准化的内部元素顺序，每个数据状态位都进行配对，并且其转换过程也会受到检查。内存回退检查读取和写入地址、写入数据以及启用功能、时钟设置以及初始内容。

Slang 为 `bit`、`int` 以及基于它们的枚举变量提供了 IEEE 1800 标准中为双状态类型规定的零初始值。而原生语言 `read_verilog`、sv2v 和 Vivado 则不为这些变量指定初始值。因此，这类寄存器的初始值需要自行指定，或者比较结果会显示不同的初始化情况。

该证明采用了上述的状态和初始化检查，然后在组合转换模型中对 `equiv_make`、`equiv_simple -undef` 和 `equiv_status -assert` 进行验证。下一状态的数据最多由 32 位的数据组组成，因此不相关的寄存器不会形成一个大的求解查询。每一对状态位都会继续进行比较。这样可以避免复杂的布尔预处理操作，无需进行时间归纳或复位可达性假设。当每个等价单元都证明满足条件时，转换就是等价的。否则，SAT 编译器会检查每一个可观测输出以及带有未定义位跟踪的配对下一状态比特。首先移除模块上的综合属性 `keep_hierarchy`，这样对接点就会使两种设计都变得平坦。检查器在定义输入约束中，从未定义位跟踪中找出互补的布尔约束，并通过 SAT 方法证明这些约束的有效性，之后再将其移除。每个后续的查询都会选择其输出组的完整输入范围。在包含超过 4,096 个端口的切割中，会将这些大型家族的端口进行比较，这些端口的名称仅在其索引上有所不同，它们被划分为最多 256 位的组：Xilinx 视图中的 `coherence_home` 观察到了 21,437 个端口，其中大多数都是单引脚的每比特 LUT 原语，而有一个查询不符合阶段的限制。词级查询优先处理：它们会合并共享的算术运算，并快速完成大部分查询。每个查询的处理时长为 20 秒。那些未被开放的组，或者舞台的允许范围未达到的组，会进入第二阶段，该阶段会再次进行相同的比较，一次是在一个包含金子、门控以及门控的精炼副本的网表上，然后获取米特的通过值。首先，必须定义金的位置，因为斜接部分的未定义位跟踪会读取两种设计。其次，经过修正的副本中，每个未定义的多路复用输入和常量都应有明确的值（`opt_expr -mux_undef`、`setundef -zero`），并且这些值必须在金的位置处与金的值相等。在门被定义的情况下，每个细化步骤都有其价值，因此两部分结合起来就是原始的比较。这一结论仅成立在每一个门单元都能传播未定义的值时：对于未定义的输入，`$eqx`、`$nex` 和 `$bweqx` 可以被定义，因此带有其中一个未细化门的值会被进行比较。在 `read_verilog` 模式下，函数的结果在调用它的分支之外被定义为未定义，在 `eth10g_mac_rx` 和 `nic_pause_rx_wire` 模式下，这些未定义的值会交错排列 CRC 链，这些 CRC 链与 slang 的结构无关，因此进行组合比较的 SAT 算法无法完成。他们的精细处理在字级别得到验证，其中第二阶段会先对每个操作数进行查询，每次查询耗时 20 秒，总共持续 120 秒。位级回退功能能够同时映射最多 32 个开放观察组的范围。在编码未定义的比特后，它能够减少操作数的宽度。门映射通过少量运行时间位来折叠移位和部分选择操作，而 ABC 则合并等效的布尔节点。当数据路径具有宽移位或可变索引选择时，这种机制能够限制被映射在一起的圆锥数量。每一项开放定义性检查与价值验证都必须完成一个分区，并报告验证结果已通过。`observations.json` 将各个组映射回原始端口。这种 fallback 机制允许使用不同的内部线路，同时不会接受不同的转换方式。不要添加 `equiv_simple -short`：在固定工具中，带符号的 FMA 回归在启用该选项时会出错。不支持的状态布局、不匹配的初始化、工具错误以及未解决的证明都会导致任务失败。

[分片规划器](yosys_equivalence_shards.py) 使用 [记录的作业和内存测量数据](fixtures/ci_yosys_equivalence_shards.json) 将 2026-12-12 日进行的参考运行中的 4,833 次比较任务分配到 128 个任务中。它根据来源视图和安全工作线程数对比较任务进行分组，根据任务量分配分片，并将最长的比较任务优先分配到负载最轻的工作通道上。部分选择会根据其相对于完整处理的估计工作量来调整分片数量，同时至少保留每个选定视图/内存类中的一个分片。对一个类别进行少量选择时，会共享一个分片，而进行空选择时，则不会创建任何分片。所有视图共享同一个矩阵，可复用的证明工作流程为每个分片创建一个任务。模块列表在选择工件中呈现，从而保持矩阵的输出规模较小。新的、未测量的变体以串行方式运行，每个比较过程的运行时间估计都是完整的。如果 128 个分片会超出作业的时限，规划器会添加分片，直到达到 256 个分片的矩阵限制。如果仍然无法满足条件，则会出现“空间不足”错误。对规划器或其配置进行的更改会进行一次完整的分片分配。

参考信息与选择矩阵以及 [运行 48935664500](https://github.com/twosigma/frost/actions/runs/48935664500) 中的所有五个设计清单在查看方式和案例 ID 方面是一致的。第 0 至 25 个样本分别进行了一次之前未测量过的对比。规划器使用了每个经过的 `results.json` 行中监督者所花费的时间（6.310–766.216 秒）作为参考。每位工作人员收据都显示同一案例的通过情况，并且 `resources.json` 确认了有一位工作人员参与了该案例。

该固定装置保留了之前的工作任务和工件 ID、时序以及本地内存样本。来自运行 48473471898 和 48620883036 的验证步骤时间不包括镜像下载和检出的时间。用于匹配五模块选择的步骤时间，是根据记录的每个模块持续时间所分布的平均步骤时间来确定的。已更改选件，使用它们自己的收据。

对于这 26 个单比较的分片，`peak_bytes` 表示容器的 cgroup 上限值，至少也是工具在 Worker 接收端中的峰值值。有十六名嫌疑人的内存证据是完整的。在每种视图中，`store_wbuf` 达到了旧的普通等价限制，`tomasulo_wrapper` 则达到了旧的字级 SAT 限制。这十个设备能够保持它们的运行时间并遵守峰值限制，但会保留一个工作线程和整个容器，直到在更高的限制下进行测量。早期的 Yosys 日志需要为每个工具的执行结果提供一个峰值记录。一个完整的本地进程树样本可以提供缺失的内存信息。

每个分片使用一到四个独立的 worker 进程。其规划的内存为：主管进程占用 256 MiB，每个 worker 进程的内存为分片中测量到的最大比较数据量的 1.5 倍，以及 512 MiB 的解释器内存。该峰值是历史 Yosys 峰值、本地进程树 RSS 以及任何单个比较容器峰值的最大值，包括页面缓存。工作线程数量将缓存大小保持在 14,000,000,000 字节以内。 Docker 在禁用交换分区的情况下，同样会强制执行相同的上限，即在标准 [16GB 的 Linux 运行系统](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) 配置下，主机至少保留 2GB 的内存空间。而采用未知或不完整内存测量数据的变体则会占用全部的比较预算，并单独运行。重试状态/多路复用位预算则仍然是一个与 RAM 无关的独立工作指标。

每次提取、收集以及可选的内存映射都持续 180 秒。普通的等价性尝试需要 400 秒，词级 SAT 需要 1,260 秒，而第二阶段则包括其词级查询，需要 1,200 秒。每次比较还包含一个 4000 秒的监控器监控周期（总共 3940 秒用于阶段处理，另外 60 秒用于日志记录）。预测的 shard 处理时间加上 600 秒的初始化时间，必须保持在 360 分钟任务上限的 80%以下。 350 分钟的 shard 截止时间会将所有未完成或未开始的模块记录为失败，并留出时间上传证据。这些只是正常的执行时间估计，并不能保证所有模块都能在一个任务中完成所有阶段的执行。准备工作保留了其 16 个 900 秒的分配时间，以及初始化时间，这些时间总计不超过 330 分钟限制下的 80%。每个 Yosys 进程都拥有 14,000,000,000 字节的地址空间上限，并且拥有自己的进程组。

每位工作人员都会分别记录日志和结果确认单。主管需要收到零退出记录以及相应的通过确认单，并记录每个模块的名称和实例信息。在个别任务失败之后，主管会继续完成剩余的比较工作。工作线程超时、未命中、未返回结果或 shard 的截止时间已过，都会导致 shard 失败。清理操作会终止工作线程及其会话中的所有工具进程组，包括因工作线程终止而变得孤立的工具。始终运行的工件上传会保留汇总结果、收据、日志、脚本以及见证数据。在工作人员开始工作之前，会原子性地写入汇总库存信息，该信息会跟踪待处理和正在运行的模块。因此，终止 supervisor 操作不会使过时的传递子集成为唯一的证据。收入记录还包括工作线程和等待工具的高水位 RSS 值，包括在打印 Yosys 内存页之前被杀死的工具。`resources.json` 记录了分片的线程数量、计划内存以及实际容器的最大和最小容量，当 cgroup v2 提供这些数据时，托管运行程序可以验证内存余量是否充足。

对于代表性的本地运行，请使用新的输出目录：

```bash
./scripts/frost.py run python3 tests/yosys_slang_equiv.py prepare \
  --directory tests/sim_build/frontend-sample --view vector --only vec_fd_fma
./scripts/frost.py run python3 tests/yosys_slang_equiv.py prove \
  --directory tests/sim_build/frontend-sample --view vector \
  --cases '["<id from vector/inventory.json>"]'
./scripts/frost.py run pytest tests/test_yosys_slang_equiv.py -m synthesis -v
```

`plan` 命令重新打包了保存的矩阵选择，包括一个空的选项，而不会添加未选择的模块。如果没有保存的矩阵，它将使用保存的库存中的所有条目：

```bash
# 重新打包已保存的选择，然后运行一个本地并行性降低的 shard。
./scripts/frost.py run python3 tests/yosys_slang_equiv.py plan \
  --directory tests/sim_build/frontend-sample
./scripts/frost.py run python3 tests/yosys_slang_equiv.py shard \
  --directory tests/sim_build/frontend-sample --shard 0 --workers 1
```

`prepare --base <commit>` 提供了工作流程的基线，同时支持针对特定目标的局部调查。快速规划器测试要求对所选模块进行精确覆盖，平衡工作通道以实现完整通过，并且在无 RTL 选择的情况下不使用工具或分片。 [选择夹具](fixtures/ci_yosys_equivalence_selections.json) 记录了最近出现的未命中、部分命中以及完全命中的运行情况，以及相应的设置成本，由于缺少通过基准线，最近由 CI 触发的选择都是完全命中的。 Supervisor 会测试未命中的退出、终止、超时、缺失或过期的收据，以及耗尽的分片截止时间，包括孤立的工具进程。

回归测试恢复了原始的带符号 FMA 钳位功能，包括向量执行器 `~16'(...)` 的掩码以及 JALR `~XLEN'(1)` 在临时源中的掩码。他们还涉及了两个被 native `read_verilog` 误解的声明：一个 packed 结构类型的数组会失去其维度（`tomasulo_wrapper` 的向量配置记录），以及一个参数化的基本类型输出与解包数组的元素相连时会被丢弃（`coherence_read_select` 的选择数组以及 `store_queue` 的每条目写入地址与 Xilinx 原语相关）。每个恢复的拼写都必须失败，每个修正后的拼写都必须通过。FMA 和 JALR 使用实际的模块，16 位测试将两者都隔离在一个小片段中。本地接收还检查完整的待处理执行器，包括其真实的子接口，并进行修正和还原。检查回归涵盖了 `keep_hierarchy` 切割、索引读取旁边的内存端口、死亡写入端口、不同的地址宽度、去除了某些字的打包数组或整个数组向量、以打包方式存储的二维数组、以不同顺序访问读取端口，以及两种读取端口中是否包含地址名称的情况，那些能够保留独特特征的步法，以及那些会恢复到端口顺序的奇怪步法……，已签署，但来源不明的产品，庞大的符号性记忆存储量，超出了重试预算的范围，一个尺寸过大且位置错误的内存块，在映射过程中被直接排除了，包含所有重试预算信息（包括重复的内存名称），映射原因以及所有读者的预算情况、双状态寄存器的初始值、第二阶段的两个部分、一个用于测试未定义值的门电路、位于 `UNDEFINED_OBSERVERS` 之外的产生 x 值的单元（`$div`、`$shiftx`、`$pmux`）、每次降低时唯一的最终值 `check -assert`、忽略已合成单元 `unpack_memories`、超过截止日期后的重试操作，以及分组观察结果，每个修复的回归问题在修复后都出现了问题。单元测试能够检测出内存中未抽象化的部分以及端口的缺陷，同时，有界检查机制确保解包后的内存能够返回解包前内存的每一次读取结果。

[预算固定项目](fixtures/ci_yosys_slang_equiv_budgets.json) 记录了已完成阶段的代表性持续时间以及 Yosys 的峰值内存。[GitHub Actions 运行 48935664500](https://github.com/twosigma/frost/actions/runs/48935664500) 则记录了最长的提取操作、普通等价性检查以及字级 SAT 尝试的完成时间。其最长的第二阶段耗时 248.54 秒，Yosys 的峰值内存达到 4,073.81 MiB。本地测量仍然保持着最长的本地处理时间（180.25 秒）、最长的第二阶段处理时间（538.71 秒）以及最高的总存储量（7,990.59 MiB）。本地样本包括所有需要生成路径标准化的 ASIC 变体。

一项快速测试会检查所有 13 份所需托管收据的源数据和阶段。只有“详细说明”、“降低”以及第二阶段的要求，其持续时间至少需达到记录时长的 2.2 倍。普通的等价性验证（`equivalence`）和字级 SAT 验证（`proof`）属于初步的尝试范围。在超时情况下，普通的等价性转换到词级 SAT，后者会将剩余的约束条件传递给第二阶段处理。整个阶段截止时间的延迟是完成时间的下限。对这些尝试应用一个持续为 2.2×的边际值，可以不断提高它们的限制条件，因为更长的尝试会在每个新的截止点附近完成。

生产库存、精确的证明脚本、日志以及结果记录会被作为工作流工件上传。会使用本地验证样本模块，而不是运行完整的工作流库存。

### `test_run_formal.py`

关于各目标、每个目标的证明内容以及其假设，请参考 [形式验证指南](../formal/README.md) 部分。`tage_predictor_twin` 和 `ittage_predictor_twin` 目标将每个预测结果和 RAM 端口与原始预测器进行比较。`*_halfword_key` 任务还会将上半字的结果与方向预测器的 `HALFWORD_KEY` 设置进行比较。 `pd_history_twin` 目标将 PD 数据与历史数据在寄存器边界处进行比较，包括解码的数据包和所有训练输出。当 ITTAGE 覆盖快速获取的调用时，原始的 PD 数据会省略堆栈推送操作。该双处理器使用参考数据包来确认，经过修正的 PD 是否能够将地址推送到刚好在调用之后的位置。其 `prove_cold_return` 任务会设置候选者的 `COLD_RETURN`，并且在排除所有冷返回模式的轨迹上需要相同的输出结果，包括位于槽 2 气泡数据中的模式。其 `*_slot2_bimodal` 目标任务会设置候选者的 `SLOT2_BIMODAL`，排除那些仅由双峰比特预测被占用的槽 2 分支，并且要求所有其他数据包具有相同的输出。`backing_btb_twin` 目标涵盖了被保留和移位读取操作，以及所有五个 RAM 接口。 `predictor_fetch_contract` 目标会检查取指阶段的包以及已经寄存的 PC 输出。PD 比较会读取相同的包，并从 `predictor_fetch_contract.sv` 中恢复断言，将其作为输入假设。 `vec_int_exec_mask` 目标在 VLEN 128 时，会针对独立的位真值表，检查生产执行器的打包掩码逻辑指令。其深度为 12 的 BMC 包含重启和空体情况处理、尾部保留机制、任意寄存器重叠处理，以及针对相同来源的数据的独立读取副本机制。这 24 项覆盖要求包含所有八种操作和四种别名、一次正向重启以及一次传输拍，以完成这些任务。这两项任务都在 `.github/workflows/ci.yml` 的 `test-formal` 矩阵中运行，同时会检查预留资源和并行预算是否与 `tests/fixtures/ci_formal_budgets/` 一致（参见形式验证指南）。

```bash
./scripts/frost.py formal                          # 每项 CI 任务
./scripts/frost.py formal --list-targets           # 目标及其任务
./scripts/frost.py formal --target reorder_buffer  # 一个目标
./scripts/frost.py formal --target pd_backing_redirect --task prove_indirect  # 两个间接槽位
./scripts/frost.py formal --task bmc               # 每个声明了该目标的 CI 目标上都有一个任务
```

每个 CI 目标和任务对都是一个独立的 pytest 案例。选择 `LOCAL_FORMAL_TARGETS` 或某个 CI 目标的额外 `local_tasks` 以及 `--target`。例如，`./scripts/frost.py formal --target coherence_l1d_overlap` 会运行所有六个任务。CI 则运行 `overlap_array_prove`、`overlap_l1d_prove` 和 `overlap_array_cover`。它还同时运行 `coherence_l1d_local_overlap` 的两种证明和两种覆盖操作，这些操作能够检查写入完成情况以及所有权转移，同时具备单向和四向缓存中的独立更新能力。

`./scripts/frost.py formal --target coherence_l1d_sc_acquire` 执行单端点的读取检查。`prove` 和 `prove_prims` 通过感应方式检查可移植性和 Xilinx LUT 相位解码器。`cover` 和 `cover_prims` 对 LW 和 LR.W 进行 SC.D 碰撞和重试测试，同时处理在队列中的 AMO 或维护任务，以及每个信用停顿情况。 [形式验证指南](../formal/README.md#ci-task-budgets) 描述了相关假设以及见证流量。

CI 运行了 25 帧的 `vec_dot_exec` BMC，并在 VLEN 为 256 时计算打包字节的点积，同时处理两对 `rob_wrap`。这 34 帧的配对检查了两个被回收的标签。第 45 帧的 `successor_bmc` 和 `successor_cover` 对指令遵循了通过 CDB 完成的十二条重定向指令，其中包括在重新分配边缘进行的陈旧写入操作。

快速检查会将所有任务与 SBY 文件进行比较，并将点标记和换行标记与它们的安全模型和边界进行匹配。对于 `lq_l0_store_update` 以及本地 `store_wbuf_responses` 诊断，它会比较每个 BMC 和覆盖对中的解析模型命令、分阶段文件、属性计数以及深度。对于 `vec_sector` 模式，它们会检查 90 帧的界限以及限制有向覆盖关系的确切假设，这些假设与字节值 BMC 相关。对于组合式 `data_mem_response_mux` 模式，它们要求一个帧、一个断言，并且在每个可移植和 Xilinx 宽度变体中不需要任何状态或假设。选择没有匹配的任务是一个错误。快速检查要求将 CI 案例以不相交、全面的方式放置在 `test-formal` 矩阵中的 `.github/workflows/ci.yml` 中，并且要求在并行加载下至少实现测量运行时间的 2.2 倍，如形式验证指南中所记录。在第二次提交比较的层次中，`rs_payload_twin:cover_cmo_request` 需要两个副本同时提交请求。该覆盖层使用真正的整数运算。六个安全任务仅共享用于匹配输入的自由算术值。该通用任务还会检查发射、形式验证以及标签和操作数之间的关联。在形式验证模型中运行 `python3 tests/rs_payload_twin_partition.py`，以检查编译后的比较结果，并运行覆盖测试。

运行 `./scripts/frost.py run python3 tests/vector_options.py` 以获取向量选项的 JSON 清单。它列出了每个形式视图和已经寄存的测试平台中的顶级选项、任务模式、配置项状态、顶级覆盖选项、包值以及直接切换绑定，包括那些仅通过名称即可访问的选项。一个证明可以包含多个设计。比较 `modules` 和 `shipped`，以查看哪些独立默认设置与内核传递的值不同。`missing_ci_proof` 列出了未被发现的 RTL 消费者，而 `missing_by_target` 显示了各个目标点处的差距，包括局部检查。`missing_by_target` 中的列表仅用于参考信息。 `gated` 表示因宽度或接口限制而禁用的浮点运算选项。请检查任务的假设条件，以确保指令和调度方案符合要求。

`test_vector_options.py` 检查每个选项边界处，CI 安全任务是否使用了所有已发布的开关值。它分别检查了 11 个已跟踪的包默认值，因为继承新值的证明可能需要新的不变量。已知的开集会跟踪局部配对和预读证明目标，并且当这些目标获得 CI 安全任务时，其规模会缩小。单元测试平台和可达性任务则提供独立的证据。

内存检查包括步长 8 解码器、裸加载和转换加载、元素运行以及在 `vec_head_stride_span` 中的准备工作。在 `vec_vmu_ctx` 中，CI 保持有序的路由处理和 512 位校验，有序的错误和上下文覆盖功能，仅启用早期加载的覆盖功能，而在 `ctx_fast_cover` 中，则启用所有三种选项。本地任务 `early_bmc`、`ctx_fast_bmc` 和 `err_fast_bmc` 分别使用加载后的设置，这些设置包括生产许可、无约束授权以及错误响应。它们的命令是连续的。覆盖程序会检查两个加载项都指向同一个目标时的字节路由情况。`vec_sector` 中则检查了 8 步数据。早期的 `vec_unit_prepare` 算术 BMC 检查一个算术指令和一个内存操作。`vec_fp_release` 内存检查允许在仍在排队进行冲突的浮点运算时开始加载操作。 `stale_clear` 突变在一个地址处使用交替的加载和存储操作，而 `stolen_credit` 则会在接纳队列模型中导致出队停顿。这两种情况都需要一个命名的断言失败，并且需要启用提前加载功能的 VCD。

在 VLEN 256 时，将 [发射与内存检查](../formal/README.md#vlen-256-issue-and-memory-traffic) 从非零重启状态加载到引擎中，比较每个 VMU 的写回字节，并检查双命令路由。共享端口的浮点运算情况下，除了加载操作外，还会检查有效寄存器预留情况。队列和 VMU 写回检查则使用归纳法进行处理。这两种交通模型各自检查 14 帧数据。

在形式验证中，`test_predictor_mutations.py` 会修改 John Goodacre 的 backing BTB 和 TAGE/ITTAGE 预测器设计中 RTL 版本中的一个表达式、条件或寄存器赋值。它破坏了目标表的外置折叠索引，使拥有间接提供程序的读取阶段更新中的目标正确性失效，从持有的 backing BTB 的有效性清除中移除了重定向操作，破坏了查找方向-历史折叠，并翻转了已经寄存的 PD 间接可用性标志。三个案例涉及对 BTB 的清除操作：第一个案例是将 BTB 无效化从 IF 的请求中移除，第二个案例通过清除操作保持训练阶段的有效性，第三个案例则通过清除操作保留第二个镜像的写入索引。在构建中，当设置 `COLD_RETURN` 时，有四种情况会改变冷返回：它刷新一个后备条目，在禁止跳转预测时，它重新定向，它的权限与在停顿期间被冲刷的数据包一起保留，另一个大小的后备条目不会阻塞它。三个案例涉及第二槽位双峰 fallback 情况：PD 在默认构建中使用该位，该位会覆盖被标记为未获取的方向，IF 则从错误的一半字中读取该位。另外两个案例是在 IF 提供输入字段之后，PD 的第二槽位 rs1 或 rs2 中交换了位 4 和位 3。每个断言都需要在相应的早期源断言处有一个反例。取指情况会反转服务中的第二个槽位上的分支标志，并且需要数据包检查器来识别该标志。在取指阶段，有三种情况会破坏方向预测器的半字键：第 2 个槽位取指的是下半字的匹配值，未命中的表会保留字的标签，而键会被应用两次。每个断言必须恰好匹配一次，每个案例都需要在指定的断言处有一个反例，并且需要保存一个求解器追踪结果。

在形式验证中，`test_fp_forward_wake_mutations.py` 将孤立的 RTL 错误注入到 John Goodacre 提出的流水线标量 FP 执行和前向唤醒设计的证明的私有阶段副本中（`fp_engine_op_class`、`fp_forward_wake` 和 `rs_divide_gate`）。这些案例涵盖了操作码类协议、FIFO 信用和负载跟踪、CDB 路由保留和授权交付、FP 站引擎门控、双通道上的包装器前向字交付、唤醒通道和源选择排除、消费者冲刷覆盖率、新标签的发放、ROB 标签的重新分配，以及繁忙输入转换。每个案例都需要在其目标断言处有一个反例，并且需要保存一个求解器追踪结果，同时有 360 秒的运行时间限制。

在形式验证中，`vec_unit_prepare` 通过 75 个框架检查相同的六种存储到步长的断言，涉及缓存的单元步长、未缓存的单元步长，以及缓存的掩码步长第二次加载。每个场景都包含一个 BMC、一个匹配的绑定覆盖以及一个未绑定的绑定证书：`store_walk_bmc`、`store_walk_uncached_bmc` 和 `store_walk_serial_bmc`，分别对应 `*_inputs_prove` 任务以及 `store_walk_assert_cover`、`store_walk_uncached_cover` 和 `store_walk_serial_cover`。每个证书都证明了所有 48 个替代值：43 个输入端口和 5 个被黑盒化的引擎输出端口。该指令退休覆盖了三种场景中的每一个断言触发点，包括串行接受以及两个头部 VRF 端口。`store_walk_cover` 仅在深度为 90 的情况下运行两个未缓存的场景覆盖：一个是在重叠准备之后的遍历操作，另一个是在指令退休之后进行的加载操作的 VMU 写入操作。 `test_vec_store_walk_mutations.py` 使用缓存的绑定模型和深度来修复三个问题，这些问题可以通过 ABC 和 SMT 方法解决：旁路较早的存储操作、在存储摘要中省略 VMU，以及在确认之前删除存储操作繁忙报告。 ABC 必须报告失败并保存 `trace.aiw`，SMT 必须失败 `p_walk_after_vector_ack` 并保存一个 VCD 跟踪。快速检查需要完整的证书覆盖率，以及每对边界 BMC/覆盖器都具有相同的模型和深度。CI 还运行了八个 `vec_head_admission` 和 `vec_issue_admission` 任务。

在形式化 CI 中，`test_vec_vmu_fwd_mutations.py` 会在 RTL 或验证代码的私有阶段副本中植入向量内存单元从加载到存储的转发设计中的每个错误，并运行 `vec_vmu_ctx`、`vec_vmu_fwd_idle`、`vec_fp_mem_overlap` 或 `vec_unit_prepare` 中的一个任务来捕获该错误：转发会等待未命中的写入操作或存储扇区窗口中的某个字节，或者等待那些未被读取的字节，存储记录的所有权和完成状态，响应错误，有无转发情况下的构建比较，允许 FP 读取器提前发射的例外情况，以及未被纳入准入不变式的记录。该案例仅因其包含的断言失败，同时保留了相关跟踪信息，之前报告相同缺陷的断言在該运行中被移除，而两个案例修复了副本循环或双寄存器副本的问题，从而确保其更详细的证据能够保持有效。

在形式验证中，`test_vec_vmu_pipe_mutations.py` 在 `vec_vmu.sv` 的私有阶段副本中植入了十五个流水线与流式收集相关的缺陷，并运行 `vec_vmu:bmc` 或 `vec_vmu_ctx`（`ctx_bmc`、`route_bmc`、`err_bmc`），以验证每个断言是否以保存的求解器跟踪失败：阶段 A 或 M 进入冻结的下游阶段，阶段 L 忽略槽位或队列的占用情况，过早的 `ctx_issuing_q` 发布、存储端在存储切换时的覆盖位或结果过时、跨扇区传输的未屏蔽数据、从阶段 A 获取的请求地址、保留存储报告的最终扇区为空、被占用的阶段在致命停止后仍然继续运行、`o_ready` 在阶段仍被占用时断言 从当前寄存器而不是下一个寄存器获取流处理切换结果，且阶段 G 的最后一个捕获标志或阶段 L 的空标志从未被设置。

在形式验证中，`test_vec_fp_options_mutations.py` 在向量 RTL 的私有副本中植入了九个漏洞，并作为复位后的有界检查，运行 `prove` 任务、`vec_fp_exclusive`、`vec_int_idle` 或 `vec_fp_due`。每个任务都必须以保存的跟踪信息失败其指定的检查。这些漏洞使得一个用于合并打包点的指令能够提前发射，使得一些不应该同时发射的指令也能同时发射，还会过早地报告整数执行器处于空闲状态，或者将浮点操作数寄存器加载到错误的位置。

`test_pa_bridge_mutation.py` 在每个 AXI 地址通道上，使用私有的测试环境运行 64 GiB 的证明，并且要求在该通道的完全偏移断言处有一个反例。 `test_probe_launch_mutations.py` 对 `load_queue:bmc_probe_launch` 执行了四个形式验证的负面控制（移除 `!probe_zero_hold`，在冲刷时清除 `twin_wait_q`），以及对 `coherence_store_boundary` 执行控制（将 SQ 转发匹配延迟一个周期，并从 `coherent_sector_hold` 中移除 `push_prev_q` 的推送匹配项）。每个控制点都需要在指定的断言处发生故障，并且需要保存一个 Yosys 见证文件。这两个加载-队列操作都使用了在深度为 12 的 BMC 的私有副本上的 `smtbmc boolector`。这两种情况都在第 5 步失败。每种情况都允许有 660 秒的时间来准备模型、进行搜索以及重新执行见证文件。这些副本保留了完整的探测启动配置、假设和断言。未经修改的证明版本可以在 ABC 环境下运行。 `test_lq_port1_amo_mutations.py` 对 `load_queue:prove_port1_amo` 执行了四种形式验证的阴性测试：从 `issue_block_q` 中移除 `older_amo_block_d`（测试 SQ-forward 和 L0-hit 碰撞情况以及未修改的感应排斥机制），并清除分配时间 `older_amo_dep_d` 的重建过程。每种阴性测试都有一个 180 秒的子过程限制。积极的 `prove_port1_amo` 证明具有 360 秒的时限。`test_coherence_l1d_path_mutations.py` 在 `coherence_l1d.sv` 的私有副本中植入了两个漏洞。每一个能够证明 L1D 命中路径读取-槽事实的阶段，以及每一个假设这些事实的阶段，都必须以反例让 `p_route_path_request` 失败，因此假设的事实并不能掩盖这两个漏洞。这两个错误都发生在 `coherence_l1d_link:s1_path_prove`、`s1_controller_prove`、`coherence_l1d_home:path_prove` 和 `prove` 阶段。直接的 `prove` 任务会检查路径请求，同时考虑归属节点，并参考其他结论组的前期检查结果。第一个错误会导致所有类型的读取操作都触发路径请求。第二个方法可以让响应端口释放因未读取查询而滞留的空闲插槽。第一个错误在第三步出现，超出了归属节点的复位基础情况。第二个错误在第八步出现，超出了每个阶段的复位基础情况。在这些情况下，测试会保留该阶段的前提和目标，并运行足够深入的有限检查，以发现错误。

`test_coherence_l1d_lemma_mutations.py` 在存储空间中埋下隐患，以对抗那个单端点的零线所引发的麻烦，全缓存行和撤回式控制 BMCs 以及零缓存行 BMCs 假设：一种双分配方式，使得其缓存行无法被记录，这种情况必须失败 `coherence_l1d:coh_l1d_buffer_lemma_prove`（从复位状态开始，以 8 帧为单位的有限搜索），以及一个横跨各个区块设置的上层区域标志，该机制能够保留每一个引理，但在假设了这些引理的情况下，仍然会在 `coherence_l1d:coh_l1d_zero_bmc` 和 `coherence_l1d:coh_l1d_zero_stream_line_bmc` 阶段失败。该形式验证工具 `aplic_msi_mutations.py` 会检查基线和孤立的突变体，同时使用 cocotb 和形式验证方法进行检测。在应用编辑之前，该工具会使用 `sby_config.stage_proof` 将验证证据的 `[files]` 输入数据以检查-相关布局进行复制。这包括了被嵌套的 Yosys 脚本读取的文件。内联的 `[file]` 部分会与证明一同传输。

在常规的手动 CI 运行中，选择 `aplic_msi_mutations` 以在每个 [APLIC MSI 故障](../hw/rtl/peripherals/aplic/README.md#verification) 周期添加一个任务。CI 会运行所有五种故障（`supervisor_shift`、`retire_at_accept`、`unlocked_writes`、`generator_ie` 和 `fixed_priority`）。可以通过使用 `./scripts/frost.py run python3 tests/aplic_msi_mutations.py --fault supervisor_shift` 在本地运行一个任务，或者省略 `--fault` 来依次运行所有五种故障。

每个测试阶段都会对测试平台、固定装置、测试平台以及测试样本进行 `sim_build/` 阶段的测试。未经修改的 `aplic_msi` 测试平台以及 `aplic:msi_prove` 测试平台必须在单独的副本中检测到故障之前通过测试。定向的 cocotb 测试必须未能通过预期的断言，而 `aplic:msi_bmc` 必须在相应的 RTL 断言处报告一个反例。对于 `retire_at_accept`，第二次有界检查会省略未处理的转换断言，并在新的副本中要求在守恒断言处有一个反例。 CI 会保存每个故障的日志和 XML 报告。

`formal_selection.py` 列出了工作流程的 **其他任务** 分片对应的 pytest 节点 ID。输入一个或多个仓库路径后，系统会列出读取这些证明文件或其声明输入的情况。列表中包含诸如两个 AXI 突变之类的固定装置用例。如果没有输入路径，则系统会列出整个分片的情况。使用 `--shard` 来选择另一个形式验证任务。

```bash
./scripts/frost.py run python3 tests/formal_selection.py formal/free_undefined.ys
./scripts/frost.py run bash -o pipefail -c '
  python3 tests/formal_selection.py formal/line_port_axi_bridge.sby |
    xargs -r -d "\n" python3 -m pytest -m formal -v --durations=0
'
```

CI 运行 [取指侧带传输检查](../formal/README.md#fetch-sideband-delivery)。下面的三个命令会执行所有五对安全和覆盖检查。存储和 hart 检查使用归纳法。队列和 PD 检查使用相同的六个框架来进行安全和覆盖检查。 `test_fetch_sideband_delivery` 负责保护配对模型、属性计数、数组大小以及在存储和传输边界处的切割信息。

```bash
./scripts/frost.py formal --target fetch_sideband_store
./scripts/frost.py formal --target fetch_sideband_delivery
./scripts/frost.py formal --target fetch_parcel_delivery
```

默认的运行器超时时间为 40 分钟，每个任务的 SBY 和运行器配置分别存储在 `formal/*.sby`、`tests/test_run_formal.py` 和 `tests/fixtures/ci_formal_budgets/` 中，而当前的分片分配和作业限制则存储在 `.github/workflows/ci.yml` 的 `test-formal` 矩阵中。预定的本地真实数组检查涵盖了三个互补分区中的 80 个周期：`coh_l1d_local_data_bmc` 检查字节的保留情况以及延迟的探测数据，`coh_l1d_local_hold_bmc` 检查宽有效载荷的身份和持有情况，而 `coh_l1d_local_control_bmc` 则检查每一个断言。这些检查之间没有相互依赖的情况。快速测试会确保模型与预定的本地覆盖范围相匹配，断言选择涵盖了所有属性，并且每个任务恰好在单个 CI 作业中运行。

该脚本化流检查使用相同的分割方式，共分为 42 个周期：`coh_l1d_stream_bmc` 保留所有断言，除了五个宽 payload 身份和 hold 断言，这些断言由 `coh_l1d_stream_hold_bmc` 进行检查。而自由输入无存储流模型也在第 24 层使用相同的分割方式（`coh_l1d_stream_free_nostore_hold_bmc` 和 `coh_l1d_stream_free_nostore_bmc`）。快速测试能够确保模型匹配和属性覆盖率的完整性。

六个深度为 32 的无约束输入流任务，启用了存储功能，会检查所有非负载断言。这些分区涵盖了端点区分性、存储头部和排除、存储获取、授予和快照处理、读取和命中路径行为，以及其余的控制断言。

四个存储边界的 BMC 加载到深度 114，由十二个独立任务执行。其中一个任务负责检查所有被监视的存储器的控制状态。值检查使用四个加载-发射窗口，分别用于存储 0 和 2，以及存储 1 的发射。存储 3 有一个不受限制的任务。加载深度为 120 的任务在帧 57 处进入交接阶段，并在帧 92 处结束（将 BMC 恢复至深度 120 是一个开放的 [验证项目](../ROADMAP.md#verification)）。在此期间，加载的 BMC 保持深度为 140，由五个 BMC 任务以及一个顽固的致命诱导组成。相同扇区和不同扇区的 AMO 断言、致命/粘滞检查、探测发射检查、SC 检查以及直接/链接的存储-归属节点检查作为独立任务运行，无需考虑跨分区的情况。`--verbose` 打印求解器输出。

`coherent_hart_cache:coh_hart_maint_owned_prove` 通过归纳法证明了 `coh_hart_maint_prove` 拥有 286 的事实。在自由状态对中，`coh_hart_maint_free_owned_prove` 通过 PDR 证明了所有权，`coh_hart_maint_free_prove` 则假设这些事实以验证剩余的 89 个断言。独立的快照所有权和剩余的 PDR 任务分别独立地验证所有权和可见性。每个形式验证都声明了一个工作线程数量（`workers: 1..4`）和预算约定，由 `test_atomic_proof_pairs_and_formal_shards` 对 `fixtures/ci_formal_budgets/` 中的每个案例记录进行验证。形式验证通过 `tests/ci_parallel.py formal` 来执行。有一个工作线程负责保持 pytest 的收集顺序。在有多名工作线程的情况下，调度器会选择等待时间最长的任务，但前提是该任务符合当前的内存预算。调度器会使用每个任务记录中最大的 `memory_peak_bytes` 或 `peak_bytes` 值，以及任务记录中保留的观测数据。`tests/ci_formal.py` 中的 `FORMAL_MEMORY_BUDGET_BYTES` 设定了默认的预算为 12.0 GB，因此在 16 GB 的内存环境中，剩余 4 GB 的内存可供使用。那些没有记录到峰值，或者峰值高于预算范围的任务。

并行分片要求每个任务都有记录的最大执行时间，并且在调整了竞争因素后，为任务和工作负载都提供了足够的时间。每个作业允许在 360 分钟的限制内，至少使用其计划中的 2.2 倍的处理时间。如果一个作业包含多个一致性 L1D 任务，那么该作业的最大执行时间限制为 330 分钟。 `workers` 字段即使在作业名称中包含 `serial` 时也能控制并发性。[形式验证指南](../formal/README.md#ci-task-budgets) 描述了案例的分配方式以及新案例的分配位置。`test_parallel_formal_jobs_follow_their_memory_plan` 通过工作线程队列重新执行每个并行作业，并将其与预算计划进行比较。对于参数化突变，`ci_formal.py` 中的 `collected_case_budget` 在某个参数的限制比函数的上限更严格时，会应用测试模块中的 `mutation_timeout_s`。

存储使用 360 分钟的时限来完成一项完整的工作。三阶段 L1D 链接验证任务（`coherence_l1d_link_s3_prove`）在一个单工任务中运行，任务时限为 7800 秒。其他链接任务则在两个或三个工单中运行。单阶段联合证明的任务限制为 4,500 秒，而归属节点存储对证明的任务限制为 1,260 秒。任务成本包括恢复的本地完成结果以及最大适用的历史已完成观测结果。

每个形式验证队列都会传递 `--memory-records`，以生成包含每个新传递任务的最高内存值的 JSON 数据。队列报告会决定任务是否需要上传一个 `formal-memory-<memory_index>` 工件。该矩阵为每个分片分配了一个稳定的索引，因此重新排序也不会影响上传名称的连续性。一个需要重复使用所有证明的作业无需进行上传。调度器会跟踪每个任务在占用时隙时的最大并发数（`max_overlap`），并在任务失败或超时时计算其他任务可以共享的时隙。只有通过的任务才会生成内存记录。 `tests/import_formal_memory.py --run <run id>` 将 `memory_peak_bytes` 写入 `fixtures/ci_formal_budgets/measurements/` 中。默认情况下，对于具有确切峰值或边界的任务，会采用最大的调整后峰值作为参考值。如果原始样本的值更大，则可以使用更大的值。对于仅使用原始样本的任务，可以使用 `--accept-sampled` 来表示。默认情况下，如果 `max_overlap` 的值大于 1，则整个文件将被排除在外。 `--accept-overlapped` 使得该文件中的每条记录都具备执行资格，包括后续的单任务操作以及确切的记录。后续单任务的生命周期可以继承之前重叠任务的峰值值。使用 `--allow-lower` 可以允许降低记录的值。记录的峰值值使得调度器能够并行执行任务。 [形式验证指南](../formal/README.md) 表示该方法及其测量到的误差。`FROST_PARALLEL_CLAIM_TIMEOUT_SEC` 用于设置一个工作线程，该工作线程会等待一段时间后再尝试获取一个空闲时间槽，而不是一直进行轮询操作，并行运行器会设置该值。每个收集到的案例都需要有测量记录，包括那些需要汇总时限的案例，并且在并行加载的情况下，每个任务和每个案例的边际至少要有 2.2 倍。对于通过重叠任务来测量的托管持续时间，将观测到的 `max_overlap` 记录为 `parallel_workers`。例如，在双 worker 的工作任务中，`coh_l1d_multi_data2_bmc` 会涉及到 `"parallel_workers": 2`。其持续时间已经包含了在该 worker 数量下的竞争情况。对于可以重叠的任务，`tests/ci_formal.py` 会在任务中的 worker 数量超过测量值时应用完整的竞争因子。一个需要三名工作线程的任务，其完成时间是一名或两名工作线程所需时间的 1.28 倍。两个需要三名工作线程的 L1D 任务（索引 7 和 8）各自需要 330 分钟来完成。其他需要三名工作线程的任务（索引 24、60、64、65 和 72）各自需要 360 分钟来完成。在这七个队列中，最大的三个保留内存的界限之和小于 12.0 GB。工作流程列出了每个队列的 worker 数量和内存索引。

两个双工作线程的 L1D 队列采用测量的持续时间和内存限制来进行打包。在 12.0 GB 的预算范围内，较长的队列可以与适合其旁边的工作共享一个运行器。作业顺序采用由此产生的内存感知计划。

加载队列的内核配置、忙碌端口禁用型 BMC、L1D 控制证明以及其他探测证明在其原始深度上使用独立的断言组。`test_formal_control_partitions.py` 会将其实际制定的断言组合与原始模型进行比对，包括相同的假设和覆盖范围。请参阅形式验证指南，了解每组数据的测量方法和预算要求。

形式验证中，存储每个文件一个名为 JSON 的记录，因此独立任务的添加会与普通的 Git 操作合并。在 `fixtures/ci_formal_budgets/measurements/<test-module>/` 目录下添加一个文件，该文件的唯一键是完整的 pytest 节点 ID，其值包含 `seconds` 和 `source`:

```json
{
  "tests/test_run_formal.py::TestFormalVerification::test_formal[example_prove]": {
    "seconds": 10,
    "source": "example-source"
  }
}
```

将文件命名为案例名称的缩写形式，例如 `test_run_formal/TestFormalVerification.test_formal.example_prove.json`。可以重用现有的源代码，或者在 `fixtures/ci_formal_budgets/sources/` 目录下为现有记录添加一个新的文件。用于保留汇总数据的文件则每个任务使用一个文件，位于 `fixtures/ci_formal_budgets/job_measurements/` 目录下。在刷新任务时，将其之前的观测数据保存在 `observations` 数组中。将 `seconds` 和 `source` 设置为最大保留的已完成测量值，以便策略检查能够保留之前的余量。制定作业预算前，先更新所有耗时变长且已完成的用例。将各用例的最大耗时相加，再加上准备时间，得到作业预算。旧的汇总值无法覆盖尚未记录的较慢结果。若一次运行的实际耗时超过用例时限除以 2.2 所得的值，必须先提高时限，才能用该结果设置 `seconds`。在此之前，将结果保留在 `observations` 中，并计入作业预算。只有在证明仍然包含其运行的引擎、选项和脚本时，才需要添加运行操作。添加的源文件并不重要。如果某项优化显著缩短了任务时间，优化之前的测量记录可能带有 `superseded` 原因标记。该测量仍保留在历史记录中，但不再参与确定 `seconds`，后者取未被取代的测量值中的最大值。 `ci_formal.load_formal_budgets()` 会组装与策略检查中使用的相同的 `sources`、`measurements` 和 `job_measurements` 字典，并会排除文件中的重复记录键。不需要共享索引或合并驱动程序。

<a id="environment-and-output"></a>

## 环境和输出

`scripts/frost.py` 按名称转发 `COCOTB_*` 和 `FROST_*` 变量。当设置仿真快捷键时，这些快捷键也会继承这些主机设置。

- `cocotb` 和 `pytest` 传递 `OPT_FAST`、`OPT_SLOW`、`OPT_GLOBAL` 以及 `VERILATOR_NUMA_STRATEGY`。
- [`native`](../hw/sim/native/README.md#running-applications) 传递 `ASSERTIONS`、`SAVABLE`、`PORTABLE`、`STATIC_RUNTIME`、`CXX_OPT_FAST`、`CXX_OPT_SLOW`、`CXX_OPT_GLOBAL`、`NATIVE_LDFLAGS` 和 `VERILATOR_NUMA_STRATEGY`。

例如，`SAVABLE=1 ./scripts/frost.py native hello_world` 构建的模型支持检查点功能。使用通用的 `run` 命令时，可以直接将这些设置传递给工具，就像在 `./scripts/frost.py run make -C hw/sim/native build SAVABLE=1` 中那样。

| 变量 | 用途 |
|----------|---------|
| `COCOTB_TEST_FILTER` | 测试功能的正则表达式。运行器会在通过 `--testcase` 传递的值后附加 `$`。 |
| `COCOTB_RANDOM_SEED` | Cocotb 激励种子。CLI 的 `--random-seed` 参数会设置该种子，并在 `FROST_DDR_MODEL_SEED` 未设置时提供 DDR 时序种子。 |
| `FROST_BOUNDARY_NEGATIVE` | 在边界日志中设置指向特定案例名称（例如 `mask`），以注入结果不匹配的情况。 |
| `FROST_COCOTB_MEM_CONFIG` | 应用内存层（默认为 `bram`，或 `ddr`） |
| `EXTRA_CFLAGS` | 额外的固件编译器标志。`scripts/frost.py` 将这些标志转发给容器。 |
| `FROST_RANDOM_START_SEED` | 用于启用随机寄存器与存储器上电状态的种子字符串，每次运行都会打印出该字符串以及 Verilator 的种子值。 |
| `FROST_DDR_MODEL_SEED` | 对整个系统架构和直接 DDR 仿真进行延迟（1 到 160 个周期）、抖动以及重排序的仿真。可以单独选择 DDR 通道阶段和 AXI 流。仿真结果会打印出包括固定参数在内的有效设置。它还负责调度 cocotb AXI 的流量、响应时间以及排序，同时也会处理 cocotb 本身的相关操作，除非设置了 `COCOTB_RANDOM_SEED` 或 `RANDOM_SEED`。缓存机制则保留其编译后的时间调度信息。 |
| `FROST_DDR_STRESS` | 在具有 DDR 种子的情况下默认为 1，否则为 0。启用连续响应功能。IRQ 和向量比较的兼容性时间保持不变。 |
| `FROST_DDR_MAX_STALL` | 在 AR、AW 和 W 中，每个系统连续停顿的最大次数（0..65535，默认在压力模式下为 3，否则为 0）。即使队列已满，仍可能导致请求被阻塞。 |
| `FROST_DDR_{RD,WR,AR,AW,W}_SEED` | 可以用 1 到 65535 的值覆盖单个服务或 READY 阶段。 |
| `FROST_DDR_WATCHDOG` | AR 周期内的无进展限制值（默认值为 1024，值为 0 则禁用此功能）。故意的停顿、未完成的倒计时以及响应背压都是无效的。 |
| `WAVES=1` | 在仿真工作目录下写入 `dump.fst`，该目录的默认路径为 `tests/` |
| `FROST_COVERAGE=1` | 采用行和分支覆盖率以及覆盖点进行构建（参见 [覆盖率](#coverage)） |
| `FROST_COVERAGE_TOGGLE` | 在 `FROST_COVERAGE=1` 的情况下：`0`（默认值）会禁用切换覆盖率功能，`1` 会收集默认设置，`control` 会选择控制信号。这两个切换设置共同构成了 `frost`，而 `--public-flat-rw` 则与之相关联。 |
| `FROST_COVERAGE_DIR` | 每个运行都会写入自己的覆盖率文件（默认值为 `tests/coverage`，相对路径从仓库根目录开始） |
| `NUMBER_OF_CPU_CORES` | 并行 Verilator 构建任务（默认：每个内核，种子扫描会将任务分配给其工作线程） |
| `FROST_VERILATOR_PREBUILT_RT` | 默认为 `0`。在干净的 cocotb 构建中，将 [镜像运行时间比较](#build-products) 设置为 `1`。 |
| `FROST_SIM_CXX` | C++编译器用于 `tests/Makefile` cocotb 仿真模型：只需一个可执行的文件名或绝对路径，无需空格或 shell 元字符。如果“Unset”或为空，则在 `PATH` 时选择 `clang++`，否则选择 `g++`。[原生运行器](../hw/sim/native/README.md) 会读取 `FROST_NATIVE_CXX`（或 `CXX`），而独立的 `tests/net10g/` 则通过 `g++` 进行构建。 |
| `FROST_NATIVE_CXX` | 适用于 [原生运行器](../hw/sim/native/README.md) (`hw/sim/native/Makefile`)的 C++编译器：仅提供一个纯可执行文件名称或绝对路径，不得包含空格或 shell 元字符。由 `scripts/frost.py` 转发，`FROST_NATIVE_CXX=g++` 为可移植的回滚版本。在直接调用 `make` 时，命令行参数 `CXX` 会覆盖继承的 `FROST_NATIVE_CXX`，除非命令行中还传递了非空参数 `FROST_NATIVE_CXX`，环境变量 `CXX` 仅在 `FROST_NATIVE_CXX` 未设置或为空时生效，并且不会通过 `scripts/frost.py` 进行传递。当两者均未设置或为空时，如果在 `PATH` 状态下，则选择 `clang++`，否则选择 `g++`。 |
| `FROST_NATIVE_BENCHMARKS` | `1`（默认情况下）在预构建的、支持断言的 `frost-native` 模型上运行断言覆盖率较低的标量向量程序。为 cocotb 设置 `0`。这些程序会检查缓存层上的 NIC 复位历史，保护无时钟的 NIC 访问，并在每次通过之后观察 10,000 个周期。如果向量前面有空格，则可以使用“PASS”作为标签。其后只能使用 CR 和 LF。BRAM 和 DDR CoreMark 的值始终保留在 cocotb 中。向量字符串、性能、利用率以及软件结构在每次启动时都使用与 cocotb 相同的 UART 验证器。用于广告 `misa.V` 的配置文件则使用 cocotb。 |
| `FROST_NATIVE_CAPTURE` | 一个非空的目录会选择 cocotb Run 1 参考值作为本地奇偶校验。校准的追踪路径和观察器请求也会选择 cocotb，包括任何非空的 `FROST_FULL_LINE_WATCH`、`FROST_BP_COUNT` 或分支追踪范围、跳过或循环设置。 |
| `FROST_FULL_VISIBILITY=1` | 使用 `--public-flat-rw` 而非 `hw/sim/frost_cocotb_visibility.vlt` 来构建 `frost` |
| `FROST_VERILATOR_THREADS` | Verilator `--threads` 在选择性可见性 `frost` 构建中不使用波形或覆盖率（默认值为 1，上限为 `NUMBER_OF_CPU_CORES` 以及 Python 可用的 CPU 数量）。`WAVES=1`、`FROST_COVERAGE=1`、完全可见性以及单元级构建会使用一个线程。 |
| `FROST_RETIRE_TRACE=1` | 在重排序缓冲区中启用 `tests/retire_trace.log` 在 `frost` 中运行（默认值为 0）。包含重排序缓冲区的单元默认会启用其写入器。 |
| `COCOTB_MAX_CYCLES` | 每次应用程序运行的周期预算（默认值为 500,000），一些目标自行设定预算 |
| `COCOTB_COREMARK_MAX_CYCLES` | CoreMark 与 CoreMark-PRO 的循环预算（默认值为 15,000,000，对于 `coremark_pro_loops` 类型，注册表设置为 20,000,000） |
| `COCOTB_AMO_TORTURE_MAX_CYCLES` | AMO 中断工作周期预算（默认值为 6,000,000，注册表为 `amo_irq_torture_sim` 设置值为 12,000,000） |
| `COCOTB_COREMARK_PROGRESS_INTERVAL` | CoreMark 进度诊断间隔以周期计算（默认值为 500,000），`0` 会禁用可选的每周期 Python 观测器，就像 CI 对 CoreMark-PRO 所做的那样。 |
| `COCOTB_NUM_RUNS` | 在共享的测试平台上，每次启动后都会进行复位操作，且启动次数较多。测试平台会检查完成后的计数结果。默认值为 2。在 DDR 模式下，该运行程序会为以 `rerun_after_reset=False` 开头的条目设置 1 的值。有些条目直接设置了数值。 |
| `FROST_CALIBRATION_TRACE_PATH` | 记录一次运行中对 [性能模型](../perf-modeling/README.md) 变量的校准数据，其他 `FROST_CALIBRATION_*` 变量用于指定运行、窗口以及更多输出文件。 |
| `FROST_CALIBRATION_TEST` | 将校准捕获限制在该注册表测试所指定的运行范围内 |
| `FROST_CPU_PERIOD_PS` | 在 `frost` 构建中启用 `ASYNC_CPU_CLOCK=1`，实际程序和调试测试平台使用此周期来驱动独立的时钟。 |
| `FROST_CPU_PHASE_PS` | 选择独立时钟时，初始的 CPU 时钟相位以 ps 为单位，默认值为 700 |
| `FROST_ASYNC_CPU_CLOCK` | 在 `test_run_yosys.py` 综合测试中，`1` 使得独立的 CPU 边界成为可能 |
| `FROST_YOSYS_EQUIV_DIR` | 用于前端等价性脚本、日志和见证文件的空目录（默认是 pytest 的临时目录） |
| `FROST_REUSE_DIR` | 开启形式验证和综合过程的 [重复使用](#reusing-formal-and-synthesis-results) 参数，标记位置在该目录中（相对路径以仓库根目录为起点），如果未设置或为空，则所有任务都会运行，且不会读取或写入任何标记 |
| `FROST_SKIP_IMAGE_ON_ALLHIT` | 将 Actions 仓库变量设置为 `0`，以加载每个模拟器生产者的镜像。默认值为 `1`。 |
| `FROST_REUSE_TOOLS_ID` | 工具镜像的身份，需要与 `FROST_REUSE_DIR`（`python3 tests/ci_reuse.py image-id --archive <archive.tar>`）一起提供 |
| `FROST_REUSE_FORCE` | `true` 或 `1` 会运行每个任务，并刷新其标记。 |
| `FROST_REUSE_MAIN_RUN` | `main` 次运行的计数，标记仅在十次计数的一个块内被重复使用，在第一次运行时不会被重复使用。 |
| `FROST_REUSE_MAIN_LIFETIME` | 开始计算 `main` 次运行的次数，另一个生命周期的标记不会被重新使用。 |
| `FROST_REUSE_NO_RTL` | `true` 用于标记为 [`[no-rtl]`](#landing-without-rtl) 的推送操作，它重新使用了过去十个计数的标记。 |
| `FROST_REUSE_CANARY_SEED` | 运行次数（在 `main` 上，即 `main` 运行的次数），用于选择负责执行特定任务的任务 |
| `FROST_REUSE_REPORT` | 每个任务对应一行 JSON 数据的文件：已验证的、已重用的、处于测试阶段的、失败的 |
| `FROST_NIC_MAC_CLOCKS` | 验证框架的默认设置。`1` 同时启动两个 NIC 的 MAC 时钟。`0` 保持时钟运行，并将时钟验证结果输入为低电平。在这种模式下，测试平台在访问 NIC 寄存器时会失败。TestRIG 使用验证框架的 RAM 进行设备访问，并且 NIC 的连接被断开。 ISA、折磨程序以及 TestRIG 运行器的默认值为 `0`。 |
| `MEMORY_LINK_STAGES` | 在 `frost` 构建版本中，hart 与集群内存之间的注册阶段（默认值为 0）。`*_link1` 注册表条目通过一步操作来运行内存系统程序。 |
| `MISALIGNED_HW` | 使硬件能够完成对未正确对齐的普通加载和存储操作的处理，这些操作会存储到缓存的 DDR 中。默认值为 1，表示使用缓存层，值为 0 则表示不使用缓存层。将值设置为 0 可以测试固件在处理这两种内存布局时的表现。 |
| `SIM_FAST_MAINT` | 在一次仿真周期中，清除标签、一致性状态以及替换位，在复位时，还会清除 L1I 标签以及替换 RAM，每当发生无效化操作（默认值为 1）时，也会执行上述操作。L1I 无效化操作可以在任一模式下，在一次周期内清除所有有效的触发器。数据 RAM 不会被清除。硬件使用 0 来表示这些操作。连贯的隔离措施使得脏的 L1D 数据仍然可以被归属节点使用。物理地址访问权限（1 GiB / 裸访问）的 CI 作业使用 0 作为起始值，以覆盖实际的复位过程。 |

### DDR 时序与重放

单元测试 A 会运行独立的 DDR 时序变体。它们的短运行过程与单元分割内存和时间预算中的较长构建过程并行进行。

在整系统运行阶段，最后的 `-GDDR_MODEL_LATENCY`、`-GDDR_MODEL_LATENCY_JITTER` 和 `-GDDR_MODEL_REORDER` 值分别起作用。运行程序在 `FROST_VERILATOR_EXTRA_ARGS` 之前应用注册参数。`DDR_MODEL_LATENCY` 环境变量会固定基础延迟，除非被参数覆盖。空值则固定为默认值（系统为 80 个周期）。在没有种子或引脚的情况下，SoC 使用 80、0 和 0 作为输入值进行覆盖。运行器会拒绝原始的 DDR 时序参数，以保持 IRQ 预算、校准清单和模拟器的同步。HDL 在启动时会检查这些有效值。重新排序的值必须为 0 或 1，且最大延迟值必须能够存储在 16 位内，包括在启用重新排序的情况下，最多可额外增加 7 个周期。

对于处于 READY 高电平状态的空闲通道，在压力模式下，最早的响应传输时间是在槽分配后 `max(1, draw)` 周期后，在兼容性模式下，则在一个周期后。关于队列和配对的具体时间，请参见 [DDR 服务规则](../hw/rtl/lib/cache/README.md)。 `axi_behavioral_memory_*` 时序案例会检查请求、首次报价和传输边沿，这些边沿遵循固定的时间表，并且具有不同的读取和写入 ID。重新排序案例还会检查在背压情况下，超车 B 响应是否保持稳定。密集的、双列直插式的宽存储结构能够匹配传输拍的分割写入响应，并验证数据回读。Python AXI 和线路对等体需要经过 1 到 `max_eligibility_delay` 个周期才能达到资格。它们的 `timings` 记录将之与首次提交和被接受的传输拍区分开来。突发序列化、仲裁和背压可以延迟传输。

<a id="build-products"></a>

### 构建产品

有关 C++编译器的默认设置和覆盖值，请参考 [工具指南](../docs/tooling.md#tool-versions)。CI 从工作流的 `env` 中获取 `FROST_SIM_CXX` 和 `FROST_NATIVE_CXX`，这些值会被规划器、模型生成器以及所有消费者读取。因此，更改其中的一个设置就会同时影响所有相关的内容，包括指令包键和仿真重用键。 `test_run_cocotb.py` 会清理由其他编译器生成的构建文件（同时，当 `.build-config` 发生变化时，`hw/sim/native/Makefile` 还会清理过期的对象和预编译的头文件）。直接的 `make` 操作在 `tests/` 中是不适用的，因此需要在切换后运行 `make -C tests clean`。Tier-1 非 RTL 摘要（`tests/ci_config_identity.py`）和模型指令包缓存键（`tests/ci_sim_models.py`）都包含 `tests/cocotb_test_filter.mk`。 `tests/ci_sim_reuse.py` 也会通过 `tests/Makefile` 和 `tests/net10g/Makefile` 对其进行跟踪。

CI 和多配置仿真工作流程会将 `FROST_VERILATOR_PREBUILT_RT` 同时传递给镜像构建和仿真作业。将其保持为 `0`，直到托管比较包含镜像构建和传输成本以及冷仿真密钥。使用 `1` 时，镜像会在空目录中创建六个独立的 Verilator 运行时对象。[运行时辅助工具](verilator_runtime.py) 会检查固定的清单、对象字节数据以及排序后的编译器参数。 Clang 必须在清理模型目录后，选择已记录的目标、资源目录、GCC 安装位置以及排序后的包含路径。依赖项、符号链接及其父级必须与记录的路径相匹配，且属于根目录，同时排除组级和全局级的写入操作。直接 CI 消费者以结账所有者的身份运行。

只有使用 VPI 进行验证框架的 Clang `-Os` GNU C++17 覆盖率构建才能使用这些对象。生成的链接顺序、模型、验证框架以及预编译的头文件属于每次构建的结果。该辅助工具会检查 `SHELL` 和 `.SHELLFLAGS` 的值和来源，并通过构建的 make 标志进行验证，随后使用 `make -n` 预览编译器命令。默认目标 `Vtop` 以及所有六个运行时目标必须使用 GNU make 的默认设置。在安装之前，生成的片段会再次对这些值进行验证。在 `MAKEFLAGS` 中，唯一允许继承的赋值就是来自架构运行器的 `frost` 和 `cocotb_tests.test_real_program` 对。那些经过初始化的 DDR 参数在运行时作为输入，它们与从 Verilator 命令中过滤出来的三个时序设置完全匹配。额外的制造选项、缺失的对象、可写入的路径、额外的输入、跟踪、SystemC 以及预定的延迟都使用了生成的默认规则。该开关参与了模型和仿真的重用机制。在切换模式时运行 `make -C tests clean`。

要验证工具更新，请使用临时备份，并使用 `--build-arg FROST_VERILATOR_PREBUILT_RT=1` 构建镜像。在该镜像中，检查配方、输入路径、依赖关系以及对象摘要。在运行 `pytest tests/test_verilator_runtime.py` 作为非根检查点所有者之前，先运行 `sha256sum /opt/frost-verilator-rt/v2/manifest.json`，并将 `tests/verilator_runtime.py` 的临时副本中的 `MANIFEST` 设置为候选摘要。确认 `test_live_runtime` 能够正常运行并通过测试。该工具在比较原始版本、隔离版本和镜像版本之前会进行 pin 校验。在确认了三个版本并审查了相关输入信息后，才采用该候选引脚。

本地原生运行器将可执行文件缓存到 `tests/sim_build_native/` 中。它使用包含检查源、构建设置和本地工具版本在内的 CI 模型密钥。不同的运行时种子可以使用相同的可执行文件。共享 `FROST_COCOTB_LOCAL_CACHE` 的 worker 会在那里使用相同的缓存。一个构建会将其可执行文件和配置文件一起发布在一个锁定目录下。在 `tests/` 中运行 `make clean-local`，以删除默认的构建目录。

Cocotb 的构建过程会生成文件到 `tests/sim_build/`，而 Cocotb 会将测试结果写入 JUnit 文件到 `tests/results.xml`。只有当模拟器以状态 0 退出，并且生成了无失败或错误的全新报告时，Cocotb 的运行才算成功。至少必须有一个测试能够正常运行。如果您指定了 `--testcase` 或 `COCOTB_TEST_FILTER`，则至少有一个执行案例必须符合您的正则表达式以及注册表所设定的任何过滤器。在 `cocotb` 和 `pytest` 快捷方式之外调用运行器时，请先清理 `tests/`（先处理 `./scripts/frost.py run make -C tests clean`）。如果 `doctor` 报告了工具未命中或版本与 Dockerfile 不符的情况，请重新构建镜像。如果长程序运行时间过长，请先使用扩展限制测量一次完整的通过运行，然后为其设置预算裕度。

对于每个运行周期，小型 L2 应力项集合的预算分别为：`drain_trapframe_test` 为 1,000,000，`restore_window_stress` 为 3,000,000，`pde_return_hazard` 到 `COCOTB_MAX_CYCLES` 为 4,000,000。`linux_irq_find_next_slot_test` 则设定了 1,000,000 个周期的预算，使用相同的变量表示。

`memerr_test_seeded` 将 DDR 时序和随机启动种子均固定为 `41317470809-test-verilator-10`。它在 BRAM 配置下检查两次致命写回错误，两次运行之间复位 20 个周期，在 DDR 配置下检查一次。“Cache management and memory errors”分片将它与使用作业种子的 `memerr_test` 一同运行。

任务 C 以 510 秒的加载时间运行 `test_memerr_decerr_rd_preserved_retry` 程序。它执行了一个 DDR 解除操作，并确认发生故障的加载程序仍然能够保留其目标寄存器，然后在 MRET 之后重新尝试填充操作。任务 D 从任务 C 获取 `vec_fp_exec_v128`，以确保计划能够在预算范围内完成。逐出地址的确定取决于 FENCE.I 之后的 CSR 结果以及每次之前的读取操作，因此，在目标存储安装之前，推测性填充无法使逐出集变得活跃。

`bus_error_test` 程序有四个注册表项，用于注入 DDR 读取错误。`ptw_fetch_bus_error_test` 在每个 Sv39 级别检查 S 模式取指过程，并查找陷入 32 位指令的地址。`ptw_misaligned_bus_error_test` 检查上层页面的陷入地址以及分割存储的两部分的保存情况。 `vec_ptw_bus_error_test_v256` 检查加载在 `vle8.v` 上的故障元素中的 `vstart`，以及修剪后的 `vl` 在 `vle8ff.v` 上的状态。`l2_prefetch_bus_error_test` 使用相邻缓存行中的依赖负载来训练 L2。它在对同一缓存行的访问之前，先检查读取错误计数器和粘性状态位，然后再检查精确的访问故障和另一个已计数的读取错误。

`async_hello_world`、`async_nic_loopback` 和 `async_dma_torture` 程序配置分别采用了具有相位偏移的一致性、更快的 CPU 以及较慢的 CPU。这些配置在 DMA、NIC 和一致性分片中的两种内存配置下都能运行。 `axi_cdc` 和 `axi_cdc_256` 分别以 512 位和 256 位的宽度，在 6/17 纳秒、17/6 纳秒以及相位偏移 10/10 纳秒的时钟频率下，同时传输所有五个通道的数据。他们会检查每个停顿通道中六个传输拍的传输情况，同时关注其他通道的进展，并通过 FIFO 循环和单周期 READY 脉冲来确保订单的按时完成。在复位过程中，这些停顿点会导致 RAM 读取时的交通堵塞，以及断言和释放命令时的停顿，其中包括释放过程中的第二次脉冲。`axi_cdc_reset_pair` 在时钟停止的情况下重复进行队列中交通的复位操作。`cdc_mailbox` 则检查连贯的快照。 `cdc_reset_pair` 通过停止的时钟来检查复位释放。它分别检查每个时钟的断言以及每个同步复位触点的单沿触发情况。单位预算为 `axi_cdc_256` 提供了 30 秒的时间，为 `axi_cdc_reset_pair` 提供了 24 秒的时间，以等待相关的测量数据。 `soc_axil_async_1300`、`soc_axil_async_3000` 和 `soc_axil_async_7000` 目标负责检查存储映射、子系统复位、制造体复位，以及 AWUSER 标记的调试模式存储镜像在那些 CPU 周期内的复位情况，其中 SoC 周期为 3000 ps。7000 ps 配置在单元测试 CI 作业中运行。手动控制的 `soc-clock-and-timer` 内核运行另外两个内核。这些目标以及使用公共时钟的 `soc_axil` 内核会检查：对未映射地址 `0x4003_1000` 进行调试写入时，是否能在外部内核复位的情况下获得稳定的释放响应。这些控制内核还会分别检查在没有复位且没有调试标签的情况下进行相同的写入操作时的结果。这些镜像的 BRAM 存储单元通过将指令读取和写入地址分开至少一个 SoC 周期，并确保在读取仍占用端口时，写入地址已经到达。它们的写入响应范围允许在 CPU 运行速度超过 SoC 时，进行分段的编程操作。 `soc_async_reset` 检查保留的写入操作，并在第二个镜像停顿时要求接受较晚的调试写入地址。在复位后，该字被取消，测试平台会检查错误响应，并通过新的镜像来确保被取消的字永远无法到达指令内存。 `frost_async_reset` 检查了与已配对系统复位相关的情形，此时 CPU 处于停止状态，时钟也处于停止状态。在这种情况下，已经寄存的 fabrics 和内核复位会被触发并释放，同时也会检查电源开启时的复位情况，此时 SoC 时钟处于停止状态。这两种情况都要求冷复位在编程时钟的过程中等待延迟的 CPU 时钟。

`dma_cdc_reset` 以一个待处理的别名读取开始，并检查第一个 SoC 边沿、所有五个 FIFO 复位对以及每个通道的两边。在 `ndmreset` 期间，它还通过部分写入和停顿读取来使 SoC 时钟停止。CPU 在四个或五个释放边沿后停止工作。两个时钟必须在其中一个释放之前，同时采样两个引脚的高电平状态。重新使用这些标识符时，必须只返回最新数据和响应。`dma_cdc_reset_seeded` 会处理第一种情况，即随机启动状态且没有存款的情况。在初始化过程中，测试平台会复位时钟，并在驱动第一个时钟边沿之前发出上电复位信号。为了重复下一次测试，需要设置 `FROST_RANDOM_START_SEED`，并让 `dma_cdc_reset` 与 `--testcase dma_cdc_first_soc_edge` 一起工作。

`x3_ddr_init` 和 `vcu118_ddr_init` 仍然可以支持初始化器进行 16 次写入操作的限制。一个接受八个写入请求的节点在 ID 为零的情况下，会暂时延迟对下一个地址和数据的处理，直到 B 节点检查完成，并且只有在最后一个响应被释放之后，才会继续处理后续数据。

`x3_ecc_consumer` 将 poller 连接到实际的 MMIO 单元。它采集消费端端的报告，并在系统重启时检查 sticky UE、分片维护写入、延迟错误、中断启用以及同时清除 STATUS。在内核发布之前，板对仅允许使用 ECC_ON_OFF。

这些复位测试平台使用带有时钟和 DDR 接口的物理顶部，以及一个四字扫描功能。`vcu118_ddr_init_reset` 中断可以分割写入操作，同时处理 SW5 导致的锁定丢失问题，并且可以在所有四个 CPU/4 阶段中调整校准阈值。它会在时钟跳动、按钮按压以及锁丢失等情况下，检查所有四个 LED 输出。`x3_frost_reset` 和 `x3_frost_reset_div2` 用于测试 GTY 时钟路径。`x3_frost_reset_div3` 和 `x3_frost_reset_div4` 则用于选择 MMCM。他们会停止并重新启动那些有未处理写入操作和 ECC 读取操作的时钟，检查互连处的复位功能以及 AXI 提供的功能，并进行重新校准测试。第二次的 UI 复位会中断最后一次的分隔保持阶段以及释放序列。X3 设备将投票间隔缩短至 16 个周期。它连接了生产的 BRAM 加载器，包括其两个生成的 AXI 内核的模型，并且具有 16 个 CPU 时钟周期的安静时间。测试平台会检查第一个不间断的复位间隔，以不同的顺序提供写地址和数据，同时也会进行停顿操作，并允许在释放命令之后进行写入操作。它会停顿该命令，并通过复位操作将其中断，之后 CPU 会保持停顿状态，除非它已经完成了复位操作。此外，当写入操作接受了一半或写入脉冲为高电平时，时钟也会停止。只有在 CPU 保持完全静止状态之后，写入操作才能到达 BRAM，在时钟停止期间进行板级复位会阻止未采样脉冲的发送，而如果在时钟停止之前已经采样了指令副本的脉冲，那么对指令副本的分阶段写入仍然可以在复位保持 CPU 静止的情况下，在第一次返回 CPU/4 边缘时完成。测试平台在内核运行期间以及运行过程中读取命令地址。在停顿之后，测试平台会接受 AXI 读取响应，并确保在镜像加载复位状态下保持不变。当前，加载器在读取时返回零值。还有三个加载器案例，它们都使用了 BRAM 控制器的两个命令：在控制器接受写入操作后发出脉冲，在之前发出脉冲，就像在生成的内核中那样。在释放命令之后直接进行的写入操作必须保持 CPU 处于等待状态，直到发出新的命令。一个释放命令，其响应需要等待，必须保持 CPU 处于运行状态，直到该响应被接受。任何高于镜像值的写入操作都不应到达 BRAM，而位于与命令地址在最高位不同的地址处的释放键也不应终止这种保持状态。另外两例（`test_reset_during_write_after_key_keeps_hold` 和 `test_reset_during_half_write_after_key_keeps_hold`）表明，在完整或单通道写入操作完成后，复位信号出现延迟，并验证 CPU 会一直保持等待状态，直到出现新的复位信号。此外，`tests/test_image_load_hold.py` 在一个 CPU/4 时钟周期内，对每一个不同的复位到达顺序，都运行一个无限制的 SBY ABC PDR 证明（`test_hold_survives_reset_skew_proof`）。该证明证明了保持性条件仍然成立，并且在一个不间断的密钥中，没有新的写入操作，密钥的响应恰好在两个 CPU/4 时钟周期后结束。只有写入指令才能在释放后恢复对资源的锁定。该验证机制会拒绝复位同步器和启动计时器之外的设计逻辑，这些逻辑会在其三个阶段中的任何阶段读取一个未校准的复位值。预设的故障负控制机制（`test_hold_proof_catches_planted_faults`）会检查该验证结果本身。 `bram_ownership` 在默认的静默时间内将加载器连接到 `soc_top` 和 CPU 的 AXI 主设备。它存储了一个 CPU 存储，该存储位于缓存后面的低 BRAM 中，缓存的写回操作需要等待 4,500 或 9,000 个时钟周期，然后写回相同的数据到 JTAG 中。存储必须首先加载，JTAG 数据必须保持，第二次加载镜像必须再次等待。只有在存储加载完成后，才能响应保持命令。如果 DDR 不接受任何操作，则不会写入任何数据。BRAM 控制器的模型使用生成的内核的顺序进行操作。在最后一次采样校准后，两个开发板都需要有 20 个稳定的时钟频率。X3 还会检查至少 16 个重叠的 CPU/4 复位时刻，包括在第二次用户界面复位后，当两个 CPU 时钟都在运行时。它检查在控制器用户界面复位时进行的 ECC 读取操作失败的情况，以及通过校准损失导致的延迟响应。另一个独立的负面控制机制会丢弃已接受的扫描结果，而不会发出复位信号，并验证 CPU 是否仍然处于锁定状态。这些模型会独立地执行这些输入操作，而与生成的 IP 无关。缺失的设置、早期发布以及超时会导致运行失败。

单元测试 H 中的时钟电路使用相同的板载固定装置。它们的注册表条目将 `-DFROST_BOARD_CLOCKS`、`--timing` 和 `--assert` 设置为编译生产时钟模块，以替代直接驱动的时钟端口。使用 `./scripts/frost.py cocotb <key>` 运行一种配置。

* `vcu118_clock_<hz>` 可以接受 `100000000`、`162500000`、`200000000`、`240000000`、`250000000` 和 `280000000` 作为 `<hz>` 的输入。数字 MMCM 从配置好的乘法器和除数中获取两个输出时钟。它在采集过程中启动这些时钟，并且需要四个反馈信号才能锁定。该测试在启动时、时钟丢失后以及按下 SW5 使时钟运行或停止后，对 CPU、CPU/4 以及自由运行的 150 MHz 时钟信号进行 480 个参考周期的计数。该测试还会检查 DDR 复位情况，并排除故意交换两个 CPU 时钟信号的情况。
* `x3_cpu_clock_gty_div1` 和 `x3_cpu_clock_gty_div2` 分别引导程序完成两个校准步骤、两次超时处理、未完成操作、在 TXOUTCLK 停止且仍在运行的情况下失去完成操作的机会，以及仅失去校准锁的情况。该装置将超时时间设置为 24 个监督周期，而复位操作则设置为 5 次。它从采样边缘开始，将每个 supervisor 周期内的两个 TX 脉冲进行复位。该测试会检查用户时钟的使能、时钟比率、在第二个合格的 CPU 边缘的锁定情况、在停止缓冲器的边缘的丢失情况，以及精确的复位间隔。其负控制功能使记录的复位脉冲缩短一个周期。

这些设备会检查数字线路和时序。采集时间、时钟相位以及生成的 IP 响应都是仿真过程中的选项。需要运行 `./scripts/frost.py pytest -k test_board_clock_guard` 来进行单独的 Fast Python 检查。每个合法的配置都必须在时间零点之后继续进行。不支持的速率、时钟范围超出 1-4 或脉冲宽度超出 1-24 时，必须停止相应的时钟模块的诊断功能。

`frost_reset_release` 检查 FROST 中的复比特流水线。其明确的外部 DDR 变体 `frost_reset_release_x3` 和 `frost_reset_release_vcu118` 分别使用 64 KiB 和 32 KiB 的指令缓存。它们在核心处于复位状态的情况下，测试 30 位和 31 位的地址窗口。 BRAM 程序随后会请求一个缓存行，将其置为脏缓存行，并强制进行逐出操作。X3 变体还会直接向 FROST 发送短脉冲，检查首先传输到 UART 的 BRAM 字节，此时 FIFO 为空。 VCU118 变体在背压情况下，分别拥有读取用的 SLVERR 和写入用的 DECERR，且这两个部件位于不同的启动模块中，没有使用 ECC 读取器。单元测试 D 在 CI 环境中运行 X3 变体，而单元测试 E 则在 CI 环境中运行 VCU118 变体。包括编译过程在内的初始本地运行时间，X3 变体需要 134 秒，而 VCU118 变体则需要 91 秒。使用 `./scripts/frost.py cocotb <name>` 来运行它们。

`ddr_reset_distribution` 和 `ddr_reset_distribution_async` 使用共同的且独立的时钟来检查外部 DDR 复位。这两个条目都支持 RTL 断言。在时钟停止的情况下，它们会触发制造器复位，并在释放过程中重复该操作。使用共同的时钟时，这五个输出控制项会立即被隔离。当使用独立时钟时，CPU 的复位会在第三个时钟边沿被触发。测试平台会评估每个采样阶段以及每个时钟边沿后的分布情况。对于单个稳定的脉冲，原始掩码会在第 5 个时钟边沿后下降，分布情况会在第 8 个时钟边沿后发生变化，桥接过程会在第 9 个时钟边沿后发生，而 CPU 的复位则会在第 10 个时钟边沿后触发。

`platform_dma_reset` 和 `platform_dma_reset_async` 在外部 DDR 传输激活的情况下，从 BRAM 固件中执行 DMA 复制操作。每次操作都会中断一个待处理的连贯读写操作，并且会导致一次仅针对内核的复位，该复位持续时间为一个 SoC 时钟周期。共同时钟测试还会在一个单边缘上施加一个 2 皮秒的脉冲。复位时钟的测试脉冲在时钟边沿之间完全复位一次仿真周期，并且需要在该复位时钟的第三个边沿进行复位操作。均会检查复位边沿和进入复位边沿，将所有 CPU 复位信号与 SoC 的 CPU 复位信号进行比较，在释放后重新使用读取和写入 ID，并检查复制的字节和返回的信用值。该独立时钟测试平台还会在时钟边沿之间发出仅针对 DDR 的脉冲，以中断实时读取或写入操作，并同时检查两个域中的复位状态。`platform_dma_reset_async_hw_init` 会运行相同的测试用例，同时设置硬件 L2 的遍历功能。 `frost_reset_release` 检查复位同步器及其对应的边沿状态，然后从 BRAM 固件中加载缓存数据。在启动复比特流水线稳定后（五个时钟上升沿），其 L2 监控器开始工作，此时平台与 L2 阵列仍处于复位状态，该监控器会检查一次完整的初始化过程。`frost_reset_release_hw_init` 变体会检查所有 8,192 个 L2 集合，并覆盖在加载数据到达归属节点过程中的所有步骤。在 L2 仍处于复位状态时，立即在释放 DDR 和系统复位输入之前，对两个 bench 的 RTL 断言进行复位操作，并检查在加载之后这些断言是否仍然处于激活状态。硬件初始化键仅适用于 CLI 环境，因为每个键都需要单独的全平台或全系统构建。他们记录初始化周期，并记录在遍历过程中观察到的请求。

`platform_ext_ddr_reset` 和 `platform_ext_ddr_reset_link` 中断用于处理外部 DMA 和 AXI4-Lite 流量，同时需要复位 DDR。仅 CLI 使用的 `platform_ext_dma_b_visibility` 也使用相同的外部 DMA 路径，并且采用 32 字节的 L2 缓存行结构。它保存了归属节点上最后一次传输拍的写入操作，检查了停顿后的响应以及立即进行的逐字节读取回读操作，并确认最后一行填充错误是否会导致出现一个 SLVERR B 错误。

`platform_ext_ddr_reset` 和 `platform_ext_ddr_reset_link` 可以区分出处于停顿状态的外部 DMA 填充待替换行与已接受的、带有旧数据队列的 DDR 读取操作。冲突的流式写入操作会导致待替换行变为“脏待替换行”。单独的脉冲中断仅适用于 AW 和 W，而同时发生的 DDR 写入操作则等待 B 的完成。这些测试会重新使用外部的 DMA 标识符，并检查新的数据，其中链接阶段的数量为零或一次。

当 `ddr_dma_reset` 和 `ddr_dma_reset_link` 的时钟达到完成时间时，它们会中断连续的读取或写入操作，当桥接器提供新的 DMA 请求时，它们也会中断该操作。它们使用外部 DDR 接口，零个或一个或多个连续链接阶段，以及 1、2、3 和 8 个时钟周期的脉冲。每个步骤都会检查旧设备的相关信息并进行相应的处理，然后需要重新启动固件程序，以便通过相同的标识符来复制新的数据字节。他们还执行了一项非常特殊的请求，即停顿的 DMA 寄存器读取操作，以及 hart 所处理的、不可缓存的 Svpbmt 存储和加载操作。在 AW 和 W 之间的存储中，会观察到在一致性桥上的缓冲 W，因为多路复用器可以从 hart 接收两个通道的数据。`ddr_dma_reset_stopped` 通过 `frost` 执行这些路径操作，并在时钟停止期间完全执行复位脉冲，然后检查首次恢复的边缘。它还会让 DDR 读取操作停顿，直到解码器将地址缓冲起来，然后在整个时钟停止期间保持 ARREADY 为高电平。外部 DDR 请求的确认信号和响应信号必须在任何时钟边沿之前下降，并且在第一次恢复采样传输复位时保持低电平。重新启动后的固件必须复制一个新的字节。

`./scripts/frost.py cocotb memory_cdc_late_alias_core_reset` 通过 1.3 纳秒的时钟、3 纳秒的 SoC 时钟以及外部 DDR 来测试 `platform_top`。一个不可缓存的 Sv39 叶子节点向 `0xC000_0000`（AXI ID 32）发送一个字节加载指令。在没有复位的情况下，它必须取指来自 `0x8000_0000` 的冷缓存行，并将数据传递给 `0xa5`。在本地状态 6 期间仅进行 CPU 复位时，必须清除被中止的回复，同时不将其发布，并允许重新启动的 hart 重新执行加载操作。

[原始排队读取跟踪](fixtures/memory_cdc_late_alias_core_reset_trace.txt) 展示了在启动取指过程中，存储操作如何阻塞了冷填充操作。在将请求推入交叉点后，取指和存储操作被暂停，内核复位。当系统重新启动时，请求到达从设备，此时两个内核的复位操作仍然保持。该 SoC 会中止开始的别名操作，因此测试会保持从设备的本地端口处于忙碌状态，直到复位释放。SoC 在开始别名操作之前会清除中止状态。读取测试需要 DDR 填充以及其 `0xa5` 数据，同时 ID 32 处于无效状态。主设备必须在发出重启取指之前，丢弃旧的别名回复。新的 hart 必须重复页表遍历，并在 4,096 个 CPU 周期内从驻留行中接收到 `0xa5`。该测试同时检查了连贯读取和单个 DDR 行的填充情况。

在停顿的 AR 情况下，DDR 的 ARREADY 保持较低状态，而 SoC 的 AR 缓存中有一个较早的推测性冷读操作，其别名数据则被排队在交叉点的 AR FIFO 中。复位操作会释放 ARREADY，并完成原始的别名加载操作。复位情况下，内核复位请求保持高电平，持续 24 个 SoC 时钟周期，同时 DDR ARREADY 保持低电平。当两个内核的复位信号都降为低电平时，ARREADY 才会释放。测试平台会记录 CPU 端的 AXI 读取操作及其响应。该陈旧掩码必须与因内核复位而放弃的未回复的读取结果相匹配，包括任何已排队中的取指。在第一次复位时接受的回复会在该时刻将其 ID 从内存中清除。所有旧的响应必须在重启取指之前被清除，而较早的 DDR 响应则必须在别名填充其行之前被清除。重新加载后，加载程序从被旧别名填充的行中返回 `0xa5`。

存储单元将 `0x39` 写入同一个字节。一个被标记的 BRAM 标记使得重新启动的 hart 会跳过存储过程。半字加载会检查目标字节及其未改变的相邻字节（`0xd2`）。在没有复位的情况下，存储过程必须正常完成。在状态 6 开始时复位会中断存储操作，使其在达到连贯的接入之前就终止，从而留下 `0xa5`。由于 AW 和 W 在复位时仍被排队，归属节点必须填充线路并合并该字节一次。只有旧的 B 响应才能使过时的 ID 32 失效。测试确认主设备确实丢弃了该加载，重新启动的 hart 没有进行任何写入操作，且加载返回了 `0xd239`，并且该行数据没有再次被填充。

`./scripts/frost.py cocotb memory_late_alias_core_reset` 通过 DDR 别名进行冷加载和字节存储操作，使用外部 DDR 模型，并共享 CPU 和 SoC 时钟。在主机接受复位时，旧的访问操作会填充该线路。复位操作以及两种和二十种边缘接受复位机制会在旧的连接到达归属节点之前就中断它。在重新启动的内核获取指令之前，旧的响应会被清除。这些控制机制在复位状态下也能正常运行。

在重新启动时，BRAM 标记会跳过存储操作。第一次别名读取会检查完成存储后的合并字以及 abort 后的原始字。短脉冲会触发低于平台 20 时钟复位最小值的操作。在公共时钟情况下，操作会以手动方式运行在 [扩展 Cocotb 复位内核分片](#extended-cocotb-cache-checks) 状态。分时钟模式在单元测试中运行。

<a id="board-phy-interfaces"></a>

### 板级物理接口

选择一个没有应用程序的用例，其值为 `./scripts/frost.py cocotb <key>`。单元测试 H 会执行这些用例，并启用断言功能。相同的开发板夹具将真实的封装连接到子系统端口。完整的封装会保留生产时的计时器值。

* `vcu118_eth1g` 将 Clause 22 PHY 对端连接到管理接口，并驱动数字 PCS。它检查复位和稳定间隔、引导写入、接收计数器轮询以及两个时钟确认引脚，在初始化前后，针对 TX 锁定、RX 锁定、PCS 复位和时钟使能的所有组合进行相关操作。它比较了 GMII 字节、错误、状态以及每字节在 1、10 和 100 时钟下的帧内寄存链接丢失情况。在 SW5 和 MMCM 锁丢失之后，它会在停止的管理时钟间隔内重复进行引导过程。
* `x3_nic_gty_supervisor` 和 `vcu118_nic_gty_supervisor` 使用短计时器来在第一次和第十次重试过程中同步移动块锁，并在仅接收数据的状态下与一次性的或持续的 PLL 丢失情况发生冲突。
* `x3_nic_gty_mac` 和 `vcu118_nic_gty_mac` 将生产主管连接到 10G MAC 的原始回环接口。它们在帧的每个节点处停止接收时钟，在 100 皮秒的时间内禁用 RX 复位，并在比时钟周期长短或短的间隔后恢复。在传输拍之后写入接收 FIFO 的字符不得到达内核，包括被保存在流水线中的帧结束符以及等待 FIFO 满的传输拍。下一个帧必须完整到达。他们还在传输拍返回的第一个接收边上进行写入操作，FIFO 中有足够的空间，同时 NIC 会检测到时钟正常的时间晚于该路径上 XDC 的边界允许的时间。他们在传输帧的最后一个传输拍之前、期间以及之后重新启动 MAC。每个传输拍有效、准备就绪、缓冲区写入以及标志必须在传输时钟边沿发生变化，并且 FIFO、MAC 及其帧缓冲区必须在每个传输拍上达成一致。
* `x3_nic_gty` 和 `vcu118_nic_gty` 将生产主管和原始寄存器连接到向导端口。一根数字电缆在独立的 RX 时钟下传输采样后的 TX 数据。该电缆先丢弃一个比特，然后以 64b/66b 同步头和数据负载的形式传输 63 个比特。该测试会检查两个寄存器、走位位、连续有效性、回环编码、时钟允许边沿、PHY 复位，以及每次恢复后第一个具有信号许可的块。在恢复的时钟停止期间，测试还会短暂地暂停 RX 完成操作。 RX 时钟必须立即正常，并且在整个过程中保持较低状态，当该时钟恢复时，必须发出许可信号。电缆会注入延迟，因为封装器会暴露原始数据。软 PCS 负责处理块对齐问题。

使用 `./scripts/frost.py pytest -k test_x3_nic_gty_supervisor_guard` 进行单独的配置检查。最小合法设置的时间点为一。短毫秒和超时设置会在相应的保护点停止。零次重试会导致 Verilator 在仿真之前拒绝零宽度铸造。该测试会检查整个模块上的诊断功能，并逐字执行声明和初始化块，重试次数为零或一次。[监督者证明](../formal/README.md#gty-supervisors) 检查会利用短计时器来重新排序重试过程与复位操作。

<a id="coverage"></a>

## 覆盖率

`FROST_COVERAGE=1` 构建使用 `tests/Makefile` 的仿真，这些仿真具有 Verilator 的线性和分支覆盖率，以及 [RTL 覆盖点](#cover-points) 的覆盖率。`FROST_COVERAGE_TOGGLE=1` 增加了切换覆盖率，该覆盖率统计每个信号中每比特的上升和下降情况，且信号长度最多为 256 位，这是 Verilator 的默认限制，包括未打包数组的元素。 `FROST_COVERAGE_TOGGLE=control` 将其限制为最多 8 位的控制信号：由非阻塞赋值写入的标量端口和标量寄存器，其名称与 [coverage_toggle.json](coverage_toggle.json) 中的模式相匹配，以及枚举状态寄存器。它省略了时钟、形式验证、调试、参考和覆盖率记录，以及 `hw/sim/`，还包括数据总线、存储器、计数器和组合式临时变量。在同一限制范围内，源行上关于选定信号或被覆盖语句的其他声明也会被包含在内。为了选择它们，`coverage_toggle.py` 会详细设计并编写一个 Verilator 配置文件 `coverage_control.vlt`，将其放入仿真构建目录中。这两种切换设置都保留了行覆盖率、分支覆盖率以及覆盖点。

这些开关适用于 cocotb 后端，包括 TestRIG。对于生成的向量程序，使用 `--rtl --simulator verilator` 来收集覆盖率信息。每个被覆盖的运行都会将文件写入名为其测试名称的文件，文件保存在 `tests/coverage/` 或 `FROST_COVERAGE_DIR` 中。当进行清理操作时，`cocotb` 和 `pytest` 快捷方式会保留这些文件。并行工作线程将数据写入 `w0/`、`w1/` 等文件，并在选定的目录中共享一个 `runs.txt` 文件。将该目录通过 `--require-runs` 传递给 `coverage_report.py merge`，以进行每次启动时的检查。使用 `coverage_report.py report` 来汇总这些文件。

```bash
FROST_COVERAGE=1 FROST_COVERAGE_TOGGLE=1 ./scripts/frost.py cocotb load_queue
FROST_COVERAGE=1 FROST_COVERAGE_TOGGLE=control ./scripts/frost.py pytest -k '[dma_torture] or [nic_loopback]'
FROST_COVERAGE=1 ./scripts/frost.py run python3 tests/test_testrig.py --tests 20
./scripts/frost.py run python3 tests/coverage_report.py report tests/coverage
```

该报告被发送到 `tests/coverage_report/`。`coverage.dat` 是合并后的数据，`verilator_coverage` 负责读取这些数据，而 `coverage.info` 则以 lcov 格式保存其行覆盖率和分支覆盖率信息，路径以仓库根目录为基准，供 `genhtml` 或编辑器使用。 `summary.md` 提供了所有运行中的各模块的覆盖率、分支覆盖率、切换覆盖率，以及每个覆盖点的命中情况，包括整个 SoC 运行中的程序、ISA 套件和 TestRIG。同时，还列出了那些在任何运行中都没有命中的覆盖点，以及那些仅在单元测试平台上命中的覆盖点。一个模块的统计数据会将其构建时的所有参数集都纳入计算。一个切换点相当于一个比特的方向变化。该报告会对每个点进行计数，并汇总其在多次运行中的命中次数。整个系统级的切换统计数据则仅使用整个系统级构建过程中收集到的数据。那些被某次运行收集到但从未被击中的点会被标记为已发现，而那些从未被任何运行收集到的点则会被排除在总数之外。因此，整个系统集的统计数据仅来自控制集覆盖控制信号。`--annotate` 还会记录每条线的数据计数副本。注释操作需要位于 `coverage.dat` 中记录的源文件路径。报告会列出所有缺失的源文件路径，并在注释操作之前退出。`merge` 会合并那些没有出现在报告中的文件。这两个命令都会对每一个解析出的输入文件进行计数，即使提供的文件路径存在重叠情况也是如此。

```bash
./scripts/frost.py run python3 tests/coverage_report.py merge tests/coverage --output all.dat
```

覆盖率构建是单线程运行的。使用 `FROST_COVERAGE_TOGGLE=0` 时，一个 `frost` 构建仅暴露 `hw/sim/frost_cocotb_visibility.vlt` 中的信号，就像普通构建一样，并且保持每个 `always` 块完整（`-fno-split`）。启用覆盖率和单位测试则会暴露每一个信号（`--public-flat-rw`）。这两种 `frost` 分支寄存器构建的是相同的线路、分支以及用户点。通过比较它们，可以判断某个点是否被触发，而不是其计数，因为每种类型都是在各自的时序下评估组合逻辑的。分割这些模块还会改变在逻辑在零时刻稳定之前被计数的分支。

根据工作负载和主机负载的不同，覆盖率构建所需的时间可能是普通构建的几倍。完整的切换设置会显著增加仿真开销，并且生成的覆盖率文件可能会达到数百兆字节。使用 `FROST_COVERAGE_TOGGLE=control` 时，CoreMark 的模拟速度大约比使用 `FROST_COVERAGE=1 FROST_FULL_VISIBILITY=1` 时慢四分之一。

<a id="cover-points"></a>

### 覆盖点

覆盖点标记了微架构中的特殊情况，测试可以通过这些情况而不需要达到这些情况。每个情况都被标记为 `cover property`，名为 `cover_<event>`，并在 `` `ifndef SYNTHESIS `` 和 `` `ifdef FROST_COVERAGE `` 内附有描述该情况的注释。只有 `FROST_COVERAGE=1` 版本的构建定义了 `FROST_COVERAGE`，因此综合、形式验证以及没有覆盖率要求的仿真永远无法接触到覆盖点。对于具有多个实例的模块，例如 `frost_cache` 的 L1D、L1I 和 L2 实例，其计数是将所有实例相加得出的结果。

| 模块 | 覆盖点 | 事件 |
| --- | --- | --- |
| `lq_coherence_port` | `cover_dma_write_replays_load` | DMA 写入会使已执行的、未恢复的加载读取操作对应的行无效，并且该加载操作会被标记为需要重新执行 |
| `lq_coherence_port` | `cover_dma_write_replays_pending_observation` | 在无效化脉冲到来时，有一个加载观察结果在下一个周期后到达。只有独立单元测试会处理这种情况。在整个无效化过程中，hart 会保持加载队列的状态。 |
| `lq_coherence_port` | `cover_dma_admission_waits_for_atomic` | DMA 写入操作的受理过程，需要在其读取操作和写入操作之间等待 AMO 或 LR 的响应。 |
| `lq_coherence_port` | `cover_dma_admission_clean` | DMA 写入操作的受理确认表明其线路已清理 |
| `lq_coherence_port` | `cover_dma_admission_held` | DMA 写入操作的受理过程发现其行已被占用 |
| `lq_coherence_port` | `cover_dma_admission_waits_for_sc` | DMA 写入操作的受理等待 ROB 头处的 SC，或者仍在继续处理中。 |
| `lq_coherence_port` | `cover_sc_held_by_dma_write` | 在 ROB 头端的 SC 正在等待，因为一次 DMA 写入操作占用了它的线路。 |
| `load_queue` | `cover_dma_write_clears_reservation` | 对预留行的 DMA 写入会取消 LR 的预留 |
| `load_queue` | `cover_dma_write_hits_lr_in_flight` | 对正在传输的 LR 中的行进行 DMA 写入操作，随后不会设置任何预留。 |
| `load_queue` | `cover_dma_write_hits_load_in_flight` | 对正在加载的缓存行进行直接内存访问写入，但该数据并未填满 L0 缓存行 |
| `load_queue` | `cover_head_load_evicts_staged_load` | ROB-head 加载操作会从较晚的加载操作中获取暂存寄存器 |
| `load_queue` | `cover_nonhead_load_evicts_staged_load` | 较早的未处于顶层的加载项会从较晚的已处理加载项中获取调度寄存器 |
| `load_queue` | `cover_oldest_higher_slot_selected` | 物理索引较高的较早的、非头部负载，优于物理索引较低且较晚的负载 |
| `load_queue` | `cover_cdb_oldest_higher_slot_selected` | 在物理索引较高的较早的加载数据相比，在 CDB 发射中较晚的较低索引的加载要更好。 |
| `load_queue` | `cover_staged_load_yields_to_amo` | 分阶段加载是将加载寄存器交给较早的 AMO，而该 AMO 尚未进行写入操作 |
| `load_queue` | `cover_load_waits_for_unforwardable_store` | 加载的内容与较早的存储内容有重叠，无法向前转发，因此等待 |
| `load_queue` | `cover_cached_load_slots_full` | 每个加载的缓存槽都已被占用，因此没有新的加载任务启动 |
| `load_queue` | `cover_flushed_cached_load_drained` | 冲刷后的缓存加载的响应到达并被处理完毕 |
| `load_queue` | `cover_cached_response_held` | 路由器在低 BRAM 或设备响应之后缓存了响应结果。 |
| `dispatch` | `cover_store_waits_for_full_sq` | 存储在存储中，处于分派队列的任何位置，因为存储队列已满 |
| `dispatch` | `cover_load_waits_for_full_lq` | 加载在分派处等待，无论处于哪个队列中，因为加载队列已满 |
| `data_mem_request_router` | `cover_flush_cancels_parked_device_read` | 一次全面的冲刷可以取消在接受之前被停放的设备读取操作 |
| `trap_unit` | `cover_memory_order_replay_taken` | 内存顺序的重放会重新从 ROB 头部开始加载 |
| `trap_unit` | `cover_interrupt_waits_for_device_read` | 一个受保护的中断在设备读取操作处于 ROB 头部时等待 |
| `trap_unit` | `cover_interrupt_waits_for_amo` | 在原子屏蔽激活期间，程序会等待，直到中断被处理。 |
| `wfi_commit_guard` | `c_wfi_armed_before_atomic` | 在 WFI 退休后，等待中断会持续一段时间，并在发射之前保持下一个原子状态 |
| `wfi_commit_guard` | `c_wfi_admitted_atomic_retained` | 被承认的原子在武器被拔出的期间会保持其防护装置，并且不会被持有。 |
| `wfi_commit_guard` | `c_wfi_back_to_back_atomic_deferred` | 在之前的提交和继承的屏蔽都被设置的情况下，Drain 等待会持有下一个原子操作。 |
| `wfi_commit_guard` | `c_wfi_precise_gap` | 一个延迟的头部原子，带有未处理的未缓存存储，在 Drain-Wait-To-Armed 期间仍然保持未受保护的状态 |
| `wfi_commit_guard` | `c_wfi_admitted_store_shield_under_irq` | 已经识别出的头部原子在存储端设备屏蔽状态下获取该设备（且未读取任何停放的设备），而中断则会导致设备屏蔽或解除屏蔽 |
| `wfi_commit_guard` | `c_deferred_store_take`, `c_parked_take` | 在预武装边界或停放的设备上进行的武装中断，通过 SC 进行读取，该设备被启动保持功能隐藏起来。 |
| `wfi_commit_guard` | `c_load_service`, `c_store_service`, `c_atomic_service` | 一个经过屏蔽的加载项、精确的存储项或连贯的原子操作在五周期截止时间退休 |
| `wfi_commit_guard` | `c_vector_service`, `c_assist_release`, `c_home_release`, `c_withdrawal` | 有武装要求的截止日期已到，该要求将按服务顺序处理或被撤回 |
| `wfi_commit_guard` | `c_timer_withdrawal_releases_atomic` | MTIP 指令退休会放下手臂，在陷入、冲刷或指令退休之前释放手中握住的原子 |
| `wfi_commit_guard` | `c_step_takes_after_vector_drain` | 单步停止在向量内存之后等待，然后在下一个 AMO 头部执行 |
| `wfi_commit_guard` | `c_m_masked_pending`, `c_s_masked_pending` | 在截止时间内，目标目标能够完成武装中断或调试暂停操作，而 M 类或 S 类目标则处于全局屏蔽的待处理状态。 |
| `frost_cache` | `cover_read_takes_waiter_seat` | 未命中一条行的读取操作需要等待一个 waiter 座位 |
| `frost_cache` | `cover_read_takes_later_waiter_seat` | 第二次读取未命中到已有 waiter 的 slot（L2） |
| `frost_cache` | `cover_read_waits_for_waiter_seat` | 读取操作未命中，因为其线路中每个未命中位置的座位都被占用了。 |
| `frost_cache` | `cover_miss_waits_for_way` | 未命中会导致等待，因为未命中插槽拥有其集合中的每一种方式。 |
| `frost_cache` | `cover_write_merges_into_miss` | 一次写入操作合并到了其行中未命中的写入分配未命中操作中。 |
| `frost_cache` | `cover_fill_waits_for_writeback` | 未命中需要等待取指操作，直到其自身的写回操作得到确认 |
| `frost_cache` | `cover_writeback_takes_starvation_turn` | 写回操作会从处于等待状态的填充操作中获取请求寄存器。 |
| `frost_cache` | `cover_fill_withheld_by_probe` | 一个未命中的缓存行中持有的 PROBE_INVAL 会保留该未命中时的填充信息（即 L1D） |
| `frost_cache` | `cover_probe_waits_for_writeback` | 探测程序会等待其缓存行（L1D）的写回操作 |
| `frost_cluster_cache` | `cover_demand_read_meets_prefetch` | L1D 读取到达 L2，而预取器对同一 L2 缓存行的读取仍处于未完成的状态 |
| `line_port_arbiter` | `cover_starved_port_granted` | 在饥饿限制下等待的端口会优先处理优先级更高的请求。 |
| `frost_cache` | `cover_write_merge_on_fill` | 存储在成功的填充响应边缘时，会合并到其未命中槽位中 |
| `frost_cache` | `cover_waiter_on_fill` | 一个读取器将其未命中的位置附加到成功填充响应的边缘上 |
| `frost_cache` | `cover_fill_retries_tag_lookup` | 一次填充安装在同一组标签上引发了延迟的标签响应，从而不得不重新尝试。 |
| `frost_cache` | `cover_read_error_with_waiter` | 失败的读取填充操作会附带一个读取器，该读取器也必须接收错误信息。 |
| `lq_l0_cache` | `cover_dma_invalidation_overrides_fill` | DMA 无效操作会清除四个被索引的 dwords，而响应操作会填充其中一个。 |
| `lq_l0_cache` | `cover_amo_invalidation_overrides_fill` | AMO 无效化和响应填充操作都作用于同一个字节中。 |
| `lq_l0_cache` | `cover_store_update_displaces_fill` | 存储更新需要从另一个索引处的响应填充中获取 RAM 端口 |
| `dmmu` | `cover_tlb_hit_with_walk_response` | 当匹配的寻址响应到达时，DTLB 命中会完成一个操作 |
| `dmmu` | `cover_stale_walk_fault_with_live_op` | 在正在进行中的操作中，出现了一个错误，此时正在使用的 VPN 与自己的请求所接受的 VPN 不同，或者即使是同一个 VPN，情况也是如此。 |
| `dmmu` | `cover_flush_on_walk_response` | 恢复操作会终止在其匹配的页表遍历器-响应边缘上的操作 |
| `ptw` | `cover_discard_on_read_accept` | PTE 阅读题在边缘处被接受，其路径被丢弃。 |
| `ptw` | `cover_discard_on_read_response` | PTE 的读取响应到达边缘，导致其处理流程被丢弃。 |
| `ptw` | `cover_interior_pte_read_error` | 在 页表遍历器 使用有效的父指针后，PTE 读取失败。 |
| `trap_unit` | `cover_interrupt_over_memory_replay` | 中断的优先级高于待处理的内存顺序重放操作。 |
| `trap_unit` | `cover_wfi_wakes_without_enabled_interrupt` | 当两种中断类别均未被捕获时，一个原始的待处理源会唤醒 WFI |
| `imsic_file` | `cover_msi_reasserts_claimed_identity` | MSI 决定了同一周期索赔的清除条件。 |
| `imsic_file` | `cover_msi_over_eip_clear` | MSI 设置了一个待定位比特，该比特由同一周期的 CSR 写入操作清除。 |
| `pd_stage` | `cover_pd_slot2_taken_redirect` | 一个名为 Slot-2 的条件分支会在遇到标记匹配时（或者，当 `SLOT2_BIMODAL` 被设置时，会在遇到双峰位时）重定向到其目标，前提是该目标不是被捕获的 BTB 预测结果。 |
| `pd_stage` | `cover_pd_slot2_not_taken_veto` | 一个标记为“slot-2”的条件分支匹配，否决了被占用的 BTB 预测，导致程序会执行 fall-through 操作。 |
| `pd_stage` | `cover_pd_slot2_redirect_held_through_stall` | 在前端停顿期间，会发出一个槽 2 条件分支重定向信号 |
| `pd_stage` | `cover_pd_slot2_candidate_lost_to_flush` | 一个已经寄存的槽 2 条件分支方向候选者被冲刷流水线清除 |
| `backing_btb` | `cover_backing_btb_s1_slot1_hit` | 移位查找服务镜像 1 的第 1 个插槽 |
| `backing_btb` | `cover_backing_btb_s1_slot2_hit` | 一次移位查找操作服务于镜像 1 中的第 2 个相同字位置 |

只有加载队列中的测试平台达到了两个一致性要求，因为整个系统从未构建出它们所检查的状态。对于 `cover_dma_write_hits_lr_in_flight` 来说，一致性端口只有在其线路上的 LR 没有进行数据传输时才会允许 DMA 写入，而加载队列则保留着线路上的 LR 启动信息，直到写入操作被释放。对于 `cover_staged_load_yields_to_amo`，分派按照程序顺序分配加载队列条目，因此当加载操作被分派时，较早的加载操作已经处于等待状态，而被某个加载操作阻塞的加载操作则永远不会被分派。

三个覆盖点只能从各自的单元测试平台到达。陷入单元的 WFI 点会检查其独立的接口：`cpu_ooo` 将该接口的启动输入置低，并在 ROB 中处理 WFI。在集成内核中，AMO 无法满足 L0 填充要求：较早的加载在 AMO 到达 ROB 头部之前就已经有了响应，较晚的加载内容正在等待写入操作，其自身的读取操作并未填满 L0 缓存，而那些已设置“保存下拉选项标志”的响应消息则无法填充该字段。数据 MMU 在收到匹配的 walk 响应时，会检查防御优先级：共享的 页表遍历器 一次只处理一个请求，而数据 MMU 只有在未命中时才请求 walk 操作，而且只有成功的 data-walk 响应才会建立 DTLB 条目。

要添加一个新的模块，请在模块的覆盖点块中写入 `cover property`，或者从模块末尾开始添加一行，并在此位置添加一行。

<a id="ci-integration"></a>

## 集成

[CI 工作流程](../.github/workflows/ci.yml) 在大多数任务中使用了固定的 Docker 镜像。ASIC 流程则使用其自己的镜像，该镜像位于单独的 [工作流程](../.github/workflows/asic.yml) 中。

一个拉取请求本身不会自动开始运行。添加 `run-ci` 标签会触发 CI 工作流程，而 `run-asic` 则会启动 ASIC 流的综合和布局规划，这些操作会在将拉取请求当前的工作头合并到 `main` 后的提交上执行，只有当拉取请求的运行通过验证后，这些操作才会开始。对于 CI 和 ASIC，其他标签仅运行它们的任务选择，再次添加标签会取消拉取请求中正在运行的工作流。为了在后续推送后重新运行，请移除该标签后再重新添加，或者在分支上手动启动工作流。单独的 [前端等价工作流程](../.github/workflows/yosys-equivalence.yml) 也会跟随 `run-ci`，选择与其基线相比发生变化的模块，并每周检查完整的库存情况。向 `main` 提交的内容会进行定期的代码集成测试，在 `CI` 在 `main` 上完成之后（除非被取消），ASIC 流程和前端等价性测试都会在 `CI` 的提交中执行。它们可以重叠下一个 CI 运行。前端等价处理将所有普通运行序列化，这些运行被限制在六个运行器的范围内，同时还有一个独立的、由两个运行器组成的每周队列，设置、镜像清理和记录等操作也都在这些范围内进行，使得总使用量控制在八以内。其外部主队列保存着一个正在运行的任务以及最新的等待任务，而拉取请求会取消同一标签下更早运行的任务。主 CI 和 ASIC 也各保留着一个正在运行的任务和一个等待中的任务。在 CI 中，被标记为 [`[no-rtl]`](#landing-without-rtl) 的推送任务会单独列在它们自己的组中运行。 ASIC 提交过程以及等价性工作队列的提交流程与其他流程相同。`./scripts/frost.py check` 负责在本地运行 Lint 和 Fast Python 测试任务。

AXI Checker Four-State 作业在 Ubuntu 上定期进行集成测试。它安装 `iverilog`（该组件会提供 `iverilog` 和 `vvp`）以及 `python3-pytest`。从仓库的根目录中运行相同的八个必要案例，同时使用 `PATH` 上的模拟器命令。

```bash
python3 tests/ci_required.py axi-four-state
```

所需的运行器会检查每个案例是否执行了一次操作，并拒绝任何跳过操作的情况。Fast Python 在缺少 Icarus 命令时会跳过这些案例。

常规 CI 在镜像中还会运行 `tests/ci_required.py`。`negative` 组需要发生所有 19 次预期故障，包括 14 个 AXI4-Lite 探测器的故障，才能产生预期的诊断结果。 `reference` 组负责执行整数、浮点数和加密数据的合法性检查，以及三个完整的向量清单的验证，其中包括每个宽度下的全部 20 种旋转选择。该组需要完成在 VLEN 128、256 和 512 情况下的九种合法性比较。 `controls` 组用于设置 `FROST_RVV_TESTS_RTL=1`，以检查原生奇偶校验、损坏的数据以及修改后的 RTL 代码。`dependencies` 组则负责获取 CoreMark、CoreMark-PRO、架构套件以及 riscv-tests 的相关信息，包括其测试环境。该组还构建了所有四个静态 Linux CoreMark 程序，并对两个端口上的被拒绝的测试配置进行验证。它会检查发布/调试重建、镜像字节数及边界条件、引用关系以及源代码清单。此外，它还会在 Spike 上运行全部 17 个 [基准测试故障注入案例](test_riscv_benchmark_checks.py) 测试。每种情况都需要原始驱动程序通过，而带有注入故障的驱动程序则会导致测试失败。Linux 生产者在实际的 Debian 内核上运行 `kernel` 测试组。每个命名的 pytest ID 都需要通过相应的执行步骤。`bridge` 任务要求所有收集的 Linux 串行测试都必须通过。此外，还需要一个没有失败、跳过、取消或待处理事项的非空节点套件。

<a id="cocotb-registry-ownership"></a>

### Cocotb 注册表所有权

快速的 Python [逐一检查每个注册表键](test_ci_ownership.py) 实现，包括那些被 pytest 排除在外的情况。每个关键部分在常规 CI 中都需要一个主要负责人，此外还有手动任务或 `LOCAL_ONLY`。DDR 和切换重跑任务必须有一个 BRAM 负责人。六个精确的开孔单位检查实现了普通的覆盖率。服务捕获内容属于其十个手动任务。这六个故障探测使用了 19 个必需的 pytest 检查，以验证预期的诊断结果。

`LOCAL_GROUPS` 列出了每个本地拼写及其保留本地的原因。它包括了需要单独进行冷时序处理的特殊时钟、可见性、缓存和向量构建方式，以及用于本地比较的 DMA 锁和缓存测量数据。三次完整的仿真过程超出了有限仿真任务的范围。`amo_irq_torture` 在每次启动过程中执行 24,000 次 64 个 AMO 的仿真操作，而 `amo_irq_torture_jitter` 则能将 DDR 的抖动控制在 19 个周期内。`tick_torture` 在每次启动过程中至少需要 589,824 个 8,192 时钟周期的定时器操作。常规的 CI 运行则涉及 `amo_irq_torture_sim` 和 `tick_torture_sim` 操作。

审计还针对这些作业和独立运行程序，在 `tests/` 和 `fpga/ooc/tests/` 模式下检查了运行缓慢的情况以及 Cocotb pytest 发现的缺陷。部分开发人员检查工作仍保持本地进行。`test_primitive_pin_fault` 将 LUT 或时钟启用缺陷注入到 [基本比较](../formal/README.md#primitive-twins) 的私有副本中。CI 会运行未修改的测试并覆盖相关情况。 `test_rtl_sample` 对生成的向量数据集进行一小部分测试。`test_home_lookup_calibration` 在两个 RTL 版本下检查查找延迟和启动间隔，并使用 `FROST_LOOKUP_CALIBRATION_REV` 来选择当前版本。`test_native_exactness_and_checkpoints` 需要一个可保存的构建版本，以及额外的实时 CoreMark 测试。 `test_seeded_ddr_coremark_parity` 比较了在相同的启动条件下，使用 DDR CoreMark 进行本地测试时，使用原生架构和 cocotb 架构的停顿情况。原生 CI 作业通过 `--ci` 来测试可移植的运行时环境。 [Linux 压力测试套件](test_linux_stress.py) 从本地构建的 Buildroot 镜像中启动一个 hart QEMU 虚拟机，以检查性能计数器与向量上下文。`test_scrub_recovers_from_amo_access_fault` 则在 QEMU 下启动固定的 RISC-V 内核，并使用 Zicbom 进行检查，包括 AMO 访问错误、缓存清理缺页异常以及并发擦除操作。

### 物理地址窗口作业

15 个常规作业，分别使用 64 GiB、128 GiB 的内存。在 64 GiB 的情况下，该单元作业同时运行 `dma_test_engine_wide_64g` 和 `dma_test_engine_wide`。它们共享一个处理流程，并且每个作业都需要自己的结果。

在常规的手动 CI 中启用 `pa_width_sweep`，将添加 20 个作业，每次运行两个作业。2GB、4GB、8GB、16GB 和 32GB 的每种容量将分别得到四个串行分片。

| 碎片 | 会议记录 | 检查项 |
| --- | ---: | --- |
| 直接访问和直接内存访问 | 45 | 基本的 CPU 访问和连贯的 DMA |
| 取指与 NIC | 45 | Sv39 取指与 NIC 寄存器 MMIO |
| 故障、地址转换与数据包 | 90 | PMA 故障、Sv39 行走以及 NIC 数据包回环 |
| 单元边界 | 30 | DMA 引擎的最后一列复制、状态及范围错误 |

这三个程序片段每个容量都使用同一个共享的稀疏 DDR 模型。固件和模型使用相同的地址窗口指数。每个 BRAM 程序都需要一个新的 `test_real_program` 处理过程。引擎会根据其地址宽度进行本地构建。该测试平台在发出任何线路请求之前，会先拒绝源寄存器、目标寄存器以及状态寄存器上的 DDR 别名。在 2 GiB 的情况下，`dma_test_engine_wide_2g` 使用 SoC 的 33 位端口，因此别名可以适配该端口。同一个 shard 还会运行 `dma_test_engine_wide_min_2g`，其使用的端口最小为 32 位，而别名则大于端口宽度。两者都会检查 DDR 的末端、交叉传输、溢出以及端口宽度之上的地址。每个作业都会上传一份 `pa-results-<capacity>-<index>` 报告，其中包含每个任务的结果以及完成任务所需的时间。

这个裸程序会检查最终缓存行中的数据以及原子性操作，该缓存行是一个独立的低 DDR 字，同时还会检测带有完整地址的加载访问错误。 Sv39 程序使用一个虚拟地址，该地址包含两个物理映射，并且需要不同于低页和最终物理页的标记。DMA 程序会检查最后缓存行中的每一个字，并在独占端或无效地址处进行拒绝操作，这些无效地址会冒充低地址。 NIC 程序会检查 RX 和 TX 环基的两个部分，验证是否拒绝了超出范围的写入操作，并在检查 TX 保持其基址的同时，修改 RX 的基址。

对于从 `0x80000000` 开始的 2 GiB 容量，独占的结束点是 `0x100000000`。使用精确的注册表键来在本地运行 2 GiB 的容量情况。

```bash
FROST_COCOTB_MEM_CONFIG=bram ./scripts/frost.py cocotb pa_width_test_2g
FROST_COCOTB_MEM_CONFIG=bram ./scripts/frost.py cocotb pa_vm_fetch_test_2g
FROST_COCOTB_MEM_CONFIG=bram ./scripts/frost.py cocotb pa_dma_test_2g
FROST_COCOTB_MEM_CONFIG=bram ./scripts/frost.py cocotb pa_nic_mmio_test_2g
```

`test_real_unmkinitramfs_and_modinfo_check_a_real_initramfs` 集成测试在同时具备 `unmkinitramfs` 和 `modinfo` 功能的 Linux 主机上仍保持本地运行。CI 镜像中缺少这些主机所需的工具。Fast Python 仍然使用 fixtures 来检查驱动程序和 initramfs 的验证逻辑。

| 套件 | 配置 |
| --- | --- |
| Cocotb 应用程序 | 在支持的情况下，使用 BRAM 和 DDR，多测试分片可以并发执行多达四个独立的测试，通过 `tests/ci_parallel.py` 实现，每个工作线程都有独立的工作目录，共享的作业本地 Verilator 构建结果（序列化到所有四个核心上，以确保覆盖率接近 4.5 GiB），并且每个工作线程的覆盖率目录在作业结束时合并。矩阵的行按照中位数托管时长（[`fixtures/ci_hosted_job_seconds.json`](fixtures/ci_hosted_job_seconds.json)）从长到短排序，矩阵的设计也是按照这个顺序来排列这些行的（[订单](#job-order-and-setup-cost)）。三个最长的 CoreMark-PRO 工作负载（`core`、`loops`、`nnet`）共享一个三 Worker 的 `CoreMark-PRO / long` 分片，其余六个工作负载则共享一个分片，`lq_stale_slot_probe`、`cbo_zero_pages`、`full_line_test` 和 `node_reuse_test` 共享一个四 Worker 的 `Memory and cache benchmarks` 分片，符合条件的不可分割的单 Worker 覆盖分片则使用 `FROST_VERILATOR_THREADS=4` 运行。 `Vector crypto interrupts` 分片并行运行其四个不相交的案例掩码部分（`v128`/`v256` 与 `sha512`/`aes_sha256`），两个 OpenSBI 烟雾作业仍然保持单一测试分片状态，因为冷启动到 S 模式的有效载荷占其运行时间的约 97%（其余 3% 分布在所有八个 S 模式部分中），在 hart 和集群内存之间有一个寄存器级的存储系统程序（`*_link1`），该程序包含三个分片 |
| Zicboz 应用程序 | 基本配置和逐出配置拥有独立的 BRAM/DDR 分片。页面基准测试在 `Memory and cache benchmarks` 中运行。两种 4 MiB 缓存配置在另一个独立分片中自行选择 BRAM 或 DDR 的布局。清除基准测试也有自己的分片。 |
| Cocotb 单元测试平台（每个有 10 个作业，最多可容纳 4 名工作线程，每个作业的容量不超过 11.5GB，根据 `cocotb_unit_a` 到 `cocotb_unit_j` 的标记进行划分，并根据 [测算出的预算](#unit-bench-shard-budgets) 的大小进行划分）、DDR 探测、取指器、SRAM 宏上的程序、OpenSBI 复位和烟雾处理、OpenOCD 上的缓存计数器 | 仅限 BRAM：与层级无关或固定布局的运行 |
| 物理地址端口 | 软件边界、取指、综合、直接内存访问以及网卡检查在 1、64 和 128 GiB 的容量下进行（通过 `tests/ci_parallel.py` 并行运行最多四个案例），在 128 GiB 的容量下进行综合，Yosys 作业涵盖了 1 GiB 的默认情况 |
| 架构合规性 | BRAM 和 DDR 都包含 CMO 的 Zicboz `cbo.zero`。Zifencei、b15、Sv39 和 FLI.H 在 DDR 中运行。F 和 D 共享三个 BRAM 分片。手动操作 `arch_ddr` 为所有 26 个长文件或超出 BRAM 容量的 F/D 文件添加 [三块 DDR 内存条](#test_arch_compliancepy)。只有 BRAM 中的 IBC 能够收集到覆盖率。 |
| riscv-tests | BRAM 和 DDR 中的物理模式（包括 `rv64mzicbo`），DDR 中的用户级 Sv39 测试，以及两种环境下的基准测试（按长度顺序排列，`mm` 位于首位）。每个作业都会在一个 Verilator 版本上运行一组测试或基准测试。快速检查会对比工作流程中的测试集与运行器支持的测试集。 |
| 折磨 | BRAM、DDR 和分页 DDR 中的所有 20 对源文件和黄金签名对 |
| Spike 上的向量程序 | 在快速的 Python 工作中：向量长度的三种情况下的启动程序，以及 VLEN 为 128 和 256 时的 riscv-vector-tests 示例 |
| TestRIG 向量 | 在三个不同的计算机体系结构版本上，分别有三项任务（`core`、`segment` 和 `ext`），分别位于 VLEN 为 128、256 和 512 的环境中（总共九项任务）。这些任务都涉及对标记为 `run-ci` 的推送和拉取请求的操作。在三个向量中，每个向量长度会比较 12 个带有种子的向量记录、源宽度以及有向向量记录（状态向量和标量结果、分数型 LMUL、基础 FP、`fli.h`、融合乘加、FP 比较、FP 转换、缓存的 DDR 加载和存储、未对齐的 DDR、单位步长、步长型、索引型、仅故障优先、非零 `vstart` 恢复） 未缓存区域、标量 NC/IO 排序在缓存的向量存储之后、向量 PTE 在未经 屏障指令 的加载操作之前发布、页面存储的重复利用、已存储操作的排序、整数比较、进位/借位、掩码寄存器、整数乘法加法、整数标量/合并、整数数据的扩展与缩小、定点数运算、单宽度浮点数运算、整寄存器操作 对向量扩展 FP、排列、减少操作，以及由 `vector_segment.S` 加上五个生成的段矩阵轨迹，以及所有八个 RVA23 向量扩展轨迹进行与 Sail 的对比测试，此外还包括 VLEN 128 的结果控制检查。 |
| 向量 RTL | 在 VLEN 为 512、256 和 128 时，[原生分片](#generated-vector-programs-in-ci) 会执行所有形式的运行，标记为 PR 的运行会执行一个切片加上固定的加密分片，而每周的战役则会执行所有分割。 |
| TestRIG | 在默认的 1 GiB 分派情况下，四个任务将 FROST 与 Sail 进行比较，使用 `--tests 100`、`--atomics 200`、`--mmu 40`、`--cmo 80`、`--fp-ext 60` 和 `--zcb 50` 作为参数，同时每次通过 `tests/ci_parallel.py commands` 分派三个任务。第一项任务还会重新播放保存的反例，并通过同一个调度器运行 `--misaligned`、`--page-transitions`、`--page-transition-controls`、`--crypto 50`、`--svinval 50` 和 `--sscofpmf`，然后作为单独的步骤运行 `--wfi`。 |
| 以太网 | 独立式的 MAC/PCS 仿真与便携式综合 |
| 前端等价性 | Yosys 的读者可以处理经过修改的综合模块变体、它们的后代以及集成祖先，定期的全面检查涵盖了通用、PA 宽度、Xilinx、ASIC SRAM 和向量视图。选定的模块最多可共享 128 个测量分片（当有许多变体未被测量时，最多可达 256 个）。每个模块可分配给 1 到 4 名 worker。普通运行可共享 6 个 runner 槽位，每周运行可共享 2 个，所有阶段的运行总数均不超过 8 个 runner 的限额。 |
| 工具制造 | Lint 工具对 Python 代码进行快速测试（包括 ASIC 流中的宏映射和布局检查），并进行综合处理，Xilinx 的目标系统分区在两个综合作业中进行运行，而其他综合测试则在第三个综合作业中进行，通用目标以及每个 Xilinx 分区 [重复使用](#reusing-formal-and-synthesis-results) 都通过了测试。 |
| 形式验证 | 这些作业按区域分组，并按估计的持续时间从最长到最短依次排列。这 73 个作业使用了 59 个双工作线程队列、7 个三工作线程队列和 7 个单工作线程队列。`tests/ci_parallel.py formal` 配置了一个 12.0 GB 的并发内存预算。并行作业需要为每个任务记录一个峰值。没有峰值或容量超过 12.0GB 的任务可以单独运行。360 分钟的时限包括 2.2 倍的作业余量。有关任务分区和预算的详细信息，请参阅 [形式验证指南](../formal/README.md) 部分。较早的 [重复使用](#reusing-formal-and-synthesis-results) 任务 |
| ASIC 流程 | 在 Nangate45 上，使用 OpenRAM 的 SRAM 宏进行 [OpenROAD](../asic/README.md) 综合和布局规划，该流程是在 `CI` 完成后在 `main` 时开始的（除非被取消），而 `main` 时的新运行不会取消该流程，其余流程则会在 `./asic/orfs.py run` 时，在 CI 之外完成，并生成 GDS 文件。 |
| Linux | 固件和根文件系统构建，提取内核标志检查，以及三个需要有序的 `frost_sigprobe` 结果和完成情况的 QEMU 启动过程，这些过程在压力测试、SUPM 和登录之前进行。这 3 个 GiB 的启动检查涉及 Linux 内存使用超过 4 GiB 的情况。 |
| 覆盖率 | 一项任务将 48 项任务的覆盖率合并到一份报告中 |

在 `main` 阶段，除了标量 TestRIG、以太网以及原生运行程序之外的仿真任务，也会在 [重复使用](#reusing-simulation-results) 阶段之前完成。

软件地址窗口测试还提供了 2、4、8、16 和 32 GiB 的注册表条目，可通过 `./scripts/frost.py cocotb <test_name>` 访问。AXI 桥接单元测试涵盖了 CI 中所有的 2 的幂次方容量。它们会检查通过两个端口能够到达的最后一行。在默认的等宽构建中，非零的基础会使输入地址达到限制。独立的 `test_ddr_width_config.sv` 和 `test_ptw_high_addr.sv` 工具并未在测试运行器中寄存，也不会被持续集成流程调用。

构建模拟器作业会编译在运行过程中多次使用的 Verilator 配置。该工作流程根据选定的分片、注册参数、覆盖率、切换模式、可见性、指令退休跟踪和线程设置、随机启动模式、时钟选择、内存几何结构以及编译器等因素来生成这些结果。镜像构建器在托管运行环境中运行 `ci_sim_plan.py` 到 `ci_plan_python.py`，这些运行的编译器并不属于该镜像，因此规划器会采用 `FROST_SIM_CXX` 的编译器（如果未设置或为空则使用 `clang++`）。启动器则接收镜像存档、规划器路径及其参数。它将导出存档中的 pip 层读取到一个临时的 zip 文件中，该文件包含 Python 源代码。隔离的 Python 环境在禁用站点包的情况下，从该 zip 文件中导入镜像的 pytest 和 YAML 解析器。规划器在计算模型键之前，将 Verilator 的绝对输入映射到镜像的 `/workspace` 上。该注册表仅对仿真构建加载本地的 cocotb 库。这样可以节省 Docker 加载过程中的资源，同时让每个消费者都能使用相同的存档和镜像身份。

共享配置被 `tests/ci_sim_plan.py` 打包到有限的构建批次中（最多包含五个模型，二进制总大小约为 80 MiB，每批次的构建时间约为 300 秒）。具有重叠模型的消费者被分组在一起，而向量 TestRIG 模型则不被打包，且原生 `rvv-*` 宽度的模型也被合并在一起打包。单模型工件保留 `sim-<key>` 名称，多模型批次则上传单个 `sim-batch-<16hex>` 存档，消费者仅复制并验证其 `shared` 列表中的键。将 `--max-builders 0` 传递给规划器 CLI 或导出 `FROST_SIM_MAX_BUILDERS=0`，将禁用批量处理，并恢复用户设置的精确捆绑包。

这些编译后的模型会在多个运行过程中通过 `actions/cache`、`sim-model-cache-restore` 和 `sim-model-cache-save` 这些复合操作进行缓存处理，而 `tests/ci_sim_models.py`、`cache-keys` 和 `build-or-restore` 则负责进一步的缓存操作。每批最多包含五个模型，每个模型都拥有独立的缓存插槽。较大的指令包需要使用一个完整的指令包密钥。在每一个工作流程中，v2 路径始终为 `sim-model-cache/<cache-key>`。只有完全匹配的结果才符合条件。每个键都会对镜像身份（`tools_id`）、Verilator 版本、编译器标志、模型配置、`tests/Makefile` 以及该顶层中活跃的检核输入进行哈希处理：这五个非 `frost.f` 的共享框架会对其精确的 `.f` 清单和头部进行哈希处理（在无法识别的标志或缺少输入的情况下，会失败到 `hw/`）， `frost.f` 和原生 `rvv-*` 构建的哈希值被记录为 `hw/`，显式的 `FROST_VERILATOR_EXTRA_ARGS` 源文件和文件列表则直接进行哈希处理，而 `boards/`、`tests/fixtures/` 和 `asic/sram/` 只有在被顶层节点或 `FROST_SRAM_MACROS` 选中时才会进入哈希过程。生成的向量 CLI、模拟器启动器、操作数生成器和共享的 RVV 构建标志，会为调用该 CLI 的构建过程生成二进制密钥。生成的向量测试结果仍然依赖于完整的输入集。本地基准测试和生成的向量版本构建也会对本地基准测试运行器和结果读取器进行哈希处理。Cocotb 的开发者使用 `make` 来编译标准化后的模型配置。

0 级、1 级以及扫描生成器在传输镜像之前会恢复这些插槽。当每个请求的插槽在标准化的 cocotb 配置下都能被精确匹配时，`restore-allhit` 会在运行环境中验证私有副本。它从不运行已恢复的可执行文件。镜像构建器在加载编译环境以及配置及其包含的清单的 SHA-256 摘要时，会将其导出。Docker 可以根据存储的镜像，通过任一摘要来识别已加载的镜像。生产者和消费者在使用镜像之前会验证这种匹配性。运行范围始终使用导出的配置摘要。重复使用的密钥则使用来自同一配置的各个层和环境。

两条路径都会检查缓存模式、键、平台、模型、文件哈希值、编译器设置、记录的 Verilator 命令以及检查源代码。每条命令都必须包含 Makefile 参数，并且按照消费者在归一化后使用的顺序来安排计划中的覆盖项。 `/workspace` 下的路径指的是 checkout 路径，而相对路径则从 `tests/` 开始。只有 `fp_engine_equiv_harness` 和 `fp_fma_pipe_equiv_harness` 可以使用与镜像配方中完全相同的 SoftFloat 包含文件和链接器选项。该程序在验证后通过重命名一个分阶段目录来发布整批数据，并给每个清单加上运行信息、镜像 ID 和修订版本。只有成功的探测结果为 `ready=true` 时才会跳过镜像传输。如果探测失败或缺少输出结果，则会选择其他镜像。取消操作则会停止两条路径的传输。将 Actions 变量 `FROST_SKIP_IMAGE_ON_ALLHIT=0` 设置为旁路探测。

对于未命中、检查失败、整个指令包或包含原生或 RVV 模型的批次，`build-or-restore` 会在镜像中运行。它会验证每个恢复的插槽，检查原生配置，并将每个恢复的 `frost` 命令与扩展的制造配方进行比较。它只会编译缺失或被拒绝的插槽。只有未经过缓存命中的新构建才会触发缓存保存。该步骤会将输出结果写入 `sim-model-step/` 中，与可选的缓存分离。如果缓存保存失败，新构建的工件仍然可以上传。

在层级 0、1 和 3 上的真实程序作业最多会查询作业通过决策之后的前五个排序后的本地 `frost` 键。该描述符包含了有效的仿真线程。在运行过程中，运行程序会检查密钥、目标平台、文件、扩展的 Make 命令以及有效的断言模式，之后将当前作用域分配给缓存模型，并标记为已准备就绪。记录的构建目录必须是编号为 `/workspace/.ci-cocotb-w<worker>-<pid>_<timestamp>` 的工作树中的 `/workspace/tests/sim_build` 或 `sim_build` 目录。一名或多名工作人员使用相同的本地工作目录。缺失的模型仅在首次使用其密钥锁和重构建锁时才会进行构建。成功的主分支作业可以保存完整的导出文件。缺失的未命中列表则允许进行懒惰的导出操作。在部署任何模型之前，运行器会检查计划、命中列表以及每个槽位的 `.miss` 和 `.save` 路径。如果这些路径中的任何一处存在格式错误的元数据或不符合标准的文件，所有可选的导入和导出请求都会被丢弃。在这种情况下，工作线程将无法正常运行。该保存操作在发布任何输出之前会验证每个缓存槽，因此，一个损坏的保存标记会取消该任务中的所有保存。缓存诊断仅基于最佳努力原则进行。如果导出失败，工作程序的可执行文件仍然可用于仿真。测试执行、覆盖率以及结果记录必须能够独立于缓存而成功完成。

将仓库变量 `FROST_LOCAL_SIM_MODEL_CACHE` 设置为 `0`，以跳过两个工作流程中的本地恢复和保存操作。相同的环境设置还会禁用直接运行中的查找规划和种子操作。共享构建器、通过检查、程序运行以及覆盖率要求均不受此开关的影响。 JSON 事件报告缓存尝试、验证成功的请求、被拒绝的请求、首次使用时保存的构建文件、验证所需的负载字节数及秒数，以及传输过程的相关信息。

模拟器下载每个工件最多尝试四次，每次尝试限时为 40 秒，并设有 10 秒、30 秒和 80 秒的延迟时间。GitHub 的速率限制允许重试，包括针对 HTTP 403 状态的速率限制响应。诸如存储不足、凭证不可用、访问被拒绝以及本地磁盘故障等错误会立即中断下载过程。每次尝试都会将数据提取到一个新的临时目录中，只有完成下载的数据才会被复制到模型存储中。重试次数在现有的作业设置预算范围内，包括向量作业的五分钟取指步骤。下载策略位于 `ci_transfers.py` 中，由取指模拟器工件来加载。仅更改该策略就能保留模型缓存键。消费者在使用前仍然会验证下载的模型。

Cocotb 消费者会验证运行的程序、检查点、Docker 镜像、编译器参数、可执行文件的源内容以及其 Verilator 构建记录的校验和。不同名称参数的相邻十进制值可以任意顺序出现。对一个参数的重复覆盖会保持其原始顺序。每个作业都会运行自己的程序、启动检查以及覆盖率收集。程序映像和内存层在运行时被选择。十进制表示的 DDR 延迟、抖动和重新排序的覆盖会作为 plusargs 影响行为内存。注册表和环境对本地和 CI 运行使用相同的参数优先级。未命中或不兼容的工件会导致作业失败。每个向量 TestRIG 分片都需要其 VLEN 对应的生产者。不相关的失败生产者不会跳过取指或比较操作。

生成的向量分片具有相同的向量长度，可以下载适用于该宽度的四线程原生可执行文件。对于某个宽度，可以单独编译一个分片以在本地运行。原生运行器在运行选定的程序之前，会检查其源代码、配置以及可执行文件的摘要信息。

生成的向量分片共享一个 DDR 种子，并使用冷复位。整个 SoC 的 cocotb 分片以及单元测试 A 到 J 会随机化上电状态，在适用的情况下，还会随机化 DDR 模型的时间安排。工作流程从运行 ID、作业及其矩阵索引中分别设置 `FROST_DDR_MODEL_SEED` 和 `FROST_RANDOM_START_SEED`。普通的 Cocotb 任务使用内存层和分片名称来代替索引，因此重新排序矩阵可以保留每个任务的配置。在 `main` 状态下，能够执行 [重复使用通行证](#reusing-simulation-results) 任务的任务会同时获取其键中的两个种子值。这些种子值会随着输入的变化以及每十个计数的运行次数而发生变化。注册表条目可以固定这些设置，向量性能比较则使用上述存档的基准测试配置。失败的测试输出会列出需要重新执行的任务，重新运行任务会重复执行这些任务。要本地重现某个任务的功率上升效果，需要传递包含该任务 `FROST_VERILATOR_THREADS`、`FROST_COVERAGE` 和 `FROST_COVERAGE_TOGGLE` 设置的两个种子值，同时让 `WAVES=1`、`FROST_HANG_PROBE` 和 `FROST_FULL_VISIBILITY=1` 保持未设置状态。这些检查会在拉取请求和合并任务中执行。每个程序在每次复位序列中只运行一次，随机的电源启动不会增加仿真运行次数。

单元测试 A 到 J 每个分片使用一个启动种子，且启动扫描功能被禁用。例如，要重新执行单元测试 A 的测试，请将两个种子都设置为 `<run-id>-test-verilator-bram-Unit Tests A`，如果要执行在 `main` 上的测试，则根据作业日志中的种子值进行设置，并将 `FROST_VERILATOR_THREADS`、`FROST_COVERAGE` 和 `FROST_COVERAGE_TOGGLE` 设置为 `1`。独立的物理地址寻址单元会持续进行常规的上电检查。

在 CoreMark 分片的 BRAM 任务中，`coremark` 测试还记录了 CoreMark 计时区域的校准轨迹，并将经过验证的 UART 报告保存在其清单中。后续步骤需要将该报告及其轨迹哈希值，以便将测量到的 IPC 与模型进行比较。该比较会输出各项数值和差异，并检查 `perf-modeling/calibration/ci_baseline.json` 中所需的事件类别及容差。详情请参阅 [`perf-modeling/` 校准检查](../perf-modeling/README.md#calibration-check-in-ci) 文档。

覆盖率选择来自一份报告，该报告涵盖了 34 个模拟作业，这些作业保留了 99.9%的行、分支和覆盖点，且没有丢失任何覆盖点。现在，加密中断扫描有一个独立的覆盖部分，保留了这些程序，并增加了 VLEN 128 扫描。以下缓存作业包括 Arch Tests（I B C / bram），真实程序作业包括 Debug 和 UART、Debug 和 UART（OpenOCD 和 GDB）、Debug 程序缓冲区、OpenSBI 的多种测试配置、冷启动和温启动的 OpenSBI 复位、网络接口压力测试、内存压力测试、缓存管理和内存错误、自修改代码以及边界检查。此外，还包括运行时基准测试，向量程序（内存和步长、CSR 排序、BF16 以及其余的向量程序）、向量加密中断，这三个取指与分支预测的分支、ISA、NAPOT 以及指针掩码、运行时等其他相关技术，以及 BRAM 和 C 库中的 SRAM 宏、RTOS、DMA NIC、一致性、中断处理等方面，测试平台中的内存链接阶段（其他程序）以及 DDR 中的权限和 MMU，四个物理地址分区任务（1 GiB / 裸访问，1 GiB / 单元边界，128 GiB / 直接内存访问，128 GiB / 网络接口），riscv-tests（所有套件 / 分支 / 处理器），riscv-torture（DDR / 分页），TestRIG 的分片 1、2 和 4，以及所有十个单元测试任务。 Debug 和 UART 在 BRAM 中收集 `irq_take_hold_test` 数据。中断在 DDR 中收集这些数据。覆盖率可能会显著增加构建和仿真的时间，因此其他任务可以在没有这些数据的情况下进行构建。矩阵条目的 `coverage` 字段会设置 `FROST_COVERAGE`，从而启用合并和上传步骤。

在这两种工作中，`irq_take_hold_test` 都会将机器计时器的时间戳从 LR/SC 区域扫描到未缓存的 BRAM 字中，并在读取缓存的 BRAM 数据后运行 LR/SC 和 AMO 控制流程。程序会检查保存的 PC 值、处理程序所看到的字，以及返回并重试后的结果。仿真还需要在 SC 被延迟时计算计时，并检查对数据的完整写入顺序。

当某个变更增加了新的任务或将测试在任务之间移动时，需要检查报告所涉及的要点，如果某个依赖的任务不再起作用，则将该任务对应的字段进行移动。在常规的持续集成中，单元测试平台也会设置 `FROST_COVERAGE_TOGGLE=1`。该控制设置适用于本地运行。每个贡献作业会在 `tests/coverage/runs.txt` 中记录每次发布的操作，并将其文件合并到一个名为 `coverage-job-*` 的成品文件中。CI 合并操作需要一个全新的、可读的文件，该文件中应包含每次发布的有效记录。该报告会检查每个任务中所需的分支和行级 instrumentation、整个 SoC 的覆盖点以及实际的切换点。它还会验证每个记录的源代码中的注释内容。这些检查并不设定命中率阈值。覆盖率报告会在其他作业完成后，将下载的工件与选定的矩阵进行比对，包括那些未命中的作业。如果某个工件缺失，或者没有覆盖率数据，那么该作业就会失败。在所有输入都存在的情况下，该任务会将它们合并到 `coverage-report` 成果中（即带有注释来源的 [报告](#coverage)），并在任务页面上显示摘要。对合并后的记录进行一次性处理可以计分，同时复制行和分支记录以生成 LCOV，并根据来源对原始字节进行索引以便注释。该报告作业通过使用与单元测试相同的 Makefile 规则，将生成的 HDL 源代码重新生成为 `tests/sim_build/` 到 `make -C tests coverage-sources` 格式。一个并行的 cocotb 工作程序将其生成的源文件存储在名为 `.ci-cocotb-w*-*` 的目录下，该目录实际上代表 `tests/`，而 `tests/` 中的构建运行则记录相对路径，报告会将这两个信息都映射到 `tests/` 下的文件以及仓库根目录中，如果缺少其中任何一个，报告就会失败。只有默认的 `sim_build/` 布局会被重新生成，使用其他构建目录的工作线程则会导致报告失败。具有相同文件名称的注释源代码（生成的 `riscv_pkg.sv` 和原始文件）会被写入 `annotated/duplicate-<n>/`，而不是相互覆盖。

手动输入 `toggle_coverage` 会运行共享镜像构建、十个测试平台作业、为切换覆盖率而选定的整个 SoC Verilator 组件片段，以及生成覆盖率报告。它需要 48 个覆盖率输入，并且优先于向量和证明输入进行处理。每个完整的 OpenSBI 烟雾测试装置必须将其自身的复位模式作业预算视为单一工作负载。具有和不具有硬件错位的烟雾配置仅在常规覆盖率下运行。冷复位和温复位测试将复位操作分别安排在不同的作业中，每个作业都有自己复位模式的时间限制。

翻转覆盖率测试的预算以托管环境中每个作业和程序的实际耗时为依据，并按 `tests/ci_parallel.py` 在每台运行器上最多并行执行四个工作进程的情况调整。若某个分片的预计耗时超过 216 分钟（托管平台时限的 60%），应拆分该分片，并在新分片中计入从头构建模型、额外的启动扫描和上传产物的时间。超时时间按计划并行耗时的 2.2 倍向上取整到分钟，下限为 45 分钟，上限为 360 分钟。将各程序、各作业的开销及分片方案记录在 [ci_toggle_budgets.json](fixtures/ci_toggle_budgets.json) 中。快速检查要求每个选定程序在所覆盖的每个层级运行一次。每个作业为各仿真器构建中的启动种子和断言控制测试共预留 40 分钟串行时间，使用 `tests/ci_parallel.py` 时按相同的工作进程竞争系数调整。

[Verilator 矩阵](ci_verilator.py) 具有与常规 CI 完全匹配的工作过滤器。命名的真实程序分片根据名称选择应用程序，而“运行时及其他”分片则运行所有未列出的应用程序。 NIC 压力测试包含 NIC 基准测试，而内存压力测试则包含 L2 容量检查、未对齐访问以及 DDR 复位测试。缓存管理和内存错误包含缓存管理及内存故障检查、自修改代码和边界保护。自修改代码程序和边界保护包含在基准测试中，而指令集扩展、NAPOT 和指针掩码则包含 ISA 扩展、Svnapot、Sstvala、Svpbmt CMO 以及指针掩码检查。取指和分支预测在 DDR 中同时执行。在 BRAM 中，陷入对、探测任务和模糊任务各包含四个工作线程、一次完整的启动扫描以及必要的覆盖率输出。在 [托管作业 144869385410](https://github.com/twosigma/frost/actions/runs/47263193237/job/144869385410) 中，陷入对的执行时间为 1,435 秒，因此它与三个执行时间最短的模糊任务共享一个执行器。快速预算测试以通话时长的 6.2 倍来计费，此外还包括启动和设置时间，要求每个部分的运行时间不超过 4 小时的 80%。运行时间基准测试将 PAUSE 和 RAS 基准测试按照共享的构建版本进行分组。向量程序、内存和步长决定了向量内存的排序方式、分段访问、索引方式、段式访问、仅错误处理的优先顺序、中途中断以及调试检查。向量程序在内存层上分别进行 CSR 排序运行 `vec_csr_order_test_v256`，其中，BRAM 的覆盖率（单线程）以及 4 线程版本的 Verilator 在覆盖率较低的 DDR 内存环境下运行。完整的本地 BRAM 运行时间共 1,081 秒，包括模拟器的构建时间，因此其允许的最大运行时间为 2,400 秒。 DDR 机箱有 1800 秒的仿真时间，在本地运行过程中耗时 818 秒。向量程序方面，BF16 在一个 worker 上运行默认的 VLEN 256 程序，每个层级有一个仿真线程。其测量内容包括使用两个有盖的 BRAM 启动器或单个无盖的 DDR 启动器进行构建。每个层级所预留的时间是其测量值的 2.2 倍，此外还需要加上设置所需的时间。当前的计划包括相关设置内容，详细内容请参见 [`ci_real_program_budgets.json`](fixtures/ci_real_program_budgets.json) 文件。向量加密中断负责处理 SHA-256、AES 和 SHA-512 中断及异常处理，这些任务被划分为四个部分，分别存储在 `VLEN=128/256` 中，并且这些部分之间是相互独立的（`0x038` 用于 SHA-512，`0x1c7` 用于 AES 和 SHA-256）。因此，四个线程可以并行处理这四个部分，从而在一个处理器上完成所有任务。向量剖面检查在 BRAM 轴上使用两个 worker 执行 [两个典型案例](#vector-profile-checks) 操作，且未使用覆盖率工具进行监控。其 9,475 秒的测试计划中，以 SHA-512 扫描结果作为下限，并预留 2,000 秒用于设置以及两个模拟器的构建。启动流程计划每次构建进行 29 次采样，此外还包括断言控制。向量程序在标量比较中选择了所有三种性能维度（`workers: 1`、4 线程版本的 Verilator 运行时间，预计为 7,526 秒，这包括了从新构建的本地容器运行中获得的每个维度的额外时间以及额外的 500 秒开销）。向量程序，FP 软件生成的 VLEN128 结构，VLEN256 和 VLEN512 各自都使用其配套的 `vec_perf_bench_shapes_v*` 宽度版本进行运行，这些版本分别适用于单线程环境（`workers: 1`）和双线程环境，240 分钟的 BRAM 轴分片没有覆盖率，导致需要使用缓存的 DDR 资源。因为每对向量都共享相同的 4 线程 Verilator 配置，因此 CI 在 `build-sim-models` 阶段一次性构建这三个模型，并将它们下载到两个作业中。向量程序会选择所有以 `vec_` 开头的 pytest 注册表名称。其中，“运行时及其他”选项则排除了相同的前缀。 BRAM 行请求每个构建生成七个启动种子，其算术和加密切换任务请求 18 个。这些计数涵盖了禁用打包点指令的独立构建。其他切换任务以及 DDR 行使用默认分配。在常规的 CI 过程中，多测试分片通过 `tests/ci_parallel.py` 在独立的 worker 目录中同时运行最多四个独立案例，这些目录拥有共享的本地模型缓存，并且 Verilator 的完整 SoC 构建是串行执行的。此外，`tests/ci_verilator.py` 会按照中位数承载时间对矩阵条目进行最长优先排序，对于尚未记录任何结果的任务，则按照计划中的墙时间进行排序。每个作业在其构建配置中共享一个固定的随机启动分配。`tests/test_ci_job_order.py` 会检查每个程序的启动样本数量。每个实际程序的作业都有四小时的超时时间，包括设置过程和覆盖率上传过程，除非其分片设置中使用了 `timeout_minutes`。将超时时间设定为计划中的并行处理时间 1.8 倍（每个本地测量结果的持续时间至少应达到 4 个 CPU 并行处理时间 2.2 倍），结果向上取整到整分钟。实际程序的运行上限为 300 分钟。向量加密中断、向量配置文件检查、向量字符串以及 OpenSBI 的两种变体都使用了这个上限。`CoreMark-PRO / long` 将 `coremark_pro_core`、`coremark_pro_loops` 和 `coremark_pro_nnet` 打包到默认 240 分钟的超时时间内，因此没有任何实际程序片段超过 300 分钟的上限。 `Memory and cache benchmarks` 将 `lq_stale_slot_probe`、`cbo_zero_pages`、`full_line_test` 和 `node_reuse_test` 分配到四个工作线程上，每个线程拥有 `startup_seeds: 69` 个层级，因此无论是默认的 DDR 配置还是固定的延迟为 150 的 DDR 启动配置，都能保持 69 样本的基础配置。 `debug_openocd_test` 独自运行在自己的 1 个 worker 节点上（`Debug and UART, OpenOCD and GDB` 的默认超时时间为 240 分钟)，由于采用单线程处理方式，因此 OpenOCD 和 GDB 能够在 1800 秒的实时 GDB 会话限制下，保持足够的处理能力，而剩下的 12 个调试和 UART 相关测试则可以在 240 分钟的默认时间内，以四倍的速度完成。调试程序缓冲区在内存的两个层级中同时运行 `debug_progbuf` 和 `debug_progbuf_btb_test`，并且具有 BRAM 覆盖率。这两种情况共享一个用于强制握手的任务本地模型，以及一个启动扫描过程。普通计划和切换计划都包含了本地构建成本。 FP 加载机制在每个内存层单独运行 `fpu_assembly_test`，并采用 Verilator 技术进行强制跳转预测。其专用版本在每个内存层获得 69 个启动样本，而 CPU 和取指版本则分别获得 33 个样本。这两个 FP 加载任务都从 `build-sim-models` 下载相同的模拟器文件。该计划将承载运行的步骤时间增加 2.2 倍，并将剩余的任务时间增加 2.2 倍，以便在 BRAM 中预留 421 秒的时间，在 DDR 中预留 302 秒的时间。 OpenSBI 仿真中的烟雾靴仍然保持单一测试状态，因为在 S 模式下的 `main()` 测试中，低温 OpenSBI 靴子占仿真时间的 97%，因此将测试部分分开可以节省不到 2%的仿真时间，同时还能在多个运行器之间重复进行靴子的测试。

快速预算检查将作业开销与所选程序在内存层中的最长优先并行调度（`parallel_plan_seconds`）相结合，对于在 4 个工作者负载下未直接测量的多工作者实际程序情况，应用 1.15 倍的竞争因子。墙时间输入来自托管作业的耗时、pytest 调用的时长，以及 4 核/15 GiB 容器的运行时间。对于缺乏完整测量数据的配置，会提供估算值。记录每个程序的成本，以及每个分片在运行层级中的并行 `shard_planned_seconds` 值，用 `tests/fixtures/ci_real_program_budgets.json` 表示。节点复用计划使用了成功的最大托管时间：BRAM 为 1,149 秒，DDR 为 658 秒。在保守设置的情况下，预留时间分别为 2.2 倍，即 2,528 秒和 1,448 秒。该设备记录源作业，而快速测试则会对每个记录的本地和托管测量值进行乘数检查。在成本中包括任何额外的模型构建部分。当完整的托管运行测量到选定值时，更新输入数据。如果天花板限制了 1.8 的乘数倍，那么记录的计划会限制选择的总成本。`local_measurements` 条目记录了每次运行中的耗时以及相关的建设成本。快速检查要求每个记录的层级允许的时间至少是其测量值的 2.2 倍。分配错误程序当前的 325 秒 BRAM 运行时间和 292 秒 DDR 运行时间分别有 800 秒和 650 秒的预留时间。单独的 CSR 排序任务保留了其 2400 秒的预计运行时间，以及 1346 秒用于构建和设置过程的时间，普通运行并不计算排序任务的执行时间。

形式验证任务有一个 360 分钟的时限。在常规的持续集成过程中，十个 cocotb 单元任务会明确选择 360 分钟的时间限制。那些没有配置超时时间的任务，包括物理地址检查、riscv 测试、性能测试、Lint 以及 Fast Python 任务，都继承这 360 分钟的默认时限。

为每个启动 OpenSBI 的程序提供自己的仅支持 BRAM 的 shard，并包含覆盖率，包括禁用硬件功能的变体或通过固件进行复位的情况。对于循环次数超过 1000 万的程序，包括测试平台默认设置，或者至少有 30 分钟的计划运行时间，也需要提供名为 shard 的程序。在添加命名的选择时，请将这两个层级中的“运行时及其他”选项排除在外。在 `test_ci_real_program_shards.py` 中的快速检查要求每个经寄存的 CI 程序在每个支持的层级上只能有一个选择，并且 OpenSBI 和长程序不应被包含在内。带有 `include_in_pytest=False` 的条目仍然可以通过命令行访问。要查看过滤器的选择结果而无需运行过滤器：

```bash
FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py pytest --collect-only -q \
  -m "cocotb and cocotb_real_program and not coremark_pro" -k '[coremark]'
```

pytest 标记器：

| 标记器 | 选择 |
| --- | --- |
| `cocotb` | 仿真目标 |
| `cocotb_unit` | 单元测试平台 |
| `cocotb_unit_a` .. `cocotb_unit_j` | CI 的十个单元测试任务（从 A 到 J）的各个单元测试平台 |
| `cocotb_real_program` | 应用测试 |
| `coremark_pro` | CoreMark-PRO 工作负载 |
| `synthesis` | Yosys 检查 |
| `formal` | SymbiYosys 进行检查 |
| `slow` | 长时间运行的测试 |

`pytest` 快捷键仅收集 `tests/test_run_cocotb.py`，使用 `./scripts/frost.py run pytest tests -m <marker>` 选择其他标记。

<a id="extended-cocotb-cache-checks"></a>

### 扩展 Cocotb 缓存检查

在定期手动分派任务时启用 `extended_cocotb`，以运行以下缓存检查以及额外的启动、CPU、SoC、向量和虚拟机检查。[选择器](ci_verilator.py) 会分配 16 个分片，每次最多可处理 8 个任务。原来的 8 个分片仍然受 60 分钟的限制，而新增的分片则允许每个任务持续 45 到 360 分钟。每个组件都会按顺序运行其关键函数，每个关键函数都会进行独立的构建，同时覆盖率会被关闭，也不会进行随机启动扫描。

[命名作业预算](fixtures/ci_named_cocotb_budgets.json) 列表列出了扩展分片以及已更改的地址窗口作业。`case_seconds` 表示每个键的冷许可值。没有 `local_seconds` 指标的条目则仅使用估算值。本地时间包括用于干净 CLI 运行的模拟器构建时间，或干净、串行地址窗口作业中的任务经过时间。 Aperture 任务可以在作业内重复使用相同的模型。[预算审查](test_ci_unit_budgets.py) 为每个新增的 Aperture 程序分片收取所有案例的费用、600 秒的设置时间以及 300 秒的启动时间。每个计划使用的超时时间必须少于其作业总时长的 80%。

对于两个 VCU118 启动任务，`local_seconds` 表示容器的 CPU 时间（包括用户时间和系统时间），其中包括四个任务的构建以及单线程的仿真过程。每个任务所需的资源是上述成本的五倍，结果舍入后保留到最接近的整数秒，此外还包括设置工作和上传操作所需的时间。

| 注册表键 | 检查项 |
| --- | --- |
| `coherence_stale_line_misses8`, `coherence_stale_line_stages`, `coherence_stale_line_prefetch` | 重新执行所有三个节点复用、复制以及零双程序，这些程序都带有选定的端点、链接或预取设置。 |
| `coherence_full_line_perf_on`, `coherence_full_line_perf_off` | Pair 将提示存储和未提示存储与全线存储以及归属节点服务事件启用了或禁用了的情况进行了对比。这两种构建方式都会检查写入的数据和 DMA 接受脉冲。启用的构建还会运行全线功能测试。 |
| `fence_speed_slow`, `fence_speed_fast` | 在缓存容量达到最大值时，检查写回和无效化间隔、标记过的指令重新获取以及维护后的空闲状态。 |
| `l2_slots_8x2`, `l2_slots_16x4` | 在冷 misses 累积时保持下游端口的开启状态，然后检查数据、ID，以及 1000-cycle 的等待时间和 quiescence 状态。 |
| `memory_late_alias_core_reset` | 检查过期的响应数据，合并冷存储，并通过仅使用时钟的复位操作重新加载数据。 |
| `vcu118_boot_chain` | 通过 OpenSBI 进行启动，并检查在 SYSRESET 下的完整重新加载过程。 |
| `vcu118_boot_checks` | 请检查 SPI 启动配置文件、SRAM 编程功能，以及 FSBL 对错误 CRC 值和长度的拒绝机制。 |
| `compressed`, `directed_atomics`, `tomasulo_wrapper_sc_checker` | 检查压缩指令退休、LR/SC 以及过滤后的 SC 成功流程。 |
| `coherence_cluster_vector_retry`, `coherence_cluster_vector_retry_link1` | 在零链接阶段和单链接阶段下进行客户端重试操作。 |
| `cpu_top_pmap_32`, `cpu_top_pmap_55`, `cpu_top_pmap_56` | 分别使用 18 次、4 次和 3 次执行测试，以检查通用地址映射。 |
| `soc_async_reset`, `soc_axil_async_1300`, `soc_axil_async_3000`, `hello_world_period` | 在每个时钟周期和问候计时间隔中，有 27 个 AXI4-Lite 案例处于复位状态。 |
| `vec_smoke_v128`, `vec_zvbb_v128` | 检查向量配置以及 VLEN 为 128 时的位操作。 |
| `rv64ssvnapot_ddr`, `vm_retry_test` | 检查固定 Svnapot 测试及重试过程中的 DDR 签名是否独立。 |

使用 `./scripts/frost.py cocotb <key>` 在本地运行案例。只有 VM 分片使用 DDR。在不使用 `--testcase` 的情况下运行整个密钥。运行器需要为每个预期的 Cocotb 测试提供合格的 XML 结果，无论是否跳过任何注册表过滤器或时钟或宽度参数。该作业会上传 XML 文件、循环计数日志以及插槽报告。比较配对构建中的 `FULL_LINE_PERF` 行和 `FENCE_I_MAINT_CYCLES` 行。

<a id="unit-bench-shard-budgets"></a>

### 单元测试平台预算

单元测试 A 到 J 分别在 BRAM 轴上进行运行，其中线覆盖率、分支覆盖率、覆盖点覆盖率以及手动切换覆盖率在常规 CI 和手动切换运行中分别得到统计。常规 CI 为每个单元测试任务提供 360 分钟的时间。手动切换运行会为每个单元测试任务设置一个超时时间，该超时时间以 `toggle_job_minutes` 表示，并且上限为 360 分钟。将每个计划中的作业时间控制在 288 分钟以下，并至少预留 2.2 倍的超时时间，这包括了测试平台的设置以及覆盖率上传过程。注册表条目中的 `unit_shard` 用于选择其作业。其余的作业则使用 `UNIT_TESTS_IN_JOB_B` 到 `UNIT_TESTS_IN_JOB_I` 在 [test_run_cocotb.py](test_run_cocotb.py) 中分配，每隔一个收集到的单元就会加入测试平台。在将新测试平台添加到 CI 之前先制定预算，并在需要时将工作转移到较轻松的任务上。

以下托管运行提供了 `--durations=0` 个测量数据，其中包括每次 pytest 调用中的本地模拟器编译结果。作业总数包括设置过程和覆盖率上传时间，所有数据均以分钟为单位。

| 提交 | 测试步骤/任务 | B 测试步骤/任务 |
| --- | ---: | ---: |
| [46098319719](https://github.com/twosigma/frost/actions/runs/46098319719) / `9854cd25d` | 249.0 / 253.8 | 159.8 / 163.0 |
| [46152220109](https://github.com/twosigma/frost/actions/runs/46152220109) / `328985ff1` | 224.8 / 229.3 | 124.3 / 129.8 |
| [46209746620](https://github.com/twosigma/frost/actions/runs/46209746620) / `7da410852` | 311.1 / 316.9 | 159.0 / 162.5 |

在最新的运行中，A 分别花费了 28.1 分钟和 26.3 分钟来处理 `coherence_stale_line_pressure` 和 `coherence_stale_line`，而处理 `ddr_dma_reset`、`ddr_dma_reset_link` 和 `ddr_dma_reset_stopped` 则分别花费了 29.1 分钟。平台的数据传输/动态随机存取内存复位操作共花费了 35.0 分钟，`frost_reset_release` 的复位操作花费了 9.7 分钟，而五个 CPU 顶部的复位操作则花费了 40.3 分钟。陈旧线路情况来自 `91085aff1`（类似模块的节点复用）和 `f6e73af21`（在流旁边复制），DDR-DMA 复位情况则来自 `d8b34dc98`（一起复位一致性 DMA 所有者）。

在最后两次发射中，A 增加了 12 个席位，这一切都归功于默认的 A 分配任务：`4570d8807` 增加了寄存-VRF FP/加密和离线版本（12.1 分钟），而 `26bd4e08a` 增加了分割发射引擎版本（2.6 分钟）。这两个版本最终都归入了 `3091a7bd0`。现有的 A 测试占到了增加时间的剩余 71.5 分钟。B 的测试数量保持在 180 次，但其测试步骤增加了 34.8 分钟。现有 A 测试的平均每次测试耗时比为 1.34，而 B 的则为 1.30。未修改的缓存缓存行运行速度也有所减慢：在三次运行中，两个“陈旧缓存行”案例都运行了相同的模拟长度，但总运行时间从最后两次的 42.8 分钟增加到了 54.3 分钟。因此，日志显示出托管执行速度的变化以及新的向量覆盖率的变化，仅增加测试平台并不能解释这种增长。

这十项工作分布在 622 个岗位中，其中：A 岗位有 77 个，B 岗位有 24 个，C 岗位有 16 个，D 岗位有 68 个，E 岗位有 45 个，F 岗位有 121 个，G 岗位有 93 个，H 岗位有 128 个，I 岗位有 48 个，J 岗位有 2 个。在托管 Clang CI 中运行 [51719284497](https://github.com/twosigma/frost/actions/runs/51719284497)（`a4bb297f5`，三个线程，全行/分支/覆盖点/开关覆盖，随机启动），对 Unit Tests A 到 I 中的所有 591 个基准进行了测试（其中 589 个通过，F 中的两个失败的 `coherent_zero_c0*` 基准仍保留之前的保守允许范围，并占用 8.1 GB 的预留空间），以及 J 中的两个 `vec_dot_fp_*` 测试平台仍然保持各自的覆盖率预算和双员工计划。在 Clang 的测试中，所有九个 A-I 作业中的容器峰值内存保持在 4.70-6.21 GiB 之间（在 `perf_vector_and_store_accounting` 上最高的单测试平台 RSS 为 6.06 GB），这使得所有九个 A-I 分片能够在不变的 11.5 GB 并发内存限制下运行，同时让那些使用大量内核的构建（`frost`、`platform_top`、`cpu_top`、`cpu_tb`）在 `heavy-build.lock` 上串行运行。 `Unit Tests B` 与 `vec_integer_exec_v512` 配对（5,580 秒的 Clang 托管运行时间），另外还有 23 个测试平台，其三个协作 worker 预计在 14.2 至 15.0 分钟内完成（在 1.00x-1.05x 扩展模式下，预计有剩余时间，在四 worker 的托管运行上尚未测量）。 `Unit Tests G` 仍然只能是标量形式（93 个测试平台，包括合并后的 `platform_dma_reset_async` 和 `memory_cdc_late_alias_core_reset` 对，因此相同的模型键会被分散到不同的单元中），而 `Unit Tests J` 仍然只能是向量形式（两个测试平台）。 shard 检查要求每个单元测试平台都至少出现一次。

| 碎片 | 工作者 | 长椅 | 计划秒数（`shard_planned_seconds`） | 说明/注释 |
| --- | ---: | ---: | ---: | --- |
| 单元测试 A | 4 | 77 | 2,426 | 默认补码分片 |
| 单元测试 B | 4 | 24 | 7,017 | 包括 `vec_integer_exec_v512`、`immu_pa56`、`ptw_pa56`、`ptw_relocated_ddr` |
| 单元测试 C | 4 | 16 | 2,483 | 包括 `coherent_cpu_faults`、`bf16_scalar_boxes` |
| 单元测试 D | 4 | 68 | 2,367 | 包括 `cpu_top_vec_ff_irq`、`cpu_top_writethrough` |
| 单元测试 E | 4 | 45 | 3,369 | 包括 `dmmu_pa56`、瓦片测试以及矩阵测试 |
| 单元测试 F | 4 | 121 | 6,660 | 分派操作数模式和 `coherent_zero_c0*` 的保守预算 |
| 单元测试 G | 4 | 93 | 2,379 | 包括 `platform_dma_reset_async` 和 `memory_cdc_late_alias_core_reset` 的标量测试平台共享构建过程 |
| 单元测试 H | 4 | 128 | 2,467 | 包括 `rs_age_branch_b2b`、`cpu_top_vector_store_routes`、`l0_cached_store_vector`、`vec_bf16_mac`、`vec_bf16_widths` |
| 单元测试 I | 4 | 48 | 2,925 | 包括 `x3_wave1_combo`、`cpu_top_debug_vector`、`l0_cached_store_aliases` |
| 单元测试 J | 2 | 2 | 4,491 | 仅向量 (`vec_dot_fp_pair`, `vec_dot_fp_all`); 局部覆盖率预算 |

`vec_cfg_unit_v*` 预算保留了托管分配，并增加了完整 AVL 扫描过程中测量到的本地仿真时间的 2.2 倍，结果向上取整。扩展的检查使用了相同的 RTL 架构。 `vec_head_mmu_v*` 预算将仿真结果中的两个局部仿真总数中的较大值乘以 2.2，然后加到每个托管测量值上，最后舍入到整秒。

`vec_unit_memorder` 程序在默认和 tile 配置下运行相同的整数子测试。这些允许值加上了相应 VLEN 下单 CPU 仿真时间的 2.2 倍，然后向上取整。`ci_unit_budgets.json` 中的 `vec_unit_memorder_subtests` 记录列出了按宽度划分的局部测量值。历史测量数据保持不变。

F 和 H 中的估计值共享 2GB 的 `vec_fp_estimate_multi` 资源预留。这一保守的估计考虑了比单格式顶级流水线宽得多的需求，而单格式顶级流水线的最大预留为 1.2GB。托管情况下的时间以及 RSS 样本数据描述了单格式下的测量结果。

`sync_dist_ram_fifo` 在 H 中管理着 512 个元素的 32 位配置，该配置由 MMIO FIFOs 共享。Python 队列会检查每个可读取的头部、标志、无数据的读取操作（无论是否进行了写入操作）、通过指针循环进行的完全替换操作、以及在进行同时读写操作时的复位操作。 [有界先入先出证明](../formal/sync_dist_ram_fifo.sby) 检查一个包含八个元素的实例。该单位的预算包括 2.2 倍的仿真时间和清洁构建时间，同时还有一定的覆盖率要求。

#### 在 Clang 出现之前的歷史校准记录（`g++`，三 Worker 环境），适用于 F 到 I 版本。

在 Clang 迁移（`51719284497`）和四 Worker 重新平衡之前，Unit Tests F 到 I 的测试环境拥有较小的资源分配、三个 worker，以及 8.1 到 10.5 GB 的 Clang 之前的 `g++` 内存预留。以下段落和表格作为历史记录保留，用于仍存储在 [`ci_unit_budgets.json`](fixtures/ci_unit_budgets.json) 中 `local_measurements` 下的本地清洁构建记录（包括保存在 F 中的 `coherent_zero_c0*` 预算）。有关当前表格和 `shard_planned_seconds` 中的四工位布局及预算信息，请参考上述内容。

历史上，单元测试 F 最初运行 `coherent_zero_c0`、`coherent_zero_c0_link1`、`control_hazard_storm`、`cpu_top_memory_errors`、`rs_reserve_one`、`tomasulo_issue_default` 和 `tomasulo_issue_split`，以及三种 `vec_cfg_unit_v*` 配置、`vec_fixed_lane`、`vec_div_lane`、`vec_ordered_sum`、`dma_cdc_reset`、`dma_cdc_reset_seeded`、`x3_ecc_consumer`、`x3_ecc_reader`、`x3_nic_gty_supervisor`、`vcu118_nic_gty_supervisor` 和 `nic_pause_10g`。在 Clang 出现之前，`g++` 环境下，这六个向量计算节点在全覆盖状态下运行时间为 17.83 到 184.18 秒，每个容器的覆盖率峰值低于 0.76GB，以及那七个 DMA 控制器、ECC 模块……，GTY 的主管以及 10G 暂停机制确保了历史记录中的 9,361 秒计划得以维持，同时让 H 的时间控制在 9,818 秒的限额之内：

| 测试平台 | 标准耗时（秒） | 全覆盖耗时（秒） | 峰值 cgroup（GB） | 时限（秒） | 规划内存（GB） |
| --- | ---: | ---: | ---: | ---: | ---: |
| `dma_cdc_reset` | 40.55 | 73.97 | 1.55 | 163 | 1.8 |
| `dma_cdc_reset_seeded` | 39.75 | 68.24 | 1.55 | 151 | 1.8 |
| `x3_ecc_consumer` | 13.65 | 12.66 | 1.60 | 31 | 1.7 |
| `x3_nic_gty_supervisor` | 12.99 | 13.19 | 1.54 | 30 | 1.7 |
| `vcu118_nic_gty_supervisor` | 13.71 | 13.26 | 1.54 | 31 | 1.7 |
| `x3_ecc_reader` | 18.64 | 18.35 | 1.60 | 42 | 1.7 |
| `nic_pause_10g` | 51.15 | 81.81 | 2.05 | 180 | 2.2 |

从历史上看，Unit Tests G 最初运行了 `cluster_alias_redirect`、`cluster_alias_two_fetch_progress`、`coherence_home_progress_cpu`、`memory_cdc_late_alias_core_reset`、`uart_mmio_repro` 和 `uart_rx_backpressure`。在 Clang 出现之前的每个测试阶段，覆盖率都会是干净标准运行次数与完整覆盖率运行次数的 2.2 倍。 `coherent_zero_c0` 和 `coherent_zero_c0_link1` 的干净运行时间分别为 755.13 秒和 778.80 秒（标准运行时间为 245.26 秒和 256.46 秒），覆盖率始终低于 7.90 GB 的 cgroup 峰值内存限制，并且运行时间分别达到了 1,662 秒和 1,714 秒（由于这两个案例在托管 Clang 运行 `51719284497` 时失败，这些数值仍保存在 F 中）。

在 Clang 出现之前，`g++` 阶段的 `control_hazard_storm` 时限设为两次冷启动运行中较慢一次耗时的 2.2 倍，这是默认或随机启动情况下的结果（即四个编译器作业，且覆盖率较低），此外，历史记录显示，10.5 GB 的预留空间仅用于 F 阶段的构建，这些历史计划包括设置过程和覆盖率上传，F 阶段的耗时为 9,361 秒，G 阶段为 9,574 秒，均低于 9,818 秒的上限。

对于每一个四路 C0 测试平台，快速测试仍然会使用最新的标准以及该测试平台的覆盖率测量值来检查舍入后的允许值。

在 Clang 出现之前，`uart_rx_backpressure` 的干净标准运行和完全覆盖率测试分别需要 11.62 秒和 15.72 秒，`debug_slice_writer` 则分别需要 13.15 秒和 17.03 秒。根据之前的 9,814 秒计划，G 地区的历史允许时间为 35 秒，A 地区为 38 秒。

历史上，Unit Tests H 最初在 Clang `g++` 之前的版本下，由 3 名工作人员运行着 41 个测试测试平台。在那种历史性的 11.5 GB 布局下，`cpu_top_vector_store_routes` 和 `l0_cached_store_vector` 各自保留了 10 GB 的存储空间，并且各自独立运行。这两个未对齐的访问测试平台无法同时运行，而普通作业和切换作业则共享一个历史长度为 9,355 秒的计划。对 `l0_cached_store_vector` 的历史估计采用了 `cpu_top_vector_store_routes` 的完全覆盖率与标准运行时间的比例。下面的历史表格显示了在 Clang 出现之前进行的 BRAM 测量结果（预留空间至少是以最长测量或估计运行时间的 2.2 倍来舍入的，所使用的两个未对齐访问测试仅使用了完全覆盖率测量）：

| 测试平台 | 标准耗时（秒） | 全覆盖耗时（秒） | 峰值 cgroup（GB） | 时限（秒） | 规划内存（GB） |
| --- | ---: | ---: | ---: | ---: | ---: |
| `cpu_top_vector_store_routes` | 279.12 | 1,046.36 | 8.37 | 2,302 | 10.0 |
| `l0_cached_store_vector` | 226.00 | — | 5.17 | 2,302 | 10.0 |
| `cpu_top_misaligned_no_assist` | — | 508.98 | 8.26 | 1,120 | 8.5 |
| `cpu_top_misaligned_assist` | — | 554.62 | 7.95 | 1,221 | 8.1 |
| `coherence_home_store_progress` | 88.71 | 223.59 | 2.87 | 492 | 3.5 |
| `cache_dma_peer` | 36.07 | 58.69 | 1.16 | 130 | 1.6 |
| `frost_cache_sequences_32` | 43.65 | 85.06 | 1.52 | 188 | 1.6 |
| `frost_cache_sequences_64` | 50.49 | 232.46 | 1.62 | 512 | 1.8 |
| `dma_test_engine_axi` | 12.66 | 17.81 | 0.64 | 40 | 1.6 |
| `imsic_decode` | 12.03 | 16.47 | 0.65 | 37 | 1.6 |
| `imsic_decode_limits` | 11.50 | 16.79 | 0.64 | 37 | 1.6 |
| `jtag_tap` | 11.50 | 16.28 | 0.64 | 36 | 1.6 |
| `uart_tx` | 12.32 | 16.78 | 0.64 | 37 | 1.6 |
| `uart_tx_min` | 12.51 | 16.20 | 0.64 | 36 | 1.6 |
| `vcu118_clock_100000000` | 22.57 | 27.33 | 0.73 | 61 | 1.6 |
| `vcu118_clock_162500000` | 25.32 | 28.81 | 0.73 | 64 | 1.6 |
| `vcu118_clock_200000000` | 20.62 | 29.37 | 0.73 | 65 | 1.6 |
| `vcu118_clock_240000000` | 22.83 | 30.67 | 0.67 | 68 | 1.6 |
| `vcu118_clock_250000000` | 22.34 | 27.30 | 0.72 | 61 | 1.6 |
| `vcu118_clock_280000000` | 20.90 | 31.13 | 0.69 | 69 | 1.6 |
| `x3_cpu_clock_gty_div1` | 19.50 | 40.74 | 0.70 | 90 | 1.6 |
| `x3_cpu_clock_gty_div2` | 22.56 | 37.35 | 0.73 | 83 | 1.6 |
| `fetch_dir_4b` | 17.52 | 23.71 | 0.64 | 53 | 1.6 |
| `instruction_type_decoder` | 22.84 | 28.11 | 0.64 | 62 | 1.6 |
| `eth10g_pcs_rx` | 11.60 | 14.02 | 1.11 | 31 | 1.6 |
| `eth10g_pcs_tx` | 9.55 | 10.28 | 1.13 | 23 | 1.6 |
| `nic_desc_fetch` | 10.06 | 13.26 | 1.12 | 30 | 1.6 |
| `nic_pause_rx` | 9.18 | 11.99 | 1.05 | 27 | 1.6 |
| `nic_pause_tx` | 10.20 | 12.15 | 1.13 | 27 | 1.6 |
| `nic_pause_tx_gmii` | 9.75 | 11.74 | 1.09 | 26 | 1.6 |
| `vcu118_eth1g` | 16.91 | 27.79 | 1.12 | 62 | 1.6 |
| `vcu118_nic_gty` | 18.44 | 29.18 | 1.08 | 65 | 1.6 |
| `x3_nic_gty` | 19.12 | 31.97 | 1.09 | 71 | 1.6 |
| `cdc_synchronizers` | 12.56 | 15.60 | 0.64 | 35 | 1.6 |
| `generic_regfile` | 11.16 | 16.52 | 0.64 | 37 | 1.6 |
| `generic_regfile_fp` | 14.41 | 16.78 | 0.65 | 37 | 1.6 |
| `generic_regfile_int` | 16.98 | 15.32 | 0.65 | 38 | 1.6 |
| `imem_sideband_scalar_bank` | 20.98 | 23.61 | 0.76 | 52 | 1.6 |
| `sdp_dist_ram_init` | 11.97 | 14.49 | 0.64 | 32 | 1.6 |
| `sdp_dist_ram_init_min` | 13.01 | 15.28 | 0.64 | 34 | 1.6 |
| `sdp_dist_ram_init_wide` | 11.14 | 15.05 | 0.64 | 34 | 1.6 |

历史上，我最初在 Clang `g++` 之前的版本下，使用三名工作线程进行了二十次单元测试。在那种历史性的 11.5 GB 布局下，下表中的三个大型测试平台各自保留了 10.5 GB 或 10.0 GB 的存储空间，并且可以独立运行。而十五个小型测试平台（`bram_ownership`、`x3_nic_gty_mac`、`vcu118_nic_gty_mac`、`if_stage_halfword_key`、`tage_predictor_halfword_key`，以及三个 `_cold_return` 测试平台）则共享这些资源，两个 `_slot2_bimodal` 探测台和五个探测页面过滤台共占用了 1.6 GB 到 2.6 GB 的内存，因此，在较大的构建环境中，最多可以有三个探测台同时运行。对于 `x3_wave1_combo`，在默认初始化情况下，无覆盖率的情况下，干净的 Clang 之前的 BRAM 运行需要 176.51 秒，在随机启动的情况下，需要 173.88 秒，峰值达到了 5.61GB 的 cgroup 内存，其历史上的 2,302 秒运行时间是以 `cpu_top_vector_store_routes` 的实测完整覆盖率成本作为下限的。在 Clang 之前的运行环境中，`l0_cached_store_aliases` 程序在默认初始化模式下需要 308.00 秒，而在随机启动模式下则需要 300.00 秒。其最大内存使用量达到了 5.17GB，并且使用了相同的底层硬件资源。 `cpu_top_debug_vector` 仅具有干净的标准运行结果（其峰值出现在被采样的容器 cgroup `memory.current` 中，该容器包含页面缓存），因此历史上的临时允许时间为 469 秒，直到有主机上的 Clang 运行 `51719284497` 通过完整的覆盖率测试来确认其性能。那些历史性的普通和切换计划，每个总计 9,032 秒，包括设置时间和覆盖率上传时间。 `cpu_top_mov_load_steer` 历史上保留了 8.1 GB 的 `cpu_top` 估计值（1,347 秒的允许时间，是其完整覆盖运行时间的 2.2 倍），`tomasulo_wrapper_wbuf` 历史上拥有 309 秒的允许时间以及 3.0 GB 的估计值，因此在之前的 9,818 秒限制下增加了 246 秒。

在下面的历史表格中，两个 `_halfword_key` 测试平台和三个 `_cold_return` 测试平台的峰值，指的是每个测试平台上的进程在完全覆盖的情况下，采样得到的驻存内存的最大总和，三个 `COLD_RETURN=1` 测试平台则各使用一次完全覆盖的运行方式（而 `ex_comb_synthesizer_cold_return` 则保留了较慢的早期运行的剩余数据），而那两个 `SLOT2_BIMODAL=1` 测试平台在两次实验中记录到了更大的驻留峰值：

| 测试平台 | 标准耗时（秒） | 全覆盖耗时（秒） | 峰值内存（GB） | 时限（秒） | 规划内存（GB） |
| --- | ---: | ---: | ---: | ---: | ---: |
| `x3_wave1_combo` | 176.51 | — | 5.61 | 2,302 | 10.5 |
| `cpu_top_debug_vector` | 212.86 | — | 9.16 | 469 | 10.0 |
| `l0_cached_store_aliases` | 308.00 | — | 5.17 | 2,302 | 10.0 |
| `cpu_top_mov_load_steer` | 236.35 | 612.18 | — | 1,347 | 8.1 |
| `x3_nic_gty_mac` | — | 47.16 | 1.98 | 104 | 2.2 |
| `vcu118_nic_gty_mac` | — | 47.31 | 1.97 | 105 | 2.2 |
| `bram_ownership` | — | 66.36 | 2.17 | 146 | 2.6 |
| `if_stage_halfword_key` | 47.37 | 81.80 | 1.75 | 180 | 2.0 |
| `tage_predictor_halfword_key` | 27.87 | 34.83 | 1.30 | 77 | 1.6 |
| `if_stage_cold_return` | — | 76.71 | 1.60 | 169 | 2.0 |
| `pd_stage_cold_return` | — | 28.53 | 1.08 | 63 | 1.6 |
| `ex_comb_synthesizer_cold_return` | — | 11.47 | 0.97 | 30 | 1.6 |
| `if_stage_slot2_bimodal` | 38.18 | 67.31 | 1.67 | 149 | 2.0 |
| `pd_stage_slot2_bimodal` | 19.06 | 34.30 | 1.19 | 76 | 1.6 |

#### 单元测试 J 和 PA56 笔记

单元测试 J 继续在两名工作线程的情况下运行 `vec_dot_fp_pair` 和 `vec_dot_fp_all`（在托管的 Clang 运行 `51719284497` 时未测量）。它们的覆盖率所需的内存超过了 `vec_unit` 所需的 2.0 GB 内存估计值，因此每个工作线程都有自己的内存需求。普通计划和切换计划总共需要 4,491 秒，包括设置时间和覆盖率上传时间。在 `ci_toggle_budgets.json` 中，单元测试指向 `ci_unit_budgets.json#/local_measurements/41`，其中包含了两个测试平台，下面的表格记录了该历史性的本地测量结果（以 `verif/cocotb_tests/vector/test_vec_dot_fp_pair.py` SHA-256 前缀 `7506327d` 为基准），不应将其视为后续测试源版本的新测量结果，除非重新运行了覆盖率测试平台。峰值是指覆盖率运行过程中各进程所占用内存的总和的最大值。

`test_doc_reference_audit.py` 解析每个单位覆盖率测量参考，并检查其指定的案例是否属于声明的单位 shard。

| 测试平台 | 标准耗时（秒） | 全覆盖耗时（秒） | 峰值驻留内存（GB） | 时限（秒） | 规划内存（GB） |
| --- | ---: | ---: | ---: | ---: | ---: |
| `vec_dot_fp_pair` | 196.85 | 715.80 | 3.41 | 1,575 | 3.8 |
| `vec_dot_fp_all` | 179.41 | 850.17 | 3.28 | 1,871 | 3.8 |

单元测试 B 运行了 `immu_pa56`、`ptw_pa56` 和 `ptw_relocated_ddr`。单元测试 E 运行了 `dmmu_pa56`。PA56 测试平台涵盖了最后一页中的 Sv39 地址转换内容，包括寻址和 TLB 的复用。重新定位的 DDR 测试平台检查了新 DDR 底座上的 Svpbmt NC 和 IO 问题，同时考虑了不同的页面大小。该注册表为这些基准测试在 BRAM CI 轴上设定了 DDR 基础值。干净的测试运行时间介于 10.19 秒到 15.04 秒之间，峰值低于每个容器 1.12GB。每个新的测试案例都有 23 到 34 秒的测试时间，并且使用现有的 1.5GB 最高估计值作为基准。从历史上看，将 `mops` 从 B 移动到 C 后，使用 Clang 之前的三个 worker 计划作业的时间分别为：B 为 9,781 秒，C 为 9,752 秒，E 为 9,796 秒，这包括了设置时间和覆盖率上传时间。

[ci_unit_budgets.json](fixtures/ci_unit_budgets.json) 记录了在三次测试中的最大耗时，以及每次测试的原始允许时间，这些数值均舍入到最接近的秒数。GMII PAUSE 测试平台在添加刷新和保持帧的情况下进行全套测量，耗时为 1,235 秒。扩展的加密传输测试平台还记录了本地清理构建的测量结果，计划中预留的时间为实测耗时的 2.2 倍。同样的允许时间也适用于分引擎加密切换情况，以及 `store_wbuf`、`tomasulo_wrapper_wbuf`、`cpu_top_writethrough` 的清理覆盖运行，以及单元测试 C 和 E 中的六个后端测试平台。 `store_wbuf`、`load_queue_writethrough` 和 `tomasulo_wrapper_wbuf` 分别增加了 2.2 倍的仿真时间，以模拟排除这些情况的场景。`coherence_store_pressure` 和 `coherence_store_pressure_link1` 则分别从它们的覆盖率测量数据中减去了 185 秒和 168 秒。单元测试 A 同时运行了两种存储压力变体。 `cpu_top_writethrough` 使用 960 秒的串行规划时间。其承载的工作线程持续时间包括模拟器的构建过程，并且在执行单元测试 D 的并行操作之后，该时间仍然满足要求。该夹具会在 `hosted_measurements` 下记录这一持续时间。每个任务还会获得十分钟的设置时间和覆盖率上传时间，这比上述列出的托管单元任务所观察到的开销要多。对于 `coherence_cluster_lr_credit` 和 `coherence_l1d_grant_pressure`，初始的持续时间分别设定为 120 秒和 60 秒。根据其他归属节点的设置，测试平台使用 120 秒作为计时单位。对 `fetch_parcel_queue`、`cpu_debug_slice_cross_page` 和 `nic_mac_cdc` 的初始预留时间分别为 60 秒、45 秒和 60 秒，具体取决于主机端的测量结果。`debug_conformance` 的预留时间可设置为 600 秒，这一设置基于其他 `platform_top` 配置。四个 X3 复位测试平台每个可持续 40 秒，而扩展的 VCU118 复位测试平台在等待主机测量结果时可持续 36 秒。在 VLEN 为 128、256 和 512 的情况下，内存顺序测试平台每个可持续 120 秒，而本地运行的测试平台分别可持续 27.4 秒、36.2 秒和 41.5 秒。共享链接包装器使用 144 秒的分割 RS 包装器许可。六条通道的 FP 站使用 24 秒的预留站许可。`ptw_leaf_change` 在等待托管测量结果时使用临时 625 秒的许可。 256 个存储项的 `lq_l0_cache_256_pre_index` 测试平台在延迟存储、调用方提供的索引位以及上层 DDR 地址方面，有 90 秒的临时允许时间。页面重复使用的测试平台在等待托管测量数据期间，有 60 秒的临时允许时间。 `vec_integer_exec_v128`、`_v256` 和 `_v512` 的许可时间（分别为 380 秒、680 秒和 1,820 秒）在打包的掩码逻辑下至少是其本地时间的 2.2 倍，具体结果还需取决于实际测量结果。每个 `coherence_home_progress` 集群配置允许使用 180 秒的时间。该分阶段执行的 `coherence_cbo_zero_links` 案例与 `coherence_cbo_mgmt_links` 具有相同的构建方案，并增加了 17 秒的等待时间。这两个指令退休测试具有相同的 CPU 构建方案，第一个测试有 500 秒的等待时间，第二个测试有 20 秒的等待时间，等待期间可以进行托管测量。 CPU 结果仲裁测试平台使用了现有的 `directed_traps` CPU 构建提供的 379 秒的复位时间。另外五个较小的仲裁测试平台各自可容纳 25-30 秒的时间，直到获得主机端的时序数据。在主机端测量数据尚未获得之前，基于 `frost_reset_release` 的两种外部 DDR 复位方案各自可容纳 600 秒的时间。根据平台复位版本的测试，三种内存区域配置分别允许 560 秒的时间。根据 `cpu_top_writethrough` 的测试结果，PMU 计费配置允许 840 秒的时间。在等待托管测试数据的情况下，`l1d_lookup_cpu` 配置允许 892 秒的时间，而 AXI4-Lite 检查器则允许 40 秒的时间。表格中显示了之前的 shard 计划。在 [`ci_unit_budgets.json`](fixtures/ci_unit_budgets.json) 中找到当前位于 `shard_planned_seconds` 的计划。

| 作业 | 计划中的会议记录 | B 计划分钟数 | 计划分钟数 | D 计划分钟数 | 计划分钟数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 在移动这五张长椅之前 | 322.9 | 172.6 | — | — | — |
| 双向重新平衡 | 239.4 | 256.1 | — | — | — |
| 三路分割（串行） | 193.4 | 194.0 | 172.4 | — | — |
| 五路分割（448 个处理器核心，3/2 个线程，最大容量 11.5GB） | 163.0 | 162.9 | 161.2 | 78.5 | 133.9 |
| 五路分割（464 个测试平台，3/2 名工作线程，最大容量 11.5GB） | 158.0 | 162.9 | 157.8 | 158.9 | 158.4 |

每个单元作业（从 A 到 I）可以通过 `tests/ci_parallel.py` 同时运行最多四个测试平台（J 使用两个测试平台，配备两名工作线程），在 11.5GB 的并发内存预算下运行（`--memory-budget-bytes 11500000000`）。在所有的四个运行核心上，通过 `heavy-build.lock` 机制，重负载的全内核/平台 Verilator 构建（`frost`、`platform_top`、`cpu_top`、`cpu_tb`，在 Clang 环境下，覆盖率达到 3.00-6.06 GB RSS 的峰值）进行串行处理，而较轻的单元测试则位于其旁边，总容量不超过 11.5 GB（为 16 GB 的运行核心提供了充足的宿主操作系统、Docker 以及托管运行代理的空间）。在 [ci_unit_budgets.json](fixtures/ci_unit_budgets.json) 中，`toplevel_memory_peak_bytes` 列出了 208 个单元。其中，204 个单元的测量数据来自 `memory_peak_measurements`，有 4 个单元有估计的预留资源。对于 `lq_coherence_port` 的 1.4 GB 预留资源，包括了超过 1.10 GB 本地峰值 RSS 的裕度，以及切换覆盖功能。 `case_memory_peak_bytes` 记录了针对 9 个向量全内核构建版本（6.5-7.0 GB）、两个失败的 `coherent_zero_c0*` 测试平台（之前保守的 8.1 GB 上限）以及两个 Unit Tests J 测试平台（3.8 GB）的测试平台特定预留。没有这些估计值的测试平台则单独运行。 `tests/ci_parallel_worker.py` 记录每次测试时采样到的 cgroup 和进程树的 RSS 峰值。将 [ci_verilator.py](ci_verilator.py) 内核的托管式三线程 Clang 单元测试扩展到四线程，使用 `UNIT_PARALLEL_3_TO_4_FACTOR = 1.15`（以及使用 `UNIT_PARALLEL_FACTOR = 2.08` 进行串行测量的测试平台），然后再进行内存感知的最长优先调度（`memory_parallel_plan_seconds`），无法与任何其他任务配对的重任务将在其串行预算下单独运行在所有核心上。常规 CI 的超时时间至少为每个作业计划并行耗时的 2.2 倍。

这三个分支应力测试条目使用了与 `e9bd53603` 相对应的成对干净构建，采用四台 CPU 资源、四个编译器作业、一个仿真线程，以及 CI 的线、分支、用户和全切换覆盖率测试。存储量为 3000、4000 和 1500 的测试分别耗时 188.83 秒、219.87 秒和 159.52 秒，存储量为 1200、1500 和 1500 的测试分别耗时 144.29 秒、162.04 秒和 145.60 秒。将之前的 CI 最大值按照这些比例进行缩放后，得到的结果为 168.82 秒、177.75 秒和 158.86 秒。该设备会取局部持续时间的较大值、缩放后的 CI 估计值以及之前的 CI 最大值，然后增加 10%，最后舍入到十秒：分别为 210 秒、250 秒和 180 秒。这些都是保守的规划，等待新的 CI 测量结果。该设备会记录所有的输入数据。合并后的种子 1、11 和 41 分别达到了 59、72 和 26 个同扇区 DMA 窗口，而原有的基础值分别为 6、7 和 6。

快速 shard 检查会评估实际的标记和关键词选择器，每个测试平台需要恰好一次选择和一定的预算，并且会强制执行 80%的限制以及 2.2 倍的并行预算限制。重用规划器的关键词选择会搜索注册表中的 ID 和 pytest 标记名称。名单检查会将所选内容与 pytest 集合进行比较，其中包括一个用于匹配单元标记的过滤器。当工作负载或编译成本发生变化时，需要重新更新每次测试的测量结果。 [ci_toggle_budgets.json](fixtures/ci_toggle_budgets.json) 中的单元条目在 `observed_seconds` 中记录了相同的并行计划总数，并各自有独立的源运行记录，其余的切换条目则保留文件原有的源运行记录。所有十个手动单元作业都在 360 分钟的时限内使用 `toggle_job_minutes`。上述 216 分钟的分配政策适用于切换程序作业，各单元测试平台则遵循 288 分钟的政策。

在 DDR 复位期间，当外部 DMA 读取回复停顿且发生部分写入时，`platform_ext_ddr_reset_async` 情况会停止 CPU 时钟。它会重新使用这两个 ID，并在复位过程中检查 AXI 和 DDR 的内容。在启动过程中，它会等待最多 16 个 SoC 周期，直到 SoC 和 CPU 都复位完毕。 Job A 执行分时钟模式的操作，其允许时间为 553 秒。Job E 执行探测-无效化操作，其允许时间为 50 秒。Job I 执行 `tomasulo_wrapper_wbuf` 操作，其允许时间为 309 秒，这个时间不足以满足 A 或 E 的操作需求。

<a id="reusing-formal-and-synthesis-results"></a>

### 重新使用形式验证和综合结果

形式验证和综合是确定性的，因此，当一个 CI 作业以其在上次运行后输入保持不变的方式运行时，该作业会跳过形式验证任务，或者跳过针对通用目标或 `test_run_yosys.py` 的 Xilinx 分区。`tests/ci_reuse.py` 为每一个目标计算一个密钥，该密钥是对以下内容的 SHA-256 哈希结果：

- 对于形式验证任务，需要 `.sby` 文件以及其 `[files]` 部分中每个文件的路径和内容，对于综合任务，则需要 Yosys 脚本、测试生成的输出、每个 `read_verilog` 源文件（包括 NIC、MAC 和 BF16 矩阵对的 sv2v 输出），以及工作目录中除 Python 和 Markdown 之外的所有文件，源目录以及 `-I` 目录，Yosys 会在这些目录下解析包含路径和 `$readmemh` 名称，
- 任务的时间限制，以及 `tests/test_run_formal.py` 或 `tests/test_run_yosys.py` 的源，不包括其顶层 `test_*` 函数和注册表表，这些表的条目通过值方式存储任务信息。每个形式验证的键还包括 `tests/formal_define_inputs.json` 中的任务信息，以及 `tests/sby_config.py`、`tests/sby_dump.sby`、`tests/formal_model.cc` 和 `tests/formal_predicates.py` 的哈希值。 `rs_int_equiv`、`dmmu_ppn_equiv` 和 `l0_store_boundary_twin` 键分别包含了对应详细模型的 Python 验证器。重用测试在 `stage_proof` 之后将这些验证器复制到它们的 fixtures 中。`coh_home_cmo_cover` 和 `coh_home_cmo_fast_cover` 键则包含了它们的 Python 重放辅助工具。两个 `store_completion_cofactor` 键都包含它们的源投影辅助功能。所有六个 `zvkt_vtox` 键都包含 `tests/zvkt_vtox_projection.py` 以及它读取的生成的 `hw/rtl/cpu_and_mem/cpu/vector/vec_unit.sv`。`stage_proof` 则复制了重放和投影辅助功能及其源输入。
- `tests/conftest.py`，`pyproject.toml` 中的 pytest 设置，其他 pytest 配置文件（存在或缺失），以及 `scripts/frost.py`，
- 工具镜像的身份（其层和环境的摘要，该镜像由加载镜像后的每个作业计算并验证），一个模式版本，以及 `tests/ci_reuse.py` 中的一个盐常数。

编辑 `scripts/frost.py` 会同时改变这两种类型的键。仿真快捷键设置的值以及随机启动种子不会进入任何一种键中。综合设置如 `FROST_DDR_CAPACITY_LOG2_BYTES` 和 `FROST_YOSYS_GENERIC_TIMEOUT_SEC` 则通过生成的脚本和超时时间来设定。

`[files]` 条目必须是一个指向仓库中文件的相对路径，而综合源文件或包含目录必须位于仓库中或测试的临时目录中，否则测试将失败。关键条件不依赖于检出的位置，也不依赖于 `[files]` 行的顺序。

只有在任务在该作业中成功完成后，才会写入综合标记，在运行结束后，其关键参数才会重新计算，且工具的输出以 SymbiYosys 的 `DONE (PASS, rc=0)` 结尾（用于综合，Yosys 的脚本结束行）。如果失败、超时、取消或跳过操作，则不会写入任何内容。缓存器是 `.ci-reuse/` 中的小型 JSON 文件，保存在动作缓存中，每个作业和运行都对应一个条目。在 `main` 上运行时，仅读取 `main` 的条目，拉取请求会读取自己的条目以及 `main` 的条目，且其条目仅对该拉取请求可见。缓存器中的条目丢失仅意味着其任务需要重新执行。

该密钥仅覆盖变更通常会触及的输入，而非所有可想象的输入，未命中的输入在三个方面存在限制：

- **金丝雀。** 在每次运行中，当任务的名称的哈希值除以 20 的结果等于该次运行的编号除以 20 的结果时，该任务会被再次验证（在 `main` 模式下，指的是 `main` 次运行的次数）。如果某个“金丝雀”任务失败，它将无法完成任务，系统会记录下写入该标记的运行次数，并移除该标记。
- **每十次运行一次 `main`。** 门作业计数会推送到 `main` 缓存中，但被标记为 [`[no-rtl]`](#landing-without-rtl) 的计数除外。如果某个重新运行的作业的计数仍然存在于缓存中，那么该作业的计数会保持不变。缓存可能会返回较早的计数，因此 `tests/ci_main_runs.py` 会将恢复的计数与 GitHub 上最新的 100 次 CI 运行的列表进行比较。该查询会拒绝 GraphQL 错误、重复的运行或尝试 ID、无法识别的尝试状态以及缺失的必需时间戳。计数只有在 GitHub 列出当前运行以及自开始那次运行以来的每次运行时才会继续，计数系统会知道每次运行的结束时间，这次运行尚未被计数，而且这次运行并不早于那次运行。如果某次重运行的计数项被清除，则该步骤将失败，从而该重运行将无法再次使用，且不会推进或覆盖更近期运行的计数。如果再次进行连续性检查失败，或者在成功查找后没有找到匹配项时，则计数将从 0 开始。这次运行证明了一切，并且在门控确认计数被保存后，为第一次运行提供了新的机会。如果查找失败，GitHub 不会列出这些运行（包括当前运行），或者门控无法验证计数，那么门控仍然成功，每个作业都会报告自己已经通过了所有检查，而无需读取或写入标记。在 lifetime 内，一个 `main` 运行只会重用其自身十个计数块中在或之前写入的标记。每个块的第一次运行不会重用任何内容。未完成的检查仍然有效，因此，最多连续九个计数的运行可以报告一次无效的通过。
- **强制。** 在具有 `reprove` 设置的分支上开始完整的手动 CI 运行，或将提交到 `main` 中包含 `[reprove]` 的头部提交（拉取请求中的提交不会携带该内容）。在 `tests/ci_reuse.py` 中更改 `SALT`，则所有键都会变为新值，当键或标记的含义发生变化时，需要更改 `SCHEMA`。

一个强制性的证明，或者对新区块的验证，如果某个任务存在失败的情况，则会被报告为“金丝雀故障”。每次新的综合运行都需要使用 Yosys 的脚本结束行。在跳过镜像下载之前，形式验证会将其缓存的选择与为分片单独分配的节点 ID 进行比对。需要为相同的 `-k` 表达式、测试模块、工作流和镜像选择一个非空且无重复的选项，并为每个任务提供一个可重复使用的标记，同时不允许出现无效记录。无效记录将导致数据收集失败。形式验证队列记录了其分配给工作线程的相同实时收集过程。如果验证失败，则会清除之前的选择记录。每次新的形式验证都必须有相应的内存记录。如果某个证明被跳过，则必须有一个匹配的再利用决策。每个任务的摘要会列出每个任务的状态：已验证、已复用（附带指向验证该状态的运行的链接）、再次被验证作为“探路鸟”任务，或者失败。同时还会说明何时该运行能够再次验证所有内容。

形式验证和综合作业在检查仓库时不会遇到子模块，并且会设置 `FROST_SKIP_SUBMODULE_INIT=1`，它们的输入都不属于子模块。

<a id="reusing-simulation-results"></a>

### 复用仿真结果

在 `main` 上，如果仿真作业之前使用相同的输入已经成功通过，则该仿真作业将被跳过。这适用于 Cocotb、aperture、architecture、riscv-tests、benchmark、torture、vector TestRIG 以及生成的向量作业。 CoreMark 分片的 BRAM 作业始终在运行，因为它会捕获其提交的校准轨迹，同样，标量 TestRIG 在每次运行时也会绘制其他序列。拉取请求和手动运行则模拟了所有操作。

`tests/ci_sim_reuse.py` 为每个作业分配一个密钥，该密钥是基于 SHA-256 算法生成的：

- 该任务提交时所选跟踪文件的模式和内容，包括每个子模块的提交。运行程序 `tests/test_run_cocotb.py` 以及两个时间预算文件仅包含它们的模式以及下面列出的部分，
- 该作业收集或其脚本查询的每项测试的注册表条目和调度预算，
- 每个收集到的测试的参数、标识和标记，以及是否自行跳过测试，
- 没有仅描述测试内容的运行程序，
- 该工作的矩阵行及其 Verilator 设置，
- 工作流程对任务及其所需的所有任务的定义，除了它们的矩阵之外，以及所有任务共有的设置，
- 能够改变仿真的环境变量，这些变量是由 `scripts/frost.py` 传递给镜像处理的，同时也包括编译器和 Python 中的环境变量，
- 工具镜像的标识、开始当前十个计数中的第 `main` 次运行的运行次数、模式版本以及盐常数。

如果某个表达式或壳变量在这些作业的 workflow 定义中、共享的模拟器构建器中，或它们的任何本地操作中（包括 `sim-reuse` 和 `sim-record`）在不同运行之间有所不同，那么规划器会拒绝该表达式或壳变量。插值项（`${{ ... }}`）在扫描过程中需要特别注意单引号的处理（也就是说，字符串字面量中的带单引号的项 `}}` 不能导致扫描提前结束），以及那些未完全闭合或嵌套的 `${{` 模板，这些模板在闭合时会引发错误，此外，还禁止了相关上下文的查找操作（例如，未键化的矩阵属性等），使用变量名进行匹配，同时采用通配符过滤器时，系统会进行不区分大小写的匹配，从而与 GitHub Actions 中的上下文查找规则保持一致。该表达式可以使用仓库中的常量和事件，矩阵行中的键属性（不包括如 `matrix.*` 这样的通配符过滤器），以及工作流定义的变量（不包括运行变量和通配符 `env.*`）。 `RUN_VALUES` 将每隔一个的值——例如 `github.sha`、`strategy.job-index`、仅有的 `matrix`、从键中省略的仅用于命名的矩阵字段（`matrix.artifact_index`）、工作流/复合动作的 `inputs.*`，或步骤输出——映射到一个 `(job or action, step, field)`。 `sim-reuse` 必须定义其 `outputs` 映射，其中 `key`、`run` 和 `seed` 需固定为与其对应的 `steps.select`/`steps.decide` 表达式。这些缓存条目可以选择步骤、命名工件或缓存条目、取指已检查的镜像或模拟器、传递每个作业自己的矩阵输出，或者直接控制重用操作。种子回退（`steps.reuse.outputs.seed || format(...)`，可由一个带键的矩阵条件进行保护，该条件位于括号中的回退操作中，以及共享的向量 `campaign_seed` 回退操作）在单个完整的 `${{ ... }}` 插值过程中进行结构验证，并且仅允许在由无条件 `sim-reuse` 步骤（或 `test-rvv` 的作业环境）引导的仿真步骤中使用的已验证的种子字段中使用。在作业或操作的所有步骤中，重复的步骤标识均会被拒绝（包括仅限手动操作的步骤）。在过滤仅限手动操作的步骤之前，步骤 `if:` 字段会验证插值语法（拒绝未闭合、嵌套或混合的表达式/文本模板）。 `RUN_STATEMENTS` 同样将允许的 shell 运行变量语句限制在其确切的 `(job or action, step)` 范围内。如果 GitHub 提供了比规划器更多的矩阵行，那么任务就不会重复执行，也不会记录任何内容。

在执行修剪操作之前，它会从工作树中删除所有未命中其选定视图的已跟踪文件，而构建共享模拟器的操作也会执行相同的操作。如果代码直接打开、导入或读取缺失的已跟踪文件，那么代码将会失败。 Git 的自身目录名称包含了每个被跟踪的文件及其内容，因此密钥并不涵盖那些向 Git 请求这些信息的仿真过程。这些文件会一直保留下来：

- `hw/` 和 `asic/sram/` 是 HDL 文件，`boards/` 是共享软件，`tests/Makefile` 是设备，`Dockerfile` 以及大多数其他文件既不是 Python 文件也不是 Markdown 文件。因此，对任何 RTL 文件的修改都会触发所有这些操作。
- `sw/apps` 中的目录，其测试会生成这些目录，以及其文件所指向的目录，
- 这些 Python 文件包含了其工作流步骤、Makefiles 以及 benches 所导入或命名的变量（包括对于链式 `pathlib` `/` 字面表达式的启发式处理，例如 `ROOT / "fpga" / "debug" / "openocd_sim.cfg"` 或 `Path("fpga/debug") / "openocd_sim.cfg"`），以及这些文件依次导入或命名的变量。
- `OTHER_TREES` 目录中所有非 Markdown 的文件，在 `closure()` 之后会在 `files()` 中展开，前提是所选的 Python 文件存在于该目录中。 `fpga/` 被列在直接子目录中（`fpga/build/`、`fpga/common/`、`fpga/ddr_ecc/`、`fpga/debug/`、`fpga/flash/`、`fpga/load_software/`、`fpga/ooc/`、`fpga/program_bitstream/`），因此导入 `fpga/common/bf16.py` 会保留 `fpga/common/` 而不是整个 `fpga/`。而像 `fpga/hw_regression.py` 这样的顶级脚本则只保留它们自身以及它们引用的文件。直接放置在 `fpga/` 下或未列出的 `fpga/` 子目录中的非 Python、非 Markdown 文件会输入所有键值，
- 运行程序以及两个时间预算文件。它们保持完整，因此对于这三个文件来说，关键取决于选择作业所使用部分的规则。

一个必须直接打开、导入或读取这些规则未命中的文件的作业会失败，因为文件不存在，请在使用该文件的代码中指定文件名称，或者扩展这些规则。该检查并不涵盖可选的探测、模糊匹配、目录列表、导入回退策略或依赖存在的配置，这些配置在文件消失时可能会悄无声息地改变行为，但仍然能够通过检查。子模块、生成的输出、容器镜像内容以及 Git 的 `.git` 对象存储也处于 checkout 修剪的范围之外。拉取请求的操作会删除这些文件，因此缺失的所需输入会在文件下载前显示出来。

该作业的向量种子来源于其密钥。具有相同密钥的作业会重复相同的内存时序、上电状态以及 cocotb 随机值。生成的向量数据的各个部分共享同一个种子，它们的报告也会基于这个种子进行比较。

跳过的工作任务既不会下载镜像，也不会下载模拟程序。它只会上传所代表的通关的覆盖率、报告以及向量存档，因此覆盖率报告和任务检查会覆盖所有任务。向量 TestRIG 作业的日志不属于某个批次，因此被跳过的作业不会上传任何内容。其摘要链接指向了模拟该作业的运行过程。

模拟的作业会在动作缓存中保存其执行的记录

- 在最后一次下载之后以及最后再次检查时，其提交信息与密钥一致：每个文件都有其内容、模式和数据类型，索引和工作树中没有添加任何内容，每个被取指的子模块都存在于其中，且文件没有发生变化。只能添加由 `.gitignore` 命名的文件、作业的输出以及编译器的输出。在两次检查之间发生的更改不会被识别，
- 它的环境与其关键要素相匹配
- 它会在上传的每个文件中留下缓存，而这些文件就存储在缓存中。

该记录仅描述了一次通过过程。是否算作通过，则取决于 GitHub 上最新的 100 次持续集成运行记录，该记录包含了每次尝试的结果，其中包括被取消、超时或失去运行者的尝试。 GraphQL 查询使用了 45 秒的超时时间（在两分钟的生成向量查找步骤中留出缓冲时间），并且在 GraphQL `errors` 时失败关闭（即使退出状态为 0），出现重复的工作流运行或尝试 ID（在所有运行中都存在），无法识别的尝试状态，截断的尝试列表，缺失或无效的时间戳，以及无法完成的间隔（`completedAt < startedAt`）。尝试的开始和结束时间会被解析为精确的 UTC 时间，然后进行比较，以确定一次失败的尝试是在记录的通过开始时间之前还是之后结束的。如果一个任务需要查找某个记录，它会将自己的尝试记录到 `main` 中。只有在某些情况下，才会跳过这个任务。

- 该列表包含了从最初开始的那次运行到最新列出的运行，其中每次运行的开始时间都包含在返回的区间内。
- 列表显示该作业正在运行（在块开始或之后的某个时刻），并且该作业已将其通过操作记录为对其最后一步的操作，
- 在那项工作开始之后，所有以失败告终的尝试也都失败了，无论其关键是什么，
- 没有其他尝试正在运行。已识别的未启动状态（`QUEUED`、`WAITING`、`PENDING`、`REQUESTED`）不计入统计，任何未识别的状态都会强制进行仿真。

否则，它会进行模拟。如果 GitHub 没有回应或超时，它也会这样做。作业保存记录的顺序并不重要，丢失或过期的缓存条目无法恢复后来尝试中失败的记录。被跳过的工作则不会保存任何内容。

关键部分遗漏的输入，比如托管运行器的更改，是有限制的，因为这些更改在证明中是有限的。每十个块的第一次运行会模拟所有情况，使用其他种子进行模拟，因此最多有九次后续计数运行可以使用过期的数据。被标记为过期的运行可以使用这些数据，直到下一个块的第二次运行。在每次运行中，大约每 20 个作业中有一个作业的模拟结果有效，该结果是通过该作业的名称以及提交信息生成的哈希值来确定的。如果该作业失败，那么该作业会在其通过的运行中被标注为失败。一个包含 `[resim]` 的提交消息会运行每次仿真，`[reprove]` 也会运行每次证明和综合检查，而重新运行一个作业则会启动其仿真。在 `tests/ci_sim_reuse.py` 中更改 `SALT` 会更改每个关键参数。

<a id="landing-without-rtl"></a>

### 无需 RTL 即可着陆

在 `CI` 工作流程中，向 `main` 提交的资源共享一个并发组。正在运行的提交会等待其他提交，并替代那些处于等待状态的提交。那些提交的头部的提交消息中包含 `[no-rtl]` 的提交资源则共享一个属于自己的并发组。这样的推送只等待另一个被标记的推送，而 RTL 更改的等待过程则保持原位。ASIC 流程和前端等价性工作流程在 `CI` 之后各自独立运行，这不会造成被标记推送与其他推送之间的区别。

一次显著的推动可能会改变任何普通的、不可执行的 Markdown 文件。同样的规则也适用于其他被支持的文本、图表以及记录在 `docs/`、`perf-modeling/docs/` 和 `perf-modeling/results/` 中的数据，以及 `HOST_TESTS` 在 `tests/ci_landing_guard.py` 中列出的测试文件。只有 Fast Python 作业会运行这些测试。每个作业都为其自己的测试文件命名，没有其他文件的名称包含这些名称。

这样的测试不得有由其他任务选择的标记。标记可以来自在 pytest 加载文件并收集测试时运行的任何代码。因此，该检查会读取所有代码，包括变更之前和变更之后的代码。它只允许这个列表中所描述的内容，拒绝所有其他内容，包括它不认识的语法。它命名的常量位于 `tests/ci_landing_guard.py` 的顶端。

- **测试文件。** 仅将 pytest 导入为 `import pytest`，仅将其用作 `pytest.<name>`，并且仅使用 `HOST_MARKS` 中的标记。只有 `def` 和 `class` 在其中定义了测试：没有赋值，`from` 导入或其他语句会绑定以 `test`、`Test` 或 `pytest` 开头的名称，并且没有函数被调用 `pytest_*`。它的测试方法和测试夹具都只有 `pytest` 装饰器，而一个测试夹具也只有一个。它的类只从彼此以及内置类继承，并且只有 `class` 语句才能绑定基础类的名称。测试类以及它继承的类的定义中没有任何特殊方法。该文件无法生成代码、加载代码或根据计算出的名称查找属性。
- **重要的文件。** 这些是测试文件，每个文件上方有一个 `conftest.py`，这些文件中的每一份在加载时都会被某个文件导入，而 `__init__.py` 则代表所有这些文件之上的文件。普通函数和类内部的导入也算在内，除非这些导入属于非普通的函数。同样，那些由 `LOADERS` 或 `importlib.import_module` 中的函数通过字面名称加载的文件也是如此。绝对导入指的是仓库中每一个文件及包，因为它们可能对应着某个名称，不过 `sys.path` 并不为人所知。那么，一个相对导入是否可以从一个没有 `__init__.py` 的包中导入？因为 Python 会将所有名为该包目录的目录合并在一起。所有其他的导入都必须在 `STANDARD_MODULES` 或 `PACKAGE_MODULES` 中。一个包内的模块需要自己的入口点，因为它可能是一个程序，比如 `unittest.__main__`。从已安装的软件包中，文件还可以导入类以及这些规则所识别的名称。存储库中不得包含编译后的 Python 代码、已安装软件的元数据，或者名为 `RESERVED` 的文件，因为 Python 可能会加载该文件，而不是自己的模块。每个被计数的文件都是 UTF-8 编码的普通文件。不得设置 `.gitattributes` 的 `filter`、`ident` 或 `working-tree-encoding`，因为 Git 会检出与提交内容不同的其他文本。
- **声明。** 该文件可以导入名称，但无法使用 `*` 进行导入。它可以定义函数、类与类型，为名称赋值，将元素添加到由字面量或推导式生成的列表中，并可以在 `sys.path` 中向仓库中添加或移除目录。它还可以设置另一个包的一个属性，`PATCHED`。条件语句、循环结构、`with`、`try` 和 `match` 的头部需要包含纯代码，条件语句也可以与 `is` 进行比较，或者查看 `sys.path` 的值。其余的内容整体也必须是纯代码。如果某个块在 `if __name__ == "__main__":` 下且没有 `else`，那么该块就不会执行，也不计入统计中。
- **纯代码** 用于计算数据。其中的每个名称都代表仓库中的普通代码，或者代表 `PLAIN_NAMES` 中的某个名称。它所使用的每个属性都存在于 `PLAIN_ATTRIBUTES` 或 `SPECIAL_NAMES` 中，或者只有仓库中的某些类具有这些属性。一个函数或类包含了其所有内容，因此无论其使用其中的哪些方法、属性、默认值或装饰器都无关紧要。简单的代码可能不会为测试文件、测试类或测试类继承的类命名测试，因为 pytest 会从这些元素中获取更多信息，而不仅仅是它们的标记。它也可能不会命名 `conftest.py` 的钩子，因为钩子的属性会改变 pytest 调用它的方式。除了这个列表中列出的调用之外，加载一个文件只会调用普通的代码。
- **具有影响力的文本。** 通过一些参数，Python 的函数可以编写文件、运行文本代码，或者设置仅由文本名称表示的属性。普通代码只能按照 `PLAIN_USES` 中列出的方式使用这些函数。它仅使用 `replace` 和 `copy` 来调用方法，这些方法的参数与文本和容器相关的参数相同，因为这些方法是用于移动和复制文件的。它不会设置名为 `name` 的属性，因为 `dataclasses` 会根据字段的名称来生成代码。它仅在 `__init__` 方法中将 `__init__` 作为 `super().__init__` 使用，且该方法没有装饰器。普通类的基类是 `class` 语句或 Python 的变量名。普通枚举类型有一个具有常量的成员，没有 `_ignore_`，也没有仓库中的基类，因为当代码调用没有成员的枚举类型时，Python 会创建一个新的类。
- **存储的值。** 标记、带有标记的参数、函数、类和模块并非简单的事物。文件可能会为它们指定名称，将它们放入新的列表、元组或字典中，并将它们传递给 `STORING` 中的标记或函数，该函数仅保存这些元素。这些元素可能不会直接传递给普通代码。
- **定义。** 装饰器、默认参数、注释以及基类在 Python 定义函数或类时，或者当某些代码读取它们时会被执行。装饰器本身就是一个普通的函数，或者它是一个标记，`pytest.fixture`，一个位于 `DECORATORS` 中的名称，或者是一个仅定义并返回函数的函数，该函数可能包含带有 `functools.wraps` 的多个名称作为装饰器。在测试类中，每个部分都有其独立的价值，因此第一种类型对于类的装饰器来说是不够的。默认值是“plain”或“ stored”。注释可以是“plain”，也可以是名称，或者类型的组合。一个非纯类没有关键字，仅从仓库中的类以及 `BASES` 继承。以两个下划线的名称必须位于 `SPECIAL_NAMES` 中，或者对于非纯类的某个方法，则位于 `INSTANCE_NAMES` 中。另一种这样的绑定是 `__test__ = False`。因此，例如，没有任何类具有 `__set_name__` 或 `__init_subclass__`。一个类也可能没有私有名称，比如 `__load`，甚至在没有执行的代码中也是如此。在类 `Late` 中，Python 会将该名称视为 `_Late__load`，而 pytest 和其他代码则可以使用这个名称。
- **参数。** 测试中每个参数的所有标记，以及每个测试夹具的参数中的所有标记，都必须位于 `HOST_MARKS` 中。`ids` 是普通标记，只有当所有参数都是普通标记时，函数才能计算这些标记。如果另一个文件的代码计算其中的数据，那么该文件以及它加载的文件都不能在任何地方导入 pytest，即使是在永远不会运行的代码中也是如此。
- **文本中出现的 pytest 名称。** 在这些文件中，如果文本或字节中在其括号内出现了字 `pytest` 或 `_pytest`，那么这种调用就相当于 pytest 的导入操作，无论出现在什么位置。类声明也是如此。只有两种调用是例外，因为它们显然不会加载任何内容。在这里，所谓的“plain call”指的是某种类型的调用。第一种类型是仓库中某个函数或类的 plain call，其名称可能为 `PLAIN_NAMES`，也可能为 `shutil.which("pytest")` 或 `str.index("pytest", "t")`。另一种类型是文本中某个方法的调用，例如 `" ".join(["-m", "pytest"])`。第二种类型则是调用另一个对象中的某个方法，该方法的名称可能为 `words.index("pytest")`。这样的调用也是显而易见的，或者其方法位于 `TEXT_METHODS` 中，其参数也是显而易见的，并且它位于一个显而易见的函数、类或理解中，但不位于一个非显而易见的类中。这些文件中的任何类都不能定义方法的名称或 `ACCESS_METHODS` 中的名称，任何赋值操作都不能设置这样的属性，任何调用操作也不能使用这样的命名参数。
- **豁免呼叫所依赖的内容。** 对于这两种类型，纯代码以及它所命名的所有代码都必须存在于这些文件中，并且不得包含导入语句。这包括注解中出现的仓库名称。唯一的例外是在文件加载过程中由 `class` 语句指定的名称，例如在 `value: Load | None` 中的 `Load`。这样的类可能没有任何装饰器，除了 `dataclasses.dataclass`，在导入名称的情况下，且不需要位置参数。对于第一种情况，文件必须显示被调用名称可能具有的所有值，并且必须豁免每个调用的行为。因此，如果某个参数、列表中的某个元素、表达式（如 `a or b`）或其他调用的结果使得函数能够执行，那么该调用并不属于例外情况。同样，如果函数在其调用中声明某个名称为 `global` 或 `nonlocal`，也是如此。元类可以在类的主体中赋予其他名称。因此，只有在该类是纯类或正在加载的文件定义该类的情况下，才可以直接调用该主体的名称。如果主程序通过 `*` 导入了名称，则无法豁免对主体的调用。
- **这条规则没有考虑到的情况。** 仅读取调用中的文本。它不会识别代码组合而成的名称，例如 `"py" + "test"`，也不会识别变量或默认值所持有的名称，以及函数返回的名称。其他可以运行方法的语法，例如 `sys.modules["pytest"]`，则不属于调用。该规则不识别其他包是否导入了 pytest。纯代码在文件中保持原样：该规则不遵循其他代码传递给它或其中发生的更改。
- **固定装置。** 该检查会应用于每个测试、`usefixtures` 或其他夹具所要求的夹具，以及所有带有 `autouse` 的夹具。在测试中，如果某个文件中的固定装置直接定义在模块或类中，并且没有其他代码绑定其名称，同时没有其他类从该类中继承，那么该固定装置就会替换 `conftest.py`。对于另一个固定装置来说，`conftest.py` 计数也适用，因为固定装置可以通过其他装置来替代原本的装置。如果某个 `parametrize` 自行设置某些参数，并将其他参数传递给固定装置，那么以这些固定装置的名称命名的固定装置也会被计入计数中，因为某些版本的 pytest 会遵循这些命名方式。某个未知的固定装置未能通过检查。除了 `params` 和 `ids` 之外，`pytest.fixture` 的参数都是常量。`name` 是一个文本，因为 `1` 和 `"1"` 是 pytest 的两个名称。测试文件不得从其他文件中获取固定装置或 `unittest` 测试用例。
- **钩子。** 中，`conftest.py` 可以用来定义 `pytest_configure(config)` 来记录标记，而 `pytest_collection_modifyitems(items)` 则用于读取测试的名称和参数。每个参数都只有这一个参数，没有默认值，因为 pytest 并不总是为其他类型传递值。它的唯一装饰器是 `pytest.hookimpl`，还有用于 `tryfirst` 和 `trylast` 的常量。只有使用 `FROST_STARTUP_SWEEP=1` 的运行时才能调用第二个变量中的其他代码。`conftest.py` 不能设置 `collect_ignore` 或 `collect_ignore_glob`，因为 pytest 会调用每个变量中的方法。
- **配置。** pytest 9 可以在上述测试目录中读取的七个文件，可能只包含 `PYTEST_OPTIONS`，或者为空 `usefixtures` 或 `required_plugins`。这些文件中没有一个以及任何 `setup.py` 都可能包含 `pytest11`，即插件的入口点。`pythonpath` 可能只包含仓库中的目录。 `addopts` 的字必须与 `ADDOPTS` 匹配，除了 `-p no:cacheprovider` 之外。

这些规则中，一个名称代表文件所赋予的每一个值，无论顺序如何，因此检查也会拒绝一些无意义的文件。失败的任务会打印出原因。该检查涵盖的是那些通过名称向 pytest 提供测试文件的运行。如果 pytest 加载整个目录，它还会加载其他测试文件以及旁边的 `conftest.py` 文件。除了其他列出的测试之外，标记的推送无法更改这些文件，而且此检查不会读取这些文件。

此静态检查与综合作业中的明确测试文件列表以及实际的 pytest 集合检查（`test_host_tests_have_no_mark_of_another_job` 和 `test_synthesis_jobs_select_each_test_once`）相结合。如果没有标记，则会将某个文件添加到列表中，如果另一个文件开始使用该文件，则会将该文件从列表中移除。

如果推送改变了其他内容，`check-no-rtl` 作业将失败。它从最后一次推送开始执行，而该推送没有 GitHub 列出的 CI 运行标记。一个明显的运行可能从未开始过，而一次推送也可能根本不会启动运行，例如因为提交消息中包含 `[skip ci]`，因为工作流程使用仓库自己的令牌进行了推送，或者因为持续集成功能被禁用。这些消息并不能决定这一点。该任务会跳过 GitHub 的提交列表中所缺少的每次推送，而 GitHub 的提交列表则记录了每个推送的起始位置。从那时起，所有的提交都算数，包括合并后的分支中的提交，即使后来的提交会撤销之前的更改。如果任一列表缺失、未能到达足够远或存在歧义，则任务会失败。列出的运行可能是等待的，也可能是后来被未标记的推送所替换的。在分支落地之前进行检查。

```bash
python3 tests/ci_landing_guard.py --before origin/main --head HEAD
```

这需要使用 `gh` 命令，并且需要访问 GitHub。

该标记器不会选择任务。被标记的推送与任何其他推送具有相同的任务，每个任务根据其输入来决定复用哪些任务。该运行不在 `main` 次运行的计算范围内。它使用了过去十次运行中的标记结果以及当前十次运行中的仿真结果。如果最新的计数为 10、20 等，则使用之前模块的仿真结果，因为使用该计数进行的仿真可能模拟了所有情况。这种情况会一直持续，直到下一次进行计数，即使使用该计数进行的仿真已经结束。如果计数可能已经过时，则不会重新使用任何数据。较早的仿真不会节省计数或标记资源，因为计数的仿真可能会在同一时间重复相同的检查。它只会记录自己运行的仿真结果。当其中一个仿真失败之后，其他仿真就不会再使用该作业较早的版本了。一个失败的金丝雀测试表明整个运行都会失败，并且会留下已计数的运行次数的标记。

<a id="job-order-and-setup-cost"></a>

### 订单与设置成本

在镜像中运行的每个作业都会先检查仓库内容并加载镜像，然后再开始执行任务。在主运行中的 140 个真实程序中，48467437493 作业加载镜像所需的时间约为 160 秒。而“gate”作业则直接跳过加载镜像的步骤。当形式验证作业重新使用其全部选择时，可以跳过下载和加载操作，而仿真作业在重新使用其通过标记时则会跳过这些操作。综合作业在 pytest 检查通过标记之前会加载镜像。

该镜像会将其入口点、`frost.py doctor` 的输入文件以及工作区目录安装在同一层中，并且这些文件和目录所创建或写入的内容会具有固定的时间戳。使用相同镜像输入进行检出的工具在上游层匹配的情况下，可以共享工具的身份。重复使用的密钥包括每一层的摘要以及镜像环境信息。每个加载镜像的作业都会检查所导出的存档文件。

- 该镜像作为单个 zstd 文件存储在运行中（`/tmp/frost-dev.tar.zst`），上传时未再次解压（`compression-level: 0`），同时附有其 SHA-256 摘要和精确的字节长度（`image_sha256` 和 `image_bytes`）。该压缩包的大小为 1.6GB，而 5.8GB 的 tar 文件压缩成 zip 格式后大小为 1.8GB。该压缩包的解压速度与 `docker load` 读取速度相当。在 `ci.yml` 中的每个作业都通过 [加载图片操作](../.github/actions/load-image/action.yml)（`tests/ci_transfers.py load-image`）进行加载，该过程直接从重定向的工件流中读取 STORE ZIP 本地文件头，并将精确的 `image_bytes` 同步地传输到 `hashlib.sha256` 和 `zstd -dc | docker load`，在这两个进程退出后，还会验证摘要、流水线完成状态、子进程退出代码以及 `docker image inspect`，并在 `docker load` 启动后，任何失败的退出情况下，都能以最佳努力模式运行 `docker rmi -f`。瞬态 HTTP（`408, 429, 500, 502, 503, 504`）和传输中断允许最多三次尝试（每次请求的网络套接字超时时间为 180 秒，轮询流的最终截止时间为 600 秒，每次尝试后 `zstd` 和 `docker load` 的结束时间均为 180 秒），三次纯 180 秒的停顿，再加上 20 秒和 110 秒的回退时间，总共为 670 秒，在 720 秒（12 分钟）的工作流程中，停顿限制了总执行时间，当尝试继续执行时，停顿或子任务等待的时间会超过规定的截止日期，此时 `test-rvv` 的停顿限制为 30 分钟。而当出现令牌缺失或 GitHub API HTTP 403 错误时，系统会顺利回到 `actions/download-artifact` 加上 `tests/ci_transfers.py load-local`，且大小与摘要检查保持不变。
- [子模块操作](../.github/actions/submodules/action.yml) 仅获取指定的子模块，每次最多处理八个子模块。它会检查 git 链接的修订版本，包括 riscv-tests 中的嵌套修订版本。如果出现传输错误，包括 Git 的慢速中止情况，最多允许重试两次。每次取指都有 240 秒的限制，包括克隆辅助功能，总允许时间在 285 秒以内。每次重试都会清除部分检查点以及使用逻辑名称 `.gitmodules` 的对象存储。这个操作以及镜像传输在每次尝试之间分别需要 20 秒和 110 秒。分阶段下载镜像的过程将传输时间限制在 12 分钟步骤中的 650 秒内，剩余 70 秒用于哈希处理和发布。Lint 允许每次尝试安装钩子依赖项的时间不超过 240 秒。在临时安装出现错误后，系统会再次暂停，然后运行钩子一次。 Real Programs 仅在其应用程序使用时才请求 FreeRTOS、CoreMark、CoreMark-PRO 或 OpenSBI。Unit 和 aperture 作业不需要这些。仅 Arch Tests 会取指 riscv-arch-test。riscv-tests、benchmark、torture 以及生成的向量作业会取指 riscv-tests 及其环境。在扩展的分片中，只有 `x3-vm-ddr` 能够获取这个递归树。Lint 使用这些头部信息，FreeRTOS 和 CoreMark 树也使用这些头部信息。原生和演示作业使用 CoreMark。Linux 镜像构建则使用 Buildroot 和 OpenSBI。这些作业将 `FROST_SKIP_SUBMODULE_INIT=1` 传递给开发镜像，因为其入口点会获取所有缺失的子模块。演示镜像有自己的入口点。某个程序的子模块缺失时，程序会失败，且当子模块不存在或没有进行测试时，`tests/test_arch_compliance.py`、`tests/test_riscv_tests.py` 和 `tests/test_riscv_torture.py` 会报错退出，因此即使进行零次测试，该程序也无法通过。 `tests/test_ci_job_order.py` 将每个作业的设置与其运行的程序关联起来，它会读取每个程序自身的构建文件以及 `sw/common/*.mk`，并且不会遵循它们从其他地方包含到的 makefile。

Cocotb 和形式验证矩阵各自最多可处理 20 个任务，这些任务按照测量或估计的托管持续时间从长到短进行排序。`tests/fixtures/ci_hosted_job_seconds.json` 记录了成功的 Cocotb 托管持续时间，当有多个运行被采样时，使用向上取整的中位数作为结果。三个 BRAM 取指作业、BRAM 向量程序、向量字符串以及单元测试 F、G、H、I 和 J 的预计完成时间，在单独测量后会有所不同。形式验证作业使用考虑内存的任务计划，并额外增加 600 秒的准备工作时间，时间均向上取整到整秒。`estimated` 条目记录了每个计划的预计完成时间。随着 `memory_index` 的增加，得到的估计值趋于一致。这些估计值决定了作业的顺序，但不会设定截止日期。当持续时间发生变化时，需要更新文件和形式验证矩阵的顺序。形式验证分片会保留其 `memory_index` 用于上传。已退休的索引则被保留使用。在 `fixtures/ci_cocotb_artifacts.json` 中，普通的 Cocotb 指标决定了覆盖率上传的名称以及模拟器规划器分组构建的顺序。将已退休的槽位保留为预留状态，并将分片附加到预留的索引上。没有预留的作业将在声明顺序之后获得槽位。切换工作的顺序仍然遵循预先计划的安排。

仅矩阵顺序无法在仿真器的并发任务之间分配优先级。在主运行 48973327847 中，所有 24 个生成的向量任务都在第一个 Cocotb 任务之前开始运行。在主运行过程中，这八个相互竞争的仿真矩阵最多只能同时处理 18 个任务。生成的向量可以同时处理七个任务，大约需要 15-16 个运行小时来完成工作。架构方面，TestRIG 矩阵和 PA 各需要两个向量。PA 需要两个向量，以便其 15 个任务不会延迟覆盖率报告的生成。ISA、基准测试和 Torture 各需要一个向量。包括单个本地作业在内，这些任务最多只能填充 20 个 slot 中的 19 个。当其他 slot 被释放后，Long Cocotb 作业可以继续与剩余的形式验证任务竞争。其他工作流程仍然可以占用运行任务，而 GitHub 并不保证运行任务的启动顺序。手动运行和拉取请求则仍然可以拥有完整的并发执行能力。

一个作业会执行一次随机开始的扫描操作，分配的资源是固定的，这些资源由程序的各种构建配置共享。因此，将程序分组为不同的作业，以及工作流程中的设置，会决定每个程序获得的样本数量。 `tests/fixtures/ci_startup_samples.json` 记录了每个程序的每个构建下的样本楼层数，这些记录来自普通覆盖率和切换覆盖率矩阵，从提交点 031f7b698 开始。同时，它还列出了没有进行扫描的程序。 `tests/test_ci_job_order.py` 计划从工作流程自身的步骤环境中扫描每个作业，当程序在夹具中缺失、失去扫描功能，或者计划的样本数量少于最低要求时，该计划会失败。`python3 tests/test_ci_job_order.py` 向夹具中添加新程序，需要 `--allow-reduction` 来降低或撤销某个最低要求。

该独立合法性检查将解码器与分派合法性模块（`vec_arith_legality`）与已安装的 Spike 指令实现进行比较。它涵盖了所有 231 种整数算术形式，使用 `--forms fp` 可以处理 101 种浮点形式（在 Zfh 和 Zvfh 配置下的 Spike），或者使用 `--forms crypto` 可以处理 20 种 Zvbc 和元素组形式。该测试涵盖了所有 512 种 vtype 编码（保留配置可归一化为 vill），包括被允许的掩码编码、每个寄存器字段以及成对别名/相邻布局，测试范围分别达到 128/256/512 的 VLEN。每个二进制值都会将其计算出的 VLEN 与参考值进行比对。整数扫描包括所有位于 SEW 64 处的 64 个 `vror.vi` 立即数。对于 OP-VE，请求的长度为四个元素，其他情况下为一个元素，其中 vstart 为零，且具有有效的舍入模式，跟踪器和分派证明涵盖了重启策略，而 `vec_fp_test` 则代表预留的舍入模式。在请求的元素长度为 0、6、8 和 32 的情况下，以及 vstart 值为 1、2、4、8 和 12 的情况下，也会对加密形式进行比较。在 RTL 端，会添加 ROB 头部的元素组边界检查，并且 Spike 会被设置为接受非零的算术 vstart 值，这与 FROST 在 OP-VE 和无进位乘法中的做法类似。在图中运行 `python3 tests/test_vector_legality_reference.py --vlen 256`。比较器的源代码位于 `hw/sim/vector_reference/` 下，并且是相对于图的参考库和生成的 RTL 头文件进行构建的。Spike 省略了向量规范中向量操作数部分中的通用源/源 EEW 保留部分。比较器将规则与指令功能分开进行验证，使用操作数名称以及参考值的 SEW/LMUL 算法，并将这些情况标记为 `reserved_width`。这些计数属于规范验证，并非与 Spike 的协议一致。Spike 扫描中的所有其他结果必须与参考值一致。整数比较器还会直接将 `vl=0` 与 `vrgatherei16.vv`、`vwaddu.vv`、`vwmaccu.vv`、`vnsrl.wv` 和 `vmseq.vv` 的寄存器规则进行比较。每一行 `EMPTY` 会统计所有寄存器三元组以及 22 种合法的 SEW/LMUL 组合中两种掩码设置的情况，同时这些组合没有受到任何干扰。

该加密比较器会逐一检查每个 OP-V 位 31:12 模式，以及三个参考形式列表、配置、BF16 和打包点。此外，还会检查 32,768 种向量加载/存储控制组合（包括新模式和所有四种寻址模式），以确定是否将其作为加载或存储进行处理。这只是解码阶段，在寄存器布局和内存权限确定之前。

相同的运行会在 e32,m1 的情况下，检查 OP-VE 函数、vm、funct3 和 vs1 的所有 32,768 种组合，以验证它们是否与支持的参考匹配掩码相匹配。所识别的 202 种组合中，每一种都分别进行了长度为零到四的情况测试，并且起始索引也分别进行了零到三的测试。这会检查解码过程以及最终的合法性判断，包括拒绝那些没有支持的 SM 指令。这些检查与 Spike 执行总数是分开的。使用 `--negative-control` 来检查翻转后的结果是否不符合要求。

`python3 tests/test_vector_integer_corners.py --vlen 256 --rtl` 用于添加具有明确边界操作数的定点数和除法文件，分别位于 e64,m1 和 e8,mf8。在缩小剪辑时，使用 e32,m1 与 64 位源数据一起使用，因为 128 位元素不受支持。参考修补程序为每种情况记录目标字节和 vxsat，掩码模式和所有四种定点舍入模式均生效。混合通道情况会区分除法结果，并检查活动状态、掩码状态、尾部状态和粘性饱和状态。清单记录名义对和有效操作数。使用 `--resume` 可以保留现有的预处理过的语料库和已完成的实验结果。使用 `--test` 并结合精确的程序参数，可以选取一个子集进行实验。而使用 `--rtl --resume` 和 `--negative-control` 时，则需要重新运行第一个程序，并调整 Spike 期望值。在 RTL 运行之前清理 `tests/`，并将 `FROST_VERILATOR_EXTRA_ARGS` 设置为 `-GVECTOR=1 -GVLEN=256`（或选定的长度），就像主生成的套件运行器一样。

`vec_head_controls_v*` bench 同时检查单个元素的加载（每步加载 12 字节）以及 32 字节扇区的冲刷（每步冲刷 8 字节，每字 32 位）。在描述符之间发生中断时，`vstart` 会检查最后一个已完成的元素之后的区域，包括在冲刷边缘的情况。最后一个扇区在指令退休时保持屏蔽状态。 “头不匹配”会导致第一次发布被取消，将后续的发布推迟到能够准确发布一次时再进行，同时允许已被接受的描述符完成，而新的工作仍被保留。这些测试平台直接驱动 ROB 头部，因此它们定义了 `FROST_TEST_VEC_HEAD_MISMATCH` 来跳过系统级检查，以确保启动的运行时不会出现这种不匹配的情况。这五种运行保持突变检查使用了不受限制的转换见证：未以头部启动的启动、未以启动运行保护进行的准备取消或停放、被重新捕获的索引词，以及在保持期间进行的存储数据读取。各个控制平台从复位状态开始，分别达到那些启动边界。

<a id="explicit-memory-capture-groups"></a>

### 显式内存捕获组

当常规 CI 分派启用 `service_captures` 时，`copy_pair_main_{pairs,steady,chases,dma_cont,dma_periodic,strides}` 和 `dram_timing_main_{chases,rows,refresh,banks}` 条目会在 `test-service-captures` 作业中运行。每个掩码在其自己的分片中运行，最多有两个分片同时运行。基于 clean-build 的测量结果，稳态和 DMA 分片会获得更长的墙钟超时时间。每个实例都会生成一个包含性能分析的 BRAM 镜像，拥有 16 KiB 的私有缓存、256 KiB 的 L2 缓存、256 MiB 的 DDR 内存模型、3 的缩放比例，以及 120 百万个周期的运行上限。每个实例都需要通过 `test_real_program` 测试，且需要使用新的 cocotb XML 文件来读取反汇编信息，同时读取来自自身构建的二进制文件。

该任务将 DDR 延迟设置为 80 个周期，并禁用抖动和重排序功能。要重现仓库根目录中的一个分片，请运行模拟器，然后验证其报告结果。`cocotb` 快捷键在运行前会清理 `tests/`。在手动运行过程中，对于仅用于容量的 READY 状态，设置 `FROST_DDR_STRESS=0`，并让相位和停顿的覆盖选项保持未设置状态。

```bash
set -o pipefail
FROST_VERILATOR_EXTRA_ARGS='-GDDR_MODEL_LATENCY=80 -GDDR_MODEL_LATENCY_JITTER=0 -GDDR_MODEL_REORDER=0' \
  ./scripts/frost.py cocotb copy_pair_main_pairs 2>&1 | tee copy_pair_main_pairs.log
./scripts/frost.py run python3 perf-modeling/tools/capture_results.py copy_pair_main_pairs.log \
  --service-case copy_pair_main_pairs --check-gates --out copy_pair_main_pairs.json
```

该报告检查了选定的掩码、排序后的标记对、写回操作、已退休的工作、有效载荷以及移动情况。两种 DMA 掩码都要求在每个窗口中完成相关线路操作，并暂停预取操作。只有 `copy_pair_main_dma_periodic` 链接 `timer_handler`，并且需要计时器进行监控。该作业会保存日志、经过验证的 JSON 文件、COcotb XML 文件、ELF 文件以及反汇编文件。程序中的 READMEs 部分描述了编译时的掩码以及捕获的数据。

单元测试 B 以 `PERF_COUNTERS=1` 和 `FROST_TEST_SERVICE_COUNTERS=1` 执行 `coherence_home_service_counters`。运行器需要分别执行 `service_counter_windows`（包括独立的内存握手）、`service_counter_dma_sources` 和 `service_counter_clean_recall` 的测试。其他归属节点配置将这些功能标记为跳过。测试平台检查所有七个附加的计数器增量以及原始索引。预取暂停属于集群事件指令包，独立的归属节点对该字段的汇报为零。

`perf_held_jalr_link` 检查所持有的 JALR 链接是否算作第二个插槽的提交机会，以及指令退休是否等待该链接。 `perf_vector_and_store_accounting` 在页表遍历过程中检查向量头等待情况，在存储队列清空后执行存储操作，并在多条目突发过程中读取 CSR 快照以获取写入缓冲区占用情况以及资源消耗情况。它还确保将资源消耗事件作为 HPM 选择器进行拒绝处理。

这些向量内存顺序的存储结构还包含一个已发布的存储单元，以及在指令退休后通过 FP 除法和完全冲刷实现的第二个内存上下文。他们在每个周期中都会检查 CSR 的待处理状态，在标志发布后完成检查，并在 FP 目标覆盖操作前后进行字节级精确读取，这些操作适用于所有三种支持的向量长度。

手动制定的覆盖率矩阵为地址转换的复用提供了自己的向量程序部分。其 1250 秒的程序估计与分割前的覆盖率相同，而状态/重启部分则保持在 216 分钟的分割阈值以下，仍有空间对其他程序进行修改。

### BF16 检查

CI 涵盖了在 `Unit Tests C` 通道中对 BF16 的默认处理（`bf16_scalar_boxes` 通道负责检查 `Zfbfmin` 通道的标量转换、NaN 处理以及 4 周期延迟处理）、以及 `Unit Tests H` 通道（`vec_bf16_mac` 和 `vec_bf16_widths` 通道负责检查 `Zvfbfmin`/`Zvfbfwma` 通道的算术运算、旧式的数据扩展重入机制、几何结构以及重启限制），这些处理并不需要显式的 `-DFROST_*BF16*` 通道构建覆盖。

向量程序在 BRAM 和 DDR 中运行 `vec_bf16_test_absent_v256`。无论是内核还是固件都不会覆盖 BF16 的开关设置。程序在检查指令、陷入事件以及所有目标字节后，会报告预期的 ISA。要再次使用 BF16 的预读功能，请运行 `./scripts/frost.py cocotb vec_bf16_test_v256`。在 `_v256` 之前插入 `_off`、`_scalar`、`_convert`、`_minima`、`_nohalf`、`_convert_nohalf`、`_default_half`、`_convert_default_half`、`_novector`、`_disabled_novector` 或 `_rolling`，以选择另一个配置文件。两个默认的半案例省略了 RTL 和固件中的 Zvfh 开关。在 BF16 注册表循环中，给列出的传统向量案例添加前缀 `bf16_legacy_`，以便在启用所有三个 BF16 扩展时重复该案例。这些扩展和可选配置仍然属于本地范围。

对于 `bf16_scalar_equiv`、`bf16_convert_equiv`、`vec_bf16_mac`、`vec_bf16_widths`、`vec_bf16_vmu_v256` 和 `vec_bf16_stream_v256`，使用相同的封装器。最后一个测试具有普通的 VLEN 为 128 和 512 的控制项，以及 `vec_bf16_stream_rolling_v256` 和 `vec_bf16_stream_unreg_v256`。滚动测试会选择两个通道，并需要使用专用的 BF16 读取器。另外四种情况使用默认的通道数，并检查专用读取器是否处于非活动状态。在寄存器长度为 256 的情况下，从元素零开始的扩展转换可以使用普通的 FP 预取，即使禁用 BF16 预取也是如此。四通道执行器还可以提前读取通道信息，以在普通路径上进行缩小操作。使用两个通道时，缩小操作会使用专用的 BF16 路径。BF16 乘法累加操作可以使用任一路径。为长流扫描设置 `FROST_BF16_EXHAUSTIVE=1`。转换测试可以消除扩展操作，并采样缩小操作。使用 `vec_bf16_vmu_default_v256` 来检查加载到内存中的数据，以及提前加载和快速冲刷的影响。本地 `vec_bf16_dot_default_v256` 案例结合了 BF16、打包的点数据以及 FP 预读取操作，无论是否进行冲刷，都使用相同的默认开关。执行器会检查写入的数据和未受影响的字节，并基于整数模型进行处理。 VMU 测试检查了 v16 到 v23 源组在 vl=1 时的缩小转换情况。整寄存器加载操作会等待后端空闲。使用求和单元时，最后一对源寄存器会被释放，而 v8 到 v11 的源寄存器则被保留用于写入操作。加载操作会在一个周期后检测到这一变化。如果没有加载单元，两种掩码将一直持续存在，直到完成。当对 v23 的加载发生时，完整的转换会保持读取预留的激活状态。测试平台会检查所保留的加载目标仅为 v23。早期的加载可以取指其数据，但必须等待才能写入 v23。在加载功能被禁用的情况下，描述符本身会等待。在每次循环过程中，标量读取会检查 v8 到 v11 以及 v23 中的每一个字。不同的 FP32 输入、非零的加载数据以及种子化的尾部检查了所有操作以及未受影响的元素，包括 v11 上半部分中来自旧版本 v23 的结果。

```sh
./scripts/frost.py run python3 -m pytest -q tests/test_bf16.py
./scripts/frost.py run python3 tests/bf16_references.py /workspace/tests/sim_build/bf16-references --image "$(docker image inspect frost --format '{{.Id}}')"
```

第二个命令会写入每个探测的输入、模型日志、签名和计数。在再次进行清理之前，请先保存这些数据。 spike 检查从零开始。探测在 RAM 开始时加载，只有 payload x5 的写入才会对签名产生影响。 Sail 在设置过程中单独接收探测数据，并且仅对这些数据使用算术重启覆盖功能。报告了一些不受支持的对比结果、意外的差异、可能的 Sail m8 断言、Sail 不活跃的标量 NV 以及 Spike 源宽度的不一致性。在使用结果之前，需对计数进行审计。只有 ISA 比较允许对符合条件的非活动或尾部数据进行整体元素比较，包括合法的混合宽度重叠。空体和预启动元素始终保留原始数据。

在完成清洁运行后，`python3 tests/bf16_mutations.py /tmp/bf16-mutation-logs` 在当前提交的临时副本中检查了 17 个单独的 RTL 错误。该副本会复制对象，以便临时目录可以位于不同的文件系统中。在主机上，它会对每个案例调用 `scripts/frost.py`。在项目镜像中，它直接运行相同的测试驱动程序，每个仿真之前都包含 `make clean`。使用 `--case stall` 来隔离在传输拍停止期间的滚动交换操作。该脚本要求每个选定的命令都有一个未修改的基准版本，并将构建失败和不确定的结果与检测结果分开处理。

<a id="multi-configuration-tiered-ci"></a>

### 多配置分层 CI

`tests/ci_config.py` 定义了架构构建配置的声明式注册表（`ConfigProfile`），并通过 `FROST_CI_PROFILE` 选择某个配置方案（默认情况下，未设置/空白的配置文件将使用唯一启用的 Tier-0 配置方案）。形式验证被分配到四个 CI 层级中，因此多配置覆盖率仍然保持在 GitHub Actions 运行器的限制范围内，而不会在每种架构中重复形式验证或覆盖率：

- **第 0 层（默认完整集成环境，每次向 `main` 和 `run-ci` 版本的问题提交推送）：** 对单个启用的 Tier-0 配置（`non-rvy` 初始状态）执行完整的仿真、覆盖率分析、综合、形式验证以及 Linux 相关矩阵的生成。`FROST_CI_PROFILE` 在 Tier-0 作业中被忽略，因此 Tier-0 的复用键和共享的仿真器缓存与次级层相互独立。
- **一级（次要回归，位于 `ci.yml` 中的 `plan-configs` 的下游）：** 当存在启用的 Tier-1 配置文件时（例如 `rvy-hybrid`），`tests/ci_sim_plan.py --secondary --image-root /workspace` 规划标量 DDR 程序矩阵（`29` 为严格标量行，当 `supports_vector=False` 时，`30` 时 `supports_vector=True`，无覆盖率时则直接采用默认设置），四个标量 TestRIG 分片（如果设置了配置文件中的 `FROST_SAIL_RISCV_SIM` 则使用该值进行覆盖），自定义 `sail_config` 路径在 `validate_profiles()` 中失败，直到达到 `tests/test_testrig.py` 个配置文件中的 Sail 配置文件，还有可选的特定配置单元测试环境（`tier1_unit_mark`），以及范围模拟器工件（`sim-t1-<profile>-<key>`）。每个次要任务和每周任务都会通过 `tests/ci_config.py write-env` 输出配置文件的 `profile_env`，因此构建环境和运行环境保持相同。
- **多模型一级身份验证（`tests/ci_config_identity.py`）：** 当 `identity_check=True` 和 `check-config-identity` 将每个不同的 Tier-1 DDR 模型配置（包括共享和本地 Cocotb 配置，以及在 `FROST_NATIVE_BENCHMARKS=1` 下的共享和本地 `frost-native` 规格）与 `tier1_verilator_matrix` 进行比对时，如果遇到任何无法识别的描述符键、规格不匹配，或者出现 `FROST_NATIVE_BENCHMARKS` 偏差，则关闭匹配过程。它通过 `tests/Makefile`（Cocotb）和 `hw/sim/native/Makefile`（原生）执行仅使用 Verilator 的优化过程，在 C++编译之前停止。它会对单遍词法归一化生成的 C++代码进行哈希处理（保留普通 C++字符串字面量和 C++原始字符串字面量的原样状态），同时还会对每种原生规范的归一化 `.build-config`、编译器设置进行处理，将验证框架、提交以及本地验证框架的源代码，再加上一个封闭的、非 RTL 输入摘要（运行器和编译器脚本、cocotb 测试、`hw/sim/native/` 非 Markdown 源代码、运行时库、应用程序、生产级 DDR 预算、工作流/动作定义、子模块的提交哈希值以及编译器设置），并针对当前运行期间在 `main` 上的完整 GitHub Actions 历史记录，验证任何未命中的 `ci-config-id-v2` 通过标记（需要明确在 intervening push 运行中的 `SUCCESS`/`SKIPPED` 已完成证据，以及在拉取请求关闭时失败的证据，缺少 `main_run` 或当前运行的历史记录、强制标志、canary 触发、`FULL_RUN_PERIOD` 边界，或任何未通过的尝试）。 Native 验证框架会拒绝使用符号链接的文件和目录，包括 `hw`、`hw/sim` 和 `hw/sim/native`。只有在所有 Tier-1 DDR 分片在 `main` 上成功处理后，仅支持推送的 `record-config-identity` 作业才会记录标记。
- **二级（纯 cap 计算+每周回归测试）：** 在每次推送时，`run-ci` 执行 PR 操作，`test-purecap-elab` 会执行严格的 `yosys-slang` 处理（`tests/slang_frontend.py --top <elab_top> --define ...`），并且对于每个启用的二级 `rv64y_purecap` 配置，还会进行 Verilator 编译检查。在初期部署中，每周会进行严格的 `test-purecap-weekly` 运行、Verilator 编译，以及 100 个通用 TestRIG 案例的测试，一旦 purecap 工具链正式上线，完整的 purecap CHERI 工具链以及软件/单元套件也将被启用。
- **第三级（每周/手动全面扫描）：** `.github/workflows/multi-config-weekly.yml`（星期三 03:41 UTC）调用独立的、可复用的工作流 `.github/workflows/multi-config-sweep.yml`，该工作流通过 `tests/ci_sim_plan.py --tier3 --image-root /workspace` 进行规划，并运行完整的标量 BRAM + DDR 程序，以及所有非空的 BRAM 单元分片（`81` Verilator 行，当 `supports_vector=False` 时），省略所有向量单元分片，例如 `Unit Tests J`，并将混合分片 `pytest_filter` 表达式重新编写，以保留所有 `484` 标量单元测试，这些测试分布在剩余的 `9` 单元分片中，当 `supports_vector=True` 时，包括所有 `10` 单元分片的 `84` 行，进行 PA 边界检查，确保符合标量架构要求（`10` 行，当 `supports_vector=False`、`11` 且 `supports_vector=True` 时，`Zfa_H`）， riscv-tests/benchmarks/torture、标量 TestRIG 以及基于属性的覆盖率（`coverage-tier3-<profile>-*`）。

#### 激活额外配置

1. **步骤 1（初始的辅助激活和 PureCap 激活）：** 设置 `enabled=True`，并在 `tests/ci_config.py` 中提供该配置文件的 `verilator_extra_args`、`slang_defines` 以及任何 `FROST_SAIL_RISCV_SIM` 的覆盖值。将任何与配置相关的形式验证结果记录在 `FORMAL_TARGETS` 中，并在每个 `.sby`、`[script]` 和 `tests/formal_define_inputs.json` 部分中明确定义/指定参数。
2. 将 **步骤 2（在次要配置文件中启用向量支持）：** 翻转为 `supports_vector=True`，在 `tests/ci_config.py` 中的 Tier-1 配置中，以包含支持向量的 DDR 行、Tier 3 中的向量单元测试，以及 `Zfa_H`。
3. 在 RTL 默认设置发生变化后，将 **步骤 3（将次要配置文件提升为 Tier 0）：** 与 `tier=0` 和 `tier=1`（以及它们的 `verilator_extra_args`）在 `tests/ci_config.py` 中进行交换。

## 集成矩阵扩展（`Zvvm` 0.9.0）检查

[矩阵交换表](../fpga/README.md#vector-and-floating-point-switches) 列出了按向量宽度划分的默认设置。

`tests/test_zvvm.py` 会检查共享的 `fpga/common/zvvm.py` 设置，在 VLEN 为 128、256 和 512 的情况下，完成接受/拒绝的详细验证过程，使用精确的 `verif/models/zvvm_ref.py` 参考值，以及 `CocotbRunner` 和 `build_step.tcl` 的开关验证功能，最后通过 `cpu_ooo` 进行拒绝验证。

```sh
./scripts/frost.py run python3 -m pytest -q tests/test_zvvm.py
./scripts/frost.py cocotb vec_cfg_unit_zvvm_v256
./scripts/frost.py formal --target zvvm_off_equiv
./scripts/frost.py formal --target zvvm_decode_equiv
```

使用 `vec_cfg_unit_zvvm_v128` 和 `vec_cfg_unit_zvvm_v256` 来练习 `vec_cfg_unit`，同时借助 `FROST_VECTOR_ZVVM_STATE=1`。低字节和单高位字节扫描可以接受 94 个采样的 `vsetvl` 值，每种直接形式分别需要 88 个值。 `vec_vsetvl_test_zvvm_v128` 和 `vec_vsetvl_test_zvvm_v256` 使 `vec_vsetvl_test` 陷入状态，仅启用状态切换功能，包括 `vtype` 字段的转换，以及每个被禁用的矩阵和瓦片字上的非法指令陷入。这两个即时测试还要求编码寄存器编号 x19 已经完成但尚未恢复。运行器会拒绝模拟器的 VLEN 与单元预言器之间不匹配的情况，或者拒绝显式指定的 `vec_vsetvl_test` 镜像。几何参数可以接受 `-G` 和 `--G` 的值，这些值可以是小数或基于常数的形式。运行器会在执行操作之前对这些值进行归一化处理，并在其他参数中保留引号。如果经寄存的案例指定了 `EXTRA_CFLAGS`，那么该设置会在运行程序同步矩阵选项之前替代调用者的值。`zvvm_off_equiv` 则用于与所有四个开关均处于零状态的冻结源进行比较，适用于 VLEN 为 128 和 256 的情况，以及 VLEN 为 512 的默认设置。 `zvvm_decode_equiv` 证明了数据包解码及合法性条件，并且满足了启用的 `vec_cfg_unit`/`csr_file` `vtype` 状态规则。其默认情况会检查所有三条数据路径，并在 VLEN 为 128 和 256 时验证状态。

普通的向量构建能够在 VLEN 为 128 和 256 时启用所有三个数据路径。将四个开关都设置为零可以选中基础向量状态。仅使用瓦片配置可以隔离来自两个计算组的传输。

板载程序 `vec_matrix_test` 在仿真中同样以 `vec_matrix_test_v128` 和 `vec_matrix_test_v256` 的形式运行（显式选择）。它使用支持的计算形状 e32，其中λ=1。行数等于 VLEN/32。从 LMUL 1 到 8 的每个寄存器组分别提供完整的、部分的和空的列计数。该标量引用操作数 int4、int8 和 int16 的符号，并且操作数 BF16 的乘积结果必须是可以精确表示的和。读回操作会覆盖所有 32 个寄存器。如果操作数 `vstart` 为非法非零值，则必须在乘法操作处陷入，并且需要保留当前的数据状态。每个案例都会再次运行，此时机器计时器处于激活状态，且每个操作必须在寄存器加载、乘法和存储这一系列操作中至少进行一次中断。[FPGA 运行程序](../fpga/README.md) 用于选择可用的组，并对具有内存扩展的镜像进行单独的测试。

使用 `vec_head_mmu_zvvm_tile_v128` 或 `_v256` 进行地址和寄存器遍历，`vec_unit_memorder_zvvm_tile_v128` 或 `_v256` 用于依赖性检查，`vec_tile_lsu_test_v128` 或 `_v256` 用于整个内核的传输、故障和中断检查。程序还会检查相邻标量访问和 tile 访问是否涉及没有缓冲区的脏缓存行。该单元检查包括在转置行的末尾有一个掩码元素。两种头部测试还会检查跨页面边界的未对齐的 16 位、32 位和 64 位元素，包括物理页面、故障地址以及任一半部分的重启索引。 `vec_mem_reserved_forms_test_zvvm_tile_v256` 检查包含 8,192 个字的扫描结果，其中包括 e64,m1 处的 256 种合法 tile 编码。tile 配置文件允许 470 种编码，并拒绝 7,722 种编码。在禁用 tile 的情况下，该扫描结果允许 214 种编码，并拒绝 7,978 种编码。运行程序为固件提供有效的开关，以便固件能够检查完整的 `vtype` 值。整个内核 RVV 架构中，参考和随机差分测试在关闭矩阵扩展的情况下进行。向量单元的 `test_integer_spike` 在标准和瓦片配置下运行。它使用普通的向量类型，且上面的 `vtype` 字段被清空。它不会检查矩阵运算或这些字段的更改。`zvvm_tile_equiv` 会检查向量形式任务中的解码优先级、行走进度以及跨度资格。跨度结束和运行覆盖是明确的命令行界面任务。默认的 PMA 映射会达到十一个结束点。剩余的出口需要一个直接位于已缓存的 DDR 上方的未缓存区域。`zvvm_off_equiv` 任务 `zvvm_vhead_on_v128_stride_prove` 和 `zvvm_vhead_on_v256_stride_prove` 将启用瓦片的普通加载和存储操作与原始内存控制器进行比较。它们在输入处排除瓦片指令，并检查共同状态和输出结果。使用 `vec_unit_memorder_zvvm_tile_legacy_v128` 和 `_v256` 来执行相同的内存检查操作，这些操作包括早期的加载、步长跨度以及快速关闭操作。

`cpu_top_debug_zvvm_v128` 和 `cpu_top_debug_zvvm_v256` 在每个观察到的操作状态下，都会重新执行一条直线程序，并且每个操作状态下都会有一个独立的软件中断和调试暂停。这两个处理器都会切换向量配置，并恢复被中断的状态。这些检查将加载后的 PC 值、内存结果以及向量 CSR 值与连续执行的情况进行比较。第二个程序从一个加载操作中释放出一系列乘法操作和标量地址计算操作。它检查 ALU2 的结果槽位是否已满，针对每个操作数缩小两个 FP32 寄存器，执行 BF16 矩阵乘法，并缩小其前两列。它还检查存储的字节和标志。

`vec_matrix_exec_v128` 和 `vec_matrix_exec_v256` 分别用于检查 int4、int8 和 int16 的整数字段是否与整数引用相匹配。相应的 `vec_matrix_engine` 和 `vec_matrix_unit` 配置则涵盖了共享寄存器端口、数据头部的合法性检查、格式捕获以及与最后一个累加器寄存器的依赖关系。该内存排序案例比较了在具有顺序寄存器与内存模型的矩阵发射过程中，加载和存储的操作。它还检查了在矩阵单元拥有其操作数时，不连续的加载是否可以写入其结果。 `vec_matrix_dual_unit_v128` 和 `vec_matrix_dual_unit_v256` 的切换情况会在混合向量和矩阵操作之后，将所有寄存器与顺序模型进行比对。它实现了精确的分割、打包饱和处理、整数乘法以及点积运算，同时还支持在两种和四种周期转发距离下的依赖 AES、GHASH 和 SHA 组操作。`_off_v256` 执行器和引擎能够检查禁用配置的情况。 `zvvm_int_equiv` 证明了算术通道以及生产 `vec_matrix_int_reduce` 的两个阶段，所有四个位置上的产品都是独立的。CI 检查了具有独立 C 行的 VLEN 128 执行器调度。VLEN 256 的划分和覆盖结构可以通过名称获取。该单元测试在指令退休前后，都会先冲刷时钟，然后读取每个累加器寄存器。

`vec_matrix_bf16_pair` 用于检查取余后的偶数对和。`vec_matrix_bf16_{exec,engine,unit}_v{128,256}` 的检查仅涵盖 BF16 架构。`dual` 单元和引擎案例使用默认构建。CI 检查了两种宽度，并在 256 的情况下禁用引擎。 BF16 形式验证包括该对通道、两个通道、一个长度为 256 的序列器分区，以及共享的整数/BF16 所有权检查。可以使用命令行界面来处理额外的分区操作、调试扫描功能、独立的 BF16 执行环境以及算术运算处理。`zvvm_decode_all` 任务共同负责处理这三个数据路径。
