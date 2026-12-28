# FROST 多基准 RTL 相关性报告

**平台基线**: FROST `platform_top.sv` (`cpu_top.sv` + `soc_top.sv`)\ **内存架构**: 单通道 512 位（64 字节）AXI4 主从接口，用于与 DDR 连接（`axi_behavioral_memory.sv`, `LATENCY=30`)\ **RTL 源提交**: `411dee2224700a3d9d325a4f2df8bcbe83a9bed5`\ **工具链**: Bootlin GCC 15.3.0（`riscv64-buildroot-linux-gnu 15.3.0`)\ **RTL 仿真器**: Verilator 5.052，附带 cocotb 1.9.2\

---

## 1. 执行摘要

该报告记录了在三个互补的基准工作负载上，对 Verilator RTL 进行周期精确度的测量结果，并对比了这些结果与架构性能模型（`perf-modeling/frost_perf_model.py`）之间的 CoreMark 每时钟周期性能差异：

1. **`coremark`**: 实际环境中的整数/状态机/指针/矩阵基准测试，包含编译器优化（PGO，`-O3 -funroll-loops`）。测试持续流水线的吞吐量、分支预测以及 L0/L1 缓存的局部性。
2. **`tomasulo_perf`**: 微架构定向基准测试，测量 14 个独立执行原语（依赖与非依赖的算术逻辑单元、乘法器流水线、存储转发、循环缓冲区、浮点运算以及原子操作）。
3. **`ddr_mlp_test`**: 内存级并行性(MLP)探测，用于测量并发的 L1D/L2 需求缺页、MSHR 分配以及单通道 512 位 AXI DDR 延迟隐藏。

存储的聚合 CoreMark 对比结果显示，对于不相等的工作，结果为 **+4.22% 性能提升差异**。Tomasulo 和 DDR MLP 校准记录总结了他们的 RTL 追踪结果。

---

## 2. 多基准测试相关性汇总表

| 基准测试 | RTL 周期 | 指令退休 | RTL IPC | 合成模型 IPC | IPC 差异 |
|---|---:|---:|---:|---:|---:|
| **`coremark`**（定时区域） | 239,452 | 234,317 | **0.9786** | **1.0199** | **+4.22%**（不等的工作） |
| **`tomasulo_perf`**（全套产品） | 487,313 | 175,025 | **0.3592** | — | — |
| **`ddr_mlp_test`**（完整运行） | 94,010 | 30,427 | **0.3237** | — | — |

---

## 3. 工作负载 1：CoreMark（计算与流水线稳态）

- **地面真实值 RTL 运行**:
  - 计时周期（运行 2）：`239,452` 个周期
  - 指令退休人数：234,317，或 **0.9786 IPC**。
  - 该控制台在单次迭代中经历了 239,459 次计时，这意味着每百万次循环大约会有 4.18 次迭代。这次单次迭代实际上是一个计时检查。
  - 双分派周期：35.5%（85,041 个周期），双提交周期：40.2%（96,191 个周期）
  - 提交误预测事件：411 起，约占每千次指令退休中的 1.75 起。这些计数器统计的是所有预测器和处理器的累计数据。
- **模型相关性**:
  - [`calibration.json`](coremark/calibration.json) 在 3,067 个周期中嵌入了 3,128 次指令退休操作（1.0199 IPC）。
  - 当前 [合成固定装置](coremark/model_coremark_output.json) 在 7,054 个周期中共有 9,328 次指令退休（1.3224 IPC）。[BRAM 指令重放](../README.md#calibration-check-in-ci) 对同等工作进行了比较。
- **关键架构特性模型**:
  1. **L0 数据缓存 (`lq_l0_cache.sv`)**: 模拟了提供 1 周期快速路径旁路功能的 256 字节直接映射缓存（`cache_hit_fast_path`）。
  2. **早期加载唤醒（`EARLY_LOAD_WAKEUP = 1`）**: 当一个已经寄存的 CDB 通道空闲时，一个不会引发故障的加载操作会提前一个周期唤醒一个依赖内存操作。整数消费者使用普通的依赖路径。

---

## 4. 工作负载 2：tomasulo_perf（孤立的微架构原语）

`tomasulo_perf` 执行了 14 个有指导的测试基准测试，以隔离那些能够隐藏无序延迟和流水线效应的各个基础技术：

```
============================================================
     TOMASULO PERFORMANCE MEASUREMENT
============================================================
  Bench 1: Dependent ADD chain (100 instrs)   -> Cycles: 216  Instrs: 103  IPC: 0.47
  Bench 2: Independent ADD chains (4x25 inst) -> Cycles: 98   Instrs: 106  IPC: 1.08
  Bench 3: Dependent MUL chain (50 instrs)    -> Cycles: 466  Instrs: 54   IPC: 0.11
  Bench 4: Independent MUL chains (4x12 inst) -> Cycles: 129  Instrs: 55   IPC: 0.42
  Bench 5: Mixed MUL+ADD (50 pairs)           -> Cycles: 466  Instrs: 106  IPC: 0.22
  Bench 6: Load-store pairs (50 pairs)        -> Cycles: 284  Instrs: 103  IPC: 0.36
  Bench 7: Branch loop (200 iters)            -> Cycles: 434  Instrs: 606  IPC: 1.39
  Bench 8 vs 9: FP FADD.D (dep vs indep)      -> Cycles: 1930 vs 1706 (FP unit serialized)
  Bench 14: Load + younger AMOADD.W           -> Cycles: 1587 Instrs: 308  IPC: 0.19
============================================================
```

### 定向测量

- 每次 ADD 测试会执行 100 次加法运算。四个独立的链需要 98 个周期来完成运算，而依赖链则需要 216 个周期，即周期比为 2.20×。这些周期的平均间隔分别为 1.08 和 0.48 个 IPC，其中包括设置时间和计数器读取时间。
- 依赖的 MUL 链在 50 次乘法操作上花费了 466 个周期（每次乘法操作需要 9.32 个周期）。四个独立的链在 48 次乘法操作上花费了 129 个周期（每次乘法操作需要 2.69 个周期），速率大约是前者的 3.47 倍。这些时间还包括初始化和计数器读取的时间。
- 该分支在 434 个周期内执行了 606 条指令，约实现了 1.396 的指令每周期吞吐量（IPC）。程序显示的 IPC 结果保留到小数点后两位。

---

## 5. 工作负载 3：ddr_mlp_test（内存级并行性 & DDR 重叠）

`ddr_mlp_test` 配置了 4 KiB 的 L1D 缓存和 4 KiB 的 L2 缓存，并扫描了 16 KiB 的区域（512 个缓存行），以在背压环境下测量内存并发性：

```
DDR memory-level-parallelism probe
==================================
independent loads: sum=0x000000000001ff00 cycles=7262  L1D misses=512 miss-cycles=21709 overlap-cycles=3341
pointer chase:     end=0                  cycles=18483 L1D misses=525 miss-cycles=9349  overlap-cycles=147
store burst:                              cycles=9253  L1D misses=506                   overlap-cycles=5496
<<PASS>>
```

### 内存子系统分析与验证
1. **内存级并行性（MLP）因素**:
   - 指针追踪过程耗费了 **18,483 次循环** 时间，通过加载前一个地址的结果来计算每个地址。该过程共记录了 147 个周期，期间至少有两次 L1D 缓存未命中。
   - 在 512 个扇区中，各个独立加载任务耗时 **7,262 个周期**，并记录了 3,341 个周期，其中至少有两次 L1D 缺失尚未解决。
2. **AXI 总线握手**:
   - 整个跟踪记录中，所有客户端共进行了 2,476 次读取和 2,967 次写入操作，其中缓存读取次数为 1,907 次，缓存写入次数为 481 次。测试平台记录了 6 次 AR 停顿周期，而 AW 停顿周期则为零。跟踪中的 `bytes` 字段记录了每次请求的 64 字节总线宽度。

---

## 6. 记录的主机吞吐量

| 运行 RTL 代码 | 记录的执行时间 | 模拟周期/次 |
|---|---:|---:|
| `tomasulo_perf` | 306.881 s | 1,587 |
| `ddr_mlp_test` | 54.252 s | 1,732 |

该存档的 CoreMark RTL 清单在其执行过程中没有记录任何执行时间。当前的合成 CoreMark 测试工具在主机上执行 9,328 次操作，共记录了 65,678 个模拟周期。

---

## 7. 以 `perf-modeling/` 格式归档的交付成果

| 文件 | 说明 |
|---|---|
| `perf-modeling/frost_perf_model.py` | 架构模型。发射扫描 ROB 中存储最久未解决的存储，然后比较每个候选加载与该存储的 ID。 |
| `perf-modeling/results/coremark/` | 定时跟踪、流水线计数器、具有周期边界的清单以及聚合比较。 |
| `perf-modeling/results/tomasulo_perf/` | 完整的运行跟踪和计数器。清单记录了内存镜像哈希值和持续时间，其中两个边界周期都被设置为零。 |
| `perf-modeling/results/ddr_mlp_test/` | 完整的 `ddr_mlp_timed.jsonl` 运行及计数器。清单中记录了内存镜像哈希值及运行时长，两者的边界周期均被设置为零。 |
| `perf-modeling/traces/coremark_head5k.jsonl` | 5,000 条记录，包括头部信息（315 kB）。 |
| `perf-modeling/traces/tomasulo_perf_head5k.jsonl` | 5,001 条记录，包括头部信息（320 kB）。 |
| `perf-modeling/traces/ddr_mlp_head5k.jsonl` | 5,001 条记录，包括头部信息（320 kB）。 |
| `perf-modeling/results/coremark_optimization_report.md` | 合成 CoreMark 灵敏度研究。其分类阈值指出了 ROB 现象，在模型参考运行过程中，ROB 导致分派任务停顿了 762 个周期。 |
