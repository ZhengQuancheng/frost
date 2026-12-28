# X3 捕获审计与内存服务限制

该目录中包含了 PR #677 X3 捕获审计结果（`audit.json`、`duty_validation.json`、`image_identity.json`），以及从 160 个合格的非周期性窗口和 30 个经过修正的周期性 DMA 窗口中得到的内存服务校准输入数据（`manifest.json`、`measurements.jsonl`、`refresh_samples.json`、`service_calibration.json`、`model_validation.json`、`historical_service_bound.json`、`checks.json`）。

---

## X3 捕获审计

该会话使用了硬件/软件版本 `816a109e98801dbb7272e49db90393d74bf5ffe4`，并且在记录的 CPU 时钟时刻启用了性能分析计数器。保留的镜像的 SHA-256 哈希值为 `cb3721740ac176e4b74a2ab1b255190707c43e1a696a3a026ec191e2001956c1`，对保存的镜像进行独立读取后，结果与之一致。时钟配置为 MT40A1G16RC-062E，ROW_COLUMN_BANK，一等级，一个存储组，两个存储单元，72 个数据/ECC 位，且启用了 ECC 功能。所有十二份运行前/运行后/ECC 报告均无错误。原始的实现方案和时钟配置报告被保留在操作员会话中。

源日志和可执行文件仍保存在操作员的原始 `perfcapture_u08/runs` 目录中。`audit.json` 使用 SHA-256 算法对每个保留的输入进行绑定。将 `session_dir` 设置为相对于仓库根目录的会话路径，以便容器能够读取它。然后运行审计操作。

```sh
mkdir -p tests/calibration
results_dir=$(mktemp -d tests/calibration/x3-capture-audit.XXXXXX)
./scripts/frost.py run python3 perf-modeling/tools/audit_capture_session.py \
  "$session_dir" --out "$results_dir/capture-audit.json"
```

审计人员重新解析原始的 UART 数据，将其与保存的测量结果进行比较，检查与清单中记录的哈希值是否一致，并比较入口点以及所有加载的段，包括权限和 BSS 扩展区。每个应用程序的五个 ELF 文件在元数据上有所不同，但执行的加载程序是相同的。它还检查保存的 DDR IP 哈希值、ECC 报告以及五次运行分析的结果。

### 为什么初始会话返回了 4

在 cocotb 中，`CAPTURE_ISR` 仅由 `CaptureServiceMonitor` 发出。它监控处理器的 PC 值以及相邻的指令退休信号，并将观察到的计数和周期范围添加到仿真日志中。固件并未产生这样的记录：其 `isr_cycles` 字段在编译器序言之后开始，在编译器结尾和 MRET 之前结束。存在 141 个硬件计数器，没有一个计数器显示了这种每次中断后的指令退休结构。一般的冲刷和提交停顿计数器并不能替代所有的数据写入、保存和恢复操作的成本。

因此，解析器为每次五次运行中的所有六个周期性窗口都保留了 `periodic_duty_valid=null`。最终结果中恰好有 30 个未测量的项目，没有测量到的门故障，也没有重复请求。退出 4 是较早程序中的仅采集例外情况，它从未建立原生周期性职责。那 30 行数据仍被排除在定期校准之外。

### 初始会话中保留的数据

所有十次执行都通过了功能检查，生成了包含所有 141 个计数器的有序 framing-2 记录，并且通过了要求的重复检查。160 个非周期性窗口（125 个 copy_pair 和 35 个 dram_timing）能够独立通过分析门。连续 DMA 在每个窗口结束时都处于忙碌状态，拒绝启动的次数为零，写回占用积分的顺序符合预期。所有刷新捕获都保留了 16,384 个直方图样本，且没有溢出情况，同时保留了 4,096 个有序的增量。在所有五次运行中，直方图模式均为 88 个周期。 0 到 105 的缓存计数器仍然包含设置信息，仅用于诊断目的，缓存计数器、HPM 以及接口使用规定的严格时间窗口。

以下选定的中位数中，加载的加载周期以每 64 字节线路为单位，追逐的循环周期以每次跳跃为单位，其他 DRAM 内核的加载周期也以每加载为单位。追逐的结果是一种端到端的服务，而不是可以直接复制到 `DdrConfig.latency_cycles` 中的数值。

| 应用程序 | 内核 | 中位周期 | 传播 | Cycles/unit | 预取份额 | 平均写入响应时间 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| copy_pair | copy_steady_h1 | 5,560,329 | 0.1376% | 84.8439 | 32.064% | 33.718 |
| copy_pair | copy_steady_h2 | 5,582,042 | 0.0783% | 85.1752 | 24.792% | 33.714 |
| copy_pair | read_steady_h1 | 2,957,301 | 0.6539% | 45.1248 | 58.572% | — |
| copy_pair | read_steady_h2 | 2,952,135 | 0.2902% | 45.0460 | 58.562% | — |
| copy_pair | stride16 | 2,607,016 | 0.5473% | 39.7799 | 71.535% | — |
| copy_pair | stride32 | 2,006,988 | 0.1058% | 30.6242 | 51.897% | — |
| copy_pair | write_steady_h1 | 2,558,767 | 0.0125% | 39.0437 | 0.000% | 33.930 |
| copy_pair | write_steady_h2 | 2,573,990 | 0.0007% | 39.2760 | 0.000% | 33.952 |
| dram_timing | chase_dram | 1,280,728 | 0.0586% | 78.1694 | 0.000% | — |
| dram_timing | chase_dram_dirty | 1,281,615 | 0.0514% | 78.2236 | 0.000% | 33.121 |
| dram_timing | one_bank | 452,539 | 0.0130% | 27.6275 | 0.000% | — |
| dram_timing | refresh_samples | 1,727,007 | 0.0779% | 105.4081 | 0.000% | — |
| dram_timing | row_conflicts | 1,156,907 | 0.0074% | 70.6120 | 0.000% | — |
| dram_timing | row_hits | 1,083,844 | 0.0056% | 66.1526 | 0.000% | — |
| dram_timing | seven_banks | 435,803 | 0.0158% | 26.6058 | 0.000% | — |

每个内核的完整表格以及来源标识都存储在 `audit.json` 中。五次相同的执行满足 1%的追踪要求和 2%的吞吐量分布限制。无论是缺失的周期性观测数据，还是整个会话范围内的退出 4，都不会将这些独立的记录转变为失败的测量结果。

<a id="periodic-duty-repair-and-qualification"></a>

### 定期维护与鉴定

修复后的固件在返回被中断的内核后，会通过检查点打印出每个预定定时器截止时间的 `CAPTURE_DUTY` 边界。进入延迟、存储队列排水、保存/恢复、MRET 以及返回恢复操作都发生在该区间内。在指令退休之前进行的常规检查会使约束保守。一个周期/时间区间会检查固定的时钟偏移。在仿真中的每个窗口内，观察到的指令退休周期总数必须符合固件中的限制，并且中断计数也要匹配。累积的固件占用量必须低于窗口大小的 0.5%，且最多不超过 `interrupts × 131072` 周期数的 0.4%。后者是相对于窗口平均值而言的。检查点指令属于周期性工作负载的一部分。

遵循 [精确的重新运行程序](../../../sw/apps/copy_pair/rerun_periodic.md)：进行五次仅周期性执行的操作，屏蔽 `0x080`，移位 0，使用 R5 软件 SHA，并采用已识别的现有镜像。最终检查的退出值必须为 0。旧的完整会话文件保持不变，新的周期性序列则单独保存。 `duty_validation.json` 记录了已完成的资格认证和来源身份信息。

在延迟为 38、80 和 160 时，经过缩放后的执行结果通过了这些检查。仅重新解析可执行文件的 UART 线路也通过了职责门控的测试。下方的每中断周期最大次数是在每个延迟下最大的平均窗口值。

| 延迟 | 最大窗口平均值（周期/中断） | 最大窗口 duty | 最大稳定负载 | 针对 0.5%的最低储备 |
| --- | ---: | ---: | ---: | ---: |
| 38 | 297.600 | 0.2130% | 0.2271% | 54.59% |
| 80 | 323.000 | 0.2329% | 0.2464% | 50.71% |
| 160 | 299.667 | 0.2142% | 0.2286% | 54.27% |

最短的 L38 步长窗口包含一个中断。所有窗口的起始值均为零。调度周期仍为每 131,072 个周期 2,048 字节，严格的 0.5%窗口门限和 0.4%的稳定资格门限保持不变。六个非周期性程序选择在修复前后加载的段是相同的。

---

## 内存服务捕获约束

这 190 个窗口的数据集（初始会话中有 160 个非周期性窗口，以及来自 `1e9dcafc03f551b114af126bd32395842e745cd4` 的 30 个修正后的周期性 DMA 窗口）为可选的完整线路、DMA 和 DDR4 实验提供了独立的内存服务约束条件。历史 RTL 代码和回归状态在 [剩余审计](../../docs/memory_residuals.md) 中仍然可见。没有默认配置发生更改，也没有对每个内核进行修正。

### 输入与来源

- `manifest.json`：硬件和程序的修订版本、源代码哈希值、生成的 DDR 配置信息、可执行/汇编/捕获/ECC 标识，以及被接受的与被排除的窗口数量。CPU 单元使用记录的周期作为计算单位。所有比较都使用周期作为单位，而不会使用其他平台的时钟。
- `measurements.jsonl`: 共有 190 个被接受的窗口，每一条原始 PAIR 记录以及计数器数据，还有完整的处理器职责记录。每个 38 个应用程序/内核组对应有五次执行记录。原本的 30 个周期性窗口被明确排除在外，只有经过修正后的替代窗口才被记录在这个文件中。输入资格状态及排除原因保持不变。
- `refresh_samples.json`: 五个完整的直方图以及有序的样本前缀。
- `service_calibration.json`: 由计数器派生的端点估计值，每个内核的中位数/范围，所有配对和 DMA 比率，行/银行对比，刷新尾部，以及在三种服务延迟下的耗尽模型事务计数见证。
- `model_validation.json`: 重新执行所有十次历史 RTL 比较。
- `historical_service_bound.json`: 使用合并后的源身份条件性历史回归边界的重新运行。
- `checks.json`：命令、源/输出标识、软件检查以及未改变的历史残差。数值验收结果和软件检查的结果是分开的。

硬件版本为 `816a109e98801dbb7272e49db90393d74bf5ffe4`。修正后的周期性程序为 `1e9dcafc03f551b114af126bd32395842e745cd4`。所接受的非周期性观测数据来自第一次采集的数据，而非同一输入文件中被替换的周期性观测数据。所有 15 份每次执行后的 ECC 报告均无问题。文件哈希值能够保留文件的来源信息，而无需导入生成的 IP 地址。

<a id="calibration-boundary"></a>

### 校准边界

仿真中，匹配源序列仿真控制将填充位占用情况标记为 `DDR_MODEL_LATENCY + 12`，除了零/一占用位的边界边缘。写回控制将发送位占用情况标记为 `DDR_MODEL_LATENCY + 5`。计数器 120 表示填充位占用情况，计数器 134 表示写回位占用情况，计数器 117 则统计已接受的写操作次数。这两种占用情况都不会被默默地视为控制器的延迟参数。

这种纯粹的随机追踪过程会给出一个读取参数 **41.00984**，而读取-写入操作则会产生 **28.97302** 和 `Wr/Rd = 0.70649` 这两个参数。rounded 后的行为型 RTL 输入值分别为 41 和 29。该校准过程中并未使用应用程序的吞吐量目标。这些是正确配置模型时的约束条件，并非对构造函数默认值的更改。

报告中提到的 L38/L80 仿真明确是一种控制计算。它不是新的仿真、流水线预测，也不是对不同的读写参数的验证。原始控制方式同样具有这两种延迟。

### 繁殖

使用 `737ae11c6` 中的模型检查来重现这些比较。该版本的默认板模型启用了流提示、召回功能，以及归属节点功能，并且 `memcpy` 的预计读写速度为 139.7 MB/s。恢复后的默认版本预计读写速度为 94.1 MB/s。从历史 checkout 的根目录开始，在仓库镜像内运行。

```sh
mkdir -p tests/calibration
results_dir=$(mktemp -d tests/calibration/x3-service.XXXXXX)
python3 perf-modeling/tools/memory_service_calibration.py \
  --store-witness --out "$results_dir/service_calibration.json"
python3 perf-modeling/tools/lookahead_validation.py \
  --out "$results_dir/model_validation.json"
python3 perf-modeling/tools/board_calibration.py \
  --data-set perf-modeling/results/vcu118_sync10i --out "$results_dir/calibration.json"
python3 perf-modeling/tools/residual_study.py \
  --data-set perf-modeling/results/vcu118_sync10i --out "$results_dir/residual_study.json"
python3 perf-modeling/tools/schedule_bound.py \
  perf-modeling/results/l1d_lookahead_r3/schedule_L80_stream.json \
  perf-modeling/results/l1d_lookahead_r3/schedule_L160_copy.json \
  --out "$results_dir/historical_service_bound.json"
python3 -m pytest tests/test_perf_memory_service.py
```

历史性的 RTL 验证故意在三个比较结果超过 5%时退出，以 1 作为退出值。成功的服务分析会编写约束条件，退出值为零并不意味着流水线通过了验证。测量到的全线路写入操作中，最多只有一条读取操作跨越 8,192 条线路，而 R4 模型在每条写入线路后大约会获取一条内存线路的数据。可选的全线路路径能够再现一条读取操作的情况，可选的同轴 DMA 和 DDR4 服务配置文件在其端到端接受门上保持开启状态。
