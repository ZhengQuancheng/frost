# FROST 性能模型——RTL 相关性分析与跟踪提取指南

本文档描述了从 FROST Verilator RTL 仿真中捕获周期精确的微架构和内存跟踪数据的方法，验证跟踪数据的准确性，并将硬件 RTL 测量结果与快速的架构性能模型进行关联。

---

## 1. 概述与目标

该性能模型使用 Verilator RTL 追踪来近似 `platform_top` 的循环计数，以便进行比较。探测工具读取仿真状态，而不驱动 RTL 信号。为聚合追踪、计数器和 manifest 分别设置独立的输出路径。该清单记录了执行时间、可用的二进制文件及工具标识，以及提供的 DDR 种子值。

---

## 2. 追踪约定与事件架构

JSONL 跟踪中的第一条记录是 `meta`。实际程序测试平台的分派来自 ROB 分配的有效数据包和 slot-2 数据包，指令退休来自两个有效的提交，还有关于有效且准备好的握手过程中的 AXI 请求和响应。该记录还统计了测试平台中的停顿周期。空闲周期可能不存在。每个 AXI 请求的 `bytes` 字段记录了 64 字节的总线宽度。本地数据和取指客户端可以传输更窄的值。

`calibration/trace_contract.py` 会检查 JSON 对象中是否存在已知的事件名称、必需的通用字段和特定于事件的字段、非递减的整数 CPU 周期标记，以及请求中所需的 `bytes` 值为 64。它需要一个 `meta` 头部，并允许添加额外的字段。 [事件表](../README.md#supported-trace-events) 还列出了被接受的缓存、MSHR 以及背压记录。`calibration/trace_schema.json` 则记录了相关字段。

CoreMark 校准还使用了 `frost-instructions-v1`，这是一种独立的压缩指令流。[约定](instruction_capture.md) 则包含动态 PC 值、二进制字节、架构操作数、解析后的地址以及记录的预测层。重放过程会消耗这些指令记录。

---

## 3. 如何从 Verilator RTL 仿真中提取轨迹

验证框架将 Trace extraction 集成到了 cocotb 测试验证框架中（`verif/cocotb_tests/calibration_trace.py`，由 `verif/cocotb_tests/test_real_program.py` 调用）。当目标环境变量被设置后，测试验证框架仅在定时区域内输出聚合记录。单独的指令观察器还会跟踪早期的寄存器写入操作，以解析该区域中的地址。如果仿真过程中缺少用于捕获读取数据的信号，那么仿真将会出现错误，错误提示中也会指出该信号的重要性。

### 示例：CoreMark 轨迹提取

跟随 [BRAM CoreMark 算法](../README.md#step-1-execute-simulation-with-trace-capture) 来捕获两个流。该窗口从 `start_time` 退休后开始新一轮周期，并包含 `stop_time` 的第一个指令退休的那一轮中的两个槽位。测试平台会在 `sw.S` 中找到这些 PC 值。`FROST_CALIBRATION_START_PC` 和 `FROST_CALIBRATION_STOP_PC` 可以覆盖这两个端点的信息。其他程序默认采用全运行模式。

从主机 checkout 中设置 `FROST_GIT_COMMIT`。如果没有设置该值，记录器会尝试使用 Git 来获取 HEAD，如果无法获取 HEAD，则记录 `unknown`。相对路径以仓库根目录为起点。每次捕获时，应使用新的输出目录。

### 示例：Tomasulo 微架构基准测试套件
```bash
FROST_CALIBRATION_TRACE_PATH=tests/calibration/tomasulo_perf/events.jsonl \
FROST_CALIBRATION_COUNTERS_PATH=tests/calibration/tomasulo_perf/counters.json \
FROST_CALIBRATION_MANIFEST_PATH=tests/calibration/tomasulo_perf/manifest.json \
FROST_CALIBRATION_TARGET_RUN=1 \
FROST_GIT_COMMIT=$(git rev-parse HEAD) \
./scripts/frost.py cocotb tomasulo_perf
```

### DDR 内存级并行性（MLP）压力测试
```bash
FROST_CALIBRATION_TRACE_PATH=tests/calibration/ddr_mlp_test/events.jsonl \
FROST_CALIBRATION_COUNTERS_PATH=tests/calibration/ddr_mlp_test/counters.json \
FROST_CALIBRATION_MANIFEST_PATH=tests/calibration/ddr_mlp_test/manifest.json \
FROST_CALIBRATION_TARGET_RUN=1 \
FROST_GIT_COMMIT=$(git rev-parse HEAD) \
./scripts/frost.py cocotb ddr_mlp_test
```

---

## 4. 验证跟踪的完整性及校准

对于 CI 当前基于二进制边界的 BRAM 比较，使用 `--baseline`、`--manifest`、`--counters` 和 `--instructions`。该比较器会验证 UART 报告和跟踪摘要，检查二进制哈希值、运行状态、内存层以及指令流与清单之间的窗口 PC，并比较不同流中的 RTL 提交和指令退休次数。计数器总计用于检查整体数据流，而 IPC 门采用 10%的容差范围。详见 [比较命令](../README.md#calibration-check-in-ci) 部分。

仅基于聚合结果的与 `--model-run` 的比较会检查事件约定，并记录周期和已退休操作的差异。将事件头部的提交标记为 `--rtl-commit`。对于通用比较，头部或捕获清单会提供 `benchmark` 标签。 CoreMark 要求一个包含 `coremark_uart` 值的清单文件，以及与之匹配的 `trace_sha256` 值。请使用来自 [BRAM CoreMark 捕获](../README.md#step-1-execute-simulation-with-trace-capture) 的壳变量和文件，结合合成模型工具进行构建。

```bash
./scripts/frost.py run python3 perf-modeling/tools/run_calibration.py \
    --trace "$capture_dir/events.jsonl" \
    --manifest "$capture_dir/manifest.json" \
    --out "$capture_dir/aggregate_comparison.json" \
    --rtl-commit "$rtl_commit" \
    --model-run perf-modeling/results/coremark/model_coremark_output.json
```

基线检查会打印出差异信息，如果检查失败，则会输出 1。使用 `--refresh` 时，通过检查后会更新基线数据以及指令和源代码的标识。

---

## 5. 目录结构与交付成果

原始的 CoreMark 清单记录了二进制哈希值、工具版本以及窗口边界。Tomasulo 和 DDR MLP 清单则记录了内存映像的哈希值及持续时间，其中两个边界周期都被设定为零。它们的 `calibration.json` 文件则总结了所有相关的跟踪信息，其中 `model: null` 部分则包含了详细信息。

新的捕获数据被写入指定的路径。聚合跟踪记录定时区域内的周期性事件，并在第一个 `meta` 记录中的 `benchmark` 字段中标识了工作负载。 `FROST_CALIBRATION_COUNTERS_PATH` 用于选择用于周期和 UOP 计数、IPC、分派以及指令退休槽位分布和 AXI 总数的文件。

`FROST_CALIBRATION_MANIFEST_PATH` 选择用于运行身份的文件、可用的二进制哈希值、内存层以及 DDR 设置、模拟时钟、计时窗口以及墙时间。当这些设置未设置时，提交来自 `FROST_GIT_COMMIT` 或 Git。测试平台从程序的 ELF 文件中获取编译器版本，从 cocotb 和模拟器中获取工具版本，同时从测试平台中获取时钟信息。测试平台将经过验证的 CoreMark UART 报告写入 `coremark_uart`，将事件跟踪的 SHA-256 摘要写入 `trace_sha256`。 `run_calibration.py` 将比较结果写入由 `--out` 指定的路径中。

## 6. 内存系统资源对比

`tools/sweep_memory.py` 将工作负载结果以及包含源哈希值和完整配置信息的直接控制器探测数据写入存储设备。该控制器探测采用顺序读取方式，每次读取 64 字节的数据，并在物理通道之间均衡分布。它测量在单个共享 AXI 读取端口下，为配置的服务速率所需的 ID 预算。它无法预测一个 CPU 程序能够产生多少未命中的情况。需要将其饱和点与工作负载的队列、缓存未命中槽位以及观察到的 AXI 占用情况进行比较。

在每一个 RTL 比较点，使用相同的二进制码、区域、缓存状态以及内存时序。比较模拟出的周期数和已退休的工作量。仅 IPC 比率本身就可以掩盖工作量的变化。合成内核微操作计数不必等于编译器指令计数，需以绝对和相对循环误差的形式报告这一差异。

DDR 内核生成器保留了 C 循环体内的地址和依赖结构。它们省略了性能分析和周围程序的活动，并假设数据是从热缓存中获取的，而数据是从冷缓存中获取的。DDR 测试平台中的地址遵循基准测试中的基于地址的数据模式。MLP 地址则假设了种子环的存在。将 `scale_shift` 和 `mlp_lines` 与程序进行匹配，并记录任何逐出准备操作。`passes` 控制模型内的重用情况，这与 cocotb 的复位和重新运行设置无关。

默认的仿真行为 DDR 端点代表了 RTL 仿真的终点。交错端点描述了具有明确条带大小、队列深度、延迟和服务间隔的物理通道。其读写操作共享每个物理通道的带宽和一个 AXI 返回端口。它没有缓存或刷新时间设置。通道实验会分别记录这些设置以及缓存资源的数量。

AXI 桥会保留内部缓存 ID，直到操作完成。其缓存池大小不受缓存未命中情况或线路宽度的影响，不会重新编号或截断 ID。进行宽度比较时，需要明确可以分配哪些额外的内部 ID。 L1D 的生产宽度是四位，L2 和 DDR 端口的生产宽度是五位。

在合成执行中，一个符合条件的加载可以使用空闲的寄存 CDB 通道来实现内存提前唤醒。标量重放则使用这种通道限制的路径来进行整数运算和乘法发射。即使两个寄存通道都被占用，内存发射前仍然可以有一个第三加载令牌。已授予的产品也可以在广播之前唤醒整数消费者。有关通道优先级以及 CI 使用的硬件参数，请参阅 [标量重放时序](frontend_calibration.md)。

该模型中的缓存替换采用 `frost_cache.sv` 树-PLRU 待替换行替换策略，并跳过已预留的路径。命中次数会更新替换状态。在启用了双模式插入的缓存中，当插入 LFSR 的低五位为零时，分配操作会更新替换状态。默认情况下，只有经过建模的 L1D 能够实现双模式插入。多路一致性 L1D 的 RTL 采用每路 1 位的 NRU 结构，并采用 1/128 的双模式插入方式。摘要中的缓存阶段时序可能会使采样阶段相对于 RTL 时间发生偏移，因此在评估容量或插入策略时，不仅要比较未命中的次数，还要比较周期数。

板卡测量数据构成了一个名为 `results/` 的数据集，其中包含 manif、测量数值、原始线路以及模型配置信息。当标记点设定了延迟时，将其标记为 `fit`，当用于评估时，则标记为 `prediction`。记录那些导致拟合延迟的未建模页表遍历、TLB 缺失或操作系统事件。校准过程中，为所有内核（除了 `l2_chase`）的 L1D 和 L2 预加载无关的缓存行。内核负责设置脏缓存的比例和预热份额。测量在达到该份额的退休后开始。

## 7. 指令重放输入

缓存的捕获是一个事件日志，而不是一个可执行的指令跟踪。分派包括推测性工作。AXI 流量包括指令获取和写回以及数据请求。缓存命中不一定会产生 AXI 流量。因此，聚合事件无法重建指令类型、缓存之前的地址或寄存器依赖关系。程序重放需要从单独的指令捕获或工作负载生成器中获取这些字段。

重放加载器拒绝聚合事件。指令记录需要取指地址和类型，加载和存储也需要数据地址。ID 是从零开始的连续数字，依赖关系则指向更早的指令。 Replay 并不根据分派次数来推断寄存依赖关系或内存地址。使用 `model: null` 进行的存储校准仅能验证观察到的事件，并不会为模型提供任何关于 IPC 的信息。

### L1D 命中路径阶段校准

README 第 12 节和 `results/l1d_hit_path/calibration.json` 记录了当前的命中路径比较情况。分别统计 MEM_RS 次启动、L1D 到达、第 4 阶段插槽完成、读取响应以及 CDB 结果：四周期插槽完成只是依赖加载器九周期间隔的一部分。比较相同地址和依赖关系下从加载到缓存再到流水线处理过程中的时间跨度，对于仅使用缓存的链，需要考虑热 L1D 扇区和有意的 L0 别名。随机加载还会对 L0 和流水线调度进行测试，因此应独立报告它们的剩余时间，而不考虑缓存阶段的适配情况。较早的 VCU118 数据集早于命中路径，并且明确选择了较早的模型配置。
