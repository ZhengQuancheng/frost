<a id="verification"></a>

# 验证

本目录包含 FROST 仿真测试的 Python 代码，包括 `cocotb_tests/` 中的 cocotb 测试平台及其共用的模型和编码器。模块级测试平台驱动单个 RTL 模块，使用独立参考模型和断言检查其行为。应用程序测试编译 `sw/apps/` 中的程序，在完整 SoC 上运行并通过 UART 读取结果。[TestRIG](testrig/README.md) 在 SoC 和 Sail RISC-V 模型上运行同一组随机指令序列，在每条指令退休时比对结果。[`tests/`](../tests/README.md) 中的运行器使用 Verilator 构建 RTL 并启动这些测试平台。该目录的 README 介绍了运行命令、存储层次、ISA 测试套件和 CI。

[SMP Litmus 测试指南](smp/litmus/README.md) 介绍了 [test_smp_order.py](../tests/test_smp_order.py) 验证的内存顺序模型和仿真器轨迹检查。

<a id="non-h-rva23-target"></a>

## 不含 H 扩展的 RVA23 验证目标

[`targets/rva23_non_h.json`](targets/rva23_non_h.json) 记录了默认的 X3 配置：RV64、一个 hart、VLEN 256、ELEN 64、1 GiB 的连贯缓存 DDR 中的硬件错位，以及完整的 DDR NC/IO 别名。该列表列出了所有 RVA23U64 和 RVA23S64 扩展名及相关选项，包括它们的实现状态、启用配置信息、软件广告设置、测试源地址以及验收流程等细节。通过 Smstateen 机器控制器，实现了适用于 M/S/U 的 Ssstateen 功能。H 及其相关状态仍然被排除在外。架构支持声明见 [配置字符串](../README.md#profile-strings)，用户模式采用 RVA23U64，监管者模式采用带可选扩展的 RVB23S64。检查器根据 CSR 存在性映射推导预期状态。标为已实现表示有源码证据，尚不代表通过认证。

这个快速检查工具会将此清单与构建默认设置、生成的设备树、Sail 设置以及架构测试选择进行比对。可以直接运行它：

```bash
./scripts/frost.py run python3 verif/rva23.py
./scripts/frost.py run pytest tests/test_rva23_target.py -q
```

该检查会打印出所有已知的资格缺口，并且在配置发生变动时也会失败。`--strict` 在存在未解决的缺口时同样会失败。生产 Sail PMA 覆盖层将私有的低 BRAM 和设备区域与一致性缓存的 DDR 分开描述，开发阶段的 TestRIG 地图则保留其基于 RAM 的设备以及注入的取指。`--write-sail <path>` 负责写入组合后的生产模型配置。无论是那种投影还是指令比较，都无法实现物理上的一致性，也无法中断传输或延迟。

[`targets/rva23_non_h_tests.json`](targets/rva23_non_h_tests.json) 为现有的开发运行器选择匹配的模拟器参数：

```bash
./scripts/frost.py run python3 verif/rva23.py --run testrig --vector-ext
```

replay 命令首先清理 `tests/`，并选择具有完整地址键的稀疏 DDR 作为声明中的地址窗口。它运行一个覆盖率子集，并报告其局限性。architecture-test 配置在 VLEN 128 时记录其传统的向量签名。这十条验收路线仍然需要执行那些超出子集的生产测试。完整的 RVA23S64 包含 H，因此该目标并不声称完全符合 RVA23S64 的标准。

`vector_companions` 项选择 [cocotb 定期进行集成检查](../tests/README.md#vector-profile-checks) 作为 T3 的向量。`vec_arch_test_v256` 会检查 X3 向量广告、元素容量以及 Zvkn、Zvknc 和 Zvkng 的功能组成部分。`vec_arch_test_v128` 则使用独立的双寄存器 SHA-512 配置。在计时器和异常扫描过程中，两种检查都会独立生成 SHA-512 结果。在传统的 ACT 签名中，所有 e64 SHA 情况都会在参考宽度处跳过其主体部分。

[Zkt/Zvkt 形式验证清单](../formal/operand_independence.md) 记录了操作数独立性证明，包括标量乘法、向量整数运算、加密处理、浮点数滑动操作以及非头部 VMV.X.S 路径等。内核依赖使用的说明仍然是 T10 路线的独立部分。

[rva23_u_state](cocotb_tests/rva23_u_state.py) 每次复位后检查 19 条记录。三个 U 模式上下文必须在陷入前后保持寄存器堆内容，FS、VS 和带标签地址的控制状态也须精确匹配。尚待覆盖的场景包括实际部署的 Linux 根文件系统和异步调度。

[rva23_u_mem](cocotb_tests/rva23_u_mem.py) 每次复位后检查 52 条记录。拆分的标量和向量访问、原子操作排序、缓存策略、一致性 COPY 和 FILL 以及两次带屏障的代码发布共用一份有序陷入日志。尚待覆盖多 hart 排序和整个地址窗口的压力测试。

[rva23_u_edge](cocotb_tests/rva23_u_edge.py) 每次复位后检查 31 条记录。陷入和重启检查涉及原始指令片段、拆分取指、向量缺页修复、仅首元素故障和步长加载部分完成后的定时器重试。仍需覆盖更多浮点与向量操作数组合并提供独立的时序证据。

[rva23_dma_progress](cocotb_tests/rva23_dma_progress.py) 每次复位后检查 8 条记录。一个连贯的 DMA 操作，通过带有标志的 retargeted alias 将负载传输给 hart，经过修复后的缺页异常后重新启动的 LR.W 和 LR.D，以及 HPM 溢出、定时器比较和通过 APLIC 和 IMSIC 进行的引擎中断，所有这些操作都使用一个有序的陷入日志来记录。开放的覆盖率包括多 hart 排序和公平性、其他引擎模式和长度、更宽的中断优先级和阈值组合，以及外部冲突测试平台内的页错修复功能。

[walk_epoch_cross](cocotb_tests/rva23_walk_epoch.py) 每次复位后检查 15 条记录，这里使用 CI 选择的分片 0。在重新使用 ASID、采用 MODE 9 和 10 取指的情况下，Bare 和 Sv39 根节点发生了变化，使得 `satp` 保持不变。在全局和 VA 与 ASID 无效的场景下，替换了一个 64 KiB 的 Svnapot 组。Svade 修复了十六个条目。出现了嵌套的主管程序与机器陷入，其中包含了较晚的非法指令。还出现了取指分离的情况，从 M 到 M 的 `MRET`，以及在根节点变更后标记的指针，使用了一个有序的陷入日志。测试平台 1 到 3（ASIDs 0、511 以及原始 ASIDs、规范边缘以及叶级矩阵）、所有无效形式、Svade、保留位、RSW 以及 PBMT 变体，这些都是仅使用 DDR 进行的手动测试，而本地测试平台 `rva23_walk_edges` 则负责检查物理端和端到端连贯 DDR 环境中的页表条目。开放覆盖率包括特权 CSR 形式的账本，在 PMLEN 7 和 16 处，对加载后的用户数据进行的指针掩码处理，存储、取指，“Flag Sweep”动作的 SUM 和 MXR 变体，是当 `SFENCE.VMA` 已退休后，行者发出的回应动作，以及较早的断层与较晚的指令之间的分配重叠情况。

[parcel_publish_16_32](cocotb_tests/rva23_publish.py) 每次复位后检查 34 条记录。页末对齐的半字和字代码发布、同地址的 PBMT PMA、NC 和 IO 属性变化、缓存块所有权以及带屏障的 RAM 门铃共用一份有序陷入日志。开放的覆盖率包括多 hart 排序、Linux 和固件发布、大叶子节点上的热权限变更、超过一个 DMA 通道的别名窗口设备、通过清洁和冲刷进行的原始 DDR 写回（仅由本地测试平台从 M 模式可见）、DMA 启动时的存储可见性以及门铃标志，仅通过结果字进行 IO 对 NC 标量访问的操作，这是一项仅针对 `FENCE.I` 的公开声明，并且在该指令执行后会被替换为一个分割指令。

[operand_retirement](cocotb_tests/rva23_retirement.py) 每次复位后检查 26 条记录。检查指令退休、溢出请求、溢出阴影以及待处理位，这些检查是基于已退休分支和已退休指令计数器模型进行的，该模型能够隔离主管程序和用户程序。从两种模式下进行计数器读取，在匹配的操作数下，退休槽位和周期为五的配对组合，并且，主管的请求被陷入状态使能位所拒绝的 IMSIC 系统所拒绝，随后已退休的主管使用了预定的陷入日志。开放的覆盖率包括 Zkt 和 Zvkt 对的分配、发射以及广播时序，还包括所有配对的无干扰运行，操作数类别除了零之外都针对所有零，低优先级操作数针对高优先级的一热码，其他的状态启用门，以及中断文件的 `siselect`、`sireg` 和 `stopi` 访问，将所声称的身份视为一个中断，处理除计数器 3 和 10 之外的计数器和事件，从用户主体处接收溢出中断，此时 `SIE` 已设置，或者从两个同时发生的溢出中接收中断，同时还有计数器写入操作与指令退休同时进行。

对于 [`rva23_u_exec`](../tests/README.md#rva23u64-userspace-execution) 来说，`userspace_companions` 条目负责将 RV64I 架构中的 33 种必选 U 扩展功能映射到“RVA23 特权属性”作业中有序的试验数据上。这两个层级都使用相同的 VLEN 256 模型，该模型也被用于权限管理和地址转换处理程序中。每次启动时都会检查原始的 ELF 地址，包括提交槽、S 和 M 陷入帧、结果以及内存保护。Zkt 和 Zvkt 对仅比较函数和已退休的地址。DMA 干扰和脏写回则需要单独的 `rva23_cached_memory` 测试。 Linux 的发现、进程策略以及加载器检查分别使用独立的可选二进制文件。

[`rva23_dma_progress`](../tests/README.md#rva23s64-dma-progress) 的 `system_companions` 条目将 Sstc（主要）以及 A、Ziccamoa、Ziccrse 和 Zihpm（继承的）映射到同一作业中的有序试验，并记录其切片、阴性对照、剩余的空白区域以及一个仅在本地运行的测试平台 `rva23_atomic_edges`，该测试平台只能通过按键来运行。

[`walk_epoch_cross`](../tests/README.md#rva23s64-walk-epochs) 的 `system_companions` 条目将 Ss1p13、Svbare、Sv39、Svade、Ssccptr、Sstvecd、Sstvala、Svinval、Svnapot、Ssnpm 和 Ssu64xl（主要）以及 C、Zicsr、V 和 Supm（继承）映射到同一作业中的有序试验。记录了 0 到 3 的切片（1 到 3 的切片为仅使用 DDR 的手动运行）、阴性对照、剩余的空白区域以及仅用于本地测试的测试平台 `rva23_walk_edges`，该测试平台仅通过按键操作运行，且未将任何案例添加到 CI 中。

[`operand_retirement`](../tests/README.md#rva23s64-operand-retirement) 的 `system_companions` 条目将 Sscounterenw 和 Sscofpmf（主要）以及 Zkt、Zvkt、Zicsr、Zicntr 和 Zihpm（继承的）映射到同一作业中的有序试验。它记录了切片、阴性对照和剩余的空白部分。

[`parcel_publish_16_32`](../tests/README.md#rva23s64-system-publication) 的 `system_companions` 条目将 Zifencei 和 Svpbmt（主要）以及 Ziccif、Zic64b、Zicbom、Zicboz 和 Zicbop（继承的）映射到同一作业中的有序试验。它记录了切片、阴性对照、剩余的空白区域，以及两个仅局部使用的测试平台，`rva23_parcel_edges` 和 `rva23_alias_device`，这些测试平台仅通过按键操作，不会对 CI 产生任何影响。与其他必要的监督要求一起，该要求会与 [`rva23.py`](rva23.py) 中的主要所有者表进行比对，该表在 Sha 之后保留了 16 个名称的划分。

测试选择中的 `directed_profile_tests` 记录描述了裸机 `rva23_priv_test`（T6/T8）和 `rva23_vm_test`（T4/T6/T7）的情况，包括它们预期的准确结果以及测量到的允许偏差。 CI 的“RVA23 特权属性”设置使得这两个程序在 BRAM 和 DDR 中运行，且配置为 VLEN 256、向量广告、硬件错位以及启用一致性缓存的 DDR。BRAM 仅重新定位程序，所有页表以及被测试的数据/代码帧都保留在两层缓存的 DDR 中。

这些案例涵盖了每一个 `stvec.BASE` 位、直接/向量型陷入条目、监督器陷入值、UXL 写入尝试随后进行的 U 模式 RV64 算术操作，以及在 S 模式下进行的计数器启用写入操作。地址转换程序会检查所有 A/D 组合在加载、存储和指令获取方面的状态，保留精确的 PTE 数据和存储失败的数据，然后以 Svinval 排序序列在每个 Sv39 级别发布脏的缓存 PTE 编辑信息。后续的加载和取指操作都必须使用新的映射方式。现有的总线错误检测、取指交叉处理、选择性无效处理以及脏处理器测试仍然具有互补的覆盖率，这种有限单 hart 选择方式并不能实现整个区域或多个 hart 的内存属性。

该资格认证在单独合并的取指请求身份修正后通过：在复位状态下，BRAM 和 DDR 中的两个程序在延迟 38、40、44、80 和 160 时均通过，抖动为 31，重排序为 1。每个 BRAM 案例在复位状态下经过两次测试，且记录的初始化种子也通过了测试。另外四个 DDR 案例使用两个独立的作业种子，而源代码的重建也保留了原始的 160/0/0 配置。JSON 文件记录了所有 35 次完成的程序运行、启动参数、源代码哈希值以及测量到的配额。每面墙的预留空间超过完整模拟器构建值的 2.2 倍，再加上该程序和内存层中最慢的情况下的预留空间。

第一个问题揭示了在 DDR 重映射阶段存在一个取指断言问题，后续的修正解决了这个问题。测试选集 JSON 中的历史测量数据保留了其原始设置：种子案例的延迟为 160，抖动为 0，重排序为 0。在那些运行中，Bare 的 `DDR_MODEL_LATENCY_JITTER` 和 `DDR_MODEL_REORDER` 环境变量被忽略了。

使用默认阶段的兼容性服务，避免请求停顿。通过 `FROST_VERILATOR_EXTRA_ARGS` 固定所有三个 DDR 参数进行验证运行（将 38、40、44、80 和 160 分别替换为延迟值，并在 BRAM 和 DDR 中运行每个程序）。将录制的 Verilator 种子直接传递，以重现资格提升的绘制过程。

```bash
FROST_COCOTB_MEM_CONFIG=ddr FROST_VERILATOR_THREADS=1 FROST_DDR_STRESS=0 \
FROST_RANDOM_START_SEED= FROST_RANDOM_START=1 FROST_RANDOM_START_VERILATOR_SEED=658909111 \
FROST_VERILATOR_EXTRA_ARGS="-GDDR_MODEL_LATENCY=160 -GDDR_MODEL_LATENCY_JITTER=31 -GDDR_MODEL_REORDER=1" \
./scripts/frost.py --image frost:toolchain-linux cocotb rva23_vm_test
```

普通的 CI 会使用任务自己的 `FROST_DDR_MODEL_SEED` 来运行所有三个程序，而不使用资格引脚。快速检查会确保注册表为该任务的绘制操作保留所有三个设置。

## 架构

```mermaid
flowchart LR
    Blocks[块状测试平台] --> RTL[Verilator RTL 设计]
    Programs[编译型应用程序] --> RTL
    ISA[ISA 和酷刑案件] --> RTL
    RTL --> Checks[断言与有指向的校验]
    RTL --> UART[UART 输出]
    RTL --> Memory[低内存访问权限内容]
    UART --> Pass[应用程序通过/未通过]
    UART --> Signatures[签名比对]
    Memory --> Signatures
    Spike[承诺的峰值参考值] --> Signatures
    Engine[TestRIG 指令序列] --> RTL
    Engine --> Sail[Sail RISC-V 模型]
    RTL --> Compare[指令级比较]
    Sail --> Compare
```

固定的签名套件将架构结果与存储库中的 Spike 参考进行比较，因此只需要使用 Spike 来重新生成这些结果。在 DDR 层中对未对齐的加载和存储进行架构测试时，FROST 以硬件方式执行这些访问操作，与 Sail 模型的参考结果进行比较。

## 目录结构

| 路径 | 用途 |
|------|---------|
| `cocotb_tests/` | Block 验证框架、定向 CPU 测试、验证框架、TestRIG 的 RVFI-DII 服务器 |
| `models/` | 整数、浮点数以及内存模型 |
| `encoders/` | 指令编码器与操作表 |
| `utils/` | 内存访问辅助工具、数据类型、结构体打包、断言 |
| [`smp/model/`](smp/model/README.md) | 两个 hart 的一致性协议模型，以及针对该模型的包日志重放 |
| [`testrig/`](testrig/README.md) | TestRIG 支持：RVFI-DII 数据包、复位前导码、Sail 配置、A 扩展测试生成器以及保存的反例 |
| `config.py` | 常量（`XLEN=64`）和可配置的被测设备信号路径 |
| `verification_types.py` | 共享的 `NewType` 封装层 |

## 运行测试

```bash
./scripts/frost.py cocotb --list-tests                                      # 每个目标
./scripts/frost.py cocotb directed_traps                                    # 一个目标
./scripts/frost.py cocotb directed_atomics --testcase test_directed_lr_sc   # 单一测试函数
./scripts/frost.py cocotb hello_world                                       # 来自 BRAM 的应用程序
FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb hello_world           # 相同，来自缓存的 DDR 内存
```

在 `tests/test_run_cocotb.py` 中的 `TEST_REGISTRY` 定义了目标。始终使用包装器，它会清理 `tests/` 并运行固定的镜像。在 `tests/` 中运行没有参数的 `make` 会运行 `directed_traps` 套件。将带引号的正则表达式传递给 `--testcase`。包装器会追加 `$` 并设置 `COCOTB_TEST_FILTER`。使用固定过滤条件或种子值的目标会拒绝冲突的选择。至少必须执行一个匹配测试。[环境表](../tests/README.md#environment-and-output) 列出了应用程序的循环预算和运行次数。

`frost_reset_release` 检查默认 `frost` 时钟配置中的两个 `i_rst_n` 复位同步器。这两个同步器都包含三个阶段。主时钟路径包含一个输出寄存器，并在第四个上升沿释放。分频时钟路径则在第三个上升沿释放。在复位后，`i_rst_n` 之后的第一次时钟上升沿在时钟复位被断言时发生。该测试会检查 CPU 和内存子系统的两个输出端口以及复位端口处的释放边和复位电平，MMIO FIFOs、UART 发送器与接收器，以及 UART 时钟交叉 FIFOs 的双方。在启动复比特流水线稳定后（五个上升沿），L2 监控器开始工作，此时平台和 L2 阵列仍处于复位状态，监控器会检查一次完整的初始化过程。之后，BRAM 固件会通过 UART 报告一个缓存的加载结果。

## 定向 CPU 测试

有向套件将指令字取指到 `cpu_tb` 内核中，该内核具有取指器和数据内存模型，并通过等待提交事件以及通过 `DUTInterface` 读取架构寄存器堆来检查结果。它们遵循内核自身的时序，而不是固定的流水线偏移。 (`cpu_tb` 将连续的 32 位指令字打包成 64 位的取指窗口，并使用 `riscv_pkg::imem_make_sideband` 元数据，在 `o_fetch_need_word1` 较低时，以 32 字节的取指行结尾形式提供单字短窗口，在 `o_fetch_live_claim` 或发生重定向时，保留一个未被占用的窗口。) `directed_traps` 会检查 ECALL、EBREAK 以及每种非法编码情况下的错误 PC、原因、处理程序入口和 MRET 恢复情况。对于非法指令，它还检查 `mtval` 中的原始指令。`compressed` 随机流会检查以指令退休顺序排列的成对指令的结果，包括当两个指令写入同一个寄存器时的情况。riscv-torture 工具套件会将编译后的随机程序与 Spike 进行比对测试。

| CPU 验证框架目标 | 状态 |
|--------------------|--------|
| `directed_traps`, `mops` | 在持续集成中运行 |
| `directed_atomics`, `compressed` | 在扩展的 Cocotb 作业中按名称运行 |

以下命令将执行两个 WFI 回归分析：`mideleg` 写入操作，随后是 LR.D 和 MRET，中断优先级在 MTIP 退出后执行，最后进行性能分析检查。

```bash
./scripts/frost.py cocotb directed_traps --testcase test_second_wfi_after_wake_keeps_its_pc
./scripts/frost.py cocotb directed_traps --testcase test_wfi_wake_survives_branch_recovery
./scripts/frost.py cocotb directed_traps --testcase test_mideleg_clear_traps_before_lr
./scripts/frost.py cocotb directed_traps --testcase test_withdrawn_mtip_keeps_m_ahead_of_s
./scripts/frost.py cocotb perf_csr_half --testcase test_profiling_sets_misa_x
```

| 组件 | 角色 |
|-----------|------|
| `TestState` | 寄存器与程序计数器状态、计数器阴影、LR/SC 保留、预期存储队列 |
| `DUTInterface` | 通过 `DUTSignalPaths` 进行信号访问 |
| 内存监控器 | 检查每个存储体的地址、复制的传输拍以及精确的字节掩码，与预期的队列进行比对。该监控器会将读取操作和内存更新操作委托给驱动程序处理。 |

`encoders/op_tables.py` 对编码器与参考评估器相结合，用于整数 ALU 指令、加载以及字级 AMO 等操作。存储、分支、跳转以及 LR/SC 表中都包含编码器。有向 LR/SC 测试平台模型了存储和写回机制本身。其他套件则涵盖了监督程序指令。 `cocotb_tests/test_common.py` 中的 `TestConfig` 提供了复位、时钟和覆盖率选项。

## 有向时序与操作数覆盖率

以下测试是使用现有的测试套件运行的。例如，运行 `./scripts/frost.py cocotb perf_csr_half --testcase test_fp_csr_flag_edges --random-seed=1729` 可以选择一个测试套件。省略 `--testcase` 及其参数，以将其他测试包含在该套件中。使用 cocotb 的“Seeding Python random module”消息中的种子数据进行重放。每次测试都会记录其生成的种子值，并且要求被接受并验证的计数结果与所有计划中的情况一致，包括被屏蔽和终止的操作。

| 组合键 | 测试 | 观察结果 |
|-----------|------|--------------|
| `perf_csr_half` | `test_fp_csr_flag_edges` | 旧值、延迟的读取和写入操作，以及标志脉冲发生前后浮点类型的别名 |
| `perf_csr_half` | `test_counter_edge_carries` | HPM3 的冲刷、抑制、选择以及冲刷边沿，这些都在快照生成过程中以半阶的方式进行处理 |
| `compressed` | `test_csr_compressed_consumers` | Zicsr 写入意图，依赖压缩指令以及架构级读取回读机制 |
| `compressed` | `test_unchanged_and_restoring_pairs` | 退休时间和整数写入端口都用于保持不变的结果，恢复配对、提示以及移位端点 |
| `tomasulo_b2b_wakeup` | `test_wrap_recovery_wakeup` | 两个 CDB 通道、检查点恢复、标签处的同名寄存器重命名以及相关的发射 |
| `int_muldiv_shim`, `int_muldiv_shim_full_width` | `test_exceptional_completion_races` | 与乘法结果、停顿和取消操作相一致的异常且较长的分割 |
| `imsic_default`, `imsic`, `imsic_limits` | `test_winner_contention` | 在每份文件中，赢得比特数、待写入数据、时间匹配的 MSI 以及阈值相等性 |

该验证框架可以将在 `frm` 或 `mscratch` 中进行写入操作的同时，注入一个向量完成数据。对于 `fflags` 和 `fcsr`，相同的探测探测端会探测 CSR 输入端的标量旁路。CPU 负责将这些操作进行序列化处理。反测试验在计数之前，通过模拟器为只读性能分析计数器中的活动寄存器进行预加载。所有捕获数据以及半读操作都使用 CSR 接口进行。

<a id="application-bench"></a>

## 测试平台

大多数应用程序以及架构测试、riscv-tests 和 torture 运行程序都使用 `cocotb_tests/test_real_program.py`。它通常会以 `COCOTB_NUM_RUNS` 次启动程序，每次启动之间会进行复位操作。每次启动后，程序必须在其检查结束后在单个终端上打印一个 `<<PASS>>`。循环计数在该标记处结束。该监控器继续监控另外 10,000 个 CPU 周期，并仅接受以行结束符结尾的数据作为输出。如果在监控过程中任何时候出现 `<<FAIL>>` 错误，则启动失败。

`hello_world` 在首次交互时启动相同的流程，并可能持续进行打印操作。`uart_echo` 采用交互式交流方式。CoreMark 在与本地模拟器的对比标记处停止，并需要生成验证报告。`print_clock_speed` 的精确频率必须在 `FPGA_CPU_CLK_FREQ` 的成功标记之前确定。 `memerr_test` 和 `ecc_scrub_test` 需要 `<<EXPECT_FATAL>>`、预期的写回错误以及停止的 CPU。`fatal_stop_irq` 和 `fatal_stop_irq_with_engine` 测试在每种中断情况下启动一次。SYSRESET 和 OpenSBI 重启测试使用专用的测试平台。

测试平台会检查来自 `call_stress` 的格式化行以及来自 `opensbi_smoke` 的 DBCN 消息。`hello_world_period` 还会检查循环报告以及问候语之间的间距。`ns16550_test` 和 `ns16550_irq_console_test` 则负责解码完整的串行输出，并将其与预期的记录结果进行比较。

在默认共享时钟的情况下，运行循环、分频时钟发生器以及 UART 监控器都依赖于同一时钟的触发。当 `FROST_CPU_PERIOD_PS` 被设置时，运行循环会计数 `i_cpu_clk` 次触发，其余两个则遵循 SoC 时钟 `i_clk` 的触发。一些可选的诊断功能以及某些应用程序驱动程序会添加自己的协程。

Verilator 对模型的评估占据了大部分仿真时间。cocotb 自身的时钟会触发其边缘，而 Verilator 仅在评估结束后才会触发边缘，因此每个时钟边缘都会引发一次不会改变任何情况的评估。 `start_clocks` 会立即写入内核时钟和网卡时钟的边界值，这样就能让评估能够利用这些边界值。那些从不使用网卡的应用程序在没有任何链接时钟的板上运行时，不会使用网卡的 MAC 时钟，如果它们访问网卡的寄存器（`hold_nic_without_mac_clocks`），则会导致程序失败。该架构、riscv-tests 的指令集架构以及基准测试，以及 riscv-torture 运行程序默认选择此模式。`FROST_NIC_MAC_CLOCKS=1` 用于启动 MAC 时钟以进行对比测试。调试测试和 BRAM-reload 测试则以相同的方式启动内核时钟，同时关闭 MAC 时钟。这些测试在 `takes_last_edge` 模式下运行，因此模型会在仿真停止之前采用测试返回的结果或失败的结果。 `start_clocks` 的文档字符串描述了仿真与 cocotb 的时钟保持一致的条件：没有组合逻辑读取仿真时间或采样值，也没有定时器回调在边缘时刻读取时钟或改变输入。

TestRIG 测试平台也默认将 MAC 时钟和时钟正常输入状态置低。其设备访问使用验证框架中的 RAM，而 `frost_rvfi_platform` 将 NIC 的 AXI4-Lite 寄存器端口置低，因此测试平台不会向 `hold_nic_without_mac_clocks` 发送任何访问信号。在 NIC 窗口中的地址对 RAM 的加载和存储是有效的 TestRIG 刺激。相同的环境会启动该测试平台中的 MAC 时钟。

## 扩展框架

- 将编码器和对齐器对添加到 `encoders/op_tables.py` 中。
- 在测试中启动的协程中添加监视器。
- 在使用 `start_clocks` 的整个系统级测试平台中，将输入从时钟边沿回调改为定时器，然后在 `takes_last_edge` 模式下运行测试（参见 [测试平台](#application-bench)）。
- 在测试平台中的第一次等待之前，从 `cocotb_tests.clock_start` 调用 `start_clock_low(dut, period_ns)` 以保持 `i_rst` 为高电平，同时启动 `i_clk` 的低电平状态。驱动空闲输入，等待复位状态下所需的上升沿，然后释放复位状态。为不同的复位引脚或无需复位的单元的写入禁止操作，依次传递输入电平。快速时钟启动检查会跟踪测试平台中直接的 `Clock` 调用。当测试平台需要独立的时钟序列时，将直接调用记录在 `tests/cocotb_clock_allowlist.txt` 中。
- 通过覆盖 `DUTSignalPaths` 来处理层次结构差异，而不是在测试逻辑中硬编码路径。
- 当一台具有 `frost` 级别的测试平台读取或驱动内部 RTL 信号时，将其记录在 `hw/sim/frost_cocotb_visibility.vlt`（`public_flat_rd` 或 `public_flat_rw`）中，并检查 `pytest tests/test_frost_signal_visibility.py`。
- 将共享常量保存在 `config.py` 中，每次运行时的行为保存在 `TestConfig` 中。
- 复用来自 `cocotb_tests/cpu_structs.py` 的 CPU 端口布局，以及来自 `utils/packed_structs.py` 的序列化辅助功能，每个测试平台保持相同的刺激设置不变。
- 按照 [测试指南](../tests/README.md#adding-a-target) 中的描述，在 `TEST_REGISTRY` 中注册新的 bench。为每一个确切的 key 分配一个 [CI 负责人或明确的本地原因](../tests/README.md#cocotb-registry-ownership)。保留已经寄存的内存层、过滤器以及复位操作。将预期的故障通过 `tests/ci_required.py` 中的诊断工具进行处理。
