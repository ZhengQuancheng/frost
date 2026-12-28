# FROST 性能建模与架构探索

本目录提供 **FROST 平台的快速周期近似架构性能模型**（`platform_top` = `cpu_top` + `soc_top`）。

---

## 1. 目标与概览

1. **仿真速度**
   - 已归档的 Tomasulo 和 DDR MLP 测试在 Verilator 上的仿真速度分别约为每秒 1,587 和 1,732 个周期。
   - 当前的合成 CoreMark 测试在其宿主机上达到每秒 65,678 个仿真周期。指令重放另需包含依赖关系的逐条指令记录。
   - 这一速度使大范围的设计空间扫描和瓶颈敏感度分析成为可能。采用周期精确的 RTL 仿真进行此类分析，计算成本过高。

2. **与 RTL 周期数据的对照**
   - CoreMark 已完成与 RTL 的总体 IPC 对比。Tomasulo 微架构测试套件和 DDR MLP 压力测试已验证采集的事件，尚未与模型的 IPC 对比。
   - 已归档的 CoreMark 总体对比中，合成负载的 IPC 为 **1.0199**，RTL 的 IPC 为 **0.9786**（相差 +4.22%），两者完成的工作量不同。要比较相同工作量下的 IPC，请使用第 12 节中绑定同一二进制文件的 BRAM 对比结果。
   - VCU118 板上数据集（`results/vcu118_sync10i/`）使用 Linux 下 FPGA 实测的顺序访问、跨步访问、存储和指针追逐基准结果来对照模型的访存路径，详见第 13 节。
   - 模型涵盖加载队列的直接映射 L0 数据缓存、加载提前唤醒（`EARLY_LOAD_WAKEUP = 1`）及单通道 512 位 AXI 存储系统。绑定二进制文件的 BRAM 重放采用实际设计中的 512 项 L0 和实测耗时为三个周期的依赖加载命中路径。合成负载的参数扫描默认沿用早期的抽象模型。

3. **SoC 与内核的模块边界**
   - 模型对应 `platform_top.sv` 的层次结构。
     - `FrostPipeline` 对双发射乱序执行建模，由 `CpuTopMemoryHierarchy` 提供 L0、L1I、一致性 L1D 和 L2 服务。
     - `SocTopModel` 是 `SocTopPort` 的默认实现， 负责译码 BRAM、MMIO 和 DDR 地址，并提供可替换的 DDR 控制器。默认的 `SingleChannelDdrController` 遵循 `axi_behavioral_memory.sv` 的行为。
   - CPU 和 SoC 通过带 6 位 ID 的 512 位（64 字节）AXI4 接口（`SocTopPort`）连接。无需修改 CPU 内核模型，即可独立评估其他存储控制器、互连或多核互连结构。
   - RTL 中的 CPU 缓存采用一致性层次结构。L1D 使用 MSI 协议，支持缓冲存储操作和一致性探测，连接到共享 L2 的一致性归属节点。`L2_NUM_MSHR` 设置并发回填数量，在 X3 上为 8。`L2_PREFETCH` 控制向归属节点预取数据流和指令流。模型中的 L1D 模拟实际一致性 L1D 的控制器、独立加载命中路径、请求端点、流前瞻和存储记录。预取器模拟归属节点的数据预取代理，详见第 8 节。L2 采用与归属节点一致的可逆标签折叠组索引哈希，默认仍用通用行缓存模型描述未命中和等待者（`l2_coherent_home=false`）。L1I 则采用直接索引的行缓存，因此需要根据一致性路径校准 DDR 预测。

4. **可选的 RTL 观测项**
   - 模型可以独立于 RTL 运行。启用 `PERF_COUNTERS` 后，访存轨迹会多出七个观测项。默认展开配置保持原有行为。

---

## 2. 目录结构

```
perf-modeling/
├── frost_perf_model.py          # 统一架构模型（CLI 支持 run、memory-run、replay、explore、sweep、audit、selftest、report）
├── phys_addr_contract.py        # RTL 物理地址宽度、Svpbmt 别名和 DMA 地址窗口的约束模型
├── memory_workloads.py          # DDR 基准内核的地址与依赖关系生成器
├── board_workloads.py           # 板上内存基准数据集对应的循环体
├── capture_workloads.py         # 配对数据流、依赖式指针追逐和行与存储体访问模式
├── memory_service.py            # 可选的 DDR4 开行与刷新服务（Ddr4Service）和一致性 DMA 重放（CoherentDma）
├── README.md                    # 本文档
├── configs/
│   ├── vcu118_l2_4mib.json      # 将 VCU118 的 L2 容量设为 4 MiB
│   ├── l1d_full_line_experiment.json   # 可选的整行 GetMZero/GrantMZero 协议
│   ├── ddr4_service_experiment.json    # 可选的 DDR4 服务控制器配置
│   └── vcu118_sync10i_measured_ddr.json # 根据实测数据生成的可选 DDR 配置（rd=115, wr=81）
├── docs/
│   ├── rtl_correlation_guide.md # RTL 对照与轨迹采集指南
│   └── memory_residuals.md     # 内存残差、探针证据、U08/U04/U07 分析和预算检查
├── calibration/
│   ├── trace_schema.json        # 汇总轨迹事件的字段参考
│   ├── trace_contract.py        # 按轨迹规范执行检查的 Python 验证器
│   └── ci_baseline.json         # CI 校准检查使用的 CoreMark 数据与容差
├── tools/
│   ├── run_calibration.py       # 校准工具，验证轨迹、比对指标并生成 calibration.json
│   ├── refresh_baseline.py      # 重新采集 CoreMark 数据并更新 ci_baseline.json 中的数值
│   ├── board_calibration.py     # 运行板上数据集的基准测试并记录模型残差
│   ├── capture_home_lookup.py   # 从指定的 RTL 版本采集共享查找服务数据
│   ├── memory_service_calibration.py # 根据符合要求的采集结果推导端点约束
│   ├── memory_service_replay.py # 重放采集内核，可选用 Ddr4Service / CoherentDma
│   ├── memory_service_report.py # 汇总原生采集、配对、RTL 和预算检查结果
│   ├── measured_ddr_evaluation.py # 对照各项预算和 RTL 评估 configs/vcu118_sync10i_measured_ddr.json
│   ├── u08_gap_audit.py         # 核查 U08 周期差距及跨目标归因的局限
│   ├── copy_instruction_attribution.py # 利用采集的复制操作测量对指令表示形式的敏感度
│   ├── residual_study.py        # 在不拟合的情况下比较有来源依据的约束与诊断对照组
│   ├── lookahead_validation.py  # 比较历次复制、读、写和指针追逐的全部十个窗口
│   ├── summarize_l1d_lookahead.py # 检查流提示的观测结果
│   ├── summarize_recall.py      # 检查召回所有权、本地轮次和归属节点的准入条件
│   ├── summarize_schedule.py    # 检查归属节点和 L1D 的调度跨度，以及先转发后更新的规则
│   ├── schedule_bound.py        # 计算考虑 ROB 限制的依赖式指针追逐循环的周期下界
│   ├── sweep_read_credits.py    # 扫描读取信用额度、通道速率和向量组大小
│   └── sweep_memory.py          # 按显式配置扫描缓存资源和物理通道服务参数
├── rtl/
│   └── frost_perf_probe.sv      # 仅用于仿真的 Verilog 事件监视器，将 RTL 握手映射到 JSONL
├── tests/
│   └── test_trace_contract.py   # 验证轨迹和 ID 往返转换的自动化单元测试
├── traces/                      # 精选基准执行轨迹，截取起始片段以加快回归测试
│   ├── coremark_head5k.jsonl
│   ├── tomasulo_perf_head5k.jsonl
│   └── ddr_mlp_head5k.jsonl
└── results/                     # 校准证据包、报告与参数扫描结果
    ├── multi_benchmark_correlation_report.md # 三项基准的相关性和实际运行时间分析
    ├── FROST_perf_model_report.md            # 架构配置研究与参数扫描报告
    ├── coremark_optimization_report.md       # 模型估算的周期节省量和瓶颈
    ├── coremark_exploration.json             # 优化报告所依据的 CoreMark 设计变体探索结果
    ├── frost_perf_selftest.json              # 模型自检产物（14/14 项检查通过）
    ├── frost_perf_rtl_alignment.json         # 静态 RTL 一致性审计产物
    ├── frost_perf_sweep.json                 # 基线配置的参数扫描结果
    ├── read_credits/                         # 读取窗口带宽和饱和点估算
    ├── coremark/                             # 完整的 CoreMark RTL 校准证据包
    │   ├── manifest.json                     # Git 提交、工具链、二进制文件校验和与计时数据
    │   ├── coremark_timed.jsonl              # 20 MB 的周期精确 JSONL 执行轨迹
    │   ├── pipeline_counters.json            # 硬件实测的停顿、分派、提交和 AXI 计数器
    │   ├── calibration.json                  # 模型与 RTL 的相关性对比记录
    │   ├── model_coremark_output.json        # 当前的合成 CoreMark 测试数据
    │   └── findings.md                       # 瓶颈深入分析与复现指南
    ├── coremark_bram_calibration/            # BRAM 指令重放校准
    │   └── preservation.json                 # 重放前后的精确计数器值与源代码标识
    ├── l1d_lookahead/                        # 首次提示审计、工作负载和参考窗口
    ├── l1d_lookahead_r2/                     # 召回与准入探针以及完整的残差比较
    ├── l1d_lookahead_r3/                     # 归属节点和 L1D 的调度跨度（schedule_L160_copy.json）
    ├── memory_service_r5/                    # 整行操作与 DMA 探针，以及候选服务模型检查
    ├── memory_service_r6/                    # 指令重放中的复制操作归因和 R6 差距审计
    ├── measured_ddr_profile/                 # 基于实测数据的可选 DDR 配置评估
    ├── x3_copy_pair/                        # 符合要求的内存服务、DMA 与采集审计观测数据
    ├── tomasulo_perf/                        # Tomasulo 微架构基准测试套件结果
    │   ├── manifest.json
    │   ├── tomasulo_perf_timed.jsonl         # 21 MB 的周期精确 JSONL 执行轨迹
    │   ├── pipeline_counters.json
    │   └── calibration.json
    ├── ddr_mlp_test/                         # DDR 内存级并行度压力测试结果
    │   ├── manifest.json
    │   ├── ddr_mlp_timed.jsonl               # 3.7 MB 的周期精确 JSONL 执行轨迹
    │   ├── pipeline_counters.json
    │   └── calibration.json
    └── vcu118_sync10i/                       # Linux 下的 VCU118 FPGA 板上内存基准测试
        ├── manifest.json                     # 开发板、构建、时钟、程序和原始结果文件
        ├── measurements.json                 # 实测数值及其对应的原始结果行
        ├── model_config.json                 # 平台的模型配置（--config-file 格式）
        ├── main_reference.json               # 上游修改前的结果、配置和源代码标识
        ├── home_lookup.json                  # 历史 RTL 查找间隔和显式参数
        ├── residual_study.json               # 覆盖每项测量的十组实验及其计数器
        └── calibration.json                  # tools/board_calibration.py 生成的模型数据与残差
```

---

## 3. 相关性证据与性能遥测

### 多基准验证总结

以下存档的 RTL 结果和模型比较是在 hit-path 扩展之前进行的。这些结果涵盖了 Verilator 下的三个基准测试。CoreMark 部分提供了模型 IPC 的比较结果，另外两个部分则用于验证事件记录：

| 基准测试 | 工作负载特性 | 计时 RTL 周期 | 已退休的 Uops | 硬件 RTL IPC | 校准后的模型 IPC | 相关性差异 | 状态 |
|---|---|---:|---:|---:|---:|---:|:---:|
| **CoreMark** | 通用计算/整数流水线 | 239,452 | 234,317 | **0.9786** | **1.0199** | **+4.22%**（不等的工作） | PASS（经过 CRC 校验） |
| **tomasulo_perf** | 14 种有导向的微架构基准测试 | 487,313 | 175,025 | **0.3592** | 不可用 | 未进行比较 | PASS（14/14 个子基准测试） |
| **ddr_mlp_test** | 内存级并行性 & AXI 队列 | 94,010 | 30,427 | **0.3237** | 不可用 | 未进行比较 | 通过 |

### 记录的主机吞吐量

以下的主机运行时间数据来源于存档的 RTL 计数器以及当前的合成测试环境。存档的 RTL CoreMark 清单中并未包含运行时间信息。实际运行时间取决于主机以及所模拟的工作内容。

| 基准测试 / 模型 | 模拟周期 | 运行时间 | 模拟周期/次 | 已退休的运营人员/职位 |
|---|---:|---:|---:|---:|
| **tomasulo_perf（Verilator RTL）** | 487,313 | 306.881 s | 1,587 | 570 |
| **ddr_mlp_test（Verilator RTL）** | 94,010 | 54.252 s | 1,732 | 561 |
| **合成 CoreMark 测试工具** | 7,054 | 0.107402 s | 65,678 | 86,851 |

---

## 4. 如何从 Verilator RTL 仿真中提取轨迹

测试平台将 Trace 提取功能集成到了 FROST 测试基础设施中（`verif/cocotb_tests/calibration_trace.py`，从实际程序的测试平台 `verif/cocotb_tests/test_real_program.py` 调用）。聚合事件输出仅限于指定的时间范围内。观察者可以读取信号，而无需驱动 RTL 代码。

`FROST_INSTRUCTION_TRACE_PATH` 还包含与加载的二进制文件相关的单独压缩指令流。其观察者会跟踪窗口之前发生的寄存器写入操作，以解析数据地址。[指令证据约定](docs/instruction_capture.md) 则描述了字段、预测层级、完整性检查以及 CI 捕获策略。

<a id="step-1-execute-simulation-with-trace-capture"></a>

### 步骤 1：运行仿真并采集轨迹

使用仓库中的镜像来进行 BRAM CoreMark 的捕获。在同一 shell 中，从仓库的根目录执行这两个步骤。

```bash
mkdir -p tests/calibration
capture_dir=$(mktemp -d tests/calibration/coremark.XXXXXX)
rtl_commit=$(git rev-parse HEAD)
FROST_COCOTB_MEM_CONFIG=bram \
FROST_CALIBRATION_TEST=coremark \
FROST_CALIBRATION_TRACE_PATH="$capture_dir/events.jsonl" \
FROST_CALIBRATION_COUNTERS_PATH="$capture_dir/counters.json" \
FROST_CALIBRATION_MANIFEST_PATH="$capture_dir/manifest.json" \
FROST_INSTRUCTION_TRACE_PATH="$capture_dir/instructions.jsonl.gz" \
FROST_GIT_COMMIT="$rtl_commit" \
./scripts/frost.py cocotb coremark
```

CoreMark 的窗口在 `start_time` 退休后开始一个周期，并包括 `stop_time` 的第一个指令退休所经历的整个周期。捕获结果显示程序中的 `sw.S` 两个 PC 值。`FROST_CALIBRATION_START_PC` 和 `FROST_CALIBRATION_STOP_PC` 会覆盖它们。其他程序则默认采用整个运行周期的数据。如果没有 `FROST_GIT_COMMIT`，记录器会尝试使用 Git 进行写入，如果 HEAD 无法解析，则写入 `unknown`。相对捕获路径从仓库根目录开始。

### 步骤 2：验证轨迹并比对运行结果

使用捕获生成的文件进行 CI 比较。清单中保留了经过验证的 UART 报告以及事件跟踪的 SHA-256 摘要。

```bash
./scripts/frost.py run python3 perf-modeling/tools/run_calibration.py \
    --trace "$capture_dir/events.jsonl" \
    --counters "$capture_dir/counters.json" \
    --manifest "$capture_dir/manifest.json" \
    --instructions "$capture_dir/instructions.jsonl.gz" \
    --baseline perf-modeling/calibration/ci_baseline.json \
    --rtl-commit "$rtl_commit" --out "$capture_dir/calibration.json"
```

如果检查不同的捕获记录，请使用事件头中记录的指令退休。对于仅聚合的比较，`--model-run` 记录了周期和指令退休的增量。对于通用比较，需要在事件头或捕获的清单中添加 `benchmark` 标签。 CoreMark 要求一个具有验证过的 UART 输出以及匹配跟踪摘要的清单文件。事件验证功能可以接受未标记且未经过模型运行、基线或清单文件验证的跟踪数据。基线数据和计数器输入使得在 [CI 中的校准检查](#calibration-check-in-ci) 下描述的检查能够顺利进行。

---

## 5. 轨迹格式与接口约定

记录使用换行符分隔的 JSON 格式数据（`JSONL`）。在分派、指令退休以及测试平台记录到的接受 AXI 传输之前，会有一个 `meta` 头信息。如果没有这些事件，则相应的周期可以省略。

```json
{"cycle": 0, "event": "meta", "source": "frost_perf_probe", "rtl_commit": "411dee2224700a3d9d325a4f2df8bcbe83a9bed5", "clock_domain": "cpu", "memory_configuration": "axi_behavioral_memory"}
{"cycle": 29456, "event": "dispatch", "uops": 2, "source": "rob"}
{"cycle": 29456, "event": "retire", "uops": 2, "source": "rob"}
{"cycle": 29457, "event": "axi_request", "axi_id": 1, "address": 2147483712, "is_write": false, "bytes": 64, "source": "axi"}
{"cycle": 29487, "event": "axi_response", "axi_id": 1, "ok": true, "source": "axi"}
```

<a id="supported-trace-events"></a>

### 支持的轨迹事件

每条记录都需要 `cycle`、`event` 和 `source`。验证器还接受缓存、MSHR 和背压记录。测试平台将停顿作为计数器总数进行报告。

| 事件 | 附加字段 | 含义 |
|---|---|---|
| `meta` | `rtl_commit`, `clock_domain`, `memory_configuration` | 追踪头 |
| `dispatch` | `uops` | ROB 分配，为真实的第 2 个数据包预留了第二个 UOP |
| `retire` | `uops` | 有效提交槽的数量 |
| `cache_request` | `cache`, `address`, `is_write`, `request_id` | 缓存访问 |
| `cache_response` | `cache`, `request_id`, `ok` | 缓存完成 |
| `mshr_allocate` | `cache`, `slot`, `line_address` | 缓存未命中时的 MSHR 缓存条目分配 |
| `mshr_release` | `cache`, `slot`, `line_address` | MSHR 条目发布 |
| `axi_request` | `axi_id`, `address`, `is_write`, `bytes` | 已接受的 AR 或 AW。`bytes` 为 64 字节的总线宽度 |
| `axi_response` | `axi_id`, `ok` | 接受的建议或方案 |
| `backpressure` | `resource`, `reason` | 资源停顿 |

实际的 AXI 传输大小取决于客户端。

---

## 6. 工作流程与设计空间探索

### 1. 快速仿真工作负载
模拟内置的分析工作负载（`coremark`、`redis_kv`、`http_api`、`faas_cold`、`linux_service`、`memory_stress`）：
```bash
python3 perf-modeling/frost_perf_model.py run \
    --workload coremark \
    --out perf-modeling/results/coremark/model_coremark_output.json
```

### 2. 轨迹重放
回放指令记录包含架构地址以及相对于基线或实验配置的后向依赖关系：
```bash
python3 perf-modeling/frost_perf_model.py replay \
    --trace /tmp/instructions.jsonl \
    --config core_expanded_window \
    --out /tmp/replay_output.json
```

### 3. 快速设计空间探索
通过工作负载或重放跟踪，比较 20 多种参数变体下的建模周期和停顿情况。

```bash
python3 perf-modeling/frost_perf_model.py explore \
    --workload coremark \
    --out perf-modeling/results/coremark_exploration.json \
    --report perf-modeling/results/coremark_optimization_report.md
```

### 4. 配置参数扫描
对多个工作负载进行全面的参数敏感性扫描：
```bash
python3 perf-modeling/frost_perf_model.py sweep \
    --out perf-modeling/results/frost_perf_sweep.json

python3 perf-modeling/frost_perf_model.py report \
    --sweep perf-modeling/results/frost_perf_sweep.json \
    --out perf-modeling/results/FROST_perf_model_report.md
```

---

## 7. 维护者与审核者指南

### 审核此贡献
维护人员在评估此贡献时，可以通过四种标准检查来验证模型的正确性：

1. **运行单元测试**:
   ```bash
   python3 -m unittest discover perf-modeling/tests
   ```
   *预期结果：所有测试通过（`OK`）.*

2. **运行模型架构自测试**:
   ```bash
   python3 perf-modeling/frost_perf_model.py selftest --out /tmp/selftest.json
   ```
   *预期输出：所有 14 个微架构断言均通过（ID 往返、待替换行、脏写回、DDR 插槽扩展、SoC 地址路由以及确定性）。*

3. **运行静态 RTL 对齐审计**:
   ```bash
   python3 perf-modeling/frost_perf_model.py audit --out /tmp/audit.json
   ```
   审计过程会生成一组固定的 RTL 引用和模型假设。需要将这些当前参数值与源数据进行比较。例如，历史数据中的 RTL 引用包含四个 L2 填充槽位，以及 30 周期的行为级 DDR 配置。该扫描工具使用八个槽位和 80 个周期，当前 RTL 默认设置为八个 L2 填充槽位。该模型的八个 SQ 条目也与 RTL 的 16 个条目有所不同。

4. **验证可合成 RTL 隔离性**:
   ```bash
   git diff hw/rtl/
   ```
   *预期结果：完全为空。没有可合成的 RTL 文件被修改。*

CI 的 Fast Python Tests 作业通过 `tests/test_perf_model.py` 运行单元测试和自我测试，同时验证 `traces/` 中的样本事件跟踪数据，将不符合要求的样本视为指令重放并予以拒绝。此外，还会将模型输出与自我测试、审计结果、CoreMark 运行结果、CoreMark 探索结果以及存储在 `results/` 中的扫描结果进行比对，同时考虑 wall-clock 字段的数据。在本地运行它：

```bash
./scripts/frost.py run pytest tests/test_perf_model.py -v
```

对模型进行更改以移动这些结果时，必须重新编写它们，使用第 6 节中的命令以及这两个命令：

```bash
python3 perf-modeling/frost_perf_model.py selftest --out perf-modeling/results/frost_perf_selftest.json
python3 perf-modeling/frost_perf_model.py audit --out perf-modeling/results/frost_perf_rtl_alignment.json
```

Fast Python Tests 任务还会运行 `tests/test_perf_memory.py`、`tests/test_perf_workloads.py` 和 `tests/test_perf_sweep.py`（第 12 节），以及 `tests/test_calibration_trace.py`，后者在替代的被测设备上测试实际程序的测试平台校准捕获功能（`verif/cocotb_tests/calibration_trace.py`）。

<a id="calibration-check-in-ci"></a>

### CI 中的校准检查

CI 的 BRAM CoreMark 分片记录聚合事件，并在其正常的 CoreMark 运行期间保留一个独立的压缩指令流。`run_calibration.py` 负责验证清单中的 UART 成功报告和参考 CRC，并将其跟踪摘要与事件文件进行匹配。它会将指令流与清单中的二进制哈希值、运行状态、内存层以及窗口 PC 进行比较。它会检查各指令流中的 RTL 提交和指令退休次数，要求出现分派、指令退休和 AXI 事件，并对比各指标的总计值。发射次数与测量的 RTL 发射次数差异必须在 10%以内。基准选择的是完整的 16 个条目整数发射窗口、先分支后年龄调度、两个 ALU 旁路端口、一个 16 个条目的存储队列以及一个 512 个条目的 L0。在测量的十个依赖 BRAM 的加载周期中，有两个周期使用了本地端口。快速测试 `test_scalar_replay_matches_elaborated_cpu` 在启用正常内存缓存的情况下对 `frost_hart` 进行验证。它检查了队列和站点的深度、端口数量、多重深度以及选定的发射、恢复、取指和内存切换操作。它还检查了独立 CPU 解码后的队列默认值。 [时序指南](docs/frontend_calibration.md) 将这些参数检查与重放时间假设分离开来。对于经过验证的捕获结果，校准命令会打印出当前值和存储值以及差值，同时还会显示 IPC 的裁决结果。运行以下命令以检查本地捕获结果。

```bash
./scripts/frost.py run python3 perf-modeling/tools/run_calibration.py \
    --trace tests/calibration/coremark.jsonl \
    --counters tests/calibration/coremark_counters.json \
    --manifest tests/calibration/coremark_manifest.json \
    --instructions tests/calibration/coremark_instructions.jsonl.gz \
    --baseline perf-modeling/calibration/ci_baseline.json \
    --rtl-commit "$(git rev-parse HEAD)" \
    --out tests/calibration/coremark_calibration.json
```

在进行了有意的性能调整之后，只需一条命令即可更新存储的基线数据：

```bash
./scripts/frost.py run python3 perf-modeling/tools/refresh_baseline.py
```

它在 BRAM 层运行 CoreMark，并开启捕获功能，将数据写入 `tests/calibration/`。执行相同的检查，如果检查通过，则会在 `ci_baseline.json` 中重新编写 RTL 的模型数据及其差异，容忍度保持不变。在 Git 工作树中，当 Git 在容器内无法正常工作时，将 `FROST_GIT_COMMIT` 设置为提交的名称。如果重新播放的 IPC 差异超过 10%，则刷新操作将失败，基准值保持不变。在刷新之前，需要检查输入数据和建模结构，这种校准方式可以保留 10% 的容差范围。

### 采纳、扩展和完善模型

随着 FROST 设计的不断发展，维护人员可以轻松保持性能模型的同步：

- **核心参数。** 将 `rob_entries`、`mem_rs_entries`、`int_rs_entries`、`load_queue_entries` 和 `store_queue_entries` 设置为 `ModelConfig` 中的值。
- **SoC 与互连结构。** 设置 `ddr_bytes`、`local_bram_read_cycles`、`local_bram_write_cycles` 以及 `soc` 对象中的地址解码边界（`SocConfig`），或者提供一个自定义的 `SocTopPort`。
- **修改内存控制器/DDR 时序**: 调整 `DdrConfig`（`latency_cycles`、`num_slots`，重新排序抖动）或替换 `SingleChannelDdrController`。
- **添加新的工作负载跟踪数据**: 包含指令记录、取指地址、数据地址以及与 `--trace` 的依赖关系的指令供应记录。Cocotb 会捕获由 `FROST_CALIBRATION_TRACE_PATH` 选定的内容，其中包含聚合校准事件。

## 8. 内存系统配置

`ModelConfig` 提供了以下参考的 CPU 资源默认值。板卡上的自定义设置属于单独的试验配置。延迟是以内核周期为单位表示的模型假设。

| 资源 | 默认值 |
|---|---|
| 分派、指令退休、CDB 宽度 | 2 |
| ROB / 整数 RS / 内存 RS 条目 | 32 / 16 / 8 |
| 加载/存储队列条目 | 8 / 8 |
| 第二整数发射窗口 / 分支优先老化调度 / 第二端口算术逻辑单元旁路 | 8 / 关闭 / 关闭 |
| L0 数据条目 | 256 位字长 |
| L1I / L1D / L2 容量 | 16 KiB / 128 KiB / 2 MiB |
| 缓存关联性 | 四种方法 |
| L1 / L2 缓存行字节数 | 32 / 64 |
| L1D 请求端点 / L2 未命中槽位 | 8 / 8 |
| L1D 流预测端点/窗口/提示的发射 | 2/8 个扇区/默认关闭（通过 `l1d_lookahead_hints=true` 选项启用） |
| L1D 存储记录/读取槽位 | 4 / 8 |
| L1D / L2 写回槽位 | 2 / 2 |
| 每未命中次的 L2 waiter 座位数 | 2 |
| L2 预取流/身份/距离 | 4/3/8 行 |
| L1D / L2 内部 ID 位 | 4 / 5 |
| CPU / DDR AXI ID 位 | 6 / 5 |
| AXI outstanding 交易限额 | 32 |

`cpu_top` 传递了八个 L2 填充操作（`L2_NUM_MSHR`），模型也是如此。此外，还有一个包含 512 个条目的 L0 层，该层支持正常读取缓存功能。模型保留了 256 个 L0 层条目，而配置文件则规定了 RTL 层的数值，就像板卡数据集为填充操作指定的数值一样。

该连贯的 RTL 默认设置有四个 L2 写回槽位，并会根据填充和写回的占用情况来调度新的预取操作。该模型保留了两个写回槽位，并且仅针对填充占用情况来提供预取空间提示。

`configs/vcu118_l2_4mib.json` 选择 VCU118 的 4 MiB L2 缓存，直到 `--config-file`。此设置仅会覆盖容量参数，其余设置保持模型默认设置，不会校准 VCU118 的缓存延迟。

L2 使用归属节点的可逆标签折叠集索引哈希（`hw/rtl/lib/cache/coherence_l2_index.svh`）：对于 `O = log2(line bytes)`、`S = log2(sets)` 和 `W = log2(ways)`，集索引位 `i` 为 `addr[O + i] ^ addr[O + 2*S + W - 1 - i]`（`SocConfig.phys_addr_bits` 及更高位的位贡献为零），而单集 L2 使用索引 `0`。标签会保留所有高于 `O + S` 的物理位，而待替换行通过重新应用哈希函数到 `{tag, hashed_set}` 来恢复物理行地址。 L1I 和 L1D 标签及数据数组采用直接索引方式，而 `CoherentL1d` 存储顺序的归属节点比较（`l1d_full_line_stores=true`）则比较哈希后的 L2 集合索引。在默认的 2 MiB L2 配置下，这使得 `ddr_bench_streams_aliased_read` 的 2 MiB 步长流被分散到不同的 L2 集合中（5,865 次循环） 6,978 个具有直接索引的实例，下降幅度为-15.95%），与 `streams_read` 匹配的有 5,865 个实例，并且 RTL 测量的方向也与之一致。

`SocConfig.phys_addr_bits` 表示模型的直接 PMA 宽度，`max(32, bit_length(max_direct_limit - 1))`。对于 2 GiB 的 DDR 存储容量（`c = 31`），其返回值为 32 位。标准的 RTL 映射使用 33 位来包含 Svpbmt 未缓存的别名 `[0x1_8000_0000, 0x2_0000_0000)`。使用 [`MemoryMapSpec.phys_addr_bits`](phys_addr_contract.py) 作为 RTL 宽度以及相关的 DMA 地址窗口大小，包括重新定位的映射关系和 56 位的外设限制。已提交的校准数据使用了更小的地址窗口，并将测量得到的模型源代码进行固定，直到与 RTL 版本完全匹配。

在填充操作进行期间，缓存会预留一个待替换行。相同缓存行的请求会共享一个有限的未命中记录。连贯的 L1D 首先发送 GetS/GetM 指令，然后在获取响应之后，冻结一个已修改的待替换行来进行授权操作。只有端点 0 在获取存储时保留写回权限，包括升级和清理待替换行。如果存储找不到写回权限，则仅支付初始查找费用，并设置未命中标志，存储将放弃控制权，直到有空闲存储位置出现，从而允许较晚的存储进行提前查找以获取存储。非零端点在没有得到相应信用的情况下被获取，然后等待一个空闲的插槽才能开始执行 GrantOp 操作，而“脏待替换行”则会在那时抢占该插槽。PutM 会保留待替换行的地址和插槽，直到收到确认消息为止。如果 PutM 能够更早地确认，端点 0 在安装过程中仍会保留其预留的信用额度，并在安装时释放未使用的信用额度。归属节点会与替换读取过程重叠，然后在进行 Detach 操作后发送一个“脏待替换行”。 L1D 待替换行在缓存和探测中仍然可见，直到安装完成。普通控制器仍然会读取预留的路径，这一排除操作比 RTL 中的排除操作更早。缓存响应在配置后的延迟时间内，每个周期只处理一个请求。

MEM_RS 在每周期选择一个加载或存储操作时释放一个条目（`reservation_station.sv`）。LQ 在其结果到达 CDB 阶段时释放一个条目（`load_queue.sv`）。普通的存储可以在内存确认之前退休。它保留自己的 SQ 条目，直到获得确认。存储系统会依次分派存储，最多每 `store_drain_cycles` 次分派一次到 L1D 的存储记录中。模型在捕获 SQ 条目后的下一个周期将其释放。完整的 L1D 记录可能会导致停顿。当 SQ 被填满时，分派会停顿。全线模式可以在所有四个建模记录都被占用的情况下，仍将存储的匹配记录合并到最年轻的未密封记录中。RTL 有八个记录，最多可以向存储提供三个加载端点。模型的默认配置是四个记录，最多只能提供一个端点。

L1D 默认以 `coherence_l1d.sv` 为起点，接着是 `l1d_hit_path=true`。八个 `l1d_read_slots` 每个周期最多只能接受一次新的加载操作，这与控制器无关。在下一个周期中，会向命中端口提供一个加载项，它会采样一个标签副本以及所有方式的数据，在加载项到达后四个周期完成读取操作，并使用正常的序列化响应端口。该端口拒绝主动探测服务、控制器数据池请求、相同集合数组更新，或者由存储设备或冻结的写回所持有的扇区。被拒绝的报价会回到控制器，只不过在未进行读取的控制器查找期间，当没有新的读取结果时，RTL 会重新尝试处理该拒绝请求，模型不会重新尝试。在出现未命中或存储的情况时，路径可以继续处理命中请求。一次命中端口替换操作会导致数组替换写入，甚至是对另一个集合的写入。`l1d_request_cycles=1` 涵盖了从 MEM_RS 启动到 L1D 到达的过程，`l1d_response_cycles=2` 涵盖了从准备状态到读取响应的过程，而 `l1d_return_cycles=2` 则涵盖了对 CDB 的响应过程。因此，一个依赖的缓存命中需要九次从启动到启动的循环，其中包括四次命中路径。这些阶段仅适用于缓存加载，BRAM 和 L0 则绕过这些阶段。

在 `l1d_recall_controller=false` 状态下，空闲的控制器首先尝试执行授予操作或存储数据，除非有请求者先获得了读取权。符合条件的重放操作和排队中的读取操作则有机会执行。如果控制器仍然处于空闲状态，它将重试授予操作或存储数据，然后再尝试使用较新的存储方式，最后尝试流提示操作。读取轮次可以在读取选择阶段或加载阶段结束时结束。当召回控制器启用时，提供的替换探测具有优先权，但需考虑本地服务积分和读取轮次，此外，需求授权也可以结束读取轮次。该模型根据最低符合条件的终端数量来选择资助项目。

在标签路径持有该标签时选择的读取操作，包括第三阶段命中情况，使用仅基于标签的影子查找方式：它既不读取数据，也不更改替换状态，如果任一路径命中，则不会产生任何结果。未命中时，会使用该查找来进入未命中路径，而仅因标签命中而留下的阴影，其读取操作将等待后续的普通查找处理。存储为 `l1_tag_cycles + 3` 个周期的内容（空闲状态、查找操作、标签读取以及回复操作），再为 `l1_data_cycles` 个周期进行查找，另外还有一个周期进行获取操作，而在存储之后，还需要为 `l1_write_cycles + 2` 个周期进行安装或更新操作，如果待替换行出现错误，则添加其读取的数据以及冻结操作。 `l1d_mshrs` 请求端点携带的负载包括：端点 0 存储的 GetM，其他端点存储的加载未命中数据，优先选择空闲度最低的存储。请求在查找周期中完成加载，或者在满足 RTL 的旁路条件时，在接收边缘完成加载，而模型仅在查找周期中完成加载。附加到端点的加载在安装后再次被查询，其中一个加载在下一个授予之前。命中端口在数组写入端看到已安装的标签/数据镜像，而路径则通过控制器的更新等待状态保持保留状态。每个端点在安装后都会保持在线状态，直到时间 U，即 `coherence_release_cycles`。最多有 4 条存储记录包含已提交的存储资源，只有较新的、尚未密封的记录才会将其存储资源合并到其所在扇区中，该记录会在其头部进行密封处理，而每条记录都会在其头部进行安装，其中一条加载终点会被分配给较晚记录的 GetM 操作。对于具有缓冲存储资源的扇区的读取操作则会被延迟。在 `l1d_recall_controller=false` 模式下，当控制器处于忙碌状态时，`l1d_hit_path=false` 会禁用命中端口并拒绝新的读取操作，在 `l1d_recall_controller=true` 模式下，`l1d_hit_path=false` 保留独立的读取槽位和循环控制器选择。无效的探测、原子操作以及维护操作仍然不在工作负载模型范围内。

流预测遵循 `coherence_read_stream.sv` 的顺序。该模型跟踪一个上升流，而 `coherence_l1d.sv` 则跟踪四个具有八个端点的流。三个相邻的首次查找需求扇区未找到流的情况，会确认一个流的存在，非相邻未找到流的情况则会替换该流。确认存在的流也会在相邻找到流的情况下继续前进。光标始终位于边界内的八个扇区之内，以及其 4 KiB 的页面内。提示使用最高的 `l1d_lookahead_endpoints` 加载端点（至少有四个端点时为 2 个，有三个端点时为 1 个，RTL 的 `PrefetchCount` 在六个或更多端点时为 4，在四个或五个端点时为 2，在三个端点时为 1），所有权通过 U 来持有，要求可能使用每一个加载端点。默认情况下，`l1d_lookahead_hints=false`、`l1d_recall_controller=false` 和 `l2_coherent_home=false` 会保留 `origin/main` 模型以及所有默认的固定装置。选择 `l1d_recall_controller=true` 模式则可以实现独立的读取插槽、循环选择功能（即使使用 `l1d_hit_path=false` 模式也是如此）、替换调用功能，以及缓冲提示检查功能（当 `l1d_lookahead_hints=true` 启用时）。选择进入 `l2_coherent_home=true` 需要 `l1d_recall_controller=true` 的验证（由 `ModelConfig.validate()` 完成），这样才能完成替换召回操作。

使用 `l1d_recall_controller=true` 和 `l2_coherent_home=true`，替代召回功能会进入 L1D 状态，此时会执行 ProbeRead 操作：它们会跳过对本地控制器的选择过程，而是直接为符合条件的本地工作单元提供一次执行机会，连续进行四次探测可以计入一个待处理的读取操作中，而任何额外的探测都会取消“LookupWait”或“Acquire”操作的提示。所有权通过查找冲突寄存器进行采样。`CoherentHome` 为每个有效的待替换行预留一个写回槽位，发送两个探测，并且只有在 Detach 阶段两个回复及其行读取完成后，才会释放一个干净的槽位。一个脏的槽位会一直被占用，直到收到写回响应为止。内存读取与这些探测结果有重叠。[剩余审计](docs/memory_residuals.md) 记录了探测证据、剩余的调度抽象以及接受门。

L2 预取器遵循归属节点的数据预取代理（`coherence_prefetch_agent.sv`、`l2_stream_prefetcher.sv`）的指令进行工作。在每一个普通的 L1D 请求中，该系统都会处理四次进入的请求处理流程，这包括那些被 L2 接受的请求，无一例外，连续两行数据都确认了该流的存在，并且在其最后一行之后，还可以继续请求最多 `l2_prefetch_distance` 行数据，但绝不会超过页面所允许的范围。 GetMZero 不会对其进行训练。只有当超过四分之一的 L2 未命中槽位为空，且 `l2_prefetch_inflight` 身份中的一个为空时，才会加载请求，归属节点在一次查找后响应请求，其身份会在模拟的最小结果/G/C/U 阶段中返回，同时任何填充操作仍会继续。只有当两种路径都可用时，归属节点才会进行取指操作，对于有效的待替换行，每个写回槽位都是空闲的，否则，或者对于正在执行的行，预取操作将不会进行。驻留预取操作会触及替换状态，而无需取指数据。该模型省略了向量读取训练和指令预取表。可选的 `CoherentDma` 捕获适配器会在七个空闲的归属节点边缘期间暂停新的加载操作，已观察到的和已经寄存的报价则继续加载。其 DMA 缓冲区必须与 CPU 缓冲区保持分离。

`l1d_full_line_stores=true` 启用当前的 GetMZero/GrantMZero 路径。独立的 [全线路实验](configs/l1d_full_line_experiment.json) 会优先选择该路径，而不会启用实验性的 DDR 控制器。协议测试会加载此选项，一个独立的原生大小见证程序会检查每 8,192 行一次读取的行为。字节掩码能够区分完全覆盖与部分覆盖或重复存储的情况。最年轻的记录需要等待三个周期，而 SQ 则报告了更多的工作，一个完全覆盖的较低扇区则需要等待最多十二个周期，才能与相邻的较高扇区进行交互。 Pair admission 检查了所有存储、现有的端点、冻结的写回以及较早的记录。存储的预取功能能够排除那些与归属节点所设定的所有者相冲突的较早记录。一次安装可以同时安装两个存储区域，从而保留其端点以及写回权限，直到下一次安装为止。一个完整的归属节点分配过程无需进行 DDR 读取，部分或冲突的获取操作仍会保留 GetM。处于“脏状态”的待替换行仍然需要执行写回操作。[探测与流量测试](results/memory_service_r5/README.md) 每 8,192 条冷写过的行会进行一次读取操作。此开关默认处于关闭状态：端到端验收关口仍然会失败，而历史上的 `699b7068` 参考值早于该功能的推出。

`l2_clock_cycles` 以 CPU 周期为单位设置归属节点周期（默认值为 1）。默认情况下，`l2_lookup_interval_cycles=1` 和 `l2_prefetch_room_delay_cycles=0` 保留 `origin/main` 和 `CacheLevel` 的默认值。当选择 `l2_coherent_home=true`（与 `l1d_recall_controller=true` 配对）时，D 接受器会在做出标签决策之前，将流加载到两个寄存器中，并将每个匹配条目从用于请求加载的相同旧寄存器镜像中向前推进。`l2_lookup_interval_cycles=null`/`l2_prefetch_room_delay_cycles=null`（或明确的 `5 * l2_clock_cycles`/`l2_clock_cycles`）则选择每次查找五个归属周期，以及一次针对采样房间的归属周期。完整的完成操作、通道仲裁、完成路径引脚，以及保守的“Select-to-Reply”填充空间寄存器，都仍然是近似的解决方案。

所有三种缓存模型都使用树形 PLRU 算法。待替换行优先选择未预留的无效路径，并避免使用已预留的子树。命中事件会更新树结构。在启用双模式插入功能的情况下，只有当自由运行的 LFSR 的低位五位为零时，才会进行分配更新。该模型在分配时对 LFSR 进行采样。默认情况下，只有 L1D 使用 1-in-32 双模态插入方式。L2 有一个单独的 `l2_bimodal_insert` 开关，而 L1I 则使用普通的插入方式。多路一致性 L1D 的 RTL 采用每路 1 位 NRU，并使用 1-in-128 双模态插入方式。L2 的归属节点则使用树状 PLRU 方式。

`699b7068` 验证参考实现仍然使用树形 PLRU 算法和 1/32 插入策略。因此，新的替代策略无法解释针对该参考实现的错误情况。

在 `early_load_wakeup` 模式下，合成执行中的可加载资源可以使用一个空闲的寄存 CDB 通道来提前唤醒依赖的内存操作。标量重放使用这种合并机制来处理整数操作和乘法发射。内存预发射有一个第三个标记，因此它可以看到两个通道都被占用时的分阶段加载操作。缓冲的 BRAM 存储确认不会占用加载的完成槽位。

`axi_id_pool_size` 限制总的未完成的 AXI 事务数。读写事务共享这个所有权池。`axi_id_bits` 设置 DDR 端口宽度，并且必须覆盖 `l2_id_bits`。桥接器以与 `line_port_axi_bridge.sv` 相同的方式保持不变地传递每个内部缓存 ID，并在其响应中释放该缓存 ID，包括错误响应。不会重新编号 ID。缓存槽计数和内部 ID 宽度是独立的字段。超出生产默认值的宽度描述了架构上的实验，需要相应的 RTL 更改。

## 9. 可配置的内存控制器

`DdrConfig(controller="behavioral")` 选择默认的单通道端点。其读取和写入队列是独立的，每个队列都有 `max(num_slots, l2_mshrs, l2_wb_slots, 8)` 个条目。它模拟了可配置的延迟、LFSR 抖动以及跨 ID 的完成排序功能，这些功能由 `axi_behavioral_memory.sv` 控制。

`DdrConfig(controller="interleaved")` 选择具有地址交织的物理通道。`channels` 设置它们的数量，而 `interleave_bytes` 设置条带大小。该通道为 `(DDR_offset // interleave_bytes) % channels`。每个通道有 `num_slots` 个读取条目和 `num_slots` 个写入条目，这些数量与缓存资源无关。在 `latency_cycles` 时间过后，每个 `cycles_per_line` 内核周期中，读取和写入操作会共享一条服务线路。抖动和乱序现象使用与行为端点相同的控制方式。

共享的 AXI 返回端口在每个周期中最多只能通过所有物理通道传输一个读取响应和一个写入响应。可选的 `read_credits` 字段可以限制所有通道在收到响应之前接受的读取操作，这与每个通道的队列以及 AXI ID 的容量无关。当 `row_hit_rate` 和 `row_miss_cycles` 一起使用时，会增加被确定性地址采样识别为行未命中的读取操作的延迟。服务速率和行命中率是通过实验确定的输入参数。库调度、刷新以及方向变化则超出了这个端点抽象的范围。

`write_latency_cycles` 可以选择性地将写入响应与读取服务分离，`null` 则保留共同的延迟。[内存服务限制](results/x3_copy_pair/README.md) 使用 160 个定制的非周期性窗口和 30 个修正后的周期性 DMA 窗口。相应的归属节点计数器控制使得行为 RTL 端点参数约为 **41 次读取周期和 29 次写入周期**。这些是端点估计值，并非经过校准的 `FrostPipeline` 配置。

`DdrConfig(controller="ddr4", service=...)` 在 `memory_service.py` 中选择一个明确的实验服务配置。固定的读写组件仅适用于已占用的插槽。生成的内存设置包括行激活、预充电、方向变化以及刷新频率/关闭状态。该抽象结构包含八条开放行和一个共享数据总线，它并未实现完整的 ACT/列命令调度器，也未实现控制器的队列管理和刷新策略。[候选审计对象](results/memory_service_r5/acceptance.md) 会对其进行检查，记录已执行的、已释放的准备操作，以及所有失败的保留操作。端点的延迟与以 CSR 为基准的刷新样本不可互换。独立的 [DDR 实验](configs/ddr4_service_experiment.json) 会选择这些保留的参数，而不会启用全线存储或 DMA 功能。它只改变了 DDR 配置，它不会完整地复制原始候选节点的缓存、归属节点和工作负载设置。此外，[`configs/vcu118_sync10i_measured_ddr.json`](configs/vcu118_sync10i_measured_ddr.json) 还提供了一个基于测量的自动选择配置文件（来自 `stride_128` 的小李定律的 `ddr.latency_cycles = 115`，以及来自 X3 的 `0.706` 的写/读比率的 `ddr.write_latency_cycles = 81`，包含自动选择预测、召回控制器以及 `CoherentHome`）。修改后的读写延迟减少了 34.678 个复制线路中多余的 25.494 个周期。剩余的 9.184 个周期则没有明确的测量结果。`dram_chase` 的延迟超出了预算，而历史固定延迟的对比结果仍然显示存在流错误。 [内存残留数据](docs/memory_residuals.md) 列出了测量结果以及可能的原因。

## 10. 工作负载模型与指令重放

这些扫描工作负载仍然采用合成指令和内存压力模式：`coremark`、`memory_stress`、`redis_kv`、`http_api`、`faas_cold` 和 `linux_service`。合成的 `coremark` 则代表那些具有可用指令获取条件的选定内核依赖项。它与 CI 的 `coremark_bram` 是独立的，现在需要编译后的程序指令流来进行比较，对于该比较，没有合成备用方案。

`coremark_bram` 会重放与 RTL 窗口相同的动态指令、地址、依赖关系以及记录的预测结果。 `fetch_frontend.py` 实现了独立的取指光标、F0/F1 预测器以及提供者旁路功能、16 个半字指令包队列、8 个元数据槽位、经寄存的 8/7 个停止阈值、空/部分旁路功能、压缩/跨越对齐方式、PD/ID 阶段以及一个实际的解码指令包队列。重定向仲裁遵循陷入/xRET、围栏、执行、PD 和 F1 验证的优先级。PD 保留其分支和较早解码的工作，F1 验证保留较早的包裹。回填保留预测器结果，并在返回数据周期时接受新的数据。 BRAM 缓存命中在单个周期内提供一次机会，而 256 缓存行直接缓存服务则通过共享的 SoC 本地端口进行缺失处理。

Replay 可以在 F0 和 PD 都预测会执行 fall-through 时，将条件分支与顺序的、不串行化的后继指令进行配对。每个指令包最多包含一个控制转移。符合条件的相同指令包可以使用 ADDI 的源寄存器 rd,rs,0 直接操作，即使 rd 等于 rs 的情况也是如此。ADD rd,x0,rs 则需要使用不同的寄存器。

取指仍然采用固定的 8 字节窗口。它无法模拟 RTL 中取指行最后一个字或接下来 4 个字节的短窗口，因此需要使用 RTL 测量来评估奇数字位重新对齐所带来的好处。

记录的 F0、PD 方向/后备/ITTAGE/冷回程，以及执行决策，决定了何时可以取指正确的路径 successor。执行恢复会等待分支的依赖项以及 RTL 阶段 2/寄存恢复路径。重定向会保留分阶段 ALU 一个周期的时间。新的发射和分派也会在接下来的部分冲刷过程中等待。重放不会执行错误路径的指令，也不会模拟缓存的污染情况。它从窗口边界处的空流水线和数据缓存状态开始。

校准仅适用于基于块 RAM 的 CoreMark。使用仿真来确定硬件更改的尺寸、优先级或批准方案。重放结果无法准确反映硬件更改的增益。在一项针对该方法的测试中，重放结果预测的增益约为实际测量值的三倍。如果 RTL 周期增加 5%，则 IPC 错误率将从+0.69%上升到+5.72%。如果减少 5%，那么数值就会降至-4.35%。这两种方法都能通过 10%的 IPC 标准检测。在校准后的运行中，整数 ROB-head 等待时间为 3,040 个 RTL 周期，而实际等待时间则达到了 4,580 个 RTL 周期，低了 33.6%。加载等待时间则达到了 16,860 个 RTL 周期。 17,219（低 2.08%）且存储等待时间为 200，而存储等待时间为 812（低 75.4%）。第二个列表搜索循环（`list_find_inf`）少了 415 个周期（3.43%）。

Scalar replay 能够区分选择、执行、结果仲裁和已寄存广播。驻留的依赖项可以发射到任何已排序的 ALU 结果上。如果第二个已寄存通道处于空闲状态，且加载路径使标签保持可用，整数消费者也可以提前获取已授予的结果。在分派过程中，某个操作数已经在 ROB 中完成，需要寄存修复操作，因此选择会等待分派后的第二个周期。在定向追踪过程中，驻留的 L0 依赖加载操作需要三个周期来完成。

标量存储问题会选择准备就绪的最低优先级存储槽。存储队列可以在数据发送之前接收地址，因此加载操作可以继续进行。在本地 BRAM 中，如果地址组中有匹配项，则会添加一个已经寄存的存储探测。需要完全字节覆盖的重叠加载内容，以及来自最年轻的匹配存储的有效数据，才能被转发。存储在写入完成之后仍然可见。无竞争的本地数据请求可以间隔五个周期开始，其中包括两个周期的 BRAM 服务，以及三个周期的回复和下一个请求。延迟的 L0 存储更新需要一个周期。

CI 配置将端口 0 分配给最旧的就绪分支，或者最旧的就绪 ALU 操作。端口 1 选择最旧的其他就绪 ALU 操作。一个受限的第二个端口窗口使用索引选择器。条件分支旁路了 CDB，JAL 没有站点，而乘法操作使用了一个四入口的站点。分派根据已经寄存的资源可用性允许整个指令包通过。重放操作因为指令流中缺少操作数值而拒绝执行除法操作。关于循环次数、RTL 源代码以及捕获过程，请参见 [标量时序与校准](docs/frontend_calibration.md)。

`memory_workloads.py` 提供了 `ddr_mlp_test` 的三个时间体以及所有九个 `ddr_bench` 内核的数据。它保留了它们的数据地址、步长、地址生成器种子、记录扇区、累加器链、复制依赖关系以及串行化依赖关系。算术和循环控制操作是代表性的操作，并非编译后的指令跟踪。MLP 环在建模区域之前被准备并清除。DDR 测试平台在计时之前会先对输入块进行初始化和清除操作。每次逐出操作都会将双字地址索引的低 32 位与 `0x9e3779b97f4a7c15` 相乘后进行混合。设置、逐出、性能分析、UART 通信以及验证这些操作都不在模型所涵盖的范围内。

`memory-run` 以冷数据和温测指令获取开始。`--scale-shift` 应用测试平台的大小除数，默认值为 4。`--mlp-lines` 默认值为 512。`--passes` 在共享缓存内容的同时重复执行某个主体操作。对 MLP 体的缓存与 RTL 比较，需要一种逐出序列，以消耗这些缓存的存储容量或解决冲突集。

在 `run` 和 `memory-run` 上，`--config-file` 读取一个包含 `ModelConfig` 字段以及嵌套的 `ddr` 和 `soc` 对象的 JSON 对象。省略的字段会使用其默认值。例如，`{"axi_id_pool_size": 8, "ddr": {"controller": "interleaved", "channels": 2, "cycles_per_line": 4}}` 选择两个具有共享的八笔交易限制的物理通道。

通用 `replay` 命令接受包含 `kind`、`fetch_address` 或 `pc`、`data_address`、`depends_on` 和 `mispredict` 字段的 JSONL 记录，或包含相应字段的 CSV 记录。支持的类型包括 `alu`、`branch`、`load` 和 `store`。ID 从零开始连续递增，依赖关系指的是更早的 ID。内存操作需要数据地址。ID 和地址可以接受整数或整数字符串，包括十六进制字符串。浮点数和布尔值则不被接受。零地址会被保留。未知的类型、前向依赖关系、格式错误的记录以及聚合校准事件都会被拒绝。

校准事件包含分派和指令退休计数以及 AXI 握手信息。这些事件不包含架构指令流或其依赖项。它们适用于跟踪验证和观测计数器，而不适用于重建程序的缓存访问情况。存储的 Tomasulo 和 DDR MLP 校准文件包含观测到的痕迹总数，但没有模型对比。[相关性指南](docs/rtl_correlation_guide.md) 描述了捕获和对比的过程。

## 11. 模型实验命令

在仓库中的 `frost` Docker 镜像中运行 Python 命令。已提交的扫描记录位于 `results/` 目录下。其他实验输出可以使用单独的目录进行存放。

```bash
python3 perf-modeling/frost_perf_model.py run --workload coremark --out /tmp/coremark.json
python3 perf-modeling/frost_perf_model.py memory-run --kernel ddr_bench_random_read --config-file /tmp/config.json --out /tmp/random_read.json
python3 perf-modeling/frost_perf_model.py replay --trace /tmp/instructions.jsonl --out /tmp/replay.json
python3 perf-modeling/frost_perf_model.py explore --workload coremark --out /tmp/exploration.json
python3 perf-modeling/frost_perf_model.py sweep --out /tmp/sweep.json
python3 perf-modeling/frost_perf_model.py report --sweep /tmp/sweep.json --out /tmp/report.md
python3 perf-modeling/frost_perf_model.py selftest --out /tmp/selftest.json
python3 perf-modeling/frost_perf_model.py audit --out /tmp/audit.json
python3 perf-modeling/tools/sweep_memory.py --group all --out /tmp/memory_sweep.json
```

`tools/sweep_memory.py` 记录了源哈希值和完整配置信息。其 `x3` 组每次会从一个资源开始与参考默认值有所不同。其 `channels` 组则涵盖了通道数量、延迟、服务间隔以及 L2 未命中次数等参数。 `--kernels`、`--scale-shift`、`--mlp-lines` 和 `--passes` 分别用于选择被测量的物体及其尺寸。

`outstanding` 组测试了 4、8、12 和 16 个 L2 未命中插槽。其加载方式在 L1D 未命中次数、加载队列条目以及预取并发性和距离方面存在差异。该系统采用行为式端点检测机制，同时利用一到两个交织通道，每个通道的传输间隔为四个周期。 L1D ID 宽度涵盖了每个配置中的未命中槽位。这些是试验性配置，`ModelConfig` 为默认值，其他扫描组则与之无关。

`controller` 组通过 AXI 桥接和内存端点直接驱动一个平衡的连续读取流。它使卓越事务预算不受 CPU 依赖性和缓存未命中情况的影响。每个读取操作都有一个唯一的 ID，直到操作完成为止。该探测报告了从第一次响应到最后一次响应之间的平均吞吐量、峰值占用率以及综合占用率。它至少需要进行 256 次交易操作，并且预算需要是未使用预算的八倍。完整的控制器网格每个节点至少需要进行 1,024 次交易操作。有限响应窗口可能在信道突发期间结束，因此吞吐量是对持续服务的估计。其理想的吞吐量为每个周期 `min(1, channels / cycles_per_line)` 条线路。延迟与带宽的乘积是所需卓越读取能力的下限。通道不平衡、排队、写入以及 CPU 发射限制可能需要不同的预算。`all` 组包括 `x3`、`channels` 和 `controller` 组。

<a id="read-credits-and-memory-channels"></a>

### 阅读版权信息及内存通道

Q4 内核使用 8 和 4 个寄存器组的加载权重（LMUL 8 和 4）。向量内存单元将每次加载操作转化为一个命令，并将其视为 32 字节的扇区，即 64 字节缓存行的一半。它最多可容纳六个处于飞行状态的数据扇区，每个数据扇区都有一个扇区 ID，同时，它还可以同时处理两个命令，每个命令都位于一个命令槽中。在模型中，“feeder”代表那个单元，而“home”则是 L2 的一致性控制器，该控制器拥有八个填充槽（未命中状态寄存器）。一个 LMUL 8 加载操作，或者在 VLEN 为 512 时的 LMUL 4 加载操作，可以使用所有六个 ID。在时钟为 80 的情况下，这些案例等待空闲 ID 的时间最长，而在 VLEN 为 256 且 LMUL 为 4 的情况下，等待命令槽的时间则最长，为 1。在 LMUL 8 和 4 的扫描中，同时改变填充槽位和查找间距所带来的效果，远远大于单独改变任何一个参数的效果。在多个 DDR 读取操作同时进行时，归属节点有八个空闲位置，因此这些操作不会产生影响。[重量负载](../sw/apps/vec_dot4_q4_bench/q4_kernels.S#L86) [向量发射与分配](../hw/rtl/cpu_and_mem/cpu/vector/vec_vmu.sv#L52)

探测间隔是指在归属节点中两次标签探测之间所需的最少时钟数。当前的 UltraRAM 归属节点在无冲突的探测情况下需要四个时钟（`tests/test_capture_home_lookup.py:119`、`hw/rtl/lib/cache/coherence_home_array.sv:615`），而对 `699b7068` RTL 的相同探测则需要五个时钟（`results/vcu118_sync10i/home_lookup.json:21`）。该表格给出了五个、四个和三个时钟，以及一个时钟作为理想化的上限。研究以内核时钟为基准运行归属节点。[历史捕获](results/vcu118_sync10i/home_lookup.json#L21)

在后续的内存路径处理中，在确定通道接口尺寸之前，需要比较查找、填充槽位和向量单元的限制。表格给出了内核模型化的基线 DDR 带宽，以及四流 Q4_0 扫描在每查询五个/四个/三个时钟周期、一个通道、每个核心时钟周期为 16 字节的通道服务情况下，以及模型默认的 80 时钟读取延迟下的有用吞吐量提升。这些提升所使用的程序数据量是相同的。在 16 个或 64 个插槽的列中，只有当超过四分之一的填充插槽处于空闲状态时，才会开始预取操作。此时，允许进行 64 次 DDR 读取操作，因此 DDR 读取操作并不会限制额外可用的插槽数量。

基线配置包括两个命令槽、六个扇区 ID 以及八个填充槽。每一列会分别改变其中一个参数，或者同时改变查找间距、填充槽和查找参数。最后一个列则同时改变填充槽和查找参数。

| LMUL | VLEN | 基础 DDR 内核时钟 | 8 个命令槽位 | 12 个扇区 ID | 16 个填充槽位 | 64 个填充槽位 | 1-时钟查找 | 64 个填充槽和 1 次时钟查询 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 256 | 3.10 / 3.23 / 3.36 | +0.7% / +3.8% / +3.1% | +5.2% / +8.0% / +11.2% | +3.6% / +20.4% / +46.3% | +3.6% / +20.4% / +46.3% | +14.3% / +9.3% / +5.3% | +98.6% / +89.9% / +83.0% |
| 8 | 512 | 3.14 / 3.29 / 3.39 | 0.0% / 0.0% / 0.0% | +7.5% / +13.9% / +18.6% | +2.1% / +18.1% / +43.6% | +2.1% / +18.1% / +43.9% | +15.5% / +9.6% / +5.9% | +95.6% / +85.6% / +79.4% |
| 4 | 256 | 2.83 / 3.01 / 3.08 | +10.8% / +10.8% / +14.6% | +2.2% / +1.5% / −4.2% | +15.1% / +30.5% / +49.0% | +15.1% / +31.0% / +55.6% | +16.7% / +9.6% / +6.2% | +100.9% / +88.6% / +82.8% |
| 4 | 512 | 3.10 / 3.23 / 3.36 | +0.7% / +3.8% / +3.1% | +5.2% / +8.0% / +11.2% | +3.6% / +20.4% / +46.3% | +3.6% / +20.4% / +46.3% | +14.3% / +9.3% / +5.3% | +98.6% / +89.9% / +83.0% |
| 1 | 256 | 2.61 / 2.72 / 2.77 | +28.2% / +29.6% / +31.0% | 0.0% / 0.0% / 0.0% | +11.6% / +6.0% / +5.9% | +11.0% / +8.4% / +8.6% | +4.9% / +0.7% / −1.2% | +15.9% / +11.2% / +9.1% |
| 1 | 512 | 2.76 / 2.85 / 2.98 | +14.1% / +18.3% / +16.5% | 0.0% / 0.0% / 0.0% | +13.6% / +8.2% / +11.9% | +13.6% / +10.8% / +16.8% | +9.4% / +5.9% / +1.1% | +28.7% / +24.6% / +19.0% |

有一些负面情况：新增的资源会改变请求的顺序，模型的流预取器随后会获取更少的行数据。

这些排名是基于 80 时钟的读取数据得出的，这只是一个假设，并非实际测量结果，而且这些排名会随着时钟数量的变化而发生变化。在今天的测试中，每次查询使用四个时钟的情况下，使用更多的填充槽位是实现这一扫描的最佳方式，在 LMUL 8 和 4 的情况下，这一比例分别达到了 18.1%和 31.0%。更快的查找速度使得查询效率提升了 9.3%到 9.6%。在时钟频率增加 5 倍的情况下，使用时钟查找的方式更为理想（增益为 14.3%到 16.7%），而在时钟频率增加 3 倍的情况下，填充插槽的优势更为明显（增益为 43.9%到 55.6%）。在 LMUL 1 的情况下，除了在时钟频率增加 3 倍且 VLEN 为 512 时，8 个命令插槽能提供最大的增益，而在其他情况下，64 个填充插槽则具有优势。对于 LMUL 8，在一个通道上同时传输单播和组播流量时，12 个扇区 ID 能实现最佳的单点增益，其增益范围在 24.2%到 49.9%之间。在 41 次时钟的读取中，下面列出的两个拟合值中较短的那个表明，每次查找使用四个时钟的顺序更为合适：一次时钟的查找所节省的时间远远超过了在 LMUL 8 和 4 的情况下为这次扫描增加更多填充槽所带来的收益。在 115 时钟的仿真中，这些读取结果填补了由更多时钟间隔所引导的空缺，它们也成为 LMUL 1 中最佳的解决方案。在选择这两种方案之前，需要了解目标系统的读取延迟情况，并在 RTL 仿真中确认选择结果。

在拥有 64 个填充槽位的情况下，时钟一次查询的 LMUL 8 和 4 Q4_0 扫描方式，每查询一次所需的时钟次数减少了 94–101%，在四个时钟查询中减少了 84–94%，在三个时钟查询中减少了 74–83%。同时，在一通道和两通道的情况下，还减少了 12–15 次读取操作。即便如此，允许使用 64 次 DDR 读取操作而不是 8 次读取操作，也只能减少 0.8–6.1%的时钟次数。这些数值也是针对 80 时钟的读取情况而言的：使用 115 时钟的读取，八次 DDR 读取就能限制这种情况，而允许更多的读取则能显著提高吞吐量。

八填充路径上的第二个通道将向量周期变化为−3.5%到+4.9%（负值表示速度更快），每内核时钟每通道为 16 字节，且所有三种查找间隔均如此。没有哪个向量运行在每个内核时钟下能移动超过 6.3 个 DDR 字节，这还不到一个通道的 16 的一半，因此，第二个通道只有在要求更快的硬件时才能发挥作用。

标量重放在周期内的增益最多为 4.8%，在 58 次比较中，有 56 次比较的增益在 2%以内。

#### 全馈路径的传输尺寸

这些 **模型外推法** 使用一种合成流，每个内核时钟有一次 64 字节的读取。每个条目表示在飞行过程中达到 95%可达速率所需的最小读取次数（即通道的合并速率，上限为模型每时钟一次 64 字节的响应次数），每个内核时钟下达到的字节数用括号表示。读取延迟为 80 个时钟周期，这是模拟器的默认值，并非实际测量值，且计数会随着延迟的增加而上升：在目录中其他地方拟合出的 41 个和 115 个时钟周期的值（`results/x3_copy_pair`、`configs/vcu118_sync10i_measured_ddr.json`）下，16 字节的数据行分别变为 12 次和 30 次读取，而对于两个通道则分别变为 24–25 次和 60–61 次读取。

双通道条目中，先列出 64 字节的条带，随后列出 256 字节的条带。

| 每通道服务内核时钟 | 一个通道，读取（B/内核时钟） | 两个通道，读取（B/内核时钟） |
| ---: | ---: | ---: |
| 16 | 21 (15.26) | 43 / 44 (31.01 / 30.71) |
| 32 | 43 (30.99) | 86 / 87 (61.31 / 60.89) |
| 64 | 86 (61.31) | 85/86（60.88/61.38），共享读取端口 |

将得分估计为 `ceil(mean read latency * attainable rate / 64)`。以 82 个内核时钟的标称值计算，即 80 个时钟加上四分之一未命中读取时的 8 个时钟，那么对于每内核时钟可获得的 16 个、32 个或 64 个字节，得分分别为 21、41 或 82。具体的模型阈值还包括 FIFO 行延迟、条带不平衡以及启动和排空过程。在每核心时钟每通道 16 字节的速率下，假设行命中率为 75%，在 60 时钟周期时，阈值会在一个通道上变为 17，在两个通道上变为 33-34，而在 100 时钟周期时，阈值会变为 26 以及 52-53。仅在名义延迟下改变行命中率，可以在一个通道上获得 21 的命中率，并且将每个双通道的阈值最多移动一个读取。

面向 CPU 的端口为 512 位，每次读取传输拍为 64 字节。其 AXI 地址寄存器在为空时才会进行新的读取操作，因此每次传输拍最多只能进行一次读取（每个时钟周期 32 字节），而互连结构允许有 16 次未完成的读取操作，这低于表格中的任何计数。 DRAM 以 0.48 个时钟周期发射一个 64 字节的数据包，按照 DDR4 校准的比例，每个时钟周期大约传输 132 字节的数据，填充槽位、16 次读取的限制、发射速率以及 DRAM 控制器都确保了持续读取的数据量不会超过这个数值。[CPU 端口宽度](../fpga/build/x3_ddr_bd.tcl#L60) [AXI 发射器](../hw/rtl/cpu_top/cpu_axi_master.sv#L172) [接口能力](../boards/README.md#architecture-overview) [DDR4 突发设置](configs/ddr4_service_experiment.json#L15)

#### 实验与校准

在仓库镜像中运行。第一个命令会重新生成已提交的传输点和饱和度记录。第二个命令还会写入完整的传输和工作负载点表，包括向量控制、工作负载延迟以及行速率网格。

```bash
python3 perf-modeling/tools/sweep_read_credits.py --jobs 8 --out perf-modeling/results/read_credits
python3 perf-modeling/tools/sweep_read_credits.py --jobs 8 --workload-points --out /tmp/read-credits
```

一个 64 字节的探测块在通道之间交替排列行。一个 256 字节的探测块则交替排列四行一组。该通道为 `(DDR_offset // stripe_bytes) % channels`，因此两个探测块在同一通道上重合。传输探测提供了 4,096 行连续的数据，并且每个通道每个方向使用 128 个控制器条目，以及 8 位 AXI ID。它支持从 1 到 64 的所有整数预算，每个内核时钟每通道占用 16 字节，在更快的两种速率下，预算范围则达到 1 到 128。在名义阈值以下，全局读取窗口会限制传输速率。超过这些阈值后，通道服务会限制前两种速率。每个内核、每个时钟通道需要 64 字节的内存空间，两个通道的总内存需求大约只有其总通道峰值的一半，从而满足了共享端口的限制。

[已确定的传输点](results/read_credits/points-transport.csv) 涵盖了每个阈值以及其下方的预算、最佳运行情况、最大预算以及测试输入。它们提供了以每个内核时钟的字节数表示的 DDR 带宽，以及作为通道服务百分比的带宽，还有共享路径的上限以及理论引脚速率。可选的完整表格包含了所有经过测试的整数预算。[饱和度记录](results/read_credits/knees.csv) 用于区分首次读取预算，该预算为最佳观测工作速率的 95%，以及首次读取预算，该预算为模型预测的服务上限的 95%。这些工作负载条目在最小测试预算下，仍然保留着模型周期、流量、最高水位标记以及停顿计数器，这些参数适用于参考的 16 字节服务速率。对于具有八填充归属节点的系统而言，所有更大的向量预算都遵循相同的安排。这些存档的运行结果通过检查零读取信用导致的停顿来保持相同的不变性。可选的点文件标记了派生的工作负载行，并包含了相关控制信息。

该向量传输器使用对齐的 LMUL 8、4 和 1 的跨度，在 VLEN 为 256 和 512 的情况下使用。这些只读扫描功能每次可以处理 512 个打包的数据块，每个数据块对应 32 个权重值，并且采用 FP16 精度进行缩放处理。Q4_0 每个块占用 18 字节，而 Q8_0 则占用 34 字节。复制四个源组的内容，然后将它们存储到相关的目标存储中。该混合器为每个独立的存储单元发送两个加载组。已退休的存储单元可以被记录在一个存储记录中，从而释放其命令槽位，而其扇区身份则通过确认保持有效。如果存储记录已满，已捕获的存储单元则会在其槽位中等待。这两种存储工作负载都适合用作“脏缓存行”的待替换行。依赖指针机制会读取每缓存行中的八个字节的指针，并在两个向量宽度上同时进行一次读取操作。其循环次数在通道数量、 stripes 和每个固定服务假设下的信用预算方面是相同的。

该向量代理接收地址转换后的地址，使用通用的归属节点流预取器，并抽象出向量运算、前端调度以及 VRF 写回功能。它会对每个运行过程进行最后的清理操作。这 29 个标量工作负载使用存储的合成输入、密封的指令流、带有缓存准备的 VCU118 Linux 结构体，以及在 `scale_shift=5` 下的 DDR 基准测试循环。DDR MLP 循环还使用了 4 KiB 的 L1D 和 L2 缓存。每个存档的重放都涵盖了其已指令退休的结构体。在所有测试的几何结构下，每核心、每时钟通道 16 字节的情况下，所有 29 个平台在发射时都读取了缓存，并且其缓存和发射配置都是固定的。

80 周期读取-命中延迟是仿真的默认值（`frost_perf_model.py:176`）。标称写入延迟为 60 周期。读取和写入延迟的敏感性使用了 60/80/100 以及 45/60/75 个时钟周期，每个时钟周期对应 16 字节的数据。行命中率分别为 56.25%、75%和 93.75%。地址固定的样本会导致未命中情况额外产生 8 个周期延迟，并且使用相同的通道服务节奏。在 80 个周期的命中延迟下，命中率的变化使得平均延迟仅从 80.5 个周期变为 83.5 个周期。该实验采用固定服务模型来模拟延迟敏感性问题，并省略了行调度、银行冲突、周转和刷新等机制。

硬件比较涵盖了在一个 DDR 通道上进行的标量工作负载测试，以及使用八个归属节点的测试。他们使用了行为分析和 DDR4 端点进行测试。从记录的数据来看，DDR 通道上引脚的峰值读取占用率无法得到准确的数据。最接近的 DDR4 端点候选方案被排除在外。在 38 个捕获组中，至少有 27 个未命中了某个准确率限制，在 23 个周期中，性能偏差超过了 25%。该模型预测的流读取速度约为测量周期的 1.92–1.96 倍，复制速度约为测量周期的 1.38–1.57 倍。这里的每个交错结果，包括单通道结果，都是未经硬件交错比较的外推结果。[捕获约束](results/x3_copy_pair/README.md#calibration-boundary) [候选者准确性](results/memory_service_r6/acceptance.md)

## 12. 模型测试与校准范围

Fast Python Tests 任务会收集 `tests/test_perf*.py`，包括预测观察器的检查结果，以及 `tests/test_instruction_trace.py` 和 `tests/test_calibration_trace.py`。它们涵盖了模型不变量、确定性结果、跟踪契约、校准检查、内存通道服务、AXI 所有权、内核地址与依赖关系，以及控制器饱和问题。位于 `results/` 下的 JSON 文件是回归测试配置，并非独立的 RTL 验证文件。

```bash
./scripts/frost.py run pytest tests/test_perf*.py tests/test_instruction_trace.py \
    tests/test_calibration_trace.py -q -p no:cacheprovider
```

模型变更会修改存储的结果，并重新生成包含 `run`、`explore`、`sweep`、`selftest` 和 `audit` 的相应 JSON 文件。CoreMark 夹具使用种子值 11 和默认配置。探索与扫描夹具则使用其命令的默认设置。时钟字段在回归比较中被排除在外。

该模型测试将 `results/FROST_perf_model_report.md`、`results/coremark_optimization_report.md`、探索 JSON 文件以及 RTL 对齐审计报告逐字节与生成器输出进行比较。

加载量从 8 开始变化，L2 存储容量保持不变，L1D 在 8 个端点处也保持为 8。在一致性 RTL 中，第 0 个槽位用于处理头部存储和原子操作。第 1 到第 7 个槽位用于处理普通的加载缺失情况，并且还可以处理流提示或较晚的存储操作。 RTL 将插槽的编码与源类和端口类分开处理。该模型的四位 `{type, slot}` 容量检查适用于其本地 ID 抽象。

在 CoreMark 探索报告中，`Modeled cycles saved (%)` 表示通过合成基准周期数节省的周期数，并将结果以百分比形式表示。该探索 JSON 文件将这一数值存储在 `speedup_pct` 下。DDR 变体会改变假设的服务延迟。 48 个入口的 ROB 变体会改变模型的占用限制。一个包含 48 个入口的 RTL ROB 需要针对其指针进行深度特定的封装和完全检测。

CI 的 BRAM 比较需要来自同一仿真的两个数据流以及清单文件，其中包括保存在清单文件中的完整 UART 报告。UART、身份和计数器检查的描述在 [CI 中的校准检查](#calibration-check-in-ci) 中。`calibration/ci_baseline.json` 保留了测量数据以及具有 10%容差的数据流身份。在更新任何数据之前，`tools/refresh_baseline.py` 会先重新捕获并进行比较。在 BRAM 配置中，通过一次性的检查来校准这一工作负载。

[CI 基线](calibration/ci_baseline.json) 记录了 RTL 提交、二进制身份、事件计数、重放源哈希值以及已签名的内核间通信错误。另外的合成 `coremark` 工作负载仍保存在动态内存扫描中。

```bash
python3 perf-modeling/tools/run_calibration.py \
    --trace tests/calibration/coremark.jsonl \
    --instructions tests/calibration/coremark_instructions.jsonl.gz \
    --counters tests/calibration/coremark_counters.json \
    --manifest tests/calibration/coremark_manifest.json \
    --baseline perf-modeling/calibration/ci_baseline.json \
    --rtl-commit <capture-commit> --out tests/calibration/coremark_calibration.json
python3 perf-modeling/frost_perf_model.py run --workload coremark_bram \
    --instruction-trace tests/calibration/coremark_instructions.jsonl.gz \
    --config-file /tmp/ci-replay-config.json --out /tmp/coremark_replay.json
```

对于独立命令，将基线的 `model_config` 替换为 `/tmp/ci-replay-config.json`，并将 `soc.` 字段嵌套在 `soc` 之下。例如，`"soc.local_turnaround_cycles": 1` 变为 `"soc": {"local_turnaround_cycles": 1}`。CI 会在 RTL 发生变化时重新捕获预测结果。独立重放则使用录制的预测结果。通用的重放和合成扫描使用它们自己的默认设置。

### L1D 命中路径 RTL 校准

`results/l1d_hit_path/calibration.json` 记录了在固定的 `frost` 镜像中，于 `4d2a20a3` 上模拟的加载微内核（Verilator 5.052，cocotb 2.1.0）。代码从 BRAM 执行，数据来自缓存的 DDR。链节跨越 16 个节点，每个节点之间间隔 4 KiB，因此它们在 512 个元素的 L0 中的 dwords 别名保持不变，而它们的 sectors 则保留在 L1D 中。每条链需要加载两次，所测量的体包含 512 个加载项，这些加载项分布在一条、两条或四条独立的链上。随机加载使用 1,024 个预先确定的 8 字节地址，这些地址分布在 16 KiB 的内存中，种子值为 12345，然后测量第三次加载的结果。该模型使用相同的地址和依赖关系、热指令获取以及 L1D 内容，并且使用 RTL 的 512 个 L0 寄存器和 8 个 L2 寄存器进行填充。

循环窗口从第一个到最后一个 MEM_RS 加载操作开始，不包括初始化和最终清理阶段。单链跟踪设置了路径的延迟时间，链级并发和随机加载则用于检查最终的吞吐量。

| 内核 | 加载 | RTL 周期 | 模型周期 | 模型/ RTL 减 1 |
|---|---:|---:|---:|---:|
| 依赖链 | 512 | 4,599 | 4,599 | 0.0% |
| 两条链条 | 512 | 2,296 | 2,296 | 0.0% |
| 四链 | 512 | 1,146 | 1,146 | 0.0% |
| 随机的 16 KiB 加载项 | 1,024 | 1,325 | 1,090 | -17.7% |

所有 3,421 个采样到的 RTL 流水线节点都命中了路径，包括预热阶段，这些节点在 L1D 到达后四周期内完成其调度。前三个窗口中没有 L0 节点命中，随机窗口则同时包含了 L0 和 L1D 节点的命中情况，从而揭示了模型现有的单周期 L0 调度以及近似的流水线调度情况。其残差仍是一个明确的极限值，经过校准的 L1D 阶段并未进行调整以适应该值。单元测试保留了三个测量的链跨度、影子操作、端口拒绝、读取槽信用、填充可见性以及重放功能。此外，还测试了替换写入排序和流报告排序功能。

BRAM CoreMark 的 L1D 校准捕获中包含 223,556 个具有匹配 CRC 的标记，其计时窗口为 223,549 个周期，还有 226,801 个已退休的微操作。此捕获发生在 PD 中插槽 2 标记方向覆盖功能出现之前。该 CI 模型的工作负载包含 3,219 个周期和 3,128 个已退休的微操作（IPC 为 0.9717），其数值与捕获到的 RTL IPC 相差 4.22%，这些数值是在二进制限定的重放校准之前得到的历史数据。

## 13. 板卡校准数据集

该数据集包含了平台的各项测量数据以及相关模型配置信息。`tools/board_calibration.py` 负责运行 `board_workloads.py` 中的循环体，并为 L1D 和 L2 预加载与所有核心无关的数据，除了 `l2_chase`。每个内核都会设定脏帧的比例以及预热所占的比例。在那位成员退休之后，稳态窗口开始计时。标记为 `fit` 的点代表了原始的延迟校准值。`--fit` 会再次搜索那些延迟值，而 `--set FIELD=JSON` 则会覆盖一个用于灵敏度研究的配置字段。

```bash
./scripts/frost.py run python3 perf-modeling/tools/board_calibration.py \
    --data-set perf-modeling/results/vcu118_sync10i \
    --out perf-modeling/results/vcu118_sync10i/calibration.json
```

该数据集的创建时间早于 L1D 加载路径。其配置明确禁用了该加载路径，并保留了之前缓存的加载阶段（`l1d_request_cycles=0`、`l1d_response_cycles=1`、`l1d_return_cycles=0`），用于仅针对控制器进行的比较，这些数字并不用于校准当前的加载路径。预测包括经过修正的待替换行的写回顺序以及归属节点的时钟预取节奏。

`results/vcu118_sync10i/` 将自身的平台配置和原始测量参考值记录在 `manifest.json` 中，解析后的数据则存储在 `measurements.json` 中。所使用的 Linux 目标系统采用了 2:1 的 CPU 与归属节点时钟比例。该模型使用了八个归属节点填充、`l2_clock_cycles=2` 用于预取代理，并且标签阶段按照时钟比例进行了缩放。当 L1D 执行普通填充操作时，八个 CPU 周期的端点释放计时器开始计时。该配置保留了存档数据以及 DDR 的延迟信息。DDR 的延迟是根据特定的转换算法进行拟合的，其中可能包含地址转换的额外成本。

| 基准测试 | 开发板 | 默认 (`origin/main`) | 选择式加入 `measured_ddr` (`115/81`) | 基线角色 | 角色配置 |
|---|---:|---:|---:|---|---|
| 顺序 8 字节读取 | 132.2 MB/s | 129.7 MB/s (-1.93%) | 137.8 MB/s (+4.22%) | 预测 | 顽固分子，坚持己见的人 |
| 16 步法 B | 209.4 MB/s | 249.9 MB/s (+19.34%) | 207.0 MB/s (-1.12%) | 预测 | 顽固分子，坚持己见的人 |
| 32 位 stride | 327.5 MB/s | 462.3 MB/s (+41.16%) | 280.6 MB/s (-14.32%) | 预测 | 顽固分子，坚持己见的人 |
| Stride 64 B 架构 | 518.1 MB/s | 524.2 MB/s (+1.18%) | 505.1 MB/s (-2.52%) | 预测 | 顽固分子，坚持己见的人 |
| 128 位 stride | 1108.0 MB/s | 868.2 MB/s (-21.64%) | 1107.1 MB/s (-0.08%) | 预测 | 校准界限（`rd=115`） |
| 顺序 8 字节写入 | 97.7 MB/s | 100.5 MB/s (+2.90%) | 95.9 MB/s (-1.86%) | 预测 | 顽固分子，坚持己见的人 |
| memcpy | 172.3 MB/s | 94.1 MB/s (-45.36%) | 162.3 MB/s (-5.82%) | 预测 | 顽固分子，坚持己见的人 |
| 内存设置 | 97.6 MB/s | 100.5 MB/s (+3.00%) | 95.9 MB/s (-1.77%) | 预测 | 顽固分子，坚持己见的人 |
| DRAM 追逐 | 818.6 ns | 820.2 纳秒（+0.20%） | 720.2 纳秒（-12.02%） | 适合 | 顽固分子，坚持己见的人 |
| L2 链 | 181.9 ns | 182.0 纳秒（+0.07%） | 184.0 纳秒（+1.15%） | 适合 | 继承的 L2 适配 |

该表使用已归档的 [DDR 性能评估](results/measured_ddr_profile/evaluation.json)。后续的 L2 索引哈希会更改扫描计数器和源指纹。流提示、召回控制器、一致性归属节点、全线存储，以及实验性的 DDR 和 DMA 机制都是可选的。存储预取默认是启用的。

在自愿参与评估中，`dram_chase` 每加载一次就会下降 98.42 纳秒，低于基准测试的结果（-12.02%，超出了其 5.20%的预算限制）。未建模的地址转换可能是导致这一现象的原因。在历史上的 `699b7068` 固定延迟 RTL 控制方案中，`copy_steady_h2` 在 L80 和 L160 时，`read_steady_h2` 在 L80 时均出现了超过 5%的循环误差。 [内存残留数据](docs/memory_residuals.md) 提供了配置、预算和调度信息。

```bash
mkdir -p tests/calibration
results_dir=$(mktemp -d tests/calibration/board-memory.XXXXXX)
./scripts/frost.py run python3 perf-modeling/tools/residual_study.py \
    --data-set perf-modeling/results/vcu118_sync10i \
    --out "$results_dir/residual_study.json"
./scripts/frost.py run python3 perf-modeling/tools/measured_ddr_evaluation.py \
    --out "$results_dir/measured_ddr_evaluation.json"
```

### 归属节点查找校准

“归属节点”命令需要能够访问 Git 历史记录的 checkout 功能，以便能够在容器中导出选定的 RTL 版本。

独立的捕获操作会创建所选修订版本的归属节点和 RAM，并将其存放在一个新的目录中。当数组中包含 `coherence_l2_index.svh` 时，驱动程序会从同一修订版本中将其提取出来，并将提取出的包含目录提供给 Verilator。如果缺少必要的头文件，则捕获操作会失败。在检查了所报告的提交以及所有 12 个查找延迟和 11 个启动间隔之后，驱动程序会发布 JSON 文件。该 JSON 文件包含了分阶段输入的 SHA-256 摘要。

历史性的 `699b7068` 捕获需要每个查找操作进行五次循环。当前的主要源集使用相同的 1 KiB UltraRAM 数组，需要四次循环，并且标签读取需要三次循环。请给出所测量版本的预期循环次数。这些命令将 JSON 文件保存在 checkout 中的 `sim_build/` 目录下。

```bash
./scripts/frost.py run python3 perf-modeling/tools/capture_home_lookup.py \
    --rtl-commit 699b7068 --expected-interval 5 --out sim_build/home_lookup.json
./scripts/frost.py run python3 perf-modeling/tools/capture_home_lookup.py \
    --rtl-commit origin/main --expected-interval 4 --out sim_build/home_lookup_main.json
```

要检查两个源集，请将 `FROST_LOOKUP_CALIBRATION_REV` 设置为当前的四周期 RTL 版本，并在 frost 镜像中运行 opt-in 驱动测试。

```bash
FROST_LOOKUP_CALIBRATION_REV=origin/main \
    ./scripts/frost.py run bash -c \
    'cd tests && make clean && pytest -m cocotb test_capture_home_lookup.py'
```

### 已测量的差异和待处理事项

- **副本吞吐量。** 在 148 个周期的读写输入下，启用缓存和归属节点配置下，每缓存行复制操作多消耗 34.678 个周期。将输入值改为 115 和 81 后，每行的周期消耗减少了 25.494 个周期。剩余每行的 9.184 个周期未分配用途。历史性的固定延迟 RTL 探测将归属节点和 L1D 调度差异作为候选对象进行识别。
- **周期性 DMA。** X3 在两次读取过程中分别增加了 8.20%和 8.28%的循环时间，而在第二次读取过程中则增加了 1.06%的循环时间。预取暂停次数与总循环时间的中位数比例在 8.68%到 9.46%之间。暂停计数器还包含了超出定时间隔内的工作时间。固件中断绑定在所有窗口中的中位数为 0.165%，每个内核的最大中位数为 0.219%。[成对比较](results/memory_service_r6/acceptance.md#pair-and-dma-ratios) 表明模型低估了读取惩罚的影响。
- **DDR 服务。** X3 的读写计数间隔分别为 53.010 和 33.973 周期。减去 RTL 控制偏移量 12 和 5 后，得到参数估计值分别为 41.010 和 28.973。它们的比值 0.70649 用于提供 VCU118 的写入参数。测量的单银行延迟比插值得到的固定延迟控制方案高出 0.342 个周期/加载。`Ddr4Service` 曲线显示，在半周期门控之外，该数值分别为 41.717 和 29.635 个周期，并预测单银行对比度为零。
- 本地 BRAM 服务需要两个周期。CI 在端口占用之外增加了八个周期，以保留所测量的十个周期依赖的别名追踪，这些中间流水线阶段的布局仍然保持大致不变。
- 合成工作负载保留了与单周期相关的 L0 命中抽象。二进制限制的 BRAM 重放使用了测量到的与三周期相关的路径。

### 内存捕获内核

`capture_workloads.py` 与 `sw/apps/copy_pair` 和 `sw/apps/dram_timing` 具有相同的特性：物理区域、缩放方式、不透明零追踪依赖关系、未缩放的行偏移量、行排列以及七个加载组。`build_capture` 负责处理一个窗口的操作。`build_preparation(ProgramBuilder, name, shift)` 则负责返回指定的准备阶段。在同一层次结构上执行每个阶段的 `operations` 操作，并在下一个阶段之前清空存储队列、未命中记录、填充数据以及 DDR 写入操作，仅执行指令退休是不够的。L2 处理流程从清理初始化开始，然后进行热处理。后半部分包括缓存初始化和前半部分的操作，每个阶段之后都伴随着缓存的清空。可执行文件还会在这两个阶段之间读取计数器，这些计数器存储在不同的窗口中，且缓存内容会被保留下来，而不是形成一个连续的流。不要在一个操作列表中将准备工作和测量工作合并在一起，也不要使用充满脏缓存行的检查表。七 Banks 组和单 Banks 组在每次 Banks 访问时都会改变行，同时保留七个不同的 L1 集合和唯一的缓存行。 `dma_schedule` 描述了每个窗口的单次传输或周期性流量，以及必须执行的最终中止/排空操作。周期性流量每 131,072 个周期使用 2,048 字节的突发传输，从而以较少的中断次数保持之前的平均字节传输速率。突发的形状是工作负载的一部分。每个窗口至少需要一次中断，且拒绝启动次数为零。恢复操作的截止时间总和必须低于窗口时间的 0.5%，且最高不超过 `interrupts × 131072` 周期的 0.4%。第二个门限则是基于中断次数所代表的整个周期来计算的。请参阅程序的 README 文件，了解制定此计划的具体原因。该周期性可执行文件现在报告了一个固件恢复截止时间，标记为 `CAPTURE_DUTY`。其检查点及计数功能也包含在了所测量的工作负载中。早期的仅包含 `isr_cycles` 的可执行文件无法建立本地的全中断职责。重复组用于分隔不同的观测方法。`tools/memory_service_replay.py` 通过可选的 `CoherentDma` 适配器执行这些调度，其中包括对缺失的 L1D 扇区和通过 C/U 的归属节点的必要探测。使用不相交的 CPU 和 DMA 缓冲区。该模型在服务时间检查每个 DMA 扇区，如果 L1D 将其存储在有效的缓存行、存储记录、写回或活动端点中，则会引发错误。捕获内核使用代表性的操作，并省略了刷新采样器的 CSR 括号和直方图更新。对于指令级比较，需要收集同一窗口中的指令流和事件数据。[独立副本对比](results/memory_service_r6/README.md) 提供了一个来自仿真的示例。

`DdrConfig.write_latency_cycles` 独立选择行为控制器的写入响应服务。`None` 作为默认选项，使用 `latency_cycles` 并保留现有的配置。这两个字段都不会被这些工作负载生成器所适配。全线路和直接内存访问规则测试通过了，但它们的端到端准确性仍取决于记录的验收标准。
