# 本地可达性诊断

使用这些任务来检查哪些输入会影响结果的生成。明确选择一个目标。例如，从仓库根目录运行。

```sh
./scripts/frost.py formal --target bridge_address --task reuse_cover
./scripts/frost.py formal --target bridge_address --task bmc --verbose
```

第一条命令会查找具有重复身份的第二次授权。第二次授权允许使用已失效的地址，但可能会失败 `p_grant_address`。在移除输入授权后，对独立组件的反例表明调用者负有义务。在将问题视为硬件故障之前，请先检查实际的生产者。

本地文件混合了积极的证据、故意排除的痕迹以及在调用者约定之外进行的检查。它们保留了正常的求解器退出状态。[约定内 CI 案例](../README.md#in-contract-witnesses) 运行是单独进行的。除非有约束条件或固定的连接完全排除了该事件，否则未触及的覆盖仅在其范围内具有证据价值。单独的覆盖并不能保证安全性。需要单独执行相应的安全任务。

| 诊断目标 | 匹配回归任务 | 问题 |
| --- | --- | --- |
| `lq_identity:bmc` | `load_queue:bmc_core_config_amo`, `load_queue:bmc_core_config_queue` | 如果预发射的标签与选定的候选标签不同会怎样？ |
| `lq_holders` | `coherent_cpu:coh_lq_reg_sector_prove` | 加载操作能否与另一个预加载操作重叠，或者使探测动作发生？持有者能否进行交换，缓存的 ID 在匹配的情况下返回，而冲刷操作是否会导致两种加载操作中的任何一种发生？ |
| `sector_mask` | `vec_sector:prove_lemmas_{ff,stride}` 以及相关的掩码、控制项与数值任务 | 所有 85 个检查点是否仍然有效？第 0 位、第 1 位、第 2 位和第 16 位仍然空闲。原始参考文档仍然期望第一个元素处于活动状态。 |
| `store_walk_clients` | `vec_unit_prepare:store_walk_bmc` | 哪些客户端会请求并使用端口 4？它们在认证绑定下是否能够进行竞争、延迟操作或遇到无效情况？ |
| `head_grant` | `vec_head_mmu:run_hold_prove` | 第二个索引是否可能在头部不匹配的情况下失去其授予权，并在重新匹配后重新获得该权限？两个元素的覆盖驱动程序会保留授予权不变。 |
| `head_cancellation` | `vec_head_prepare:prepare_bmc` | 取消的页表遍历请求是否会延迟回复？回复是否会遇到无效情况？或者是否有未缓存的备选方案能够获得端口？ |
| `vmu_data` | `vec_vmu_ctx:route_bmc`, `route_v512_bmc`, `ctx_fast_bmc`, `err_fast_bmc` | 修改后的非零字节能否到达存储单元，即使在覆盖之后也是如此？能否在停顿期间进行恢复，或者在存储单元等待时导致加载失败？ |
| `fp_owners` | `vec_fp_mem_overlap:queue_bmc` | 该队列能否检测到超出第一个寄存器的冲突、掩码依赖、另一个读取器、在浮点运算写入过程中的收集操作，以及冲刷或升级过程中的错误？ |
| `array_lane` | `coherence_array_equiv:coh_array_equiv_bmc` 及其 BRAM、UltraRAM 以及 Hit-Port 数据任务 | 在部分写入之后进行的保留命中，是否真的能够实现数据比较？被启用的作业会选择一个跟踪常量字节，并且需要有一个不同的写入邻居。 |
| `pd_operands:backing_bmc` | `pd_backing_redirect:bmc` | 槽 1 中的前解码位 24 到 20 是否与指令不一致？是否需要使用 `a_slot1_rs2` 来修正这种情况？ |
| `pd_operands:pd_source_bmc` | `pd_id_slot2_redirect:pd_id_slot2_bmc` | 当 `a_slot2_rs2` 不再限制 IF 的 24 到 20 位时，Can Slot 2 的 early rs2 是否会与指令产生冲突？ |
| `csr_enables` | `csr_file:bmc` | 当移除这三个使能条件时，陷入的条目是否仍有可能导致与陷入决策不一致？ |
| `bridge_address` | `coherence_control:coh_reader_prove`, `coh_ingress_prove` | 早期读者是否依赖于归属节点返回正确的地址？受限的桥接是否可以重复使用同一身份，以及 DMA 是否可以执行写操作？ |

两个 `pd_operands` 任务和 `lq_identity:bmc` 任务分别移除一个断言，并在匹配模型中保留所有断言和覆盖项。加载队列检查会移除 `a_preissue_candidate_tag`，并使用 AMO 之前的总数和队列分割后的数据。如果计数不匹配，则会在求解器生成反例之前停止准备工作。在 `tests/test_run_formal.py` 中运行 `test_local_diagnostic_property_counts`，以比较不使用求解器的脚本。

VMU 路由见证分别要求转发触发条件和存储总线上的正确字节。字节和宽字节见证使用有序加载方式。拒绝读取和错误见证与明确选择的 `ctx_fast_bmc` 和 `err_fast_bmc` 模型相匹配。该覆盖情况会监视加载 1 和存储 2，并跟踪加载 0 对相同字节的更早写入操作。这样可以保持“无干预写入者”的约定。在深度 16 处使用 `overwrite_cover`，在深度 24 处将 `overwrite_long_cover` 与 `route_long_bmc` 配对使用。较长的存储要求三个完全对齐的 v8 跨度，以及从字节零开始的搜索。其安全组件保留了所有路由输入的范围。单独的 `overwrite_program_cover` 和 `overwrite_program_bmc` 在 36 个周期内重复实现相同的 v8 目标，采用 eager 服务模式，使用不同的存储页面，且没有竞争读取器。他们让初始字节、响应数据以及写保持释放时间保持空闲状态。这 41 条路径检查包括较早的写入者身份，当两个加载器拥有相同的寄存器时。

已经寄存的 [`vmu_forwarding`](../vmu_forwarding.sby) 程序现在以 18 步的速度达到了覆盖目标。它使用了与 `overwrite_long_cover` 相同的命令和监控字节，只是增加了一些调度限制。每个跟踪记录也是实现 24 帧目标的一个示例。下面的历史时间记录了最初的直接搜索过程。预定的对加载操作使无限制的 `route_long_bmc` 保持开放状态。该搜索持续 24 帧，期间启用了早期加载、快速周转和步幅跨度功能。而 16 帧的 `vec_vmu_ctx:route_bmc` 则使用有序加载方式，且所有三个选项均被关闭。

在 [参赛者](../../tests/test_run_formal.py) 中的 `LOCAL_FORMAL_TARGETS` 列出了本地文件和任务。它们与 [主要套件](../README.md) 共享运行器的定义检查以及工件验证功能。这些文件和任务不会被纳入 pytest 的参数化、持续集成结果的重用、默认的 CLI 运行，以及简单的 `--task` 过滤器中。可以使用 `--list-targets` 来查看这两个列表。

## 输入约定与度量界限

FP 队列模型排除了 v0 依赖性、头读、刷新以及响应错误。这四个因素使得 `fixed_inputs_cover` 成为一个负控制因素。`owner_cover` 还要求在第一寄存器之外发生冲突。四个 32 位元素填充一个 128 位寄存器，因此清除其某个位后，不会影响到后续的寄存器。在步骤 12 中，搜索超时了。独立的收集见证程序保留了这些限制。

在 `array_lane:nolane_cover` 中，通道在步骤 13 时达到了该状态，但 `DATA_BYTE=-1` 使得比较无效。启用的局部搜索会选择一个符号字节。CI 分别检查了块 RAM 的通道 0 和 31、UltraRAM 的通道 5 以及 hit-port 的通道 0。

四个 BMC 移除了一个调用者保证。早期的桥接在步骤 4 时释放 `a_home_grant_address` 并失败 `p_grant_address`。两个 PD 任务分别释放 `a_slot1_rs2` 和 `a_slot2_rs2`。加载队列释放 `a_preissue_candidate_tag`。在之前的#1116 之前的#1111 运行过程中，最后三次断言在模型准备阶段停止了（`ERROR (count)`，退出代码 16，在解决之前）：Yosys 统计了 84、100 和 257 条针对脚本引脚的断言，分别耗时 0.895677495 秒/88,162,304 字节，3.255331323 秒/186,359,808 字节，以及 13.460361059 秒/475,545,600 字节。在#1112 中，#1116 更新了这些引脚的断言/覆盖范围，分别为 84/26、100/34 和 258/44（在#1112 中增加了 `p_sq_exclude_disjoint_byte`）。所有三个修复的脚本都已完成准备工作，并在第 2 步生成了 Boolector 反例：`FAIL (assertion)`（退出代码 2）。对于 `backing_bmc` 生成了 `pd_stage.p_slot1_bits24_20_match_instruction`，对于 `pd_source_bmc` 生成了 `pd_id_slot2_redirect_formal.u_pd_stage.p_formal_slot2_dir_redirect_is_its_branch` 和 `pd_id_slot2_redirect_formal.u_pd_stage.p_slot2_early_rs2_matches_instruction`，对于 `lq_identity:bmc` 则生成了 `load_queue._witness_.check_assert_load_queue_sv_1621_22631`。

无约束的 VMU 覆盖方案在步骤 0 到 15 之间没有达成任何目标。深度为 24 的覆盖方案在达到步骤 22 时就已经超出了外部限制。ABC 在深度为 24 的安全运行中报告了第 13 帧的情况。两个结果仍然悬而未决。有向程序的步骤 24 既不在搜索范围内，也超出了搜索范围。

表格记录了直接的 SBY 墙秒数以及容器 `memory.peak` 的字节数，2026-12-21 当天每个固定容器上有一个任务。该步骤是最后达到的覆盖点，或者是失败的断言。省略号表示没有记录。外部限制条件为：约定内任务为 119.5 秒，之前的阴性对照实验为 75 秒，而三个#1116 实验则限制为 180 秒。CI 预算记录使用了独立的 pytest 调用。

| 本地任务 | 善良 | 深度 | 结果 | 步骤 | 秒数 | 峰值字节数 |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| `fp_owners:owner_cover` | 排除 | 20 | 超时 | - | 75.031499478 | 599,982,080 |
| `fp_owners:fixed_inputs_cover` | 排除 | 20 | 未成功 | - | 31.217567958 | 606,121,984 |
| `fp_owners:gather_cover` | 约定 | 20 | 通过 | 14 | 47.389949751 | 640,888,832 |
| `vmu_data:byte_cover` | 约定 | 16 | 通过 | 13 | 22.751052627 | 519,049,216 |
| `vmu_data:wide_byte_cover` | 约定 | 15 | 通过 | 13 | 68.181183846 | 1,566,666,752 |
| `vmu_data:denied_cover` | 约定 | 18 | 通过 | 7 | 5.129697563 | 134,615,040 |
| `vmu_data:overwrite_cover` | 约定 | 16 | 未成功 | - | 37.996429927 | 726,949,888 |
| `vmu_data:overwrite_long_cover` | 约定 | 24 | 超时 | - | 119.525327147 | 1,742,544,896 |
| `vmu_data:route_long_bmc` | 约定 | 24 | 超时 | - | 119.589531565 | 981,823,488 |
| `vmu_data:overwrite_program_cover` | 约定 | 36 | 通过 | 24 | 11.297708039 | 292,904,960 |
| `vmu_data:overwrite_program_bmc` | 约定 | 36 | 通过 | - | 14.316501756 | 292,499,456 |
| `vmu_data:error_wait_cover` | 约定 | 18 | 通过 | 10 | 7.571685948 | 201,916,416 |
| `array_lane:nolane_cover` | 排除 | 30 | 未成功 | 13 | 21.777562637 | 561,713,152 |
| `array_lane:bram_cover` | 约定 | 30 | 通过 | 13 | 13.017434245 | 403,800,064 |
| `array_lane:uram_cover` | 约定 | 40 | 通过 | 21 | 30.719096636 | 707,096,576 |
| `array_lane:hit_port_cover` | 约定 | 30 | 通过 | 13 | 13.905844783 | 404,320,256 |
| `pd_operands:backing_bmc` | 前提已移除 (#1116) | 10 | 失败（断言） | 2 | 2.115045572 | 88,379,392 |
| `pd_operands:pd_source_bmc` | 前提已移除 (#1116) | 8 | 失败（断言） | 2 | 5.153170017 | 190,521,344 |
| `bridge_address:bmc` | 前提已移除 | 12 | 失败（断言） | 4 | 0.493401966 | 40,632,320 |
| `bridge_address:reuse_cover` | 约定 | 20 | 通过 | 9 | 0.705825727 | 42,278,912 |
| `bridge_address:dma_write_cover` | 约定 | 20 | 通过 | 2 | 0.444886187 | 37,011,456 |
| `lq_identity:bmc` | 前提已移除 (#1116) | 12 | 失败（断言） | 2 | 26.219405399 | 482,672,640 |

<a id="recovery-and-fetch"></a>

## 取指与恢复

明确执行每一侧的操作，例如 `./scripts/frost.py formal --target w3_flush_contract --task prove` 和 `./scripts/frost.py formal --target w3_flush_contract --task cover`。观察者绑定到生产实例上。所有搜索都从复位状态开始。控制器使用深度六来进行归纳和可达性判断。

| 目标 | 任务 | 这些检查所确立的内容 |
| --- | --- | --- |
| `w3_flush_contract` | `prove`, `cover` | 检查四个本机捕获属性：优先级、已经寄存的副本、已发射的标签、检查点恢复、空闲的 ID 和掩码。该结构假设复位和六种输入关系。其同时待处理的情况使用不同的标签来区分早期路径和 retiring 路径。 |
| `w3_flush_parent` | `bmc`, `cover` | 在 CPU 的控制器中，将这六个关系视为断言进行检查。检查 ROB 的实际切割、标签以及后续输入。启动可以在前缘指令退休之前进行。已经处于活动状态的提前重定向可以排除因错误预测而导致的指令退休。 |
| `w3_branch_ram` | `bmc`, `cover` | 将直接预测位与当前实际目标和预测目标进行比较。同时检查 JALR 链接，对比当前目标和行 PC 加上指令长度。检查匹配情况、不匹配情况、两种长度、已解决的问题以及两种更新结果。 |
| `w3_fetch_contract` | `bmc`, `cover` | 检查任一插槽中的非法压缩分配情况，进行 JAL 启动和检查点保存资格验证，进行实时恢复，并匹配所有者。按照合法的插槽 2 JAL 流程进行恢复操作。 |

该分支对会搜索八个帧。它仅将两个有效的取指 BTB 行作为任意输入，因此无需先训练表格，两种直接预测结果都是可能的。查找数据，包括 ID 通道、分派、整数预留站、其侧 RAM 以及分支分辨率，保持连接。这会检查消费者是否有任意有效的行。找到匹配项并不说明在复位后预测器的训练情况。之前的一次单独运行成功通过了所有七个测试，其容器峰值达到了 13,287,067,648 字节。这一数值超过了 12,000,000,000 字节的 CI 调度预算。

CPU 作业继承了 `fvtri_cpu` 的初始复位、响应所有权以及停顿的响应稳定性规则。恢复父进程使用 12 个帧，而取指检查则使用 9 个帧。只有父级检查和取指检查需要确保每个被接受的 64 位指令窗口能够携带由其两个字生成的边带信息。这涵盖了正常情况和折叠后的 IF 接受情况。[取指传递检查](../README.md#fetch-sideband-delivery) 使用 `rvc_predecode` 的生成器约定来处理干净字的 IF 需求。它们允许未使用的和发生错误的元数据有所变化，并要求“字 1”准备好，以便在一个完整的窗口中拥有干净的首个字。双字诊断假设并没有表达出这种准备就绪的要求。一个非法的压缩包裹仍然可以达到识别码。特别是，`16'h8002` 可以在分支类被消除时保留一个原始的 JALR 位。`c_reserved` 能够识别这种区别。不受限制的 `fv080_bmc` 情况则仍然可用于生成不一致的输入元数据。

<a id="buffered-fence-retirement"></a>

## 缓冲指令退休

`w3_fence:bmc` 和 `w3_fence:cover` 使用相同的 14 个帧、ROB、串行器、存储队列和写缓冲区。这些被命名的“黑盒”会释放未关联的结果。该模型假设了复位序列、合法的序列化类、在头部预测错误后的部分恢复操作，以及路由器确认、信用和错误规则。复位、刷新、中断和外部完成操作之间没有仅由见证者进行的关联。

一个经过复位采样的标签会监视在非空缓冲区后面的任一分配槽中的被接受的栅栏。部分冲刷可以保留冲刷本身以及按照模块年龄排序的较早的条目。在指令退休之后，进行完全冲刷和恢复操作，此时会停止监视。指令退休必须指定一个通道，并找到一片空闲的缓冲区。被监视的通道无法在第二个通道中退休。`c_fire` 仅要求被监视的标签在第一个通道中退休。`c_survivor` 还要求有一个比被监视的通道晚得多的切割点。

`w3_fence_min_frame:cover` 仅保留同一模型中的 `c_fire`，并从步骤零开始。第一次命中发生在求解器步骤 10，采样指令退休发生在步骤 9。单独的 [内存边界检查](../README.md#first-legal-buffered-fence) 也从步骤零开始。它需要首次插槽分配，并且需要一个与空缓冲区匹配的 FENCE 指令退休。其首次法律违规出现在第 12 步，涉及缓冲器覆盖的输入限制。

[本地 CPU 诊断](../README.md#local-cpu-diagnostics) 列表包含了围栏两种模式下的输入模型、边界条件、时间限制以及目标，还包括分支和恢复检查的相关内容。

<a id="standalone-safety-and-reachability"></a>

## 独立的安全性和可达性

从镜像中的 `formal/` 启动安全文件，例如 `sby -f -d /tmp/claim standalone/store_wbuf_claim.sby claim_bmc`。对于见证列，使用来自仓库根目录的 `./scripts/frost.py formal --target <target> --task <task>`。两个 `_free` 目标需要手动选择。超时会导致相应的问题保持开放状态。

| 独立文件 | 安全任务 | 目标与任务 | 深度 |
| --- | --- | --- | ---: |
| `store_wbuf_claim` | `claim_bmc` | `store_wbuf_claim:claim_cover` | 24 |
| `vec_int_exec_mask_pair` | `pair_bmc` | `vec_int_exec_mask_pair:pair_cover` | 24 |
| `vec_hold_reuse` | `vhold_lq_bmc` | `vec_hold_reuse:vhold_lq_cover` | 16 |
| `vec_hold_reuse` | `vhold_sq_bmc` | `vec_hold_reuse:vhold_sq_cover` | 16 |
| `vec_hold_reuse` | `vhold_sq_cursor_bmc` | `vec_hold_reuse:vhold_sq_cursor_cover` | 16 |
| `fv118` | `fv118_bmc` | `fv118_free:fv118_free_cover` | 320 |
| `nic_dma_equal` | `equal_bmc` | `nic_dma_equal_free:equal_free_cover` | 96 |

前五项搜索与安全性检查使用相同的输入。掩码对的见证任务还会映射 RAM 以便重放。最后两项保留了独立任务读取的文件和假设数量，允许回滚与响应时序或 DMA 流量自由变化。原有的 `fv118_cover` 和 `equal_cover` 任务仍使用各自的定向调度。任一调度下的覆盖命中都无法证明有界安全性。

### DMA 对等端背压

`./scripts/frost.py formal --target nic_dma_hold --task hold_cover` 在输入无约束的 96 帧 DMA 模型中检查两个更严格的目标。被动观测器先等待相同描述符的响应序列结束，随后要求连续 64 个周期发生精确冲突，期间没有其他请求或响应，接着另一个引擎的请求受到阻塞。该引擎尚未达到容量上限，缓冲区为空，且没有待处理的错误。两个停止信号均未置位。每次命中也意味着满足了 `nic_dma_equal_free` 中对应的长时间保持目标。

搜索保留从复位开始的所有状态转移，从第 75 步开始查询。它仅选择观测器的两个覆盖目标，保留 19 条断言和 3 条假设。一次命中即可为一个方向上的背压提供见证，但无法确定最小步数，也无法判定完整 DMA 模型的安全性。
