<!--
   Copyright 2026 Two Sigma Open Source, LLC

   Licensed under the Apache License, Version 2.0 (the "License");
   you may not use this file except in compliance with the License.
   You may obtain a copy of the License at

       http://www.apache.org/licenses/LICENSE-2.0

   Unless required by applicable law or agreed to in writing, software
   distributed under the License is distributed on an "AS IS" BASIS,
   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
   See the License for the specific language governing permissions and
   limitations under the License.
-->

# IMSIC

`imsic.sv` 实现了根据 RISC-V 高级中断架构（AIA）1.0 第 3 章所指定的 incoming MSI 控制器功能，适用于一组 hart 设备。每个 hart 设备都拥有机器级和超级 visor 级的中断文件（`imsic_file.sv`）。该文件记录消息信号中断（MSIs），将中断身份的 32 位存储信息保存到文件的页中，并在其中一个中断处于待处理且被激活时，向 hart 的机器或监督器发出外部中断信号。软件通过 Smaia 和 Ssaia 的 CSR 进行文件传输：`miselect` 和 `mireg` 负责处理低级文件，`mtopei` 负责处理机器级文件，`siselect` 和 `sireg` 负责处理高级文件，而 `stopei` 则负责处理超级管理员级别的文件。该模块为每个文件分配了一个端口，这些端口与 hart 的 CSR 文件相连。进程间中断是一种存储到目标 hart 页的操作。`frost_hart` 保存了 `cpu_ooo` 中 `csr_file` 旁边的两个文件，这些文件包含 63 个标识符以及 APLIC 的传递功能。CSR 文件实现了 Smaia 和 Ssaia 寄存器的接口。 `imsic_decode.sv` 将字存储转换为每个 hart 都有效的寄存信号以及共享的 11 位身份信号。`imsic.sv` 组合了该解码器以及用于独立验证的文件。SoC 直接提供 APLIC 线路，并仲裁 CPU 存储和 APLIC MSI 对存储解码器的输入。它的 PMA 窗口同时涵盖了两个文件区域。

## 参数

| 参数 | 默认值 | 范围 | 含义 |
|-----------|---------|-------|---------|
| `NUM_HARTS` | 1 | 1 到 4096 | Hart 指标为 0 到 `NUM_HARTS - 1`，包括机器级和主管级文件 |
| `NUM_IDS` | 63 | 63, 127, 191, ... 2047 | 每个文件中的中断标识为 1 到 `NUM_IDS`：比 64 的倍数少 1 个，符合规范要求 |
| `M_BASE_ADDR` | `0x4800_0000` | 与区域大小对齐 | 机器级区域的基址 |
| `S_BASE_ADDR` | `0x4810_0000` | 与区域大小对齐 | supervisor 级区域的基址 |
| `APLIC_DELIVERY` | 1 | 0 或 1 | `eidelivery` 支持 `0x40000000`，通过 APLIC 以直接模式进行传输 |

每个区域包含 2^k 页，每页大小为 4 KiB，其中 k = clog2(`NUM_HARTS`)。因此，一个 hart 的区域大小为 4 KiB，两个 hart 的区域大小为 8 KiB，三个或四个 hart 的区域大小为 16 KiB。如果某个参数超出范围、某个基址未与区域大小对齐，或者两个区域发生重叠，则仿真会在时间零时终止。 63 个身份是该规范的最低要求，Linux 和 OpenSBI 则接受设备树中的 `riscv,num-ids` 字段所指定的任何允许大小。

<a id="memory-map"></a>

## 内存映射

机器级文件构成了一个区域，而监督级文件则构成另一个区域，这种布局正是 AIA 所推荐的，Linux 和 OpenSBI 也期望如此：hart h 的级别文件等于该级别的基础页面加上 `0x1000` * h。

该 SoC 在 `0x4800_0000` 处映射了一个 2 MiB 的 PMA 设备窗口，该窗口与 `pma_device_page_ok` 中的 `page[19:9] == 11'h240` 相匹配。它允许取指和存储操作，但拒绝指令取指和原子操作。未使用的页面读取值为零，并忽略写入操作。每个文件区域可以容纳 256 个 hart，当前平台使用的是 hart 0。

| 文件页面的偏移量 | 寄存器 | 行为 |
|-------------------------|----------|----------|
| `0x000` | `seteipnum_le` | 写入身份 i，从 1 到 `NUM_IDS`，并设置其待处理位 |
| `0x004` | `seteipnum_be` | 相同，采用大端字节序中的 i |

任何等于 0 的写入操作，或者数值高于 `NUM_IDS` 的写入操作，以及其他任何偏移量的写入操作，都会被忽略，同样，在某个区域内，hart 索引的值达到或高于 `NUM_HARTS` 时，也会发生类似的情况。两个地区的所有地址显示的值均为零，包括 `seteipnum_le` 和 `seteipnum_be` 地址在内。

| 设备树节点 | `reg` | `interrupts-extended` |
|------------------|-------|-----------------------|
| 机器级，`compatible = "frost,imsics", "riscv,imsics"` | `M_BASE_ADDR`，区域大小 | 每个 hart 的 `cpu-intc` 为 11，按 hart 索引顺序排列 |
| 监督级，`compatible = "frost,imsics", "riscv,imsics"` | `S_BASE_ADDR`，区域大小 | 每个 hart 的 `cpu-intc` 有 9 个，按 hart 索引顺序排列 |

两个节点都携带 `interrupt-controller`、`msi-controller`、`#interrupt-cells = <0>`、`#msi-cells = <0>` 和 `riscv,num-ids`，其值都等于 `NUM_IDS`。Linux 和 OpenSBI 通过 `interrupts-extended` 条目的数量来计算 hart-index 位 k 的值，因此，一个列出所有 hart 的节点不需要 `riscv,hart-index-bits`。

CPU 节点声明了 `smaia` 和 `ssaia`。OpenSBI 在传递给 Linux 的树结构中禁用了机器 IMSIC 节点。FROST 没有 PMP，因此这隐藏了这些页面，同时不会阻止监督软件访问它们。通用兼容性指的是驱动程序所匹配的内容，`frost,imsics` 和 `frost,aplic` 在设备树绑定中也需要厂商条目，以便进行模式验证。

在 MSI 模式下，根 APLIC 节点的值为 `msi-parent = <&imsic_m>`，而监督节点的值为 `msi-parent = <&imsic_s>`，它们分别取代了直接模式下的 `interrupts-extended` 值。每个 APLIC 节点都有一个 `0x8000` 字节长的 `reg` 值，该值位于窗口偏移量 0 处，以及 `0x8000`、`interrupt-controller`、`#interrupt-cells = <2>` 和 `riscv,num-sources` 处。根节点使用 `riscv,children = <&aplic_s>` 和 `riscv,delegation = <&aplic_s 1 N>` 来表示第 1 到第 N 个源节点。 FROST 的 Linux 配置将每个有线源都进行了委托。[APLIC README](../aplic/README.md#device-tree) 提供了直接连接和 MSI 节点规则。

FROST 同时暴露了 IMSIC 节点和 APLIC `msi-parent` 链接。OpenSBI 使用机器文件来处理 IPIs。Linux 则使用主管文件来处理 IPIs，并由主管 APLIC 转发有线中断。CLINT 仍然可用于时间管理和旧的机器软件中断处理。

## APLIC 连接

根据 AIA 1.0 的建议，FROST 在系统复位时会将 `mmsiaddrcfg`、`mmsiaddrcfgh`、`smsiaddrcfg` 和 `smsiaddrcfgh` 硬连线并锁定到 IMSIC 的地址。SoC 从该模块的基址 `MMSIADDRCFG_RESET = M_BASE_ADDR >> 12`、`MMSIADDRCFGH_RESET = 0x80000000 | (clog2(NUM_HARTS) << 12)`、`SMSIADDRCFG_RESET = S_BASE_ADDR >> 12` 和 `SMSIADDRCFGH_RESET = 0` 中获取 APLIC 参数。对于两个 hart 位于 `0x48000000` 和 `0x48100000` 位置，这些位置分别对应于 `0x00048000`、`0x80001000`、`0x00048100` 和 `0x00000000`。IMSIC 则使用 `NUM_IDS = 63` 和 `APLIC_DELIVERY = 1` 作为对应的位置。

OpenSBI 仅在根 APLIC 节点具有 `msi-parent` 时才会对 APLIC 地址寄存器进行编程，当锁被设置时，它会跳过写入操作。Linux 则不会对这些寄存器进行编程。因此，被锁定的复位值也允许根域在直接模式下运行，而 supervisor 域可以在 MSI 模式下运行。当这些地址在复位时被锁定时，树形结构只能向 supervisor APLIC `msi-parent` 提供信息。

APLIC 的 56 位 MSI 端口与 CPU IPI 存储共享这个模块的 32 位存储端口。CPU 存储具有优先权，并保持 APLIC 的就绪状态为低。在缩小 APLIC 地址之前，请检查 31 以上的所有位是否都为零。任何高位位集的 MSI 都会被接受并丢弃，永远不会被截断为有效的页面。APLIC 主程序仅与 IMSIC 解码器连接。能够存储到文件中的存储设备会保留 APLIC 顺序，包括同一 hart 的机器和主管文件之间的顺序。SoC 和联合测试平台实现了这种连接。

## 接口

写入端口具有 APLIC 的寄存器写入模式，使用物理地址代替窗口偏移量，因为这些区域有自己的基地址。没有读取端口：SoC 在加载这些区域的数据时返回零值。

| 端口 | 含义 |
|------|---------|
| `i_wr_en`, `i_wr_addr[31:0]`, `i_wr_data[31:0]` | 一个 32 位存储：其物理地址以及以小端字节序排列的 32 位值。两个区域之外的地址将被忽略，且地址的位 1:0 不会被解码 |
| `i_aplic_meip`, `i_aplic_seip` | 根据 hart 索引，APLIC 的直接模式中断线路 |
| `o_meip`, `o_seip` | 每个 hart 的 `mip.MEIP` 和 `mip.SEIP` 的注册外部中断线路 |

AIA 仅支持自然对齐的 32 位对文件页面的访问，要求忽略其他访问方式，因此 SoC 仅会在进行 32 位存储操作时触发 `i_wr_en` 信号。存储操作在呈现该操作的周期之后一个周期才到达目标文件，按照规范要求，对某个文件的写入操作会保持有序。

每个文件在 hart 侧都有以下端口，其中机器级文件的端口前缀为 `i_m_` 和 `o_m_`，而 supervisor 级文件的端口前缀为 `i_s_` 和 `o_s_`。这些向量分别存储每个 hart：hart h 使用 `iselect` 的 8h+7:8h 位，`ireg`、`ireg_keep` 和 `ireg_set` 的 64h+63:64h 位，`topei` 的 32h+31:32h 位，以及其余部分的第 h 位。

| 端口 | 含义 |
|------|---------|
| `i_*_iselect[7:0]` | `*ireg` 访问的 `*iselect` 值 |
| `o_*_ireg[63:0]` | 所选的寄存器，来自文件的寄存器，组合型 |
| `o_*_ireg_illegal` | 该选项会指定一个在 XLEN 64 架构中不存在的寄存器，对 `*ireg` 的访问会引发非法指令异常。这一决策完全取决于选项本身。 |
| `i_*_ireg_we`, `i_*_ireg_keep[63:0]`, `i_*_ireg_set[63:0]` | 使用 Zicsr 更新所选寄存器：其下一个值是（value & keep）\| 设置 |
| `o_*_topei[31:0]` | `*topei`，已寄存 |
| `i_*_topei_claim` | 本次周期对 `*topei` 的写入操作 |

CSR 文件的操作方式与 funct3 相同，将 `csr_file.sv` 作为自己的寄存器来保存和设置操作数：csrrw 操作会保留 0 并设置操作数，csrrs 操作会保留所有 1 并设置操作数，而 csrrc 操作则会保留操作数的补码并将结果设置为 0。该文件会将更新应用到其所持有的寄存表中，因此，csrrs 或 csrrc 永远不会将未完成的位 stale 版本写回。

该声明是一种书面文件，因此 CSRR 文件仅会在涉及写入操作的 `*topei` 类型访问时触发 `i_*_topei_claim` 类型的响应：所有 csrrw 操作都会引发这种响应，并且是一个 CSRRs 或 CSRCC，其 RS1 或立即字段不为零，无论操作数的值如何。一个纯读取操作，无论是 csrrs 还是 csrrc，并且包含 x0，不得进行声明，因为 `csr_file.sv` 的通用写使能也被设置为这些操作，所以声明将采用其解码后的写意图来进行。该 CSR 文件在陷入情况下不会引发任何异常，并且会判断权限：在可写入的 `mvien` 的 CSR 文件中，设置 `mvien` 位 9 后，对 `stopei` 的 S 模式访问，或者对 `sireg` 的访问，同时任意选择 `0x70` 到 `0xFF` 中的选择（包括预留的选择），都会引发非法指令异常，FROST 的 `csr_file.sv` 将 `mvien` 硬连设为只读零值，因此，`mvien` 永远不会阻塞对 S 模式文件的访问。 Smstateen 分别需要 `mstateen0.IMSIC` 用于 S 模式 `stopei` 以及间接中断文件访问，还需要 `mstateen0.CSRIND` 用于 `siselect`/`sireg`。这两个值都可以使机器复位到零状态，机器固件在进入 S 模式之前会授予访问权限。非法选择器会导致陷入。请参阅 [状态启用 CSR 规则](../../cpu_and_mem/cpu/README.md#state-enable-csrs)。

## 中断文件的寄存器

| `*iselect` | 寄存器 | 行为 |
|------------|----------|----------|
| `0x70` | `eidelivery` | 0：交付未完成。   1：文件已成功交付。   `0x40000000`：一个 APLIC 正在交付中（低于此状态）。   WARL：当新值的第 30 位被设置且 `APLIC_DELIVERY` 为 1 时，会保留 `0x40000000` 的值，否则，第 0 位会被保留。 |
| `0x72` | `eithreshold` | 当值为非零时，其之上的身份不会中断，也不会被报告。WLRL，clog2(`NUM_IDS` + 1)位 |
| `0x80` + 2w | `eip` 字位 w（规范中的 `eip2w`） | 待处理的身份信息，从 64w 到 64w+63，第 i 个身份的位 i % 64 |
| `0xC0` + 2w | `eie` 字，w (`eie2w`) | 相同身份的启用位 |

第一个字的位 0，对于不存在的身份 0 来说，是只读的零值，而 `NUM_IDS` 以上的身份对应的位也是只读的零值。最后一个已实现的字以上的位也是只读的零值。软件可以通过 `eip` 以及 MSIs 来设置或清除这些待处理的位。这些名为 `eip1`、`eip3`……以及 `eie1`、`eie3` 的变量，从 `0x81` 到 `0xBF` 以及从 `0xC1` 到 `0xFF` 被选中，这些变量仅存在于 XLEN 32 的版本中。`o_*_ireg_illegal` 负责报告这些变量的值，而这些变量在接收到数据时显示为零，并且会忽略所有的写入操作。保留选项选择 `0x71` 和 `0x73` 到 `0x7F`，这些位置读取的值为零，并忽略写入操作，而指定选项则不会为它们提供任何例外情况（一个在 `mvien` 位置可写入数据的 CSR 文件仍然可以通过 `mvien` 位的第 9 位来禁止 S 模式的访问）。选择以下 `0x70` 并不属于 IMSIC：CSR 文件会对其进行解码，其中主要中断的优先级为 `0x30` 到 `0x3F`。CSR 文件还决定了在访问该端口之前，高于 `0xFF` 的值，这些值仅取低 8 位。

`*topei` 表示最低级别的待处理且已启用的身份，当 `eithreshold` 不为零时，该身份位于第 26 至 16 位，其优先级则通过第 10 至 0 位来表示，当没有此类身份时，该位的值为零。该值不依赖于 `eidelivery`。向 `*topei`、`i_*_topei_claim` 写入数据，会清除同一周期中身份 `o_*_topei` 的待处理位，并忽略所写入的值，当 `*topei` 为零时，该操作不会产生任何影响。因此，对 `*topei` 执行 csrrw 操作时，会读取一个身份并在一次访问中将其占用。 `o_*_topei` 仅通过文件的寄存器进行注册，因此它会报告这些寄存器在上一周期的状态：在发出一个请求、进行一次 `*ireg` 写入或执行一个 MSI 之后，它会显示寄存器在下一周期的状态。因此，hart 在断言或 `*ireg` 写入操作与其下一次 `*topei` 读取或断言之间，必须至少间隔一个周期。FROST 的 CSR 访问操作从来不会连续发生，这一点由 `cpu_ooo` 中的断言来检测。在两次访问之间，MSI 只会修改文件，并且只会增加待处理位，因此，所声称的身份始终处于待处理状态且被启用。

### 反复声明

[RISC-V AIA 1.0 中断优先级规则及最高外部中断 CSRs](https://docs.riscv.org/reference/aia/v1.0/IMSIC.html) 在每次声明中都需要使用最低级别的合格身份。在丢失声明时，不存在年龄覆盖或限制，而软件或设备则会持续尝试获取较低的编号。如果编号 1 和 63 都被启用且处于待定状态，且阈值为零，那么声明 1 将会导致 63 个编号处于待定状态。在每次选择之前，可以重复进行 1 次新的 MSI 操作，这一过程可以无限重复。一旦补给停止，在最后一个 1 号单位之后，第一个符合规定间隔要求的请求将返回 63。更一般地说，当所有功能都已启用，阈值也已确定，且没有新的待处理比特时，符合条件的 ID N 最多只能处理 N-1 个请求。

`test_refreshed_interrupt_priority` 检查 1,024 个同时进行的请求和刷新操作，然后检查 1、63 和零个请求。`imsic_msi_test` 重复上述过程，但在运行中的内核中采用不同的存储和 CSR 操作。它检查在每个文件中各 64 个请求中，每个请求完成后仅剩 63 个请求未处理。

## 交付

当 `eidelivery` 为 1 且某个身份状态处于启用状态，并且低于非零的 `eithreshold` 时，文件行会被设置。当 `eidelivery` 为 0 时，行会被清除。与 `*topei` 类似，该存储单元从文件的寄存器中注册，并在一个周期后跟随它们：在一个周期内提交给写端口的存储操作会在下一个周期的末尾设置其待处理位，并可以在一个周期后提升该存储单元的状态，而最后一次这样的操作会在一个周期结束后使该存储单元失效。

在 `APLIC_DELIVERY` 的情况下，`eidelivery` 可能持有 `0x40000000`。此时，hart 在文件级别的外中断来自 APLIC，以直接传输模式进行传输，发生在 `i_aplic_meip` 或 `i_aplic_seip` 上，并且该中断会被再次寄存。在这种情况下，文件的行为就像 `eidelivery` 为 0 一样，它仍然会记录 MSIs 并报告 `*topei` 的值。复位会设置 `0x40000000`，因为规范要求在支持该值的情况下进行复位操作。那些不了解 IMSICs 的软件，包括 FROST 现有的直接交付程序、仅列出 APLIC 的 Linux 设备树，以及没有 IMSIC 节点的 OpenSBI，因此会保留来自 APLIC 的外部中断。 OpenSBI 和 Linux 在各自的层面上都会写入 `eidelivery` 1，当它们的设备树指定了 IMSIC 时。这样，固件可以通过机器级文件处理进程间中断，而 Linux 则通过监督文件处理 IPIs 和 APLIC MSIs。如果没有 `APLIC_DELIVERY`，`eidelivery` 只能保持 0 或 1，并且会复位到 0，此时 APLIC 的输入将被忽略。

## 同时发生的事件

[仿真覆盖点](../../../../tests/README.md#cover-points) 计数包含一个 MSI，该 MSI 在循环中设置身份，使得某个声明能够清除该身份，同时，该 MSI 还在循环中设置了一个待定位比特，使得某个 CSR 写入操作能够清除该待定位比特。

`imsic_collision_test` 通过 APLIC 发送连续的 MSI 信号，同时软件会声明自己的身份或清除其待处理状态。每个突发中的最后一个 MSI 会设置一个标记身份，然后软件会检查所读取的身份是否正是它之前发送的待处理状态，并清空文件。测试平台会将每次碰撞的结果与文件模型进行比对。

一个周期内的更新按以下顺序生效：首先进行声明操作，接着进行 `*ireg` 写入操作，然后是 MSI 操作。`*ireg` 读取操作会报告在以上三种操作之前的状态，而 `*topei` 读取操作则报告在之前一个周期内的状态。因此，MSI 的行为就像是在 hart 端访问之后的同一周期内才发生的操作，而 AIA 允许这种操作，因为存储对文件的影响可能会延迟：

| 在一个周期内，针对一个文件 | 结果 |
|---------------------------|--------|
| 关于身份 i 的 MSI 以及关于 i 的声明 | 该声明阅读并确认了 i，在边缘处理后，i 再次处于待处理状态。 |
| 关于身份 j 的 MSI 以及声明 i | 该声明指出，i; j 在边缘之后仍待处理，如果 i; j 获胜，那么 `*topei` 将在之后的一轮中报告这一结果。 |
| 针对 i 的 MSI，以及向 i 的 `eip` 字长写入 `*ireg` 数据 | 读取操作会返回旧的字，如果字已经处于待处理状态，则会保留“i”的值。写入操作生效后，MSI 会设置“i”的值为待处理状态，这样该字在边缘处理后就会处于待处理状态。 |
| 一个 MSI 操作，以及对 `eie`、`eithreshold` 或 `eidelivery` 的写入操作 | 两者同时生效 |
| 一项索赔和一项 `*ireg` 记录 | 写入操作适用于声明之后的状态，CSR 文件每次只发射一个 CSR 访问，因此不会出现这种情况。 |

因为存储设备在呈现该文件的那一个周期之后，又有一个周期才能够访问该文件，所以与 hart 侧访问在同一周期中访问该文件的 MSI，实际上是在该文件被写入端口之前的一个周期就已经被呈现了。与 hart 侧访问在同一周期中呈现的存储设备，其效果会在该周期之后又有一个周期才会显现出来。写入不同文件之间不会相互干扰。

## 复位

复位会清除每个文件的待处理位和使能位，同时会将 `eithreshold` 设置为 0，并将 `eidelivery` 设置为 `0x40000000`，而 `APLIC_DELIVERY` 则保持不变。关于其他值的说明则未明确给出。

## 未实现

没有客户中断文件，因为 FROST 没有 H 扩展名，因此没有 `vsiselect`、`vsireg` 或 `vstopei` 状态，地址中也没有客户索引位。hart 端的端口仅支持 XLEN 64：XLEN 32 的奇数 `eip` 和 `eie` 寄存器是不合法的选择。除了对齐的 32 位存储之外，其他类型的访问都被忽略，而不会被报告为访问故障，这符合规范的要求，SoC 在写入端口之前会过滤这些访问。文件的大小由 `NUM_IDS` 固定，软件无法更改。主要的中断优先级（`*iselect` `0x30` 到 `0x3F`）属于 CSR 文件。

<a id="verification"></a>

## 验证

测试平台 `verif/cocotb_tests/imsic/test_imsic.py` 驱动写入端口以及每个文件的 hart 侧端口，并每周期比较每个文件的 `*ireg` 读取值、非法标志以及 `*topei`。在每次循环结束后，还会比较每个 hart 的两条数据线，并使用循环级模型进行验证（`imsic_model.py`）。它检查每个文件的全部 256 个选择项、`eidelivery` 和 `eithreshold` 的写入规则，三种 Zicsr 形式中的 `eip` 和 `eie` 字，随机选择的字节顺序中的全部身份（共 2047 个）的 MSIs，身份 0 以及高于 `NUM_IDS` 的值，其他偏移量，未使用的页面，以及区域之外的地址、`*topei` 和声明，每个 `eidelivery` 值的线路、上述同时发生的事件、不同的 hart 和级别、OpenSBI 和 Linux 的 IMSIC 驱动程序的寄存器序列，以及连续循环中的随机流量。这种类似 CPU 的序列在每次写入或请求之后都会留下一个周期。争用和随机测试还会进行相邻访问的测试，包括第二次请求，该请求会再次读取相同的数据。目标测试针对每个文件中的字边界，与 MSI 进行冲突或核对，以确认该身份的准确性，并在 MSI 延迟时检查一次循环间隔。该测试包括相同的阈值、不存在的身份情况，以及同时存在的待定位比特和冲突情况。 `tests/test_run_cocotb.py` 以三种形式运行该套程序，`imsic`（两个 hart，191 个恒等式，`imsic_default` 为默认设置，`imsic_limits` 则包含三个 hart，2047 个恒等式，不支持 APLIC 交付，其他基础设置也相同）。

形式验证中，目标 `formal/imsic.sby` 会检查模块中 `ifdef FORMAL` 块中的属性，这些属性是根据规范中的寄存器映射和规则编写的，与逻辑部分无关。对于每个文件：`*topei` 是循环之前的最低候选值，如果没有循环则为零，在没有任何声明的情况下，则使用 `*ireg`。如果仍然存在候选值，则继续使用该值，当 `eidelivery` 为 1 且存在循环之前的候选值时，该值会被明确设置，或者根据 APLIC 的线路设置 `0x40000000`。每个 `*ireg` 的读取都符合映射要求，而 `0x81` 中的奇数位选择才是不合法的，每个 `eip` 和 `eie` 位、`eithreshold` 和 `eidelivery` 则完全遵循前一个周期中的更新、写入和 MSI 要求。因此，MSI 会精确地设置其对应的位，写入操作会清除相应位，除此之外不会有其他变化，而复位则会使数值恢复到复位时的值。对于解码过程：每个文件都恰好获得属于自己的存储数据，这些数据包含其身份信息，这些信息会在下一个周期中再次出现。复位操作会在第一个周期中执行，之后的输入则可以是任意值。 `bmc`、`prove` 和 `cover` 分别使用两个 hart 以及 63 个与 APLIC 传输相关的身份，`prove_harts3` 和 `cover_harts3` 则分别使用三个 hart 以及 191 个不依赖 APLIC 传输的身份，而 `prove_ids511` 则仅使用一个 hart，但拥有 511 个身份。在仅使用一个 hart 以及 2047 个身份的情况下，深度为 3 的 `bmc_ids2047` 可以执行解码、寄存器读取以及单笔写入操作。两个 `prove_ids2047_prio_*` 任务负责检查候选对象的筛选以及最低符合条件的身份信息。另外三个 `prove_ids2047_*` 任务则负责检查控制与寄存器访问、待处理与启用更新操作，以及诸如索赔清算等特定情况。深度为 6 的 `cover_ids2047` 任务则负责执行优先级流水线处理以及索赔相关操作。仿真 `imsic_limits` 使用了三个处于相同身份极限的 hart。

测试平台 `verif/cocotb_tests/aplic_imsic/test_aplic_imsic.py` 使用 `hw/sim/aplic_imsic_test_harness.sv` 以及注册表形状 `aplic_imsic_h1` 到 `aplic_imsic_h4`。它使用一台到四台 hart 来检查两种中断级别、锁定地址、源地址以及 `genmsi` 传输方式、直接通道传输、EOI 级别以及竞争情况、CPU 存储仲裁、标记排序，并在 32 位 IMSIC 端口之前拒绝每一个高位地址位。

该文件仅通过一棵 `imsic_priority` 树来计算最高优先级身份、其一热解码结果以及寄存器中的输出数据。因此，无需进行 `*ireg` 写入或 MSI 操作，这些操作会在循环过程中自动完成。该树结构包含八个身份组以及 64 个身份词，这些词可以并行查找更早的候选者。每个身份位都是固定掩码的一种简化形式。`PREDECODED_SELECT` 接受按顺序排列的已经寄存的一热选择，这些顺序为 eidelivery、eithreshold、eip 词、eie 词。`PREDECODED_MSI` 则接受已经寄存的身份位图。 CPU 同时使用这两种方式，独立的控制器则使用组合式解码器。选择解码和 MSI 位图必须描述相应的二进制选择和 MSI 输入。身份零始终被忽略。`formal/imsic_file.sby` 在 CPU 的配置中用于标识文件的属性，两种解码方式都被记录下来。

CPU 程序 `imsic_csr_test`、`imsic_msi_test` 和 `imsic_aplic_coexist_test` 在中断组 CI 中运行。他们涵盖了 CSR 的合法性、SEIP 的读取-修改-写入操作与主动交付、主要中断优先级、存储字节顺序以及被忽略的大小、转换后的 MSI 存储、WFI 唤醒、陷入声明、阈值、交付选择、UART/DMA 直接交付以及 APLIC MSI 转发。 OpenSBI 烟雾测试用于检查固件是否选择了其 `aia-imsic` IPI 设备。
