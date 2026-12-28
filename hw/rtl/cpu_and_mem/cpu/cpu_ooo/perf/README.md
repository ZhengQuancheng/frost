# 性能计数器

FROST 可以通过使用硬件分析计数器来构建，软件可以通过自定义的机器模式 CSRs 来读取这些计数器的值。这些计数器可以统计分派和停顿的原因、前端和分派实现 2 宽操作的频率、ROB 头部为何会等待、后端背压和占用情况，以及缓存流量等数据。一个 CSR 写入操作会将每个计数器冻结在同一周期内，因此任何区域的测量都可以表示为两个快照之间的差值。`perf_counter_aggregator.sv` 负责保存顶层缓存计数器和读取多路复用器的数据，而 [`tomasulo_perf_counters.sv`](../../tomasulo/tomasulo_wrapper/perf/tomasulo_perf_counters.sv) 则负责保存后端计数器的数据。此页面是有关构建选项、CSR 协议、计数器编号以及 C API 的参考文档。

架构级别的 HPM 计数器 3 至 10 可以独立于 `PERF_COUNTERS` 使用。他们统计了已退休的分支、预测错误、L1 ITLB 的失败情况，DMMU 的访问请求（数据未命中，既未命中 16 条条目的 L1 DTLB，也未命中 256 条条目的 S1 4 KiB 缓存），L1D 权限未命中，存储-队列容量会导致停顿、循环以及已退休的指令，Sscofpmf 为每项操作增加了溢出保护和权限过滤功能。缓存 16、17 和 18 分别统计了页表遍历操作占用的周期（计数器 8）、SFENCE.VMA 和 SINVAL.VMA 的 TLB 无效次数（计数器 7），以及 CSR 请求的转换状态刷新次数（计数器 4），这两个未命中计数器都包括了二级 TLB 处理的请求，而计数器 6 则排除了由 S1 缓存处理的 DTLB 未命中情况。选择器 19、20 和 21 统计 L1 级回填次数（计数器 3）、L2 级未命中次数（计数器 6）以及 L2 级预取未命中次数（计数器 5）。其中，L2 级未命中是指归属节点从内存中读取的缓存行。回填事件会将 `cache_perf_pkg::cache_instance_perf_events_t` 字段中的 `fill` 和 `fill_prefetch` 字段再次记录在 `cpu_ooo` 中。每个缓存实例有 18 个打包位，其中 `fill` 位于第 17 位，`fill_prefetch` 位于第 16 位。三个实例以及 27 位的 L2 指令包共同构成了一个 81 位的层次结构。当设置取指-停顿标志时，CPU 总线的位数为 82 位。权限过滤在 CSR 逻辑采样这些脉冲时使用该模式。在 `VECTOR=1` 模式下，[向量事件](../../../../../../docs/vector-pmu.md) 和 `0x020..0x02f` 在每一个 HPM 计数器中都是可独立使用的，与性能分析无关。在 `PERF_COUNTERS=1` 模式下，每一个 HPM 计数器还可以接受 `0x100 + index` 作为 [`PerfHpmEventSelectable`](#profiling-events-on-the-hpm-counters) 中事件的输入。Linux 的 `perf` 通过 OpenSBI PMU 映射来访问这些资源，[Linux 计数器指南](../../../../../../linux/README.md#counters-and-mcounteren) 则描述了这些资源的事件选择器、启用方式以及用户别名。以下自定义快照协议适用于可选的性能分析计数器。

## 构建选项

`PERF_COUNTERS=1` 包含计数器和 `mperf*` CSR 状态。这个自定义扩展会设置固定 `misa` 寄存器中的第 23 位（`X`）。在 FPGA 上，`build.py --perf-counters` 包含它们。在任何时钟下，这些设置默认都是关闭的。该设置是在综合阶段固定的，因此重新构建时仍能保持检查点的设置。需要计数器的仿真目标，例如 `coremark_profile` 和 `tomasulo_perf`，是由 `-GPERF_COUNTERS=1` 构建的。

在没有计数器的情况下，`misa.X` 位处于清空状态，所有 `mperf*` 位的寄存器值都显示为 0。`mperfsel` 和 `mperfctl` 不会执行写入操作。即使写入只读的 CSR，仍然会触发陷阱。C 库此时看不到任何计数器，所有的差值均为 0，因此会输出 `Profiling counters: absent`。

快照捕获和计数器读取可能会改变预测器的状态，因此，仅在同一设置下构建的运行之间以及具有相同快照放置位置的情况下比较分数。

## CSR 接口

| CSR | 地址 | 访问 | 用途 |
|-----|---------|--------|---------|
| `mperfsel` | `0x7C0` | RW | 需要读取的全局计数器索引（0–140） |
| `mperfctl` | `0x7C1` | W | 位 0 = 获取快照，位 1 = 读取之前的缓存快照（读取时视为 0） |
| `mperfdata` | `0xFC0` | R | 选定计数器，低 32 位 |
| `mperfdatah` | `0xFC1` | R | 选定计数器，高位 32 位 |
| `mperfcount` | `0xFC2` | R | 计数器数量（141，没有 `PERF_COUNTERS` 时为 0） |

每个计数器都是 64 位宽，具有自由运行功能，只有复位操作才能将其清除。大多数事件计数器和周期计数器会添加 0 或 1。L1D 访问、命中以及未命中的情况下，最多可以添加 3 个值。求和计数器则会增加诸如占用率之类的计数。每次递增操作都会先通过其所在块的寄存器，然后再计入最终的总计值。

读取操作返回的是快照数据，而非实时值，因此请先获取快照数据：

1. 请编写代码，使变量 `mperfctl` 的位 0 被设置为真值。`csr_file` 会将写入操作转换为一个单周期捕获脉冲。顶层缓存和后端都以相同的方式记录它，因此每个计数器都在同一周期内被捕获，即脉冲发生后的一个周期内。
2. 对于每个计数器，将其索引写入 `mperfsel`，并读取 `mperfdata` 和 `mperfdatah`。这两部分都来自同一个冻结的快照，因此不需要进行高/低重读循环。

缓存块还会保留当前快照之前的快照：每次捕获都会将缓存块的当前快照移动到前一个存储单元。每次 `mperfctl` 写操作都会使存储单元的选择位从第 1 位开始设置，而读取操作则不会改变该位的值。虽然缓存已设置，但索引 106–140 读取的是前一个缓存，索引 0–105 则不受影响。仅第 1 位并不能进行快照操作。因此，软件可以同时对一个时间段的开始和结束进行快照，并在之后读取这两组缓存计数器的值。

该读取路径包含三个寄存器：选择器、读取数据，它们各自通过聚合器中的一个寄存器进行传输，而 `csr_file` 则再次记录读取的数据。因此，计数器在 `mperfsel` 发生变化后的三个周期内会到达 `mperfdata`。软件无法观察到这一点，因为 CSR 指令在提交时一次只执行一个，因此 `csrw mperfsel` / `csrr mperfdata` 对无法超越它。

在 `cpu_ooo` 中，聚合器在其输出寄存器 `PreselectCsrHalf` 之前选择 32 位的一半数据，而 `csr_file` 则将那一半数据返回给 `mperfdata` 和 `mperfdatah`（`UsePerfCsrHalf`）。这种选择必须使用提交总线寄存器在同一边缘上记录的原始提交地址，任何其他版本的地址都会返回错误的一半数据。

计数器仅解码 `mperfsel` 的低 8 位：索引 141–255 被读取为 0，而更大的值则会被自动处理。

## 约定编号

全球索引空间由三个并排放置的块组成：

| 块 | 全球指数 | 定义在 | 局部索引 |
|-------|----------------|------------|-------------|
| 顶层 | 0–41, `[0, PerfTopCounterCount)` | `perf_counter_aggregator.sv` | 与全局相同 |
| 后端（包装层） | 42–105, `[PerfWrapperBase, PerfCacheBase)` | `tomasulo_perf_counters.sv` | 全球 - 42 |
| 缓存 | 106–140, `[PerfCacheBase, PerfCounterCount)` | `perf_counter_aggregator.sv` | 全局 − 106 |

`PerfWrapperBase = PerfTopCounterCount` = 42，`PerfCacheBase = PerfTopCounterCount + PerfWrapperCounterCount` = 106。计数器索引和块基数是一种软件接口：添加新计数器时无需重新编号现有的计数器。

没有共享的枚举定义编号。这些文件各自拥有自己的编号，必须一起进行更改：

1. `hw/rtl/cpu_and_mem/cpu/cpu_ooo/perf/perf_counter_aggregator.sv`（`PerfTopCounterCount`、`PerfWrapperCounterCount`、`PerfCacheCounterCount`、基础参数，以及 `Perf*` 局部参数)
2. `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/perf/tomasulo_perf_counters.sv`（`WrapperPerfCounterCount` 以及封装本地参数 `Perf*`）
3. `sw/lib/include/tomasulo_profile.h`（`TOMASULO_PROFILE_COUNTER_COUNT`、`TOMASULO_PROFILE_LEGACY_COUNTER_COUNT`、`TOMASULO_PROFILE_CACHE_COUNTER_COUNT` 以及 `tomasulo_profile_counter_idx` 枚举）
4. `verif/cocotb_tests/cpu_ooo/perf/test_perf_counter_aggregator.py`（块计数和基数、`PERF_COUNTER_COUNT` 以及 `PERF_*` 常量）
5. `sw/lib/src/tomasulo_profile_cache.c`（遵循缓存块顺序的 `CACHE_DELTA` 索引）
6. `fpga/debug/cache_counters.py` (`CACHE_COUNTERS`, 由全局索引指定的缓存块名称, 以及 `LOAD_WAIT_INDICES`, 加载窗口的索引)
7. `fpga/debug/cache_counters.tcl`（第一个缓存索引以及加载窗口的索引）
8. `perf-modeling/tools/capture_results.py`（捕获所需的计数器计数），而 CSR/debug cocotb 检查会确保选择最终索引

## 参考文件

“类型”列的值为 `cycle`（在条件成立时，每周期加 1）、`event`（每次出现时加 1）或 `sum`（每周期加一个值）。“名称”列是 `tomasulo_profile.h` 中的 C 枚举名称，去掉了 `TOMASULO_PERF_` 前缀。 RTL localparams 使用的名称采用 CamelCase 格式（`PerfDispatchFire`、`PerfCacheL1iAccess`），部分名称的拼写有所不同，因此需要通过索引来匹配它们。

### 顶级 0–22：分派、停顿、序列化

来源：`dispatch.sv` (`o_status`)、`ooo_pipeline_control.sv`、`frontend_validity_tracker.sv`，以及 ROB 提交和空信号。

| Idx | 名称 | 类型 | 增加时 |
|-----|------|------|-----------------|
| 0 | `DISPATCH_FIRE` | 事件 | 分派到槽 1（`rob_alloc_req.alloc_valid`）：每条指令通过槽 1 分派一条 |
| 1 | `DISPATCH_STALL` | 周期 | 在分派输入时，一个有效的指令包无法触发（`dispatch_status.stall`) |
| 2 | `FRONTEND_BUBBLE` | 周期 | 分派输入处没有任何指令，也没有其他问题：没有复位、冲刷、冲刷后的延迟、分派停顿，也没有 CSR 或控制流序列化 |
| 3 | `FLUSH_RECOVERY` | 周期 | 冲刷流水线处于活动状态（`flush_pipeline`: 陷入、xRET、FENCE 类或误预测恢复) |
| 4 | `POST_FLUSH_HOLDOFF` | 周期 | 流水线冲刷后的取指等待窗口（`post_flush_holdoff_q != 0`） |
| 5 | `CSR_SERIALIZE` | 周期 | 在提交 CSR 指令之前，前端会保持该状态，从指令分派后的下一个周期开始，直到该指令被提交，并且任何寄存器中的结果都会被写回。 |
| 6 | `CONTROL_FLOW_SERIALIZE` | 周期 | 已经寄存的 `front_end_cf_serialize_stall` 为高值：前端出现了意外的间接跳转，而条件分支或 JALR 尚未解决 |
| 7 | `DISPATCH_STALL_ROB_FULL` | 周期 | 存在有效的 Slot-1 指令，而 ROB 已满。 |
| 8 | `DISPATCH_STALL_INT_RS_FULL` | 周期 | 一条有效的 slot-1 指令针对 INT RS 寄存器，而该寄存器已处于满状态。 |
| 9 | `DISPATCH_STALL_MUL_RS_FULL` | 周期 | 相同，MUL RS |
| 10 | `DISPATCH_STALL_MEM_RS_FULL` | 周期 | 也是一样，MEM RS |
| 11 | `DISPATCH_STALL_FP_RS_FULL` | 周期 | 相同，FP RS |
| 12 | （预留） | n/a | 阅读次数 0 |
| 13 | （预留） | n/a | 阅读次数 0 |
| 14 | `DISPATCH_STALL_LQ_FULL` | 周期 | 有效的 Slot-1 指令需要一个 LQ 条目，而 LQ 已经满了。 |
| 15 | `DISPATCH_STALL_SQ_FULL` | 周期 | 有效的 Slot-1 指令需要一个 SQ 条目，而 SQ 已经满了。 |
| 16 | `DISPATCH_STALL_CHECKPOINT_FULL` | 周期 | 有效的槽 1 指令需要一个分支检查点，而目前没有空闲的分支检查点。 |
| 17 | `NO_RETIRE_NOT_EMPTY` | 周期 | 当 ROB 不为空且没有进行冲刷操作时，则不进行任何操作。 |
| 18 | `ROB_EMPTY` | 周期 | ROB 为空，没有正在进行的冲刷操作 |
| 19 | `PREDICTION_DISABLED` | 周期 | 快速 BTB 转向行为可以通过串行化分配或在执行中的 CSR 来抑制，前提是 `i_disable_branch_prediction` 的值较低。 |
| 20 | `PRED_FENCE_BRANCH` | 周期 | 在 PD 或 ID 中，优先级最高的不可预测的分支-1 控制流指令是一种条件性分支 |
| 21 | `PRED_FENCE_JAL` | 周期 | 相同，一个 JAL |
| 22 | `PRED_FENCE_INDIRECT` | 周期 | 相同，间接跳转（JALR） |

指令包 7–11 和 14–16 各自需要一条有效的 slot-1 指令，该指令需要所涉及的资源。多个指令包可以在同一周期内执行，因此它们会重叠而不是分割指令包 1。在一个周期内，只有 slot 2 会阻塞指令包 1 中的计数，而 7–16 中的计数则不会受到任何阻塞，指令包 1 的计数会落在 35–39 之间。

Counters 20–22 仅检查插槽 1，并且采用一热方式：每个周期最多计算一条指令，优先选择 ID 而不是 PD，在一个阶段内，优先选择间接指令而不是 JAL，还有优先选择分支指令。保留的压缩数据包和取指错误会导致陷入，因此这些错误不会计入这三条指令的计算中。这些计数器只是观察，没有任何因素能够影响它们的预测。

### 顶层 23–41：宽度为 2 的漏斗形结构

来源：`if_stage.sv` `o_width_events`，其中 slot-2 的销毁导致数据被记录在 `if_stage.sv` 的队列中（23–31），`dispatch.sv` `o_status.slot2_*`（32–39），以及记录在 `reservation_station.sv`（MEM_RS 实例，40）和 `tomasulo_wrapper.sv`（41）中的观察者。

IF 事件（23–31）在 IF 边界处被寄存，因此它们会在指令包或所描述的重定向指令出现后一个周期才到达。总数不会受到影响，只有与其他计数器的周期同步。

| Idx | 名称 | 类型 | 增加时 |
|-----|------|------|-----------------|
| 23 | `IF_DELIVER1` | 事件 | IF 向 PD 传递了一条真正的槽 1 指令（每次接受传递时仅允许一条）。 |
| 24 | `IF_DELIVER2` | 事件 | 这次数据传递还携带了一条真正的槽 2 指令（23 条指令中的一个子集）。 |
| 25 | `IF_S2KILL_S1_NATIVE_CTRL` | 事件 | 1 宽分支切换：第 1 个时隙为原生 32 位控制流（分支、JAL、JALR） |
| 26 | `IF_S2KILL_S1_NATIVE_SERIALIZE` | 事件 | 1 宽切换：第 1 个时隙用于原生序列化指令（系统指令除外，如 Zimop、MISC-MEM 或 AMO），该时隙不会引导任何配对操作。 |
| 27 | `IF_S2KILL_S1_CTRL` | 事件 | 1 宽切换：第 1 时隙为压缩控制流 |
| 28 | `IF_S2KILL_S2_CLASS` | 事件 | 1 宽向量切换：槽 2 中的候选对象属于槽 2 之外的类别（除 Zimop、MISC-MEM、AMO、FP 计算或向量之外的原生 SYSTEM） |
| 29 | `IF_S2KILL_WINDOW_LIMIT` | 事件 | 1 宽切换：在 `fetch_parcel_queue` 区域可使用的数据包数量（包括空/部分旁路）少于第 2 时隙所需的数量 |
| 30 | `IF_S2KILL_TRANSIENT` | 事件 | 1 宽切换：在槽 1 或槽 2 发生取指错误时，将槽 2 排除在外 |
| 31 | `IF_SLOT2_PRED_TAKEN` | 事件 | 在 IF 中，接受了分支 2 快速 BTB 取指预测。F0 在启动窗口立即进行调度，无需分支 2 取指缓冲，PD 仍可能否决条件分支的预测（没有计数器记录 PD 因分支类型或类型而发生的重定向）。 |
| 32 | `DISPATCH_FIRE_2` | 事件 | 分派到槽 2（`rob_alloc_req_2.alloc_valid`）：每条指令通过槽 2 分派一条 |
| 33 | `DISPATCH_SLOT2_PRESENT` | 周期 | 真正的槽 2 指令位于分派输入处 |
| 34 | `DISPATCH_SLOT2_FP_SERIALIZED` | 周期 | A slot-2 指令的目标是 FP RS（一个浮点计算操作），这些指令永远不会在 slot 2 中分派。 |
| 35 | `DISPATCH_SLOT2_BLOCK_S1_BRANCH` | 周期 | 仅指令包 2 包含该指令包，因为控制流配对规则拒绝它 |
| 36 | `DISPATCH_SLOT2_BLOCK_ROB_FULL2` | 周期 | 只有指令包所在的槽位 2：没有适合两人的 ROB 房间 |
| 37 | `DISPATCH_SLOT2_BLOCK_RS_FULL2` | 周期 | 只有指令包位于插槽 2 中：插槽 2 的 RS 房间检查失败 |
| 38 | `DISPATCH_SLOT2_BLOCK_LSQ_FULL2` | 周期 | 只有指令包能够容纳在插槽 2 中：插槽 2 的 LQ 或 SQ 空间检查失败 |
| 39 | `DISPATCH_SLOT2_BLOCK_CKPT` | 周期 | 只有第 2 个分支的指令包是空闲的：第 2 个分支没有可用的检查点。 |
| 40 | `MEM_RS_TWO_READY_ONE_ISSUED` | 周期 | 在有两个或更多条目所有操作数都准备好时发射了 MEM_RS，因此其单个发射端口就是极限（在 RS 中寄存，晚了一个周期） |
| 41 | `CDB_OVERSUBSCRIBED` | 周期 | 请求了三个或更多 FU 完成操作，而通道只有两条，因此至少有一个通道必须等待（在包装器中寄存，延迟了一个周期） |

IF 2 宽度的速率是 24/23。计数器 25–30 是互斥的，它们负责分配 1 宽度的任务，因此它们的总和等于 `23 − 24`。

分派 2 个宽度的速率是 32 / 0，分派出的指令数量为 0 + 32。

第 35 至 39 条计数器仅统计那些插槽 1 可以触发但插槽 2 不能触发的周期（`slot2_only_block`），因此整个指令包会等待。当多个房间检查同时失败时，它们的原因可能会重叠。

### 包装器 42–51：ROB 头部等待

计数器从 `reorder_buffer.sv` 中读取 `o_perf_events`。计数器 42 会计算具有有效未处理 ROB 头且未完全冲刷的循环数量。计数器 43–49 按照分支、AMO 或 LR、存储，然后是 RS 类型的优先级顺序来识别各类循环。在那些课程外等待的人，比如 `RS_NONE`、`vcpop.m`，只会贡献出 42。

| Idx | 本地 | 名称 | 类型 | 增加时 |
|-----|-------|------|------|-----------------|
| 42 | 0 | `HEAD_WAIT_TOTAL` | 周期 | ROB 头有效，但尚未完成（正在等待结果） |
| 43 | 1 | `HEAD_WAIT_INT` | 周期 | …而跳转操作是一种 INT-RS 操作（并非分支、存储或 AMO 操作） |
| 44 | 2 | `HEAD_WAIT_BRANCH` | 周期 | …而头部则是一个分支或跳转 |
| 45 | 3 | `HEAD_WAIT_MUL` | 周期 | …并且处理器使用 MUL_RS，包括乘法、除法以及 `vset*` |
| 46 | 4 | `HEAD_WAIT_MEM_LOAD` | 周期 | …而头部是一个加载项（INT 或 FP）：一种不属于存储或 AMO 的 MEM-RS 操作 |
| 47 | 5 | `HEAD_WAIT_MEM_STORE` | 周期 | ……而存储则是一个存储系统（包括 FP 存储和 SC） |
| 48 | 6 | `HEAD_WAIT_MEM_AMO` | 周期 | …而头部是一个 AMO 或 LR |
| 49 | 7 | `HEAD_WAIT_FP` | 周期 | …并且头部使用 FP_RS，包括 `VARITH_F` |
| 50 | 8 | （预留） | n/a | 阅读次数 0 |
| 51 | 9 | （预留） | n/a | 阅读次数 0 |

### Wrapper 52–56：提交在序列化有限状态机中受阻

来源：`reorder_buffer.sv`。所有那些头部已经完成但序列化有限状态机仍处于提交状态的计数周期，由类别来标识。

| Idx | 本地 | 名称 | 类型 | 增加时 |
|-----|-------|------|------|-----------------|
| 52 | 10 | `COMMIT_BLOCKED_CSR` | 周期 | 头部是一个 CSR 操作，或者 FSM 处于 CSR 执行或地址转换过程中。 |
| 53 | 11 | `COMMIT_BLOCKED_FENCE` | 周期 | 头部是 FENCE 或 FENCE.I，或者 FSM 正在消耗 SQ |
| 54 | 12 | `COMMIT_BLOCKED_WFI` | 周期 | 头部处于 WFI 状态，或者 FSM 处于 WFI 等待状态 |
| 55 | 13 | `COMMIT_BLOCKED_MRET` | 周期 | 头部是一个 xRET（MRET、SRET 或 DRET），或者 FSM 运行在 MRET 模式下。 |
| 56 | 14 | `COMMIT_BLOCKED_TRAP` | 周期 | 头部存在异常，或者有限状态机处于陷入等待状态 |

### 包装器 57–62：FU 背压

来源：RS 的 `fu_ready` 和 `empty` 状态，以及 MEM 的 `fu_cdb_adapter`。

| Idx | 本地 | 名称 | 类型 | 增加时 |
|-----|-------|------|------|-----------------|
| 57 | 15 | `INT_BACKPRESSURE` | 周期 | INT RS 不为空，且其端口 0 的 FU 尚未准备好（ALU2 可能仍在发射） |
| 58 | 16 | `MUL_BACKPRESSURE` | 周期 | 相同，MUL RS。等待繁忙除法器的除法操作不计入时间：站点会自行延迟该操作，而不会降低其 FU 准备状态。 |
| 59 | 17 | `MEM_RESULT_BACKPRESSURE` | 周期 | 当 MEM FU 获得有效结果时，而 MEM CDB 适配器仍持有之前的结果，等待 CDB 的授予。当前内核中始终为 0：MEM 适配器总是获得授予，永远不会持有结果。 |
| 60 | 18 | `FP_BACKPRESSURE` | 周期 | 与 57 相同，FP RS（不空计数）计算包装器的 FP 分派缓冲区 |
| 61 | 19 | （预留） | n/a | 阅读次数 0 |
| 62 | 20 | （预留） | n/a | 阅读次数 0 |

### Wrapper 63–66：内存/队列活动

来源：`store_queue.sv`, `load_queue.sv`。

| Idx | 本地 | 名称 | 类型 | 增加时 |
|-----|-------|------|------|-----------------|
| 63 | 21 | `MEM_DISAMBIGUATION_WAIT` | 周期 | 有效的第二阶段 SQ 检查会捕获一个关于加载阶段的加载结果，该结果报告了一个较早的存储地址 |
| 64 | 22 | `SQ_COMMITTED_PENDING` | 周期 | 存储的清理工作正在进行中，包括写入缓冲区、L1D 记录、SC 以及正在进行的缓存 SQ 启动操作。 |
| 65 | 23 | `SQ_MEM_WRITE_FIRE` | 事件 | SQ 发起一次写入操作，其中包括被吸收的写入数据。计数器 75 会记录写入缓冲区向内存端口的传输过程。 |
| 66 | 24 | `LQ_MEM_READ_FIRE` | 事件 | LQ 在内存端口上进行了加载读取操作 |

### 封装层 67–75：占用率和写入缓冲区消耗

计数器 67–74 每周期累加每个结构的条目计数。将该差值除以经过的周期数，得到平均占用率。计数器 75 用于计数资源消耗。

| Idx | 本地 | 名称 | 类型 | 添加每个周期 |
|-----|-------|------|------|-----------------|
| 67 | 25 | `ROB_OCCUPANCY_SUM` | 总和 | ROB 条目数量 |
| 68 | 26 | `LQ_OCCUPANCY_SUM` | 总和 | LQ 条目数量 |
| 69 | 27 | `SQ_OCCUPANCY_SUM` | 总和 | SQ 条目数量 |
| 70 | 28 | `INT_RS_OCCUPANCY_SUM` | 总和 | INT RS 条目数量 |
| 71 | 29 | `MUL_RS_OCCUPANCY_SUM` | 总和 | MUL RS 条目数量 |
| 72 | 30 | `MEM_RS_OCCUPANCY_SUM` | 总和 | MEM RS 条目数量 |
| 73 | 31 | `FP_RS_OCCUPANCY_SUM` | 总和 | FP RS 条目计数，加上包装器的一个条目 FP 分派缓冲区 |
| 74 | 32 | `WBUF_OCCUPANCY_SUM` | 总和 | 提交后的写入缓冲区（`store_wbuf`）条目数量，没有缓冲区的为 0 |
| 75 | 33 | `WBUF_DRAIN_WRITE` | 事件 | 写入缓冲区会将一个普通字节数据，或者一个已缓存的 `cbo.zero` 块数据，写入到数据内存端口中。在没有缓冲区的条件下，读取了 0 次数据。 |

### Wrapper 76–83: L0 缓存、宽化提交、头部加载分割

| Idx | 本地 | 名称 | 类型 | 增加时 |
|-----|-------|------|------|-----------------|
| 76 | 34 | `LQ_L0_HIT` | 事件 | 通过 L0 缓存完成的加载 |
| 77 | 35 | `LQ_L0_FILL` | 事件 | 对于填充操作，会向 L0 提供存储响应。同时进行的存储更新会占用写入端口，从而可能干扰填充操作。 |
| 78 | 36 | `HEAD_AND_NEXT_DONE` | 周期 | 在头部后面的条目仍然有效且已执行的情况下，指令退休被触发，2 宽指令退休的上限 |
| 79 | 37 | `HEAD_WAIT_LOAD_OUTSTANDING` | 周期 | 当 LQ 有任何内存响应时（`HEAD_WAIT_MEM_LOAD`），但不一定是头部加载时的响应 |
| 80 | 38 | `HEAD_WAIT_LOAD_NO_OUTSTANDING` | 周期 | `HEAD_WAIT_MEM_LOAD`：在运行过程中没有内存响应（位于 84–88 分位区间） |
| 81 | 39 | `HEAD_PLUS_ONE_DONE` | 周期 | 停顿之后的条目是有效的且已完成，无论是否提交了（没有完全的冲刷活动）。81 - 78 表示在停顿的条目之后等待完成的任务。 |
| 82 | 40 | `COMMIT_2_OPPORTUNITY` | 事件 | 这两个条目在最终的第 2 个权限授予之前，都通过了双发射准备状态和风险检查。 |
| 83 | 41 | `COMMIT_2_FIRE_ACTUAL` | 事件 | 两个条目都退休了。需要 82 的门电路，双发射提交功能启用，调试单步功能解除，且 ALU 适配器持有的头+1 结果为零。 |

L0 的命中率大约为 76 / (76 + 66)，计数器 66 还统计了设备、LR 以及 AMO 的读取操作，而这些操作根本不会使用 L0。79 + 80 = 46。

### Wrapper 84–93：头部加载分解

`load_queue.sv` 加载诊断。每一行还需要 `HEAD_WAIT_MEM_LOAD`，并且在加载过程中没有内存响应。计数器 84–88 是 80 的子桶，而 90、92 和 93 则划分到 86 中。

| Idx | 本地 | 名称 | 类型 | 增加时 |
|-----|-------|------|------|-----------------|
| 84 | 42 | `HEAD_LOAD_ADDR_PENDING` | 周期 | 头部加载处于 LQ 状态，但其地址尚未计算（正在等待 rs1 或 MEM_RS 的值） |
| 85 | 43 | `HEAD_LOAD_SQ_DISAMBIG` | 周期 | 该阶段的加载操作已经准备好地址，且没有数据或请求正在处理中，其当前的 SQ 结果显示了一个未知的较早的存储地址，如计数器 63 所示。 |
| 86 | 44 | `HEAD_LOAD_BUS_BLOCKED` | 周期 | 已准备好发射，但被总线、仲裁或流水线阻塞了（被分为 90、92 和 93 部分） |
| 87 | 45 | `HEAD_LOAD_CDB_WAIT` | 周期 | 数据已存储在 LQ 中，正在等待进入 CDB 阶段。 |
| 88 | 46 | `HEAD_LOAD_POST_LQ` | 周期 | LQ 条目已经释放，结果正在 CDB 流水线上，即将被传输到 ROB。 |
| 89 | 47 | （预留） | n/a | 阅读次数 0 |
| 90 | 48 | `HEAD_LOAD_BB_BUS_BUSY` | 周期 | 总线阻塞：内存总线正在使用 |
| 91 | 49 | （预留） | n/a | 阅读次数 0 |
| 92 | 50 | `HEAD_LOAD_BB_SQ_WAIT` | 周期 | 总线空闲，头部加载已暂存于 `sq_check` 中，等待其第二阶段的结果，或者等待捕获操作暂停后获得新的结果。 |
| 93 | 51 | `HEAD_LOAD_BB_STAGING` | 周期 | 总线阻塞：其他所有情况（在 `sq_check` 捕获之前，存在待处理的响应丢失等，按 102、103 和 105 进行分割） |

### 包装器 94–97：头部-INT 分解

来源：INT RS 头部查询端口。这些分区是根据头部操作的地点来划分的，共有 43 个分区。

| Idx | 本地 | 名称 | 类型 | 增加时 |
|-----|-------|------|------|-----------------|
| 94 | 52 | `HEAD_INT_OPERAND_WAIT` | 周期 | 头部操作位于 INT RS 中，操作数尚未准备好 |
| 95 | 53 | `HEAD_INT_RS_READY_NOT_ISSUED` | 周期 | 它处于 RS 状态，操作数已经准备好，等待在本周期被选中或被选中（该条目使 RS 处于发射边缘状态） |
| 96 | 54 | `HEAD_INT_STAGE2` | 周期 | 它已经离开了 RS 存储，并位于 RS 的第二阶段发射寄存器之中 |
| 97 | 55 | `HEAD_INT_POST_RS` | 周期 | 它已经完全离开了 RS，现在处于 FU 或 CDB 路径上。 |

### Wrapper 98–105： widen-commit 阻塞分类法 + 暂存通用分割

来源：`reorder_buffer.sv` (98–101) 和 `load_queue.sv` (102, 103 和 105)。计数器 98–101 仅统计那些提交触发且 head+1 有效且已完成的操作周期，它们划分了受到危险块影响的间隔：98 + 99 + 100 + 101 = 78 − 82。计数器 102、103 和 105 划分了 93。

| Idx | 本地 | 名称 | 类型 | 增加时 |
|-----|-------|------|------|-----------------|
| 98 | 56 | `COMMIT_2_BLOCKED_HEAD_SERIAL` | 周期 | 该分支未能通过 2 宽检查：序列化操作、异常或预测错误的分支 |
| 99 | 57 | `COMMIT_2_BLOCKED_NEXT_SERIAL` | 周期 | Head+1 是一个序列化操作（CSR、FENCE、FENCE.I、WFI、xRET、AMO、LR、SC），或者存在异常，因此不属于分支操作。 |
| 100 | 58 | `COMMIT_2_BLOCKED_NEXT_BRANCH_MISPRED` | 周期 | Head+1 是一个误判的分支，其中包含一个已经处理过的早期恢复操作 |
| 101 | 59 | `COMMIT_2_BLOCKED_NEXT_BRANCH_CORRECT` | 周期 | Head+1 是一个分支，没有误报称该分支仍被拒绝。正确预测的分支可以在第 2 个时隙退休，因此这个数值应该接近 0，持续非零的计数则表明第 2 个时隙的分支退休存在问题。 |
| 102 | 60 | `HEAD_LOAD_BBS_OTHER_IN_STAGING` | 周期 | `HEAD_LOAD_BB_STAGING`，而单独的 `sq_check` 暂存寄存器则保存另一个加载结果（一次暂存操作的成本） |
| 103 | 61 | `HEAD_LOAD_BBS_LAUNCH_GATED` | 周期 | `HEAD_LOAD_BB_STAGING`，且头部加载在第二阶段加载时分阶段进行：即其启动、命中 L0 或继续前进的循环，以及其启动仍处于等待状态的任何循环（响应延迟窗口、启动资格确认） |
| 104 | 62 | （预留） | n/a | 阅读次数 0 |
| 105 | 63 | `HEAD_LOAD_BBS_CAPTURE_GAP` | 周期 | 满足 `HEAD_LOAD_BB_STAGING` 且暂存级空闲。此时尚未捕获队首加载，原因是选择器或捕获槽位复用造成的空泡。 |

### 缓存层次结构 106–140：缓存流量、取指停顿、未命中占用率、并发性、二级缓存写入成本

L1I 事件来自 `frost_cache`，L1D 事件来自 `coherence_l1d`，L2 事件来自 `coherence_home`，而取指未命中事件则来自 `fetch_provider`。L1D 将其事件通过一个样本寄存器和一个输出寄存器进行处理。如果行回答该事件，则计为命中，如果行未回答该事件，则计为未命中。这些未命中请求会等待一个未被使用的主访问周期。每次合并的命中请求都会使用共享查找中的剩余计数来决定是否进行未命中处理。在出现未命中的情况下，延迟命中的请求会优先于其他延迟命中的请求，即使是较早的延迟命中请求也是如此。剩余计数在查找和发射之间会发生变化。 L2 事件指令包在到达 CPU 计数器之前，也会经过任何配置的链接阶段。CPU 复位会丢弃正在传输中的 L2 样本，包括写入统计信息和占用水平。

| Idx | 本地 | 名称 | 类型 | 增加时 |
|-----|-------|------|------|-----------------|
| 106 | 0 | `L1I_ACCESS` | 事件 | 在 L1I 上游端口（`i_up_req_valid && o_up_req_ready`）触发了一个请求，用于获取当前需要的缓存行，或者让取指提供程序预取下一个缓存行 |
| 107 | 1 | `L1I_HIT` | 事件 | 在标签阶段发生了 L1I 访问 |
| 108 | 2 | `L1I_MISS` | 事件 | 在标签阶段出现 L1I 访问未命中 |
| 109 | 3 | `L1I_WRITEBACK` | 事件 | 未命中的未命中会替换掉一个脏的 L1I 待替换行（计算时考虑的是未命中情况，而不是写回时的情况）。L1I 是只读的，所以通常这个值为 0。 |
| 110 | 4 | `L1D_ACCESS` | 事件 | CPU 的读取操作首先会进行权限查找，如果不存在更早的查找记录，则进行合并加载操作，如果找到了归属节点，则会得到相应的结果，或者，如果 SC 的本地或归属节点分类结果已经确定，则直接获取该结果。对于存储操作，则计算记录首次被读取时的查找次数，并在之后的每次写入操作中将 L1D 中的信息合并到该记录中。 |
| 111 | 5 | `L1D_HIT` | 事件 | S 或 M 权限用于读取，M 权限用于存储，AMO 或 SC，从行中返回的合并结果，命中路径的响应，或合并后的写入记录。在 M 权限下出现 SC 预留失败的情况，也算作一次命中。 |
| 112 | 6 | `L1D_MISS` | 事件 | 没有足够权限的访问，或者首次合并时涉及到未完成的读取操作。在归属节点获取过程中，AMO 或选定的 SC 会被统计。 |
| 113 | 7 | `L1D_WRITEBACK` | 事件 | 一个未命中的 L1D 待替换行，其 PutM 操作会被冻结，L1D 的脏扇区写回消息也会被冻结。写回操作的开始时间会被计算在内，而不是以未命中次数为基准。维护过程中的写回操作是不计数的。 |
| 114 | 8 | `L2_ACCESS` | 事件 | 归属节点的第一次查找，用于需求或预取请求，或者用于除维护之外的 PutM 操作 |
| 115 | 9 | `L2_HIT` | 事件 | 在标签阶段出现了 L2 访问问题 |
| 116 | 10 | `L2_MISS` | 事件 | 在标签阶段出现了 L2 访问失败的情况 |
| 117 | 11 | `L2_WRITEBACK` | 事件 | 内存接受来自 L2 写回插槽的写操作，包括来自 `cbo.clean` 和 `cbo.flush` 的脏块写操作。 |
| 118 | 12 | `L1I_FETCH_MISS_STALL` | 周期 | 至少有一个字需要使用缓存层，其响应处于等待状态，且存在未命中的 L1I（包括下一行预取未命中）。流水线停顿、仅使用 BRAM 进行获取、被 `fence.i` 丢弃的缓存行，以及缓存行已准备好但预取未命中的情况都不算作未命中。 |
| 119 | 13 | `L1D_MISS_CYCLES_SUM` | 总和 | 本次周期中未命中的 L1D 数量：等待未命中的读取槽位、获取的存储记录、在未命中后等待获取归属节点的存储，以及等待授予或结果的归属节点（`miss_outstanding`、`cache_perf_pkg::MissOutstandingBits` 范围，最多 12 个） |
| 120 | 14 | `L2_MISS_CYCLES_SUM` | 总和 | 被占用的非 CMO 归属节点在此周期中填充，包括预填充和已安装填充，等待它们的位置被清空 |
| 121 | 15 | `L1I_HIT_UNDER_MISS` | 事件 | 当至少有一个 L1I 未命中时，L1I 命中解决了该问题 |
| 122 | 16 | `L1D_HIT_UNDER_MISS` | 事件 | 在至少有一个 L1D 未命中的情况下，发生了 L1D 未命中被解决的加载操作。通过该查找返回的每个合并的加载结果分别计数。 |
| 123 | 17 | `L2_HIT_UNDER_MISS` | 事件 | 始终为 0：在未命中情况下，L2 一致性归属节点不会报告命中情况 |
| 124 | 18 | `L1D_SLOT_FULL_STALL` | 周期 | 在读取或存储标签未命中时，所选类的端点、写回或冲突检查会报告争用情况。存储可以计数，因为即使端点 0 正在使用，它也可以立即借用加载端点。如果有多个端点，普通的加载检查会针对端点 1 到 `MISSES-1` 进行。每次查找的计数，并排除提前存储的内容。 |
| 125 | 19 | `L2_SLOT_FULL_STALL` | 周期 | 需求查询无法继续进行，也无法分配或连接填充操作。存在被阻塞的需求命中次数。排除预取操作及维护重试操作。此事件可能与 `L2_CONFLICT_STALL` 事件同时发生。 |
| 126 | 20 | `L1D_CONFLICT_STALL` | 周期 | L1D 处于空闲状态，没有进行任何探测、授予或原子写操作，其待处理的存储也处于等待状态，因为存储的扇区仍处于写回状态。 |
| 127 | 21 | `L2_CONFLICT_STALL` | 周期 | 待替换行阻碍了请求的线路，或者阻止了原本符合条件的填充操作能够影响到其选定的待替换行。每次查找操作，包括预取或维护查找操作，最多只计一次。 |
| 128 | 22 | `L1D_MISS_OVERLAP_CYCLES` | 周期 | 出现两次或更多次 L1D 缺失的情况 |
| 129 | 23 | `L2_MISS_OVERLAP_CYCLES` | 周期 | 至少有两个非 CMO 的归属节点处于被占用状态 |
| 130 | 24 | `L2_WRITE_FILL` | 事件 | L2 归属节点分配了一个 DMA 写入填充操作 |
| 131 | 25 | `L2_WRITE_FILL_CYCLES_SUM` | 总和 | 本次循环中因 DMA 写入未命中而未能完成 L2 填充的次数（120 个中的一部分） |
| 132 | 26 | `L2_WRITE_READ_WAIT` | 事件 | 未由 L2 一致性归属节点实现，读取值为 0 |
| 133 | 27 | `L2_WRITE_READ_WAIT_CYCLES` | 周期 | 未由 L2 一致性归属节点实现，读取值为 0 |
| 134 | 28 | `L2_WB_SENT_CYCLES_SUM` | 总和 | 等待内存写入响应的插槽（`wb_sent_q`），平均响应周期除以 117 |
| 135 | 29 | `L2_WB_VALID_CYCLES_SUM` | 总和 | 有效的写回插槽，包括召回和分离 |
| 136 | 30 | `L2_WB_FROZEN_CYCLES_SUM` | 总和 | 待替换行的冻结的脏待替换行 |
| 137 | 31 | `L2_WB_ALLOC` | 事件 | 填充操作会预留一个写回的插槽 |
| 138 | 32 | `L2_PREFETCH_DECLINED_WB` | 事件 | 未命中预取操作，其中 `!decision_blocked` 找到了一个有效的待替换行，且空闲的插槽数量少于两个 |
| 139 | 33 | `L2_PREFETCH_PAUSE_CYCLES` | 周期 | 已经寄存的预取暂停被确认 |
| 140 | 34 | `L2_DMA_ACCEPTED` | 事件 | 在归属节点 D 端口接受源 2 一致性 DMA 读/写操作，hart 的源 0 线路客户端除外 |

访问会计是一种精确的分区方式：

```text
HIT + MISS = ACCESS
```

对于 L1I，`ACCESS` 统计上游端口上的请求数量，而 `HIT` 或 `MISS` 则会在之后统计其标签决策的数量，因此它们的脉冲不需要在特定的周期内对齐。一旦所有被接受的请求都得到处理，这些总数就会完全符合该恒等式。 L1D 和 L2 在同一周期内发出 `ACCESS`，其中 `HIT` 或 `MISS` 会出现。命中率为 `HIT / ACCESS`。

复位标签扫描、L1I 无效化操作以及一致性探测会跳过访问、未命中计数。L2 还会跳过维护查找，包括维护操作中的 PutMs。L1D 则省略了其写回操作中的维护写回计数。 L2 会统计从写回缓存行中接收到的有效写操作，包括为缓存维护而写的脏块。L1I 的访问、命中与未命中，以及 L2 产生的流量，包括下一缓存行的预取操作。`L1I_FETCH_MISS_STALL` 需要一个取指窗口来等待数据。

L1D 在首次访问存储记录时记录首次写入操作。之后每次写入该记录都会增加一次访问次数和一次缓冲区命中次数。使用提交后的写入缓冲区后，L1D 所记录的写入操作会被清除。一个包含来自多个标量存储的字节的缓存行，会为此次统计贡献一次写入操作。对于 64 字节的零行或满行存储对，`GetMZero` 分配会计算较低记录中的查找操作。`TwinOp` 在同一获取过程中安装上层缓存行，并且不会产生查找事件。后来通过 L1D 组合的方式进行计算。

由命中路径返回的读取操作包含一次访问和一次未命中。其影子查找不会产生任何事件。当主事件、存储合并和命中路径都发挥作用时，L1D 访问、未命中以及命中事件各自最多可累计为三次。

L1D `miss_outstanding` 统计了未解决的未命中情况：读取的存储位置在首次查找时未命中，其结果尚未准备好，存储记录尚未获取，存储头在未命中后仍在等待获取，以及选定的 SC 正在等待其授权或结果。即使在等待 L1D 请求端点时，读取操作也会发生计数错误。计数器 119 会累计这些错误次数，128 则统计出现至少两次此类错误的周期数。

L2 中的 `miss_outstanding` 计数器统计从分配到释放期间被占用的非 CMO 填充控件的数量，包括预取填充和正在等待位置释放的已安装填充控件。多个请求可以共享一个填充控件。计数器 120 用于汇总这些被占用的数量。计数器 129 则统计至少有两个此类填充控件的周期数。

将每个和除以其未命中次数，可以得到不同的度量指标：

```text
L1D_MISS_CYCLES_SUM / L1D_MISS   每次 L1D 未命中对应的未完成逻辑未命中周期数
L2_MISS_CYCLES_SUM  / L2_MISS    每次 L2 标签未命中占用归属节点回填槽的周期数
```

计数器 130–131 用于测量由 DMA 写入分配到的缓存行数量。当 DMA 写入在合并写入的字节之前，未读取来自 DDR 的 L2 缓存行时（参见 [L2 缓存行大小](../../../../lib/cache/README.md#the-l2-line-size)），计数器 130 会统计分配的数量，计数器 131 则统计这些缓存行的占用情况，包括那些等待清理的已安装缓存行：

```text
L2_WRITE_FILL / L2_MISS                       每次 L2 标签未命中对应的 DMA 写回填次数
L2_WRITE_FILL_CYCLES_SUM / L2_WRITE_FILL       每次 DMA 写回填占用回填槽的周期数
L2_WRITE_FILL_CYCLES_SUM / L2_MISS_CYCLES_SUM  DMA 写回填占归属节点回填槽总占用时间的比例
```

计数器 132–133 并未在归属节点上实现一致性操作，且读值为 0。L1D 的 PutMs 会更新驻留在 L2 中的缓存行，但不会分配填充操作。维护相关的 PutMs 也不计入访问次数统计中。FENCE.I 和 SFENCE.VMA 会在没有完整的 L1D 写回操作的情况下使 L1I 失效。

使用 `ENABLE_CACHED_TIER=0` 时，所有缓存计数器的值都读取为 0。

<a id="profiling-events-on-the-hpm-counters"></a>

## 在 HPM 计数器上分析事件

在 `PERF_COUNTERS=1` 的情况下，`mhpmevent3`-`mhpmevent10` 各自选择一个分析事件：由 `0x100 + Idx` 的事件字段（第 55 位至第 0 位）触发，而 `Idx` 则来自下方的计数器引用。这样，HPM 计数器就会开始计数该事件，因此 Linux 的 `perf` 以及任何其他 Zihpm 用户都可以对其进行计数。该计数器保持其 Sscofpmf 行为：`mcountinhibit`、MINH/SINH/UINH 过滤、溢出以及 LCOFI。固定的事件和选择器 3-10 以及 16-21 保持其原有含义，任何计数器都可以采用任何可选择的代码，因此最多可以同时计数八个分析事件。

`riscv_pkg::PerfHpmEventSelectable` 掩码使得 141 个分析指标中有 107 个被启用。不支持的代码会选择零值，并禁用 HPM 计数。

| Idx | 排除 |
|-----|-----|
| 12, 13, 50, 51, 61, 62, 89, 91, 104 | 预留（读取 0） |
| 67–74, 119, 120, 131 | 未命中次数与每周期未命中次数之和，该和表示每周期的未命中次数统计 |
| 75 | 写入缓冲区耗尽事件，仅通过 `mperf` 获取 |
| 110, 111, 122 | L1D 访问，命中与未命中，每个周期总计 3 次 |
| 123, 132, 133 | 请始终将 CPU 缓存层次结构视为 0 |
| 134–140 | L2 写回、预取和 DMA 事件，仅通过 `mperf` 访问 |

常用代码：

| 代码 | Idx | 事件 |
|------|-----|-------|
| `0x100` | 0 | `DISPATCH_FIRE`（槽 1 分发） |
| `0x101` | 1 | `DISPATCH_STALL` (性能 `stalled-cycles-backend`) |
| `0x102` | 2 | `FRONTEND_BUBBLE` (性能 `stalled-cycles-frontend`) |
| `0x111` | 17 | `NO_RETIRE_NOT_EMPTY` |
| `0x112` | 18 | `ROB_EMPTY` |
| `0x117`, `0x118` | 23, 24 | `IF_DELIVER1`, `IF_DELIVER2`（2 位宽率的） |
| `0x120` | 32 | `DISPATCH_FIRE_2`（槽位 2 派遣） |
| `0x12a` | 42 | `HEAD_WAIT_TOTAL`（ROB 头部等待） |
| `0x12e` | 46 | `HEAD_WAIT_MEM_LOAD` |
| `0x142` | 66 | `LQ_MEM_READ_FIRE` |
| `0x14c` | 76 | `LQ_L0_HIT` |
| `0x152` | 82 | `COMMIT_2_OPPORTUNITY` |
| `0x16a`, `0x16b`, `0x16c` | 106-108 | `L1I_ACCESS`, `L1I_HIT`, `L1I_MISS` (性能 `L1-icache-loads`) |
| `0x170` | 112 | `L1D_MISS` |
| `0x172`, `0x173`, `0x174` | 114-116 | `L2_ACCESS`, `L2_HIT`, `L2_MISS` (性能 `LLC-loads`) |
| `0x176` | 118 | `L1I_FETCH_MISS_STALL` |

每个 HPM 计数器在聚合器中有一个一位的事件多路复用器，该多路复用器通过其存储的 `Idx` 进行索引，它会选择性能分析计数器经寄存的增加操作中的第 0 位，并将结果记录下来。在聚合器路由脉冲时，以及 `csr_file` 在一个周期后采样时，必须选择相同的分析事件。改变事件会丢弃在写入边被路由的脉冲。由 `csr_file` 已经采样的增量仍然会在下一个边中增加。重新编写相同的事件仍然会保留原有的路径。在切换至其他分析模式后，`hpm_perf` 会屏蔽掉保存的脉冲信号，包括将其切换到具有相同低字节的选择器。

HPM 计数在性能分析计数器增加该增量后两个周期内进行更新。权限过滤在 `csr_file` 采样脉冲时使用该模式，因此权限变更前的事件可以在后续模式下被计数。源端采样、排队合并事件以及 L2 链接阶段都可能导致脉冲延迟。在没有 `PERF_COUNTERS` 的情况下，这些代码会读取 0 并忽略任何数据，也不会引发任何陷入现象。`hpm_perf_event_test` 会检查 HPM 的 delta 值与有无计数器时的快照 delta 值进行对比。

## 使用软件中的计数器

`sw/lib/include/tomasulo_profile.h` 用于封装 CSR 协议，`sw/lib/src/tomasulo_profile_cache.c` 用于保存缓存计数器读取和报告数据。

```c
#include "tomasulo_profile.h"

static tomasulo_profile_snapshot_t start, stop;
static uint64_t start_cache[TOMASULO_PROFILE_CACHE_COUNTER_COUNT];
static uint64_t stop_cache[TOMASULO_PROFILE_CACHE_COUNTER_COUNT];

tomasulo_profile_bind_cache_counters(&start, start_cache);
tomasulo_profile_bind_cache_counters(&stop, stop_cache);

tomasulo_profile_take_snapshot(&start);
/* ... region of interest ... */
tomasulo_profile_take_snapshot(&stop);
tomasulo_profile_read_cache_pair(&start, &stop);

tomasulo_profile_print_report("my region", &start, &stop);        /* full */
tomasulo_profile_print_brief_report("my region", &start, &stop);  /* 1 line */
```

在首次捕获之前，缓存对象必须被初始化为零，或者传递给 `tomasulo_profile_init_snapshot()`，或者与 `tomasulo_profile_bind_cache_counters()` 绑定。捕获操作会保留样本之间的绑定信息，因此未初始化的自动对象会携带一个垃圾值，该值后来会被用作缓存计数器数组的地址。

`tomasulo_profile_take_snapshot()` 将 1 写入 `mperfctl`，记录 `rdcycle64()` 和 `rdinstret64()`，然后从 `mperfsel`、`mperfdata` 和 `mperfdatah` 开始读取 0 到 105 的索引。这些时间戳在计数器数组的清零和读取循环之前。对于仅包含内核的循环，按照 `ddr_bench` 的做法，在起始快照之后和结束快照之前分别进行循环读取。其指令和性能计数器差异仍然贯穿了所有快照。

`tomasulo_profile_read_cache_pair()` 将当前缓存快照以及之前缓存的快照读取到两个容量为 35 个元素的数组中。它只读取计数器 `mperfcount` 所报告的数值，其余的计数器则被置为 0，对于不存在的计数器，报告会显示“n/a”。在结束快照之后进行调用，而在下一个快照之前进行调用，这样会同时更新两个缓存块。

`tomasulo_profile_delta(&start, &stop, idx)` 返回某个计数器的差值，该差值由 `TOMASULO_PERF_*` 枚举索引。

低于 M 模式的软件无法读取 `mperf*` CSRs，Linux 则通过 HPM 计数器来计数可选择的事件（参见 [在 HPM 计数器上分析事件](#profiling-events-on-the-hpm-counters)）。通过 JTAG，[`fpga/debug/cache_counters.py`](../../../../../../fpga/debug/cache_counters.py) 可以通过调试模块在某个命令或等待操作时捕获快照。缓存窗口读取当前和之前的缓存数据，并输出与 L2 写入成本相关的差异。`window --load-waits` 读取索引 79、80 和 120 的值，而 `time` 则读取每次捕获时的 CSR 值（参见 [FPGA 指南](../../../../../../fpga/README.md#profiling-counters)）。每次捕获都会更新相同的快照数据，因此每个窗口应使用一个快照读取器。 CoreMark-PRO 的构建采用了 `COREMARK_PRO_CACHE_COUNTERS=1` 快照，这些快照位于计时区域的两端，并且每个缓存计数的差值会打印在一行 `FROST_CACHE_COUNTERS` 上。

`tomasulo_profile_print_report()` 打印完整的详细信息：前端进度、2 宽度的漏斗结构、分派过程中的停顿、指令退休情况，后端背压、缓存活动与命中率、L1I 取指-未命中导致的停顿、每次未命中所需的周期数、L2 的写入成本，诊断结果以及平均入住率，所有数据均以十六进制数值和百分比的形式呈现。在树状结构中，`sw/apps/coremark` 在指定时间区域内进行 `core_portme.c` 次快照，并生成完整报告，而 `sw/apps/tomasulo_perf` 则针对每个微基准测试生成简要报告，并检查头部加载的分割情况（如上述 86 和 93 处所示）是否准确无误，同时确认预留的计数器（12、13、50、51、61、62、89、91 和 104）的值为 0。

<a id="verification"></a>

## 验证

`perf_counter_aggregator` 测试平台会检查事件计数、快照、前面的缓存块以及超出范围的选件;`perf_csr_half` 测试平台会针对纯全宽读取来检查 CSR 读取路径，并从原始请求和事件输入中预测提交资格、选择器延迟以及快照内容。它还会在软件在边界处写入一个事件或计数时，检查一对同时发生的 HPM 溢出情况。预写入的 OF 位控制了对边界计数的中断请求。选择器写入用于安装新的 OF 位，而计数写入则用于替换递增操作。 `perf_off_test` 和 `csr_file` 任务 `bmc_perf_off` 在没有计数器的情况下进行构建检查。组件缓存测试则包括命中与未命中统计、维护排除机制，以及 L2 层的写填充和写等待事件。该测试平台会检查探测过程中的查找操作、重试次数、L1D 维护情况，以及 DMA 写入操作的情况。

有关命令的详细信息，请参阅 [测试运行器](../../../../../../tests/README.md)，有关证明范围与假设的信息，请参阅 [形式验证指南](../../../../../../formal/README.md)。
