# FROST Tomasulo 乱序后端

本目录实现 FROST CPU 的乱序后端。顺序前端每周期最多取出并译码两条指令。后端完成寄存器重命名后，将指令放入预留站（RS）等待操作数就绪，随后乱序执行。为保证精确异常，指令从 32 项重排序缓冲区（ROB）按程序顺序退休。内核实现 RV64GCBV，以及 Zicntr、Zihpm、Zicond、Zbc、Zbkb、Zbkc、Zbkx、Zfh、Zfa、Zihintpause、Zihintntl、Zimop、Zcb、Zcmop、Zawrs、Zicboz、Zicbom、Zicbop 和 [ISA 表](../../../../../README.md#supported-risc-v-extensions)列出的向量子扩展、架构配置属性与监管者模式扩展。

分派、重命名、公共数据总线（CDB）和提交的宽度均为 2。四个预留站向七个功能单元（FU）槽位发射操作，启用向量单元后共有八个槽位。整数预留站每周期可向两个 ALU 各发射一个操作，分支和 JALR 只使用第一个 ALU。其他预留站每周期各发射一个操作，因此每周期最多启动五个操作。任一 CDB 通道上的结果都能唤醒等待中的预留站表项，使其在同一周期发射。

在加载结果经寄存器送上 CDB 广播之前，INT_RS、MEM_RS 和 FP_RS 还可通过空闲通道提前接收暂存的结果。INT_RS、MEM_RS 和 MUL_RS 也可以根据 INT_RS 的两个二级流水寄存器中的 ALU 操作唤醒表项并接收结果。依赖单周期整数结果的操作由此可在生产者发射后的下一周期发射。若仍有活跃的浮点操作或结果，且 MEM_RS 至少占用两行、其中一行为浮点存储，则暂停提前唤醒。上述条件连续 16 个周期不再同时满足后，提前唤醒恢复。若在封装模块中设置 `MEM_RS_FP_COOLDOWN_SHORT=1`，等待时间缩短为 4 个周期。复位后默认启用提前唤醒。

![FROST Tomasulo 后端展示了并行分配、独立算术运算以及转换内存执行机制，支持双通道处理，并且具有精确的指令退休功能](../../../../../docs/diagrams/tomasulo-backend.svg)

在发射之前，分派会分配 ROB、RS 和 LQ/SQ 条目。算术结果通过单位适配器传输到 CDB。内存操作会转换它们的地址，并经过加载和存储队列进行处理。一种不会引发错误的缓存存储、缓冲的直写存储或 Zicbom 操作（当 `MEM_RESPONSE_ERRORS=0` 为未缓存存储时），它会直接标记其 ROB 条目已完成，且从不使用 CDB，加载、原子操作、SC 结果、精确的未缓存存储完成以及存储错误都通过 MEM 插槽完成。该图显示了选定的逻辑路径，而非流水线时序，`A` 和 `S` 徽章的匹配标识了存储与指令退休之间的连接关系。

## 目录内容

| Submodule | 角色 |
|-----------|------|
| [`tomasulo_wrapper/`](tomasulo_wrapper/README.md) | 实例化以下模块，但 `dispatch` 和页表遍历器由 `cpu_ooo` 实例化，并且它充当这两个模块之间的纽带。 |
| [`../mmu/`](../mmu/) | 旁路数据 MMU（`dmmu`，包含 16 个全关联项 `dtlb`）位于地址生成与 LQ/SQ 之间的包装层，在地址转换关闭时会被旁路。只读页表访问器（`ptw`）位于 `cpu_ooo` 中，同时服务于数据和指令 MMU。 |
| [`dispatch/`](dispatch/README.md) | 双发射重命名与资源分配 |
| [`reorder_buffer/`](reorder_buffer/README.md) | 按序提交、精确异常处理、序列化指令 |
| [`register_alias_table/`](register_alias_table/README.md) | INT 和 FP 重命名表，分支检查点 |
| [`reservation_station/`](reservation_station/README.md) | 通用 RS，实例化了四次 |
| [`load_queue/`](load_queue/README.md) | 加载、L0 缓存、内存访问层、LR/AMO |
| [`store_queue/`](store_queue/README.md) | 存储、存储到加载的转发、从存储到内存的传输 |
| [`cdb_arbiter/`](cdb_arbiter/README.md) | 双通道 CDB 优先级仲裁器 |
| [`fu_cdb_adapter/`](fu_cdb_adapter/README.md) | 每 FU 持有缓冲区（ALU2 上有两个入口的 FIFO，其他所有插槽上有一个入口） |
| [`fu_shims/`](fu_shims/README.md) | RS 的适配器将端口发射到功能单元 |

一些模块会分离出辅助模块，例如 `rob_serializer` 和 `sq_forwarding_unit`，每个父级的 README 文件都会说明其辅助模块的内容。

CPU 的最高层，`../cpu_ooo/cpu_ooo.sv`，包含了前端，`dispatch` 以及 `tomasulo_wrapper`。那些贯穿前端和后端的逻辑，比如分支恢复和内存端口路由，则存在于 `cpu_ooo` 自身的子模块中（`branch_recovery/`、`memory_if/` 等）。详见 [CPU README](../README.md) 部分。

## 跨领域设计说明

### 保守式内存消歧

加载的执行顺序可以与其他加载的顺序不一致。当探测启动功能启用时，符合条件的缓存加载可以在检查较早的存储的同时开始内存读取。如果较早的存储地址已知，且查询序列（SQ）和写入缓冲区均未报告冲突，那么下一个周期的判决将保持只读状态。系统会丢弃有冲突的读取操作，并再次使用转发的数据或进行检查。如果查询序列报告匹配结果，那么查询序列的结果将具有优先权。否则，最年轻的缓冲匹配可以进行转发，如果这是一个覆盖每个字节的普通写入操作。在 SQ 或存储中存在部分重叠的情况、块中的缓冲值为零，或者进入缓冲区的存储内容存在重叠，这些情况都可能需要重新尝试。缓冲的 dword 中的其他一些字节可以命中 L0 或读取内存，而无需填满它。有关转发规则，请参见 [存储队列](store_queue/README.md#store-to-load-forwarding)，有关 verdict，请参见 [加载队列](load_queue/README.md#launch-during-the-probe)。

存储和缓冲的直写存储在提交后会释放。使用提交后的写缓冲区后，SQ 会释放存储的普通存储或缓冲中的 `cbo.zero`。这些缓冲存储会单独释放到 L1D 中。直写存储则会将 SQ 条目保留到 AXI B 响应为止。因此，通过 Svpbmt 的存储和 I/O 映射，对于那些低 BRAM 的存储来说，它们在提交后会释放资源，但会在总线上保留设备属性。`cpu_top` 中的设备和其他精确的未缓存存储会在中断和调试屏蔽后面的 ROB 头部执行，并在 B 之后退休，从而允许对它们进行精确的访问操作。在 ROB 头部，有被归类为 MMIO 问题的加载。路由器在从物理设备读取数据或通过内存进行 PBMT=IO 映射之前，会等待屏蔽和存储的释放。NC 内存的读取仍然保持接受状态。

### 双分支恢复

在分派过程中，每个分支、JAL 和 JALR 都会在十二个检查点中的一个进行暂停：这些检查点包含 RAT 的快照，以及返回地址堆栈的栈顶指针、有效计数和栈顶元素。当所有十二个检查点都被使用时，分支或跳转操作会暂停在分派过程中，其他指令则继续分派。

条件分支和 JALR 的误预测可以及早恢复。当 `branch_jump_unit` 发现一个误预测时，`early_misprediction_recovery`（在 `cpu_ooo/branch_recovery/` 中）会捕获它。下一个周期会重新引导前端，并恢复 RAT，再下一个周期则通过基于年龄的局部冲刷来清除较晚的后端工作。

早期的 JALR 恢复机制将整数链接寄存器的值映射到跳转的 ROB 标签上，并重新执行其返回堆栈操作。当发射一个较早的分支时，如果目标不在 ROB 头部（`riscv_pkg::EarlyJalRecovery`），则会发生误预测 JAL 的情况（没有 BTB 预测，或者 BTB 目标已经过时）。在这种情况下，它会分配一个临时寄存器，并在任何没有进行检查点分支或 JALR 的循环中，使用相同的链接和返回堆栈处理方式来执行相同的恢复操作，而无需等待那些尚未解决的较早检查点得到解决。一个具有 `EarlyJalrRecovery` 清除的 JALR，一个具有 `EarlyJalRecovery` 清除的 JAL，或者一种无法提前恢复的误预测，在提交时才会恢复。在跳转或分支之后，后端中每个未提交的指令都会变得较晚，并会被冲刷掉。在陷入单元的权力和委托规则下，提交操作会导致全面的冲刷。

<a id="serializing-instructions"></a>

### 序列化指令

`rob_serializer` 在 ROB 头部保存了这些指令的大部分，直到它们的副作用变得安全为止。而 LQ 和 SQ 顺序的原子操作则位于最后一行。

| 类 | 订购 |
|-------|----------|
| WFI | 等待即将发生的中断。 |
| CSR | 在头部执行读取/更新握手操作。读取到的值通过提交时的延迟写回操作数传送到寄存器堆，在此之前，前端会持有较晚的操作指令，因为 CDB 携带的是 CSR 的操作数，而不是它读取的值。 CSRs 也等待已提交的存储数据被清空。 |
| FENCE / FENCE.I / SFENCE.VMA | 等待已提交的存储项被冲刷干净。然后，等待指令复制写入和 L1I 无效化操作，并进行冲刷取指，SFENCE.VMA 还会使 TLB 和页表管理器无效。 |
| xRET | 与陷入的单元握手，然后返回 `mepc`、`sepc` 或 `dpc`。 |
| AMO / LR / SC | 在加载、存储、发射和较早的向量存储操作之后，LR 和 AMO 从 ROB 头部的 LQ 发射数据。SC 像存储一样从 MEM_RS 发射数据，并且在存储未被清空且向量存储为空的情况下，数据会在头部被选中。原子操作直接使用这些发射检查。参见 [包装器](tomasulo_wrapper/README.md#store-conditional-resolution)。 |

ROB 功能会在分配时将某个 CSR 指令标记为“地址转换型 CSR”：无论是 `satp` 级访问，还是需要写入数据的 `mstatus` 或 `sstatus` 级访问，都会被视为地址转换型 CSR。就像 FENCE.I 和 SFENCE.VMA 一样，指令退休之后会进行彻底的冲刷，从而丢弃那些在旧的 FS 或 TW 值下解码的指令。法律相关的 `menvcfg` 和 `senvcfg` 写入使用普通的 CSR 序列化方式：它们的 CBZE、CBCFE 和 CBIE 位仅影响较低的权限。`senvcfg.PMM` 则选择 U 模式指针掩码，包括 MPRV 访问操作，其中 MPP 等于 U。 ID 会保留较晚的指令，直到提交为止，而 CSR 文件会记录在该边缘上经过合法化的 PMM，之后较晚的存储才可以分配一个早期地址。陷入时，xRET 或调试过渡会清除解码，当执行模式的 `cbo.zero`、Zicbom 或 `wrs.nto` 权限发生变化时（ID 将其视为已经寄存的门）。该 CSR 文件会在每次进行 `satp` 访问时，以及在进行会改变 MPRV 的 `mstatus` 写入操作时（或当 MPRV 被设置时，也会进行 MPP 的写入操作），使页表遍历器和缓存失效，此外，当发生改变 MPRV 的情况，或者在进行属于同一 ASID 的 `satp` 写入操作以改变根 PPN 时，该文件还会刷新所有 TLB 条目，在其他 `satp` 访问时，保持带有 ASID 标签的 TLB 条目不变。 SUM 和 MXR 在查找时会被应用，因此它们的变化只需要进行完整的冲刷。

该陷入单元会在陷入 ROB 头部后的一周期内，阻止 AMO 的中断。设备在请求接受之前，会先读取存储中的数据，并进行精确的、无缓存的存储操作，从而为中断屏蔽做好准备。Svpbmt NC 和 IO 读取中，当 BRAM 或 DDR 别名中的数据量较少时，这些读取操作会绕过缓存。 IO 读取使用屏蔽，因此中断和调试操作会等待一个被接受的加载操作完成才能退休。NC 内存读取可以在返回时重新执行。同步异常保持启用状态，因此失败的事务可以报告精确的访问错误。详情请参阅 [加载队列](load_queue/README.md) 文档。

<a id="cdb-priority-and-tag-reuse"></a>

### CDB 优先级与标签复用

[`cdb_arbiter`](cdb_arbiter/README.md) 在每个周期内最多允许两次完成操作，且优先级固定。

```
MUL  >  MEM  >  ALU  >  ALU2  >  DIV  >  FP_DIV  >  FP_MUL  >  FP_ADD
```

FP 引擎和除法器位于 `FP_ADD` 插槽中，向量配置单元（`vsetvli`、`vsetivli`、`vsetvl`，其中包含向量单元）位于 `FP_MUL` 插槽中，而带有向量单元的、非头部向量到标量运算的完成操作（`vmv.x.s`、`vfmv.f.s`、`vcpop.m`、`vfirst.m`）以及头部执行的 `VARITH_C`、`VARITH_M`、`VLOAD` 和 `VSTORE` 运算的完成操作则位于 `FP_DIV` 插槽中，通过其测试输入，该输入由向量单元从 `cpu_ooo` 驱动。 FP 流水线也在 `FP_DIV` 时刻完成操作，当该输入为空时。如果操作失败，则会在 [`fu_cdb_adapter`](fu_cdb_adapter/README.md) 时刻等待，并在下一个周期再次尝试，流水线化的 MUL 路径会直接输出结果，而除法器则会将结果暂存，直到其适配器空闲为止。在完全冲刷的情况下，仲裁器的 `i_kill` 会抑制两个通道。

ROB 标签在标签尾部重新缠绕后即可被重用。ROB 仅在其入口空闲时才能容忍一个错误的完成操作。一旦标签被重新分配，ROB 就无法可靠地区分被挤占的指令的延迟完成操作与持有该标签的新指令的结果。因此，每个生产者都会在自己的边界处处理压缩后的数据：

- 这些垫片会挤压队列中的操作，当这些操作重新出现时，它们会被丢弃，或者，对于 FP 引擎来说，这些操作会在队列中被终止，详见 [fu_shims](fu_shims/README.md#flushes)。
- 这些适配器会将所持有的结果和正在传递的结果与冲刷点按年龄进行比对。
- LQ 降低了内存响应速度，并分阶段处理 CDB 结果，以处理较大的加载量。
- 仲裁器在完全冲刷的情况下抑制了两条通道。

分配遵循相同的规则。LQ 和 SQ 的分配使得 ROB 的冲刷门（`!i_flush_all && !i_flush_en`）能够被启用，因此 ROB、LQ 和 SQ 都会丢弃在冲刷过程中提出的请求。分派可以在陷入、xRET 或 FENCE 类冲刷时提出一个请求，因为前端终止信号会延迟一个周期到达。如果队列接受了该请求，那么队列中将保存一个与 ROB 从未分配的标签相关的条目，而后续对该标签的再次使用将导致队列中同时出现两个具有相同标签的条目。

每个完成操作也必须广播一次：如果第一个副本已退休后，另一个副本到达，并且该副本落在了被释放或重新分配的内存位置，那么这个副本也需要广播。具有 CDB 完成标志的操作，在标签可以被重新使用之前也必须进行广播。 JALR 在其分支更新时完成，此时端口 0 会呈现该结果，而其链接仍需到达 CDB，当 MUL 和 MEM 同时占用两个通道时，ALU 适配器会负责处理该链接。该标签标记了适配器所持有的结果对应的条目，ROB 不会将已标记的条目视为已完成，而槽位 2 在适配器持有其结果时不会让头+1 退休，因此链接永远不会到达重新分配的标签。其他条目在结果被持有时也不会被视为已完成。这里的 MEM 插槽需要特别注意，因为存储故障、SC 结果、未缓存的存储完成结果以及加载结果会按照这个顺序共享该插槽。LQ 在 MEM 多路复用器呈现结果时立即输出其结果。在冲刷之后，呈现的 MEM 结果总是会赢得一个通道，因为仅在双通道总线上，MUL 的优先级高于 MEM。因此，MEM 适配器永远不会持有结果。存储错误，其寄存器只显示一个周期，除非经过冲刷处理，否则会被广播，SC 结果仅在存储错误之后才出现在寄存器中，而未缓存的存储完成操作则会在 SQ 中，在存储错误和 SC 结果之后出现。

<a id="reservation-station-routing"></a>

### 预留站路由

| RS         | 深度 | 指令 |
|------------|-------|--------------|
| `INT_RS`   | 16 (`INT_RS_DEPTH`) | ALU 操作包括 LUI 和 AUIPC、移位操作、Zba/Zbb/Zbs/Zbkb/Zbkx、Zicond、条件分支、JALR、CSR*、ECALL、EBREAK、PAUSE（一个没有操作数的 NOP）、Zimop、Zcmop、Zihintntl、Zawrs（`wrs.nto`/`wrs.sto`）、Zicbop（`prefetch.*`）、其中 `VECTOR=1` 用于 OP-V 整数/掩码/滑动/OPFVV 向量算术（`VARITH` 和 `VARITH_X`），以及非法指令和取指故障的标记 |
| `MUL_RS`   | 4     | MUL/MULW/MULH\*/CLMUL/CLMULH/CLMULR/DIV\*/REM\*, 并且使用 `VECTOR=1`、`vsetvli`、`vsetivli` 和 `vsetvl` |
| `MEM_RS`   | 8     | 所有加载和存储操作（INT 和 FP）、AMO*、LR.W、LR.D、SC.W、SC.D、FENCE.I、SFENCE.VMA、`cbo.zero`、`cbo.clean`、`cbo.flush`、`cbo.inval` 和 `sinval.vma` |
| `FP_RS`    | 6     | 每个 F、D、Zfh 和 Zfa 都会执行以下指令：FADD/FSUB、FMUL、FMA（3 源）、FDIV、FSQRT、FMIN/FMAX、FMINM/FMAXM、FEQ/FLT/FLE、FLEQ/FLTQ、FCVT*、FCVMOD.W.D、FROUND/FROUNDNX、FLI、FMV.{X.H,H.X,X.W,W.X,X.D,D.X}、FCLASS、FSGNJ*，以及 `VARITH_F` 的标量操作数 |
| (无)     | n/a   | JAL、WFI、MRET、SRET、DRET、FENCE、`sfence.w.inval`、`sfence.inval.ir`，以及 `VECTOR=1`、`VTOX`、`VTOF`、`VARITH_C`、`VARITH_M`、`VLOAD` 和 `VSTORE`：仅限 ROB（以及 `VLOAD`/`VSTORE` 的 VMT），无需预留站条目 |

FENCE.TSO 和保留的 FENCE 模式使用普通的 FENCE 存储方式。FENCE 和 FENCE.I 忽略 rd 和 rs1。FENCE.I 还忽略其直接依赖项。

分派检查了 MEM_RS 容量，用于 FENCE 和 FENCE.I。包装器在普通 FENCE 的情况下省略了 MEM_RS 分配，包括解码为 FENCE 的 `sfence.w.inval` 和 `sfence.inval.ir`。FENCE.I 仍然需要一个行。两者都不使用 LQ 或 SQ。在 ROB 分配时，两者都已完成，序列化器会执行存储释放以及任何必要的指令同步操作。SFENCE.VMA 和 `sinval.vma` 使用 MEM_RS 来将操作数传递给 ROB。至少有两个驻存型 MEM_RS 条目存在 FP 活动重叠，其中之一是 FP 存储，该存储使用正常的 CDB 唤醒机制，包括 16 个周期的重新开启延迟。在包装器中，`MEM_RS_FP_STORE_SCOPE=0` 取消了 FP 存储的条件，而 `MEM_RS_FP_COOLDOWN_SHORT=1` 将延迟缩短至 4 个周期。 INT_RS 选择以最旧优先的方式发射，分支优先级在端口 0 上（`AGE_BRANCH_SCHED=1`），而最旧且仍处于就绪状态的非分支分支在端口 1 上的所有条目中（`ISSUE2_WINDOW=INT_RS_DEPTH`）。两个发射端口都启用了连续整数唤醒功能（`B2B_PORT1=INT_B2B_WAKEUP`）。 MUL_RS、MEM_RS 和 FP_RS 选择最低索引的就绪条目，MEM_RS 使 `ONEHOT_INDEX_ISSUE=1` 能够将一热编码的发射候选者输出到 LQ（参见包装器的 [内存发射选择](tomasulo_wrapper/README.md#memory-issue-selection)）。

`INT_RS_DEPTH` 必须是 2 到 32 之间的 2 的幂。在 `AGE_BRANCH_SCHED=1` 模式下，INT RS 的第二个发射端口会考虑所有 `INT_RS_DEPTH` 条目（以最低索引模式时，非零的 `ISSUE2_WINDOW` 可以将端口 1 限制在最低索引条目上，零或至少与 `INT_RS_DEPTH` 相等的值则会对整个站点进行扫描）。

混合的 INT/FP 指令，如 FCVT.W.S、FMV.X.W 和 FLW，这些指令会读取与相应源槽匹配的 RAT 中的各个源数据。

### FP 舍入模式

如果某个浮点运算指令的 `rm` 字段为 DYN，则分派会将当前的 `frm` 值替换到 RS 条目中。前端在分派任何 CSR 指令时，会保留较晚的指令，因此被替换的值始终是按照程序顺序排列的，而较晚的 `frm` 写入操作无法影响已经分派完毕的浮点运算。一条 DYN 指令，试图访问预留的 `frm`（地址 5 到 7）是无效的：ROB 记录着分配过程中的错误（参见其 [README](reorder_buffer/README.md#legality-checks-at-allocation)），因此该指令会陷入异常状态，且其结果永远无法退休。

### 2 宽分派

该 64 位取指器每周期执行一两条指令，可以是压缩格式或完整大小格式，其中包括那些跨越两个取指字的情况。它可以将第 1 个插槽中的条件分支指令与顺序路径上的非控制指令进行配对。如果预测该指令无法执行，PD 会丢弃该配对指令。指令包结束。没有任何插槽可以进行序列化，且第 2 插槽必须确保所有数据包都可用，且不能进行 FP 计算操作或向量指令操作。

在确认每个目标结构都有足够的空间容纳这两个组件后，分派系统会将这些组件作为一个整体进行分派，因此槽位 2 永远不会单独被分配。槽位 2 有自己的 RAT 查找、重命名、ROB 条目以及 RS 数据包。一个读取标签 1 目标的标签 2 源，会被重定向到同一周期中标签 1 所分配的 ROB 标签位置，因此该配对内部的依赖关系与其他被重新命名的依赖关系一样。

一个已重命名的源，其生产者已经完成了分派，但该源的 CDB 广播未命中。因此，分派系统为每个重命名的源寄存了一个修复查询（槽位 1 的频道 1 至 3，槽位 2 的频道 4 和 5，频道 6 保持空闲，因为槽位 2 从不进行 FP 计算操作）。一个周期后，包装器会检查 ROB，如果生产者已经完成，就会唤醒带有其值的 RS 条目。

每个指令包最多包含一个分支或跳转。其检查点会排除分支位于槽 1 时的槽 2 的重命名操作，并包含分支位于槽 2 时的槽 1 的重命名操作。有关指令包的规则，请参阅 [分派](dispatch/README.md)。

### 2 宽提交

ROB 每周期最多可以退休两条指令。当头和头+1 都完成退休时，两者会一起退休，且两者都没有引发异常，也没有进行串行化或向量化处理（CSR、FENCE、FENCE.I、SFENCE.VMA、WFI、xRET、AMO、LR、SC 或任何向量指令）。正确预测的提交可以在任何时间进行退休，而错误预测的或提前恢复的提交则单独从头部退休。RAT 和 SQ 在第二个时间槽有第二个提交端口，而第二个时间槽中正确预测的提交会通过自己的捕获路径来训练预测器。 INT 和 FP 寄存器堆各有两个写端口，这些写端口由双写端口分布式 RAM 构成，并配备了一个实时值表，该表在两个插槽都写入同一个寄存器时，会将读取操作引导到插槽 2 的写端口。

### 同周期旁路

匹配的 CDB 结果可以在同一周期内触发指令退休。在 ROB 头部，旁路处理普通的、非异常的情况。分支和跳转、CSR、 屏障指令、WFI 以及 xRETs 则使用它们通常的完成路径。在头部+1 处，任一通道的非异常匹配结果会被传递出去，并生成结果数据。两个宽度的危险门和槽 2 权限决定了该条目是否可以退休。

LQ 本身有旁路功能。MEM_RS 信号会提前一个周期通知其下一次发射，因此 LQ 可以提前记录地址更新信息，这样在 MEM_RS 周期时，该发射的地址就是有效的。开启地址转换后，前瞻标签和加载限定信号来自 DMMU S1 中仍然有效的操作。若 S1 为空或操作已取消，则使用当前发射的操作。LQ 可在 DTLB 查询结果稳定前准备好匹配。任一符合条件的条目无异常命中时直接进入 S2，其他操作经过 S1。只有 S2 的地址更新脉冲才能使匹配的条目地址有效。当 LQ 的 CDB 暂存寄存器为空，且没有存储结果等待时，来自内存、L0 缓存或 SQ 前端的加载数据会直接进入暂存寄存器，而不是通过条目的数据字段。参见 [加载队列](load_queue/README.md)。
