# CoreMark 前端校准

CI 会重新执行已退休的 BRAM 指令流，同时保留从该二进制文件中获取的地址、依赖关系和预测结果。签名检查的结果为 `model IPC / RTL IPC - 1`，其上限为 **10%**。当退休次数相同时，结果为 `RTL cycles / model cycles - 1`。 [基线](../calibration/ci_baseline.json) 记录了二进制数据、流数据、模型来源以及测量到的事件总数。这些数字是对特定捕获情况的证明。每次 CI 运行都会与自己的 RTL 窗口进行比较。

## 解读捕获内容

在比较 IPC 之前，先对比一下指令退休的计数以及二进制身份。UART 上显示的计时器所显示的间隔略有不同。为了根据功能的不同来安排指令的循环，需要将指令流与每个指令退休事件的两个槽位进行对齐。将最后一次指令退休以来的时间间隔分配给在该边缘退休的第一个 PC。同一边缘上的第二个 PC 贡献的循环数为零。使用相应的 ELF 符号对 PC 进行分组。这样可以覆盖整个时间窗口，并将工作分配给被调用方。

指令在 ROB 头部等待的时间包括生产者延迟、发射争用以及结果总线的延迟。在固定的数据流上改变一种机制，可以显示出这种重放对变化的敏感性。例如，只有当依赖操作能够在那个边缘处发射时，转发才会对依赖操作有益。将循环与头部未准备好的加载进行比较，与单独的 CoreMark 配置文件中的 `Head wait MEM load` 计数器进行比较。该配置文件有自己的计数器窗口。相位和等待的比较是诊断工具。CI 门决定了总 IPC。

## 标量时序与 RTL 源

行号指的是 RTL 修订版本 `9787f7463`。CPU 源代码位于 [`hw/rtl/cpu_and_mem/cpu`](../../hw/rtl/cpu_and_mem/cpu/) 下。[`test_perf_model.py`](../../tests/test_perf_model.py) 中的 `test_scalar_replay_matches_elaborated_cpu` 在 Verilator 中实现了 `platform_top`，且缓存的 DDR 层处于禁用状态。该测试读取平台的“正常内存”设置，并跟随 hart 到取指、解码队列、分派、调度器、指令退休、乘法以及内存实例。它会将解析出的深度、端口计数和选定的参数与 CI 配置以及以下规则进行比较。它还检查存储器的开关是否处于配对状态、是否能够提前恢复、加载时是否启动以及准备工作是否完成，同时还检查了无载波的乘法操作和本地存储器的处理。整数处理单元必须跟踪写回提示，而乘法操作和内存结果适配器则必须拥有直接授权。 hart 会覆盖解码后的队列深度，因此测试会单独检查裸 CPU 的默认设置。详细检查会读取选定的参数和接口。定向重放测试会针对模型验证时间假设。

| 操作 | 执行深度 | 无竞争地进行寄存广播的选择 |
|---|---:|---:|
| 整数算术逻辑单元 | 0 | 2 |
| MUL | 4 | 6 |
| MULH, MULHSU, MULHU | 6 | 8 |
| MULW | 1 | 3 |
| CLMUL, CLMULH, CLMULR | 1 | 3 |

选择阶段先于第二阶段启动，相差一个边缘，产品通过一条已经寄存的公共数据总线（CDB）进行传输。产品的深度分别为 `LowMulDepth`、`MulPipeDepth`、`WordMulDepth` 和 `ClMulDepth`，其中 `int_muldiv_shim.sv` 为最大值。处理器在 `u_muldiv_shim` 中选择低产品节点和短字路径。无进位路径则沿着 `riscv_pkg::ClMulTwoStage` 进行。如果结果槽位空闲，Replay 允许在每个周期进行多次发射。在间隔之后，电台可以额外停顿一个周期。例如，在进行一次 MUL 和一次 MULW 之后，空闲的发射阶段可以保留较短的操作码，并延迟新的 MULH 的发射，即使其结果槽位空闲也是如此。直接产品会绕过结果 FIFO（`int_muldiv_shim.sv`、`DIRECT_MUL`）。已授予的产品可以在广播之前将整数消费者唤醒一个周期。

| 机制 | 重放规则 | RTL 源码 |
|---|---|---|
| 派尔德恩 | 每对设备对应一个控制器。如果一个条件语句能够确保，当 F0 和 PD 预测出现异常时，该顺序伙伴仍然能够存活下来，那么就可以继续执行该语句。 | `if_stage.sv` 2546–2571, `pd_stage.sv` 715–720 |
| 分配 | 接受整个已解码的指令包，以应对已经寄存的资源可用性。即使当 rd 等于 rs 时，配对的 LD 仍然可以读取 ADDI 的 rd,rs,0。ADD rd,x0,rs 则需要不同的 rd 和 rs。 | `dispatch.sv` 893–958 和 1488–1490，`cpu_ooo.sv` 1571–1626 和 3655–3697 |
| 资源 | 四个已解码的指令包，32 个 ROB 条目，12 个检查点，16 个 INT 指令，4 个 MUL 指令和 8 个 MEM 指令包条目，CI 中还有 8 个加载操作和 16 个存储操作。 | `riscv_pkg.sv` 3150–3190 |
| 整数发射 | 端口 0 优先选择最旧的就绪分支，然后是最旧的就绪指令。端口 1 则选择所有 16 个插槽中最旧的其他非分支就绪状态。受限窗口使用索引顺序。 | `tomasulo_wrapper.sv` 3352–3369, `reservation_station.sv` 25–31, 107–114, 3397–3400 以及 5694–5695 |
| 算术逻辑单元转发 | 这两个第二阶段算术逻辑单元都可以将 INT、MUL 和 MEM 操作分派到当前的发射端。未命中的发射不会保留旁路后的操作数。在分派过程中发生的已完成的但仍在使用的重命名需要寄存修复。 | `reservation_station.sv` 155–168 以及 1931–1943，`tomasulo_wrapper.sv` 3337–3340，3546–3557，4096–4106 以及 4696–4720 |
| CDB 压力 | 在 MUL、MEM、ALU、ALU2 操作中，最多可回填两个结果。空阶段可以在保留的结果之后进行回填。驻留写入器需要在适配器中有空间。条件分支不需要任何额外的处理。ALU2 按顺序保存两个结果，每次回填时只发送其中一个结果。如果端口 1 没有数据包，且写入操作不是 JALR 操作，那么端口 0 可以借用一个空闲的 ALU2 插槽。 | `cdb_arbiter.sv` 20–23, `tomasulo_wrapper.sv`, `int_rs_port0_admit_ready`, `int_rs_fu_ready_2` 和 `alu_result_via_alu2` |
| 初步结果 | 一个空闲的寄存通道可以接收加载到 INT 和 MUL 中的数据。MEM 有一个第三阶段的发射令牌。当没有数据占用标签路径时，INT 可以使用空闲的通道 1 来进行乘法运算。缓冲的 BRAM 存储不会产生精确的完成时间。 | `cpu_ooo.sv` 3096, `tomasulo_wrapper.sv` 3119, 3661–3668, 3733–3748 和 3774–3804, `store_queue.sv` 1229–1234, 1260 和 1319–1325 |
| 分支 | JAL 在分配阶段完成。条件性分支在没有 CDB 授权的情况下得到解决。在 T 时刻的选择阶段在 T+1 时刻执行，在 T+2 时刻进行重定向。重定向以及随后的部分冲刷会阻塞新的发射和分派。只有重定向阶段处于第二阶段。在部分冲刷过程中，存活的 ALU 结果可能会被破坏。 | `dispatch.sv` 31–33, `reservation_station.sv` 1940–1943, `early_misprediction_recovery.sv` 21–27, 241–286 以及 303–304 |
| 指令退休 | 最多有两条可以退休的指令，包括被正确预测的跳转指令。串行指令和预测错误会阻止这种情况的发生。 | `reorder_buffer.sv` 385, 962–975, 1015–1043 以及 1235–1239 |

### 本地内存时序

常规的 BRAM 指令提供器有 256 条直接线路，每条线路包含 32 字节（`cpu_top/frost_hart.sv` 27, 71 以及 `hw/rtl` 下的 739–746）。两个奇偶校验插槽使用 AXI ID 34 和 35。经寄存的查找会检查两个字。填充信息在重定向后仍然有效，而代次则会丢弃过时的发布信息。窄型本地端口需要两个周期来完成加载操作，而宽型读取则需要七个周期。此外，响应握手过程还会增加一个周转周期（`soc_top/soc_top.sv` 1627–1628 和 1732–1787）。对于依赖性的 BRAM 别名操作，每次加载需要十个周期来完成，其中在端口外进行的操作需要八个周期。而一个驻留的依赖性操作则只需要三个周期即可完成。 L0 包含 512 个双字（`riscv_pkg.sv` 1797）。

**存储排水口。** 数据使用 AXI 标识 32。在 T 时刻进行无冲突的写入操作时，BRAM 会在 T+2 时刻作出响应。主设备会寄存该响应，而适配器会发出写入完成的信号，从而在 T+4 时刻释放 SQ 条目。在响应下一个请求时，允许一个边缘用于回复，同时为 fabrics 的待处理寄存器以及 AXI 地址寄存器各分配一个。下一个数据请求可以在 T+5 时发射。这些请求共享同一个物理端口，并使用不同的 ID。请参考 `hw/rtl/cpu_top` 下的 `cpu_uncached_adapter.sv` 115–137 和 191，`cpu_memory_fabric.sv` 211–267，以及 `cpu_axi_master.sv` 170–178、212–227 和 267–308。

**地址和数据。** 存储站选择最空闲的存储位置。存储选择需要两个操作数，但地址路径在每个分派位置中独立跟踪基址寄存器。在分派过程中，准备好的基址会到达下一个边缘的 SQ 位置。一个处于运行状态且已完成的存储设备，在索引修复过程中需要额外的支持。一个等待中的存储设备可以使用已经寄存的 CDB 以及保留的存储槽。如果发射过程中出现了数据丢失的情况，存储设备会重新提供该地址。请参阅 `tomasulo_wrapper.sv` 4091、5035 以及 5342–5418，以及 `sq_early_addr_pipeline.sv` 18–44 和 238–330。

**加载探测。** 在 T 时刻的选择为 T+1 时刻的地址传输和 T+2 时刻的查找准备了排除项。这两个组分别独立地比较位[6:3]和{8:7,5:4}。如果任何一个组都没有匹配项，那么加载操作可以跳过 SQ 扫描。未知地址则同时匹配这两个组。不同的存储可以提供这两种匹配方式。一种可能的匹配方式需要额外支付一个边缘费用，即使是在误报的情况下也是如此。已承诺的存储会一直参与直到完成。检查会等待所有较早的地址。只有最年轻的重叠存储需要有效数据，并且必须覆盖所有请求的字节以进行转发。部分匹配则等待处理。参见 `lq_sq_exclusion`、`load_queue.sv` 3131–3179 和 4650–4739，以及 `sq_forwarding_unit.sv` 245–281 和 373–383。

**L0 更新。** 低三个标签位与双字索引进行异或运算。如果存储未命中，则可以进行完全对齐的存储操作，如果存储部分命中，则会对已命中的情况进行更新。延迟更新会采用下一个传输拍，从而抑制两个传输拍上的未命中情况（`lq_l0_cache.sv` 45–68, 260–305 和 562–597）。 `l0_misses` 计数器统计在 L0 以下接受的加载请求。背压重试有各自的计数器。

### 重放限制

使用仿真来确定硬件更改的尺寸、优先级或批准方案。两次回放结果之间的差异并不能证明硬件更换所带来的好处。在一项针对这种方法的测试中，预测到的增益约为 RTL 实际测量值的三倍。 10%的 IPC 检查未命中率可能会漏掉几个百分点的回归情况。就本次测试而言，如果 RTL 周期增加 5%，IPC 错误率将从+0.69%上升到+5.72%，如果减少 5%，则错误率将降至−4.35%。这两种情况都能通过测试。校准仅适用于仅使用块 RAM 的 CoreMark 指标。

循环和单元的结果属于诊断信息。重新播放的加载次数分别为 3,040 次整数 ROB-head 等待和 4,580 次在 RTL 中的等待（低了 33.6%），16,860 次加载等待和 17,219 次等待（低了 2.08%），以及 200 次存储等待和 812 次等待（低了 75.4%）。第二个列表搜索循环，`list_find_inf`（`0x1a58`–`0x1a68`），需要 11,682 次重放循环，而 RTL 中则需要 12,097 次重放循环（减少了 415 次循环，即 3.43%，较低）。

Replay 从零开始执行，并遵循架构路径。它等待已记录的 F0、PD，并执行相关决策，同时忽略未命中的分支以及它们对缓存的影响。统计来自指令流的重定向次数。聚合的未命中分支计数器会采样提交恢复过程（`verif/cocotb_tests/calibration_trace.py` 61 和 478–479）。预测因子的更改需要重新捕获数据。

Replay 使用 8 字节的窗口进行扫描，且无需行结束保护。它按照程序的顺序扫描加载操作，从而简化 LQ 仲裁、适配器缓冲以及指令退休后第一个请求的竞争。这 8 个周期在 BRAM 端口之外的位置是近似的。该跟踪记录中缺少用于除法操作的操作数值。

## 捕获与复制

指令记录器将原始字节绑定到可执行的 ELF `PT_LOAD` 段，从扩展指令中解码操作数，跟踪预热过程中的提交槽位，并通过接受的已解码指令包将预测注释与 ROB 分配对齐。该记录器包括停止 PC 提交功能，并会在后续周期中停止采样。即使经过数十万次调用后，`DONE` 之后，快速窗口测试仍可以验证这一点。

真实的程序 CI 片段能够在一个仿真中捕获事件、计数器、清单以及压缩后的指令。对于独立的捕获，存储库包装器会清理固定镜像中的仿真构建。在重现特定运行过程时，应使用与作业相同的启动种子。

```bash
commit=$(git rev-parse HEAD)
FROST_GIT_COMMIT="$commit" FROST_COCOTB_MEM_CONFIG=bram \
FROST_CALIBRATION_TEST=coremark \
FROST_CALIBRATION_TRACE_PATH=tests/calibration/coremark.jsonl \
FROST_CALIBRATION_COUNTERS_PATH=tests/calibration/coremark_counters.json \
FROST_CALIBRATION_MANIFEST_PATH=tests/calibration/coremark_manifest.json \
FROST_INSTRUCTION_TRACE_PATH=tests/calibration/coremark_instructions.jsonl.gz \
./scripts/frost.py pytest \
  -m 'cocotb and cocotb_real_program and not coremark_pro' \
  -k '[coremark] or [coremark_profile]' -v --durations=0

./scripts/frost.py run python3 perf-modeling/tools/run_calibration.py \
  --trace tests/calibration/coremark.jsonl \
  --instructions tests/calibration/coremark_instructions.jsonl.gz \
  --counters tests/calibration/coremark_counters.json \
  --manifest tests/calibration/coremark_manifest.json \
  --baseline perf-modeling/calibration/ci_baseline.json \
  --rtl-commit "$commit" --out tests/calibration/coremark_calibration.json
```

仅在经过对比验证后添加 `--refresh`，以更新存储的数据和源哈希值。基线值不会替代对流的重新播放。[存档对比](../results/coremark_bram_calibration/same_capture_comparison.json) 及其 [清单](../results/coremark_bram_calibration/manifest.json) 分别描述了其记录的 RTL 和源代码版本。合成 DDR 压力工作负载使用独立的配置默认值。
