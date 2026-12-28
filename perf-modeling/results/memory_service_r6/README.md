# 复制来源信息与独立实验

[副本分析](gap_audit.md) 部分提供了历史对比和预算信息。[验收报告](acceptance.md) 部分比较了原生五分中位数与模型预测结果，并描述了未能达到的指标以及模型的局限性。底层的 [捕获窗口](../x3_copy_pair/measurements.jsonl) 部分则展示了各个运行的结果。

## 输入与范围

- `copy_pair_instructions.jsonl.gz` 是已退休的、未发生变化的指令流，该指令流已由 [捕获清单](../capture_simulation/manifest.json) 的 `instruction_capture` 条目标识。其 SHA-256 哈希值为 `edb8c56fc7a98153cbc3f363365dfb1903f869ec8211ad99ff1f8e9ea80227c6`。源库存数据以 `cf4736435` 为根节点，记录的跟踪头部的未知版本被保留下来，并未被默默地替换为另一个提交记录。跟踪头部的内容仍然保留为 `memory_tier=bram`。该重放使用 BRAM 进行取指操作，并将观察到的源/目标操作数地址（`0x82200000` / `0x82600000`）通过缓存的 DDR 层次结构进行路由。
- `copy_pair.jsonl.gz` 包含被压缩且未经修改的伴随聚合事件。未压缩的摘要为 `e6d7438e291d8f99a75026dba722836263436577f97bfb8fea17c89b0cd61e7b`，同样保存在该清单文件中。在运行之前，重放功能会对比 `instruction_reference.json` 中的该摘要、循环范围、指令退休总数、请求/回复计数以及只读流量。
- 该参考文件是一个独立的 64 KiB 副本：共执行了 88,207 次循环操作，其中 43,019 条指令已退休，还有 1,554 次 DDR 读取操作以及一次本地指令请求。该数据与分组副本的清理测量结果分开统计。没有使用分组窗口周期计数或流量计数器来进行替代统计。
- `instruction_attribution.json` 记录了八项条件性实验、它们的输入和来源、配置信息、指令退休/耗尽计数器以及流水线/前端统计信息。四种指令表示方式在有无全线分配的情况下运行。所有系统都使用现有的已执行/已释放的准备工作，相同的缓存几何结构，归属节点设置，以及恒定的 DDR 输入为 80。十周期归属节点数据设置来自单独的 R5 L2 追踪控制，没有复制结果选择该设置。空的初始 CPU 队列/L0 以及驻留代码只是近似值，这并非对整个捕获的初始状态的完整重建。读取观察器恢复了由 SoC 的 DDR 解码器移除的物理基础，并区分了源端和目的端的流量。每个区域的指令退休量必须等于端点读取计数器的值。将其相加后，所有八种情况下，每个周期内的指令退休/排水计数器和流水线结果保持不变。
- `model_validation.json`、`residual_study.json` 和 `calibration.json` 是仓库中三个历史对比脚本的重新执行结果。它们的数值预测与 R5 的结果一致，包括所有失败情况。
- `acceptance.json` 将归档文件中的门控规则应用于历史运行数据，并保留原有的预测结果。记录的运行数据验证了捕获结果以及源代码的哈希值，这些验证结果在 `ba8c789a3` 阶段完成。
- `gap_audit.json` 增加了每行的周期数、条件性指令交互、模型控制以及明确的非归属关系。其生成器会验证源身份以及独立的 DDR 配置文件的身份是否与保留的候选配置一致。零退出意味着生成报告，而不是数值上的接受。
- `rule_scope.json` 记录了在 `699b7068` 和 `816a109e9` 处的源摘要以及协议/端口令牌数量。在历史协议和 L1D 中未发现有零次出现的情况，这表明 GetMZero 和 PREFETCH_PORT 无法解释该目标的剩余情况。这些计数并非动态执行过程中的测量值。
- `checks.json` 记录了验证命令和结果。软件测试结果与失败的准确性检查结果分开保存。

## 独立选项

`configs/l1d_full_line_experiment.json` 仅选择全线选项，`configs/ddr4_service_experiment.json` 仅选择保留的实验性 DDR 字段。路径相对于 `perf-modeling/` 确定。其他设置的加载构造函数默认值保持不变。它们并不构成被认可的校准后的配置，而仅使用 DDR 选项并不能完全还原原始候选者的缓存/归属节点/工作负载设置。默认的构造函数以及历史校准配置保持不变。

该协议测试了加载公共选项以及执行不完整且相互冲突的获取操作。一个独立的本地大小见证者用于验证 1/8,192 的读取次数是否与接受的观察结果一致。服务测试独立加载了这两种选项，并通过选定的端点执行请求。

## 繁殖

使用位于 `ba8c789a3` 的模型校验点，该点包含保留的捕获数据。开发板工具使用带有流提示、召回项和连贯归属节点的存档模型。间隙工具会检查原始预测哈希值，因此后续的实现会拒绝那些被保留的预测。使用仓库镜像从历史检出的根目录开始运行。对于超出容忍度的行，固定延迟比较会返回错误码 1。

```sh
mkdir -p tests/calibration
results_dir=$(mktemp -d tests/calibration/copy-attribution.XXXXXX)
./scripts/frost.py run python3 perf-modeling/tools/copy_instruction_attribution.py \
  --instructions perf-modeling/results/memory_service_r6/copy_pair_instructions.jsonl.gz \
  --events perf-modeling/results/memory_service_r6/copy_pair.jsonl.gz \
  --reference perf-modeling/results/memory_service_r6/instruction_reference.json \
  --out "$results_dir/instruction-attribution.json"
./scripts/frost.py run python3 perf-modeling/tools/lookahead_validation.py \
  --out "$results_dir/model-validation.json"
./scripts/frost.py run python3 perf-modeling/tools/residual_study.py \
  --data-set perf-modeling/results/vcu118_sync10i --out "$results_dir/residual-study.json"
./scripts/frost.py run python3 perf-modeling/tools/board_calibration.py \
  --data-set perf-modeling/results/vcu118_sync10i --out "$results_dir/calibration.json"
./scripts/frost.py run python3 perf-modeling/tools/u08_gap_audit.py \
  --study "$results_dir/residual-study.json" --rtl "$results_dir/model-validation.json" \
  --instructions "$results_dir/instruction-attribution.json" \
  --out "$results_dir/gap-audit.json" --markdown "$results_dir/gap-audit.md"
./scripts/frost.py run python3 perf-modeling/tools/memory_service_report.py \
  --captures perf-modeling/results/memory_service_r5/captures.json \
  --rtl "$results_dir/model-validation.json" --study "$results_dir/residual-study.json" \
  --out "$results_dir/acceptance.json" --markdown "$results_dir/acceptance.md"
./scripts/frost.py run python3 -m pytest tests/test_perf_full_line.py \
  tests/test_perf_service_replay.py -q
FROST_VEC_PERF_BASE=6e006ad685f7c5ce3c2f6a03b0a5ccf77d03a189 ./scripts/frost.py check
```

该独立归因工具故意使用现有的指令、标量执行和前端实现。其模型反事实差异不得数值上转移到较早的 Linux 目标系统上。不会引入任何模型乘数、端点重新拟合或容差变化。

存档的表格使用的是早期研究的绝对残差，再加上五个百分点。当前的验收工具则使用恢复的 VCU118 默认研究作为上限值。差距工具仍然从 `memory_service_r5/acceptance.json` 读取早期的上限值。

完整的根快速套件报告了 5,238 次传递，以及一次向量历史记录失败：其隐式的 `origin/main` 基础现在包含了未合并的向量基线添加内容。R6 没有对任何向量基线、异常或检查文件进行任何修改。上述显式 predecessor 使用了 CI 的 push-predecessor 语义，所有 37 个向量历史测试都通过了。整个套件的失败以及此次针对性的解决方案都保留在 `checks.json` 中，没有声称能够完全重新运行整个套件。单独的跟踪套件以及所有 347 个模型/跟踪测试都通过了。
