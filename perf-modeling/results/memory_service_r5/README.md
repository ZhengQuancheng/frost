# 全线存储与受限内存服务

**已阻塞，未重新调整默认设置。** 可选的完整路径与所接受的冷写计数相匹配，每 8,192 行读取一次数据。该候选方案还包含了基于测量得到的探测/暂停规则的连贯 DMA 操作，以及明确的存储服务假设。端到端门控与机制测试是分开进行的。请参阅 [每一次比较](acceptance.md) 和 [当前剩余审计任务](../../docs/memory_residuals.md)。

## 证据

- `rtl_probe.patch` / `rtl_probe.json`: L1D 掩码、收集/配对等待、兄弟节点排除、双节点安装以及归属节点的 GetMZero 分配在 `816a109e9` 中。所有 11 个 `coherence_full_line_pressure` 测试均通过。计数包括它们各自的复位次数，而不是一个性能窗口内的次数。
- `dma_probe.patch` / `dma_probe.json`: 全线仪器监测加上驻留 DMA 决策、探测、回复、更新和授予观察。所有 11 个测试均通过，328 个读取决策和 15 个写入决策包含 343 次探测握手。虽然捕获适配器明确只支持与 CPU 缓冲区不冲突的缓冲区，但较慢的脏扇区观测仍然被保留。
- `fit_trials.json` 保留了探索阶段的八次试验及其来源标识。`endpoint_fit.json` 选取最大端点误差最小的方案，未使用应用程序的运行周期数。最终采集时使用最终版本的源代码重新评估这两个均值，两者均未通过舍入来达到通过标准。为便于追溯，筛选输入保留了探索阶段的配置。重放时读取其中的 `fit.parameters` 和 `configuration.l2_data_cycles`。`captures.json` 记录了每个留出样本实际采用的配置。
- `fit_seed.json`: 独立约束的 R/W 种子观测数据，以及四点匹配 RTL 归属节点检测灵敏度。所选的十周期数据结果显示，L80 L2 追踪的观测周期分别为 63,570 和 64,627 次（-1.64%）。
- `captures.json`: 候选配置、源与测量标识、端点适配历史记录、已执行的/已释放的准备工作，以及所有 36 种不同的标量捕获体。所接受的收购包含 38 个组，因为另外两个随机的 DRAM 追踪也出现在其他应用中，这些重复的对象并非独立的额外模型执行。`captures_streams.json`、`captures_dma.json` 和 `captures_remaining.json` 保留了已完成的批次。它们的合并源、配置和输入身份是一致的，`execution_batches` 记录了它们的内容哈希值。
- `acceptance.json` / `acceptance.md`：端点含义、每次流量/周期失败、复制对、连续/周期性 DMA 比率、行/库对比、采样尾部限制、历史 RTL 矩阵以及所有已发布的上限值。
- `model_validation.json`：十种历史性的 `699b7068` 控制项，其 DDR 设置被故意固定，存储功能也被禁用。
- `traffic_witness.json`: 最终被删除的本地大小写入见证数据，仅包含一个读取操作，且没有任何剩余的存储、填充或所有权记录。
- `instruction_order.json`: 捕获的汇编代码标识/顺序以及标量操作次数，说明了为什么这些代码体不是指令重放。
- `bram_calibration.json`: 二进制限定的重放次数仍为 190,556 次，且满足其不变的 10%IPC 容忍度。
- `checks.json`: 命令、结果代码、日志/来源标识以及处理情况。

所接受的输入集为 [R4 档案](../x3_copy_pair/README.md)。所有 190 个合格的窗口及其五个运行门保持不变。读写端点目标分别为 41.00984 和 28.97302 周期，这些数值是根据占用槽位计数器以及匹配的 RTL 边界得出的。固定组件仅适用于那些特定的参数，行、总线方向和刷新设置则来自生成的配置。应用程序周期或 DMA 效果都不会选择合适的参数。在评估之前，适配的半周期平均门值就已经被固定下来了。如果尝试失败，这些失败记录仍然会显示出来。有限搜索并不能证明没有其他端点参数能够匹配目标，独立的保留调度和尾部阈值方法同样无法成功。

可选的 DDR 实现是一种开放行、共享总线的抽象方式。它省略了完整的 ACT/列命令调度以及未记录的队列/批处理或刷新/延期策略。标量结构体还省略了采样 CSR 括号、直方图更新以及中断指令。端点直方图无法验证原生采样加载直方图。没有引入抖动或内核乘数来掩盖这些差异。该模型仍然受到其历史限制以及归属节点/控制器的限制。

## 繁殖

使用位于 `6e006ad68` 的模型 checkout，并从其根目录运行，使用仓库中的镜像。该 checkout 中的板工具会使用可选的流、召回和连贯的归属节点设置来进行这些比较。将输出文件保存在 checkout 目录下，以便后续调用可以读取它们。退出零点意味着报告已经编写完成。请阅读 `acceptance.json` 以获取门控结果。

```sh
mkdir -p tests/calibration
results_dir=$(mktemp -d tests/calibration/full-line-service.XXXXXX)
./scripts/frost.py run python3 perf-modeling/tools/memory_service_replay.py \
  --fit --parameters perf-modeling/results/memory_service_r5/fit_seed.json \
  --out "$results_dir/service-captures.json"
./scripts/frost.py run python3 perf-modeling/tools/lookahead_validation.py \
  --out "$results_dir/lookahead-validation.json"
./scripts/frost.py run python3 perf-modeling/tools/board_calibration.py \
  --data-set perf-modeling/results/vcu118_sync10i --out "$results_dir/calibration.json"
./scripts/frost.py run python3 perf-modeling/tools/residual_study.py \
  --data-set perf-modeling/results/vcu118_sync10i --out "$results_dir/residual-study.json"
./scripts/frost.py run python3 perf-modeling/tools/memory_service_report.py \
  --captures "$results_dir/service-captures.json" --rtl "$results_dir/lookahead-validation.json" \
  --study "$results_dir/residual-study.json" --out "$results_dir/acceptance.json" \
  --markdown "$results_dir/acceptance.md"
./scripts/frost.py run python3 -m pytest \
  tests/test_perf_full_line.py tests/test_perf_service_replay.py
./scripts/frost.py run python3 perf-modeling/tools/memory_service_calibration.py \
  --store-witness --full-line-stores --shift 0 --latencies 41 \
  --out "$results_dir/full-line-traffic.json"
```

最终的模型套件通过了所有 346 项测试，而追踪套件也通过了这两项测试。完整的快速套件最初报告了 5,235 次通过，以及两次源身份失效的情况。在重新运行二进制重放和数值研究，并刷新其身份之后，两个失败的测试在完整的模型套件重新运行中都通过了。最初的全套测试失败记录仍然被记录为 1，检查记录中没有删除任何失败或容忍情况。

历史验证结果为 1，因为有三项比较的超过比例超过了 5%。为了在不重新拟合的情况下重新执行保留的服务参数，请将 `--fit` 和种子路径替换为指向 `captures.json` 的 `--parameters`。

要重现任一探测，请在 `816a109e98801dbb7272e49db90393d74bf5ffe4` 处使用独立的分离工作树，应用相应的补丁到 `git apply --unidiff-zero`，然后在 `./scripts/frost.py cocotb coherence_full_line_pressure` 处运行仿真。分别将每个补丁独立地应用到未经过处理的源代码中，DMA 补丁已经包含了完整的探测功能。仿真前，包装程序会清理 `tests/`。 JSON 记录保留了源代码、镜像、日志信息、测试结果以及阶段计数。用于模型修改的源代码树中不包含任何探测级的 RTL 编辑内容。

这两个快速套件命令是：

```sh
./scripts/frost.py run python3 -m pytest tests \
  -m "not cocotb and not synthesis and not formal and not slow" -q -p no:cacheprovider
./scripts/frost.py run python3 -m pytest perf-modeling/tests -q -p no:cacheprovider
./scripts/frost.py run pre-commit run --all-files
```
