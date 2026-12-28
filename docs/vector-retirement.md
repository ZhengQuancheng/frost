# 向量指令退休与 CSR 访问顺序

向量算术按序将结果提交到八个元素的向量发射队列中。当该队列已满时，标量指令仍会继续提交结果。队列的注册压力计算功能为注册提交总线以及提交暂存寄存器预留了空间。其生效条件仅在于当前 ROB 头进入 VIQ 时。在原始指令退休之前，有一个独立的分配时间标志来决定这一情况，现有的 `is_varith_q` 表对于之后经寄存的提交总线来说变得有效。 ROB 的 `is_varith` 分配标志更为广泛：它还将向量内存和标量结果操作从双发射提交中排除，因此它不属于 VIQ-consumer 分类。

分配错误会清除队列消费者标志（`head_uses_viq_q`），并保持完成路径处于活动状态。浮点标量操作数算术（`VARITH_F`）通过 FP_RS 捕获其标量结果，并在 CDB 插槽 4 上完成操作。在 `RS_NONE` 算术和标量结果类别中，加密元素组（`VARITH_C`）和矩阵乘积（`VARITH_M`）仍保留头部服务。整数或浮点标量结果（`VTOX`、`VTOF`）则保留非头部操作数读取和 CDB 完成功能。 ROB 仅在指令退休完成后才会处理该异常，清除这些路径会导致指令退休未完成。记录的异常会阻止架构的退休，并会进行 `vstart` 更新和插入到 VIQ 中。

屏蔽设备的访问是标量式的，因此其头部消费者标志被清除，队列压力也不会导致其指令退休。当其已经寄存的提交操作使屏蔽状态持续一个周期时，下一个 ROB 头部的消费者标志仍然决定是否需要队列空间。内核直接将向量单元的合格持有信息传递给普通的 ROB 提交门。

`VARITH`、`VARITH_X`、`VARITH_F`、`VARITH_C` 以及启用的 `VARITH_M` 指令会进入这个队列。矩阵乘积可以同时处理两种格式的数据。它等待对算术端口的独占访问权限，并预留出两个输入组以及整个累加器区域。向量配置在指令退休时更新架构状态。每个排队中的指令在较晚的 CSR 或配置指令更改它们之前，会捕获 `vl`、`vtype`、`vstart`、`vxrm` 和 `frm` 的值。 [整数流](../hw/rtl/cpu_and_mem/cpu/vector/README.md#integer-multiply-and-reduction) 可以在较早的结果尚未完成的情况下，允许较晚的已退休用户进行乘法或减法操作。MAC 保持其完整的预留状态，直到被替换或完成。其他流在最终 VRF 读取时释放资源。每个目的地在其最后一次写入之前都保持预留状态。向量到标量运算在 CDB 中完成，此时其寄存器和操作配置的问题已经解决。已获得的标量结果可以允许下一个待处理的标量结果标签在同一边进行运算。该单元同时准备局部结果的优先级以及下一个标签的资格，这些操作与 CDB 的仲裁过程并行进行。只有对待冲刷的输出进行替换时才需要授予权限。新标签的操作数检查和同步 VRF 读取仍然会在完成之前进行。CDB 背压会保留当前的标签和值。部分冲刷会暂停完成和接纳过程。向量内存使用 VMT 和头部 MMU。一旦某个已退休的节点被移除，当经寄存的掩码检查没有找到共享的加载目标或被覆盖的存储源时，较晚的 VIQ 组可能会在该节点旁边发射。第二个排队的描述符或活动的头部预留会让该组继续等待。已退休的 MMU 仍然执行后端空闲检查和存储检查，标量加载/存储冲突仍然使用 VMT 范围，而边界处理、SC 以及未对齐的引擎仍然等待已退休的向量内存。队列持有并不属于内存排序的屏障。已退休的 VIQ 条目会冲刷推测性工作，而陷入的 VIQ 条目则不会。没有任何指令能够绕过较早的未退休 ROB 条目。

地址转换- 存储向量等待标量存储的清空以及已经寄存的向量-内存静默信号。这个组合信号从 [`tomasulo_wrapper.sv`](../hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv)（`i_vmem_quiet` 与 `sq_committed_empty`/`sq_committed_empty_rob` 的组合）通过 [`reorder_buffer.sv`](../hw/rtl/cpu_and_mem/cpu/tomasulo/reorder_buffer/reorder_buffer.sv)（`i_sq_committed_empty`）传递到 [序列化器](../hw/rtl/cpu_and_mem/cpu/tomasulo/reorder_buffer/rob_serializer.sv)（`SERIAL_CSR_TRANSLATION_DRAIN` 中的 `translation_csr_commit_event`）。当后端处于空闲状态时，以裸模式运行的安全头可以继续在较晚的 ROB 标签处准备内存地址。进行全面的冲刷、更改向量配置或更换头部时，未发布的准备工作将被取消。经过冲刷后的准备工作会在任何部分冲刷后重新开始。指令退休和内存排序检查保持不变。

VMU 从主 MMU 接收到地址转换后的页码（[`vec_head_mmu.sv`](../hw/rtl/cpu_and_mem/cpu/vector/vec_head_mmu.sv) `o_desc_ppn0`/`o_desc_ppn1` 转换为 [`vec_vmu.sv`](../hw/rtl/cpu_and_mem/cpu/vector/vec_vmu.sv)）。逐元素地址转换在指令退休之前完成。

## CSR 编写者审计

已退休的向量算术仍然可以产生两种效果：饱和（`vxsat`，以及 FS 脏态）和浮点异常（`fflags`，以及 FS 脏态）。`mstatus` 和 `sstatus` 是 FS/VS 的别名，而 SD 则是它们派生的脏态总结。 VIQ 在提交阶段、占用条目和活跃的辅助执行器中承载这两种效应类。待处理位在最后一次写入脉冲后仍保持设置状态，较晚的推测性操作不会持有较早的 CSR。 `vxsat`/`vcsr` 的读写操作会等待待处理的饱和问题，`fflags`/`fcsr` 的读写操作会等待待处理的浮点运算效果。它们无需等待与算术运算或向量内存无关的操作。

[滚动 FP 快照](vector_fp_forward.md) 仅用于推进指令中读取操作数的位置。该寄存器会保留其完整的寄存器掩码以及最后一次操作时的舍入模式。其待处理标志在有序完成过程中仍然可见，即使最后一对操作数没有任何活跃的元素也是如此。

读取 `mstatus` 或 `sstatus` 会返回整个 CSR，包括 FS、VS 和 SD，因此它会等待任何待处理的效应。ISA 没有掩码 CSR 的读取：在 `csrr mstatus` 之后的 AND 并不会改变该 CSR 指令必须遵循的规则。对 CSR 的清除操作，仅针对目标字段 x0，并且掩码仅作用于无关字段，如 MIE 或 SIE，这种操作无需等待即可完成。而完整的状态写入操作，或者涉及 FS/VS 的掩码操作，则需要等待相应的效果显现。当写入无关的状态字段时，CSR 文件能够保留并发的脏更新状态。

以下按 RTL 文件和所属符号列出了生产编写人员，他们将延迟执行的脉冲与架构中的粘性 CSR 状态区分开来，并包括了那些不需要耗尽引擎的指令退休编写人员。

<!-- writer-table -->
| 状态 | 编写与排序 | RTL 所有者（文件和符号） |
| --- | --- | --- |
| `vxsat`，别名 `vcsr[0]` | 饱和的加/减运算、分数乘法以及缩小裁剪操作会产生一个延迟的活跃元素脉冲（`o_sat` / `o_vxsat_set`），该脉冲会累积到粘性 CSR 触发器（`vxsat_q`）中，只有在该脉冲最终消失后，VIQ/执行器才有权清除该触发器，而指令退休可能发生在执行之前。软件通过 CSR 写入 `vxsat`。 | [`vec_int_exec.sv`](../hw/rtl/cpu_and_mem/cpu/vector/vec_int_exec.sv) (`fx_sat`, `fx_be_q`, `o_sat`), [`vec_engine.sv`](../hw/rtl/cpu_and_mem/cpu/vector/vec_engine.sv) (`o_sat`), [`vec_unit.sv`](../hw/rtl/cpu_and_mem/cpu/vector/vec_unit.sv) (`o_vxsat_set`), [`csr_file.sv`](../hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv) (`i_vec_vxsat_set`, `vxsat_q`) |
| `fflags`，别名 `fcsr[4:0]` | 活跃的 FP 元素标志会按上下文进行累积（`flags_q`），并在指令执行完成后产生脉冲（`o_flags_valid` / `o_fp_flags_valid`, `o_fp_flags`）。BF16 矩阵执行器在最后一次写入后会报告非零标志。它通过这种报告来保持 FP 状态的预留状态。 CSR 文件要么将信息报告到标记为 `fflags` 的字段中，并附带标量标志。软件会将信息写入 `fflags` 至各个 CSR 文件中。 | [`vec_matrix_exec.sv`](../hw/rtl/cpu_and_mem/cpu/vector/vec_matrix_exec.sv) (`o_flags_valid`), [`vec_fp_contexts.sv`](../hw/rtl/cpu_and_mem/cpu/vector/vec_fp_contexts.sv) (`flags_q`, `o_flags_valid`), [`vec_fp_exec.sv`](../hw/rtl/cpu_and_mem/cpu/vector/vec_fp_exec.sv) (`o_flags_valid`), [`vec_unit.sv`](../hw/rtl/cpu_and_mem/cpu/vector/vec_unit.sv) (`o_fp_flags_valid`, `o_fp_flags`), [`csr_file.sv`](../hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv) (`fflags`, `accumulated_flags`) |
| FS 位于 `mstatus`/`sstatus` 位置 | 提交 FP 标志、写入 FP 目标地址以及写入 FP CSR 都会使 `mstatus_fs` 处于脏状态。包括 VTOF 在内的标量 FP 目标地址的指令退休操作，会在后续的 CSR 操作之前进行。 | [`csr_file.sv`](../hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv) (`mstatus_fs`, `next_mstatus_fs`) |
| 在 `mstatus`/`sstatus` 中的 VS | 饱和状态、配置、算术/加载指令退休、在标量结果/存储指令退休时清除非零的 `vstart`，头执行加载操作会导致 `o_vmem_vs_dirty` 写入，并且陷入操作会导致 `vstart` 写入脏数据到 `mstatus_vs` 中。向量 CSR 加载操作也会将向量脏化。软件可以在两种状态的 CSR 中写入 VS 字段。 | [`csr_file.sv`](../hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv) (`mstatus_vs`, `vs_dirty`), [`vec_head_mmu.sv`](../hw/rtl/cpu_and_mem/cpu/vector/vec_head_mmu.sv) (`vs_dirty_q`, `o_vmem_vs_dirty`) |
| `mstatus`/`sstatus` 中的 SD | 源自 FS Dirty 或 VS Dirty。 | [`csr_file.sv`](../hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv) (`fs_dirty`, `vs_dirty`) |
| `vstart` | 配置、算术/加载、标量-结果以及存储指令退休清除 `vstart_q`。如果发生了向量内存错误、部分中断或调试暂停，则会在进入后将重启元素写入边缘位置。软件可以直接写入 `vstart`。 | [`csr_file.sv`](../hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv) (`vstart_q`, `o_vec_vstart`), [`vec_head_mmu.sv`](../hw/rtl/cpu_and_mem/cpu/vector/vec_head_mmu.sv) (`o_vmem_fault_vstart_valid`, `o_vmem_fault_vstart`) |
| `vl` | 指令退休写入 `vl_q`。仅故障优先的加载指令退休可以将其缩减（`o_vl_trim_valid`、`o_vl_trim`）。这两种情况都发生在下一个 CSR 窗口之前。 | [`csr_file.sv`](../hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv) (`vl_q`, `o_vec_vl`), [`vec_head_mmu.sv`](../hw/rtl/cpu_and_mem/cpu/vector/vec_head_mmu.sv) (`o_vl_trim_valid`, `o_vl_trim`) |
| `vtype` | 指令退休会写入 `vill_q` 和 `vtype_low_q`。在 Zvvm 状态下，`vsetvl` 还会写入三个格式位。合法的即时配置会保留这些位，而 `vill` 则会清除它们。CSR 从 SEW 获取了相关代码。 | [`csr_file.sv`](../hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv) (`vill_q`, `vtype_low_q`, `o_vec_vtype`) |
| `vxrm`, `frm` | 软件会写入 `vxrm_q` 和 `frm`，而较早的 VIQ 条目则保留快照。独立的 `frm` 访问会保留同时进行的标志累积。 | [`csr_file.sv`](../hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv) (`vxrm_q`, `o_vec_vxrm`, `frm`) |
<!-- /writer-table -->

向量执行会更新 `vstart`，该值来自已经寄存的指令退休状态或保存的重启状态。软件也可以直接写入 `vstart`，并通过状态 CSR 来设置 VS。配置退休会更新 `vl` 和 `vtype`，而仅故障时的加载退休则可以调整 `vl`。一个向量加载会在其头部写入或指令退休时污染向量寄存器。`vxrm` 和 `frm` 仅具有软件写入功能，它们较早的値已经为队列中的较早指令所捕获。而 `frm` 的访问仍然需要允许向量标志的同时积累。 `mcause`、`mepc`、`mtval`、陷入设置、中断使能以及临时寄存器 CSRs 均没有向量完成写入器。周期、时间和性能计数器保持其正常的实时计数器语义;`minstret` 在指令退休后生效，而不是在向量完成之后生效。

## 定向检查

`vec_csr_order_test_v128`、`_v256` 和 `_v512` 分别用于检查每个向量长度下排队操作后的结果以及 CSR 状态。饱和加法会跟随一个长时间排队的整数除法操作，因此必须设置 `vxsat`/`vcsr`。向量 1.0f 除以+0.0f 的操作只会设置 `fflags`/`fcsr` 中的 DZ 值，同时会使 FS/VS/SD 状态发生变化。能够重启的标量插入操作在指令退休时必须清除 `vstart`。立即进行配置读取操作以检查 `vl`/`vtype`，而独立的舍入模式和状态访问则必须保留待处理的结果。形式验证模型还涵盖了以 `frm` 访问方式到达的标志，以及通过无关的状态位写入导致的数据饱和情况，并会检查这些标志的累积情况，同时不会排除那些冲突情况。

在向量写入器排队后，每次写入都会立即进行 `vxsat`、`fflags`、VS 或 FS 的清除操作。之后，向量会通过 `vmv.x.s` 被清空，然后检查清除后的数值是否仍然有效。状态清除是通过 `CSRRC` 实现的，目标为 x0，同时执行基于掩码等待机制。对 `vsmul`、`vnclipu` 和 `vnclip` 进行饱和处理时，会同时检查 sticky 位和结果。排队的 `vssrl` 在后续的 RDN 写入操作之后仍必须使用 RNU，在半 ULP 冲突情况下进行的排队 FP 加法运算，在后续的 RUP 写入操作之后也必须使用 RNE。在 VLMAX 进行的 e8、m8 加法运算，仅在其最后一个元素上进行饱和处理。该程序会读取并清除该标记，在进入紧急中断时对其进行观察，并确保在误预测导致添加操作被丢弃时，该标记仍然保持清除状态。在最后一次活跃的元素上，掩码浮点数值缩小转换会触发 NX 中断。立即返回 `csrrw` 状态，此时会返回 NX 值，同时标记已初始化状态，接着会清除 `fflags` 状态，为下一次读取做好准备。`vec_fp_test_v*` 检查了这样一个问题：当 NV 已经处于“粘稠”状态时，再次调用 NV 会再次污染“干净文件系统”。进行精确加法运算后，仍然可以保持 Clean FS 和 NV 的特性不变。

独立状态检查首先验证 FS 和 VS 是否处于清洁状态，然后排队执行 FP 操作，并且仅使用 MIE 设置/清除指令直到完成。该过程避免了在该循环中执行 `frm` 写操作，因为这些写操作本身会使 FS 变脏。指令退休已经污染了向量寄存器，而软件向量寄存器在等待饱和处理时仍然保持清晰状态，因此仅通过软件测试无法隔离后期向量寄存器的污染脉冲。形式验证的 CSR 覆盖以 `vxsat=0` 状态开始 VS Clean，并禁用其他所有 VS 写入器：以无关状态进行的饱和写入必须同时设置 Dirty 和 `vxsat` 状态。与之匹配的 FS 覆盖以零标志开始 Clean，并排除标量 FP 写入器。这些覆盖仅需要延迟完成就能引发转换，软件 WAW 检查会验证完成过程不会跨越后续的架构清理阶段。

`vec_device_shield_test_v*` 会精确地检查一次性的 FIFO 访问和向量结果。每个阶段都会释放操作数的加载结果，预热陷入的条目，并在指令序列中设置计时器，以将除法操作排入队列。其监控器会统计进入队列的七个相关的除法操作，并发出并完成这些操作。 FIFO 指令退休、第一个处理程序退休以及第一个处理程序 CSR 退休必须处理六个排队的分隔符，并且引擎处于繁忙状态。由于提交流水线预留了两个槽位，因此有六个等待的条目达到了压力阈值。监控器报告了从中断激活到陷入、第一次处理程序指令退休以及第一次处理程序 CSR 退休的循环次数，并且要求在 256 个循环内完成两次退休。`EXTRA_CFLAGS=-DVDS_LONG_DIVIDES=7` 选择了七个长除法操作，默认情况下使用一个 VLMAX 除法操作以及六个短除法操作。每次 FIFO 访问之后出现的分支分支会保存恢复的 PC 值，直到处理程序对其进行更新。
