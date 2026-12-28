# TestRIG

[TestRIG](https://github.com/CTSRD-CHERI/TestRIG) 将 FROST 与 [Sail RISC-V 模型](https://github.com/riscv/sail-riscv)（即可执行的形式规范）进行比较，每次只比较一条指令。其验证引擎 QuickCheckVEngine，从模板中生成随机的指令序列，将这些序列通过 RVFI-DII 协议发送给两个实现体，并比较每个已退休指令的跟踪信息，包括目标寄存器、值、下一个程序计数器、陷入状态以及特权模式。对于标量存储，比较包括地址、字节掩码和数据。对于向量存储，比较会清除 Sail 的负载，以排除无法捕获的向量存储，并通过标量目标或内存回读在跟踪中检查向量数据。默认情况下，它会将不匹配的情况缩小为简短的反例。

定向测试会检查其作者所选择的行为，而“ torture suite”则会在固定的测试样本上比较最终状态。 TestRIG 在每次运行时都会生成新的序列，能够达到编译器和有向测试无法实现的编码和排序方式，并且会针对 FROST 作者并未编写的参考标准来评判每条指令。它已经找到了四个针对 [发射 #58](https://github.com/twosigma/frost/issues/58) 的符合性错误，并已经修复了这些错误。

| 路径 | 内容 |
|------|----------|
| [`tests/test_testrig.py`](../../tests/test_testrig.py) | 运行者：启动仿真和引擎 |
| [`verif/cocotb_tests/test_rvfi_dii.py`](../cocotb_tests/test_rvfi_dii.py) | RVFI-DII 服务器，用于模拟的片上系统 |
| [`hw/sim/frost_rvfi_dii.sv`](../../hw/sim/frost_rvfi_dii.sv) | 仅仿真验证框架：指令注入、指令退休记录、设备 RAM |
| [`hw/sim/frost_rvfi_platform.sv`](../../hw/sim/frost_rvfi_platform.sv) | 具有固定延迟指令注入接口和一致性缓存的仿真平台 |
| [`rvfi_dii.py`](rvfi_dii.py) | RVFI-DII 数据包格式 |
| [`preamble.py`](preamble.py) | FROST 在每次复位后运行，在测试之前 |
| [`atomics.py`](atomics.py) | 随机扩展测试（参见 [A 扩展](#the-a-extension)） |
| [`fp_ext.py`](fp_ext.py) | 随机标量 FP 测试（F、D、Zfh 和 Zfa）（参见 [标量浮点运算与 Zcb](#scalar-floating-point-and-zcb)） |
| [`compressed_mops.py`](compressed_mops.py) | 随机 Zcb、Zcmop、Zimop 和 Zihintntl 测试（参见 [标量浮点运算与 Zcb](#scalar-floating-point-and-zcb)） |
| [`mmu.py`](mmu.py) | 随机进行的 Sv39 MMU、ASID、SFENCE.VMA 以及 Sstvala 测试（详见 [Sv39 MMU、缓存块操作以及 Sstvala](#sv39-mmu-cache-block-operations-and-sstvala) 部分） |
| [`cmo.py`](cmo.py) | 随机 Zicbom、Zicboz、Zicbop、Zawrs、设备窗口测试，以及 Sstvala 测试（参见 [Sv39 MMU、缓存块操作以及 Sstvala](#sv39-mmu-cache-block-operations-and-sstvala)） |
| [`misaligned.py`](misaligned.py) | 在宽度、偏移、边界以及第二页故障情况下进行的定向未对齐加载和存储操作（参见 [未对齐的加载和存储操作](#misaligned-loads-and-stores)） |
| [`page_transitions.py`](page_transitions.py), [`page_transitions_oracle.py`](page_transitions_oracle.py) | 定向 Sv39 页面过渡轨迹及其预期值、回复检查以及阴性对照（参见 [页面切换](#page-transitions)） |
| [`vector.py`](vector.py) | 向量指令随机测试（参见 [向量扩展](#the-vector-extension)） |
| [`vector_segments.py`](vector_segments.py) | 用于生成覆盖所有 252 个基 V 段编码（`--vector-segments`）的五段存储矩阵轨迹的确定性种子生成器 |
| [`sail_frost.json`](sail_frost.json) | 使用验证框架的 FROST 架构设置与开发验证框架的内存映射 |
| `sail_frost_vlen128.json`, `sail_frost_vlen256.json`, `sail_frost_vlen512.json` | 在 `sail_frost.json` 上的覆盖层，这些覆盖层会激活向量单元（`V`、`Zvfh`、`Zvfhmin`、`Zvbb`、`Zvbc`、`Zvkg`、`Zvkned`、`Zvknha`、`Zvknhb`、`Zvkt`），且这些向量单元的长度相同，它们仅在 `V.vlen_exp` 上有所不同。 |
| [`traces/`](traces/) | 保存的反例，在持续集成过程中重新使用 |
| [`traces/ssstateen.S`](traces/ssstateen.S) | Smstateen/Ssstateen 复位后，共享的 WARL 字段和 M/S/U 访问控制会发生变化，同时会有明确的预期值和陷入断言 |
| [`sscofpmf/controls.S`](sscofpmf/controls.S) | 确定性 Sscofpmf 委派、控制的实现 HPM 别名，在 CI 中使用 `--sscofpmf` 进行重放 |

使用 `--zcb 50` 可以生成随机的 Zcb、Zcmop、Zimop 和 Zihintntl 轨迹（[`compressed_mops.py`](compressed_mops.py)）。该生成器使用全宽度操作数，并对 Zcb 加载和存储进行采样，这些采样基于两个缓存的 DDR 基础、MOPs、NTL 提示、整数流量以及保留的邻居节点。这条有向路径 [`traces/zcb_zimop_zcmop_ntl.S`](traces/zcb_zimop_zcmop_ntl.S) 涵盖了所有的 MOP 列表。

标量密码追踪使用 `--crypto 50`。生成器提供全宽操作数、源和目标别名、依赖关系、整数乘法和除法流量、转移分支以及环境调用。`--seed` 使得这些追踪能够重现。除了无进位乘法之外，它们还运行 XPERM4 和 XPERM8。Sail 配置支持 Zbc、Zbkc 和 Zbkx。

在仓库自有的 Sail 配置中，Smstateen 和 Ssstateen 被启用，而 H 被禁用，且缺失状态字段为只读且值为零。Sail 0.16 并未对 AIA 进行建模，因此其 `mstateen0` 掩码中缺少 CSRIND/AIA/IMSIC 字段。保存的 `traces/ssstateen.S` 执行了常见的字段检查，`ssstateen_test` 则检查完整的 FROST 掩码以及 AIA 控制机制。已固定的 riscv-arch-test 版本没有状态启用测试源。

## 运行

霜冻镜像提供了 `sail_riscv_sim` 和 `QCVEngine`。来自仓库根目录：

```bash
./scripts/frost.py run make -C tests clean
./scripts/frost.py run python3 tests/test_testrig.py                       # 每个默认模板，每个包含 50 个测试
./scripts/frost.py run python3 tests/test_testrig.py --include '^(mem|pte)$' --tests 500
./scripts/frost.py run python3 tests/test_testrig.py --trace tests/testrig_failures/failure-<time>.S
./scripts/frost.py run python3 tests/test_testrig.py --trace-dir verif/testrig/traces
./scripts/frost.py run python3 tests/test_testrig.py --atomics 200         # A-扩展测试
./scripts/frost.py run python3 tests/test_testrig.py --mmu 40              # Sv39 MMU、ASID 以及 SFENCE.VMA 测试
./scripts/frost.py run python3 tests/test_testrig.py --cmo 80              # CMO、预取、Zawrs 和 Sstvala 测试
./scripts/frost.py run python3 tests/test_testrig.py --fp-ext 60 --test-length 250  # 标量 FP（F、D、Zfh 和 Zfa）测试
./scripts/frost.py run python3 tests/test_testrig.py --zcb 50              # Zcb、Zcmop、Zimop 和 Zihintntl 测试
./scripts/frost.py run python3 tests/test_testrig.py --wfi                 # 引导的 WFI 陷入、唤醒并陷入
./scripts/frost.py run python3 tests/test_testrig.py --misaligned          # 定向的未对齐加载、存储以及第二页错误
./scripts/frost.py run python3 tests/test_testrig.py --page-transitions    # 定向 Sv39 重新映射、拒绝与重试
./scripts/frost.py run python3 tests/test_testrig.py --page-transition-controls  # 它们的阴性对照
./scripts/frost.py run python3 tests/test_testrig.py --sscofpmf           # 确定性计数器控制
./scripts/frost.py run python3 tests/test_testrig.py --vector 12 \
  --vector-source-widths --vector-directed --seed 42 --vlen 128
./scripts/frost.py run python3 tests/test_testrig.py --ddr-capacity-log2-bytes 37 --trace-dir verif/testrig/traces
```

`FROST_SAIL_RISCV_SIM` 可以选择一个包装器，该包装器在运行 Sail 时保持活跃状态。运行程序会验证监听器是否属于已启动的进程或其子进程，并让连接对 `QCVEngine` 保持可用。

当可用时，仿真器会重复使用匹配的 `rvfi_dii` 构建版本。对 DDR 容量、VLEN 或 WFI 超时时间的更改可以选择不同的模型，或者触发重新构建。在准备模型之后，仿真器会在启动仿真之前写入 `sw.mem` 和 `sw64.mem`。这些启动镜像在并行工作模式下处于 `FROST_COCOTB_WORK_DIR` 状态，在串行运行模式下则处于 `tests/` 状态，每次运行只会删除自己的镜像。反例则被放到 `tests/testrig_failures/` 状态。仿真日志、Sail 的日志以及引擎的输出（`engine.log`）和指令覆盖率表则被放到 `tests/testrig_logs/` 状态。在该日志目录中生成的 Sail 配置记录了选定的 DDR 容量。运行工具为 FROST 的 RTL 提供了相同的设置，并启用了全宽稀疏 DDR 仿真模型，默认值为 1 GiB。这是一个仿真模型，而非物理 DDR 控制器测试。一个反例文件将序列列为 `.4byte` 个字，且两个跟踪信息都包含在注释中，`--trace` 次重复该序列，而编辑这些字是快速定位错误的最佳方法。`FROST_RVFI_DII_DEBUG=1` 记录了验证框架收集到的每一条记录，包括前言部分。

成功的运行以 `TestRIG PASS: compared <traces> traces and <instructions> instructions; expected at least <traces> traces and <instructions> instructions; logs in <directory>` 结束。计数来自指令请求以及两种实现方式的 RVFI 回复。版本协商、停止令牌以及 FROST 的复位前导码不计入指令计数中。 QuickCheck 已完成的零尺寸案例计为“轨迹”，会话必须至少比较一条指令。所有非停止的执行数据包均计入总数，包括那些 RVFI 字节为 `valid` 的空响应数据包。该传输载体携带了用于比较的执行记录，那个字节并不用于过滤数据包数量。

空运行会以非零状态退出，并输出一行 `TestRIG FAIL`，列出预期结果和实际结果。重放时必须提供已有的轨迹文件，或包含 `.S` 文件的目录（也会搜索子目录）。每个重放文件必须包含至少一条 `.4byte` 或 `.2byte` 指令。必须比对所有请求的轨迹和指令，且各个实现都必须返回所有注入的指令。使用生成器时，每个选定模板都必须达到指定的测试数量。默认标量架构配合默认过滤器时，20 个模板名都必须恰好出现一次。允许单个用例的大小为零，但每个测试块都必须比对实际指令。若过滤器或架构未选中任何可运行的模板，测试会失败。

引擎断开连接后，FROST 和 Sail 都必须正常退出。运行器会检查新生成的 `frost.xml`，确认 `test_rvfi_dii` 确实执行并通过。任一端失败或报告无效时返回状态码 2，以区别于注入向量不匹配时预期的状态码 1。显式指定的测试数量和指令上限都必须为正数，包括各生成器选项的计数。

重放路径是相对于命令的工作目录而言的。上述示例是从仓库的根目录开始执行的。如果直接从 `tests/` 发起调用，则应使用 `python3 test_testrig.py --trace-dir ../verif/testrig/traces`。

探测程序在保持两个探测套接字打开的同时，选择两个回环 TCP 端口，然后释放这些端口，以便 Sail 和 FROST 能够进行绑定。这样可以防止操作系统为这两种实现分配相同的临时端口。

该验证框架使用两个 MAC 时钟以及它们的时钟正常输入为低电平（在 `rvfi_dii` 注册表条目中的 `nic_mac_clocks=False`）。设备的加载和存储操作使用验证框架的 RAM。验证框架和 DMA 引擎 AXI4-Lite 的请求通道被设置为低电平。允许访问验证框架中的 RAM。 `FROST_NIC_MAC_CLOCKS=1` 启动用于比较运行的 MAC 时钟。该设备使用 `i_clk` 作为 CPU 和 SoC 的时钟源，并需要 `ASYNC_CPU_CLOCK=0`。独立的 CPU 边界属于生产中的 `platform_top` 集成阶段。

CI 并行运行四个标量 TestRIG 作业。每个作业分别执行以下测试：每个模板 100 个序列测试、200 个 A-扩展测试、40 个 Sv39 MMU 测试、80 个 CMO 和 Sstvala 测试、60 个标量 FP 测试（`--fp-ext 60 --test-length 250`），以及 50 个 Zcb、Zcmop、Zimop 和 Zihintntl 测试（`--zcb 50 --test-length 200`）。 Shard 1 还会重新执行 `verif/testrig/traces`，并运行 `--misaligned`、`--page-transitions`、`--page-transition-controls`、`--crypto 50`、`--svinval 50`、`--sscofpmf` 和 `--wfi`，Shard 3 则执行启动断言控制（`tests/random_start_sweep.py --require-controls`）。每个作业都使用自己的 DDR 模型时序来模拟 SoC（`FROST_DDR_MODEL_SEED`，参见 [tests/README.md](../../tests/README.md#environment-and-output)）。

| 选项 | 默认值 | 含义 |
|--------|---------|---------|
| `--arch` | `rv64imfdcs_zicsr_zifencei` | 模板目标架构（`rv64imafdcs_zicsr_zifencei` 包含 `--atomics`、`--misaligned`、`--mmu` 或 `--cmo`，`rv64imafdcsv_zicsr_zifencei` 包含 `--vector`、`--vector-segments` 或 `--vector-ext`） |
| `--tests` | 50 | 每个模板的测试次数 |
| `--ddr-capacity-log2-bytes` | 30 (1 GiB) | 为 FROST 和 Sail 同时设置 DDR 地址窗口，可接受的值为 30–37（1–128 GiB） |
| `--atomics` | 关闭 | 执行这么多随机的 A-扩展测试，而不是使用模板。 |
| `--mmu` | 关闭 | 重新执行这么多随机的 Sv39 MMU、ASID、SFENCE.VMA 以及 Sstvala 测试，而不是使用模板进行测试。 |
| `--cmo` | 关闭 | 请重新执行这么多随机的 Zicbom、Zicboz、Zicbop、Zawrs、设备窗口以及 Sstvala 测试，而不是使用模板。 |
| `--wfi` | 关闭 | 使用有界 DUT 等待时间以及 Sail 回复标准化技术，重新记录有指导的 WFI 跟踪数据 |
| `--crypto` | 关闭 | 重复进行这么多标量密码学测试 |
| `--zcb` | 关闭 | 重新执行这么多次 Zcb、Zcmop、Zimop 和 Zihintntl 测试 |
| `--fp-ext` | 关闭 | 重复进行如此多的标量 FP 测试（F、D、Zfh 和 Zfa） |
| `--svinval` | 关闭 | 重新执行这么多随机的 Svinval 测试（`verif/testrig/svinval.py`），而不是使用模板 |
| `--page-transitions` | 关闭 | 重新播放有方向的页面转换轨迹，并检查双方的每一条回复（参见 [页面切换](#page-transitions)） |
| `--page-transition-controls` | 关闭 | 在每个页面过渡控制中修改一条回复，并且只有当所有回复都被拒绝时，才通过。 |
| `--sscofpmf` | 关闭 | 重新播放确定性计数器控制轨迹（`verif/testrig/sscofpmf/controls.S`），`--trace` 会覆盖该轨迹路径。 |
| `--vector` | 关闭 | 在配备向量单元的内核上重复进行这么多随机向量指令测试（参见 [向量扩展](#the-vector-extension)） |
| `--vector-length` | 20 | 每个生成的向量追踪的运算组数 |
| `--vector-source-widths` | 关闭 | 将定向整数、浮点数以及内存源宽度的数据轨迹添加到 `--vector` 中。 |
| `--vector-directed` | 关闭 | 将定向向量 CSR、标量结果、分数 LMUL、浮点运算、缓存的 DDR 以及未缓存的区域内存跟踪数据添加到 `--vector` 中 |
| `--vector-segments` | 关闭 | 重新播放从 `verif/testrig/vector_segments.py` 以及 `verif/testrig/vector_segment.S` 生成的五个种子分段轨迹（当省略 `--vlen` 时，将其设置为 128） |
| `--vector-ext` | 关闭 | 重新播放有方向的 RVA23 向量扩展轨迹（省略时将 `--vlen` 设置为 128） |
| `--vlen` | 128，带 `--vector` / `--vector-segments` / `--vector-ext` | 以该向量长度（128、256 或 512）的向量单元构建 FROST，并配置 Sail 以匹配，需要使用 `--trace` 或 `--trace-dir` 来重新播放向量轨迹 |
| `--seed` | 随机（固定为 `--vector-segments`） | `--atomics`、`--zcb`、`--fp-ext`、`--mmu`、`--cmo`、`--svinval`、`--crypto`、`--vector` 和 `--vector-segments` 的种子，运行程序会打印出它所使用的种子。 |
| `--test-length` | 200 | 模板生成器的 `-L` 设置。对于 `--zcb`，它计算设置后的案例数量。对于 `--mmu` 和 `--cmo`，它设定了最小指令数量。 |
| `--include`, `--exclude` | 看到运行器 | 模板名称正则表达式 |
| `--csr-include` | 看到运行器 | CSR 模板可以访问 |
| `--continue-on-fail` | 关闭 | 失败后继续测试 |
| `--no-shrink` | 关闭 | 报告未收缩的故障 |

## 指令注入

TestRIG 按照位置而不是地址提供指令：要执行的第 k 条退休或陷入指令必须执行序列中的第 k 个字，无论该架构所处的 PC 值如何。一个分支到自身，随后进行加法操作，会使分支和加法操作依次位于同一个地址。

`rvfi_dii` 系统构建定义了 `FROST_RVFI_DII` 到 [`tests/test_run_cocotb.py`](../../tests/test_run_cocotb.py)。`axi_behavioral_memory_dii` 单元测试也定义了它，用于检查内存复位。系统构建选择 `frost_rvfi_platform` 来代替 `platform_top`。该存储设备能够在 `cpu_ooo` 上启用 `VARIABLE_UNCACHED=1`，并将 CPU 的未缓存请求/响应接口与 `cpu_uncached_adapter` 通过 `CACHE_NORMAL_MEMORY=0` 连接。因此，生成的 `CACHE_NORMAL_MEMORY` 参数不会传递给该存储设备，未缓存的存储操作会精确地发生在 ROB 头部。 CPU 的未缓存读取大小输出支持在固定装置的 MMIO 路径上进行 32 位 APLIC 读取。[CPU 边界测试](../../hw/rtl/cpu_top/README.md#verification) 则单独负责生产级 AXI 接口的相关处理。

可缓存的数据请求和页表遍历使用一致的 hart 缓存和共享的归属节点。未缓存的数据传输通过 `cpu_uncached_adapter` 进行访问：低级别的 BRAM 和设备象限访问在本地解决，而 Svpbmt 的 NC/IO DDR 别名访问则通过 DMA 互连以单传输拍的连贯 AXI 传输方式进入共享归属节点，传输地址与 `soc_top` 相匹配。 FENCE.I 会消耗已分配的存储资源，等待指令复制操作，并使 L1I 失效。回填操作通过归属节点探测来获取脏的 L1D 数据。缓存的 LR/SC 和 AMO 操作使用 CPU 提供的受保护的原子接口。归属节点通过其探测和完成通道为 DMA 接入以及 vector 单元的 hart 行客户端提供服务。缓存行客户端与一致性 hart 缓存共享归属节点，并使用源 0、类 3。归属节点通过消息标识来路由授权和释放操作。该设备拥有四路 4 KiB 的 L1D 和 L1I 缓存，以及四路 16 KiB 的 L2 缓存。整个系统级编程作业也会对缓存容量进行测试。`FROST_RVFI_DII_HANG_CYCLES` 参数用于设置缓存服务的边界时间，默认值为 100,000 个周期。

`frost_rvfi_dii.sv` 替代了低地址的指令存储器，每次取指都会经过低地址的指令存储器。它根据序列的布局来响应每个取指窗口：地址为 R 的字 r，紧接着它的下一个字，以此类推，而 C.NOP 则位于布局之外。在时钟边上的布局发生了变化，此时取指 PC 从 `fetch_pc_decoupled` 中加载一个重定向指令：

| 重定向 | 新的布局从…开始 | 使用字 |
|----------|----------------------|-----------|
| 复位 | 0 | 0 |
| 陷入，xRET，FENCE 类冲刷，提交时误预测恢复 | 重定向目标 | 已退休或无法使用的词汇数量 |
| 早期误预测恢复 | 重定向目标 | 已退休的分支：已退休的伯爵加上该分支与 ROB 头部的距离 |
| PD 重定向 | 重定向目标 | 位于当前布局中的 PD 分支之后 |

此版本禁用了快速双向传输转向机制，并屏蔽了反向双向传输和 ITTAGE 在 PD 中的影响。双模式及标记方向预测仍然可以通过 PD 进行重定向，并更新布局。取指会在重定向过程中遵循该布局。一个窗口是根据其呈现时的布局来计算的，因此，在重定向之后呈现的窗口属于新的路径。

每个被请求的指令退休，即 xRET，或异常，都会产生一条记录：当前指令指针、下一个指令指针、陷入信息、权限信息、整数目标及其值（与 Sail 不同，浮点目标不会被报告），以及通过存储队列和未对齐访问引擎进行的写入操作的物理地址、掩码和数据。 CSR 读取的值通过延迟写回的方式到达。缓存向量存储使用 hart 行客户端。未缓存的向量存储共享标量未缓存数据端口。运行程序会清除 Sail 的内存负载，以处理即将退休的向量存储。这些跟踪记录通过后续的存储操作来检查陷入情况或验证存储的数据。存储跟踪则检查下一个向量加载操作，并通过 AMO 和 LR 结果来检查预更新字，之后标量加载操作才会验证最终的内容。指令字记录了所消耗的流字。其他字段会暴露出注入错误。验证框架还会检查自己的假设，并在出现违反假设的情况时报告为仿真失败。

该存储设备存储了所请求的跟踪信息以及后续的一个事件，用于其最终的下一个程序计数器。填充指令退休操作会推进指令布局，而不会占用存储容量。完成操作需要等待所请求的存储数据和 CSR 读取值。该指令退休或存储或 CSR 完成之前，持续计算循环，包括那些退休填充数据的循环。 `rvfi_recorder` 测试平台检查延迟数据、存储层之间的指令退休、存储完成缺失、过多的存储请求、未对齐访问的指令退休、跨页面存储报告、第二部分故障，以及带有 Svpbmt 别名位剥离的提交前未缓存的存储。

该版本与生产内核在以下方面有所不同，所有这些差异仅用于仿真目的：

- 指令访问错误会被忽略，而缺页异常则会被保留，因为注入的指令不需要内存，Sail 仅检查它们的地址转换过程，这也会忽略那些在 DDR 之外读取的指令页表遍历过程中的访问错误，而默认模板永远不会产生这种错误。
- 未对齐的加载和存储操作总是会进入未对齐访问路径，无论 `mtvec` 的值如何，对缓存中的 DDR 数据进行未对齐的加载和存储操作会由未对齐访问引擎处理（`MISALIGNED_HW=1`），而对低级别的 BRAM、设备 RAM 以及原子操作进行的访问则会引发地址未对齐的异常。
- 使用默认配置即可完成法律相关的 WFI 处理。`--wfi` 参数启用 ROB 等待功能，并设置为仅仿真时的唤醒超时时间。所有 TestRIG 模式都会抑制中断的传递至陷入单元。
- 向 MMIO、APLIC 和 IMSIC 窗口的加载和存储操作实际上是对 RAM 的读写操作，而不是对设备的读写操作，PMA 允许在所有三个窗口中加载数据，包括整个 2 MiB 的 IMSIC 窗口，并且拒绝原子操作和预留操作。
- 次级以太网和 SPI 输出处于空闲状态，闪存芯片选择无效，在此配置中，`ENABLE_1G_ETH` 不实例化板载外围设备。
- DDR 模型、低 BRAM 数据副本，以及每次复位时设备 RAM 的清除。

每次测试都从复位开始，[前言](preamble.py) 会将寄存器置零，设置与 Sail 的复位值不同的 CSRs，然后进入 0x8000_0000，此时 `minstret` 的值为零。所有的记录都会被丢弃。

## 将帆与 FROST 相匹配

[非 H 目标](../README.md#non-h-rva23-target) 提供了一个生产级的 PMA 覆盖层。`--production-pma` 在 1 GiB 和 VLEN 256 的情况下选择它，并启用 Ziccamoa/Ziccrse/Ssccptr，将私有 BRAM 和设备与一致性缓存的 DDR 分离。它仍然使用注入式取指和仿真设备，生产级取指、中断和缓存测试仍然是必要的。默认映射保留了验证框架的语义。这两种映射都允许在缓存的 DDR 中发生标量与向量之间的错位，`vector_misaligned_ddr.S`，包含在 `--vector-directed` 中，会检查跨扇区边界的未对齐向量加载和存储操作，并通过整数读取来观察这两种结果。

`sail_frost.json` 覆盖了 Sail 的默认配置，在 FROST 中采用了不同的实现方式：

| 设置 | FROST |
|---------|-------|
| 扩展功能 | RV64IMAFDC, B, Zfa, Zfh, Zfhmin, Zcb, Zcmop, Zihintntl, Zimop, Zicond, Zbc, Zbkb, Zbkc, Zbkx, Zkt, Zihintpause, Zicntr, Zihpm, Zic64b, Ziccif, Zicclsm, Zicboz, Zicbom, Zicbop, Zawrs, S, U, Sv39, Svade, Svinval, Svnapot, Svpbmt, Ssnpm, Svvptc, Sstc, Sscofpmf, Sscounterenw, Sstvala, Sstvecd; `misa` 只读。该比较过程省略了自定义性能分析计数器（`PERF_COUNTERS=0`），因此 `misa.X` 在双方中都是相同的。 |
| 内存区域 | 验证框架的映射：BRAM、MMIO、APLIC、IMSIC 等参数较低，且可配置的 DDR（默认为 1 GiB）是唯一需要遍历区域页表的区域 |
| 物理地址 | 64 位宽，因此超出内存映射的未地址转换访问会导致使用 `mtval` 中的完整地址时出现错误 |
| 错位访问 | 在 PMA 之前，Sv39 会检查地址转换和权限。裸模式以 PMA 为起点。这两种检查都优先于标量错位问题，包括原子操作以及使用 `MISALIGNED_HW=0` 进行的构建操作。该辅助功能可以处理普通的加载和存储操作，这些操作会存储到缓存的 DDR 中（`sail_frost.json` 中的 `Zicclsm`）。允许对低 BRAM 和设备窗口的陷入。Atomics 旁路 `ma_engine`。 |
| `mtval` | 非法指令的故障指令位（Sstvala） |
| `mstatus.FS` | 当浮点指令触发某个标志时，即使该标志已经被设置，也会产生错误。 |
| `mstatus.VS` | 标量固定装置中的只读零值。向量叠加允许所有四种 VS 状态 |
| HPM 计数器 | 机器计数器 3 到 10 具有存储功能，随机生成的以及已保存的痕迹会使其选择器保持禁用状态。用户别名 3 到 10 可以镜像机器的存储功能，别名 11 到 31 在 M 模式下读取的值为零，并会导致陷入状态。 |
| 启用计数器 | `mcounteren`, `scounteren`: CY, TM, IR 以及 HPM3..10，`mcountinhibit`: CY, IR 以及 HPM3..10 |
| 委托 | `medeleg` 掩码 0xB3FF; `mideleg` 掩码 0x2222 |
| PMP | 无 |
| LR/SC | 32 字节的预留资源被存储或 AMO 从 hart 处取消（FROST 在陷入时也会取消该资源），参见 [A 扩展](#the-a-extension) |
| WFI | 默认配置可以立即完成合法的水基灭火系统的运行。在这种配置下，Sail 将 WFI 视为无操作项，因此跳过了 S 模式的 `mstatus.TW` 检查步骤。对 `--wfi` 的比较检查了合法的 M 模式和 S 模式 WFI、S 模式 TW 陷入情况，以及 U 模式非法指令陷入情况 |
| Zawrs | `wrs.nto` 和 `wrs.sto` 同时完成，`wrs.nto` 位于 M 之下，`mstatus.TW` 被设置为有效，这会导致非法指令。Sail 0.16 的非空等待循环将 `Step_Waiting` 设置为 RVFI-DII 模式，同时 `pc_wdata = 0` 也消耗了一个额外的数据包，因此 `sail_frost.json` 将 `nto.is_nop` 设置为真值;`zawrs_test` 和 `sstvala_test` 负责处理 `wrs.nto` 和 `wfi` 上的 `mstatus.TW` 陷入。 |
| 赛尔斯的 CLINT | 在 0x2B6D_93F1_0000 处，FROST 的地图之外，随机序列无法形成，Sail 需要其中一个用于 Zicntr。 |

`--sscofpmf` 重放功能会检查 `mideleg` 的完整 WARL 掩码和寄存器，以及即时读取-修改-写入操作。`mhpmevent3..10` 则负责处理禁止字段（使事件选择器处于禁用状态），`scountovf` 则负责机器计数器存储以及用户别名（共 9/10 个）。默认的随机生成方式会选择 `mideleg` 和 `hpmcounter3..31`，而 `mhpmevent3..10` 则被排除在外，因此事件选择器保持禁用状态。固定的 QuickCheckVEngine 中缺少用于 `scountovf` 的 CSR 表项，其地址被标记为 `reserved`。默认的 CSR 过滤器会排除该地址。保存的跟踪数据会重新执行指令中编码的 CSR 访问操作。[Sscofpmf 规范](https://docs.riscv.org/reference/isa/v20260120/priv/sscofpmf.html) 分配了本地计数器溢出中断号 13，并指定 `mideleg` 负责将其委托给 S 模式而非 M 模式。

可以使用 `--trace <file>`（或 `--sscofpmf --trace <file>`）直接重放保存的示例反例，`--sscofpmf` 不能与 `--trace-dir`、`--misaligned`、`--page-transitions`、`--page-transition-controls`、`--atomics`、`--crypto`、`--zcb`、`--fp-ext`、`--mmu`、`--cmo`、`--svinval`、`--vector`、`--vector-segments`、`--vector-ext` 或 `--wfi` 结合使用。

## 这种比较遗漏了什么

该引擎的默认比较方式会跳过源寄存器值和加载数据，加载数据仍然会通过其目标寄存器进行验证。在默认的运行过程中，会排除那些因 FROST 和 Sail 的差异而产生的模板以及 CSRs，或者那些结果依赖于时间因素的 CSRs：

| 被遗漏 | 为什么 |
|----------|-----|
| `cycle`, `time`, `mcycle` | FROST 计算时钟周期，Sail 计算指令数 |
| `mie`, `mip`, `sie`, `sip` | Sail 在指令被中断时进行处理，而这一过程无法被跟踪机制所捕捉。 |
| `mtvec`, `stvec` | 保留的 MODE 值：FROST 保留低位，Sail 保留旧的 MODE |
| `mcause`, `scause` | 导致此问题的代码是 WLRL：FROST，它会保留写入的任何值，而 Sail 则在代码为 1 时保留旧值，因为它不支持这种情况。 |
| `mhpmevent3..10` | 实现定义的固定事件 WARL 选择器，不对其进行修改会使计数器处于禁用状态，因此 `mhpmcounter3..31`、`hpmcounter3..31` 和 `scountovf` 可以直接进行比较 |
| 未命名的 CSR 地址 | 包含 FROST 的自定义性能分析 CSR |
| `atomic` 和 `memAmo` 模板 | 他们在 LR 和 SC 之间设置了陷入点（参见 [A 扩展](#the-a-extension)），`--atomics` 则负责覆盖 A 扩展部分。 |
| `unstructured` 模板 | 随机的 32 位字能够访问自定义的 CSRs 以及其他由实现定义的编码方式。 |
| CHERI 和 HPM 事件模板 | 不适用 |
| 陷入其中的向量存储 | Sail 在捕获的局部向量存储上发出最后一个执行的元素存储字段，而 FROST 的 RVFI 则没有发出任何字段（参见 [向量扩展](#the-vector-extension)） |

## 定向行为

`menvcfg.FIOM` 和 `senvcfg.FIOM` 是可写的。FENCE 命令可以处理 I/O 和内存操作，无论是否包含前驱位和后继位。`menvcfg.CBZE` 和 `senvcfg.CBZE` 也是可写的，`cbo.zero` 用于标记 64 字节的块，这些块包含低级别的 BRAM 内存和缓存的 DDR 内存，区域 `sail_frost.json` 与 `supports_cbo_zero` 有特定的关系。

一个 AMO 写入会取消其 32 字节行上的预留。在提交时恢复的分支会保留该预留。指向 [`lrsc_amo.S`](traces/lrsc_amo.S) 和 [`lrsc_jump.S`](traces/lrsc_jump.S) 的追踪线同时满足了这两条规则。

在存储已满后，LR 会在 ROB 头部启动存储。轨迹 [`lrsc_older_store.S`](traces/lrsc_older_store.S) 将较早的存储位置放在保留双字的另一个字中，并检查后续的 SC。

## WFI

`--wfi` 在 [`wfi.py`](wfi.py) 中为每个案例运行一次复位隔离跟踪。合法的 WFI 可以在 M 模式下等待，此时中断未挂起，且 TW 被清除或设置，在 S 模式下，同样可以等待，此时 TW 也被清除。构建过程中的超时会唤醒这些等待状态。`FROST_RVFI_DII_WFI_TIMEOUT` 的默认值为零，这意味着合法的 WFI 可以在不等待的情况下完成。 `--wfi` 构建具有 4096 周期限制的 TestRIG 仿真。在 SSIP 已经待处理的情况下，无论相应的 `mie` 位是否被设置或清除，S-mode WFI 都能在无需等待的情况下完成。在 Sstc 被激活且 STIP 最初处于清除状态的情况下，S-mode WFI 会进入等待状态，并在 STIP 待处理时唤醒。 MIE 和 SIE 保持远离状态。S 模式陷入和 U 模式陷入在 TW 清除后，处理程序会检查 `mcause`、`mepc` 和 `mtval` 的值。

再次运行 `--wfi`，以重现一种有指向性的 WFI 故障。案例文件及其预期的等待和唤醒观察结果是确定性的。

Sail 覆盖层设置了 `wfi_is_nop=false` 和 `max_time_to_wait=0`。合法的 WFI 会发出一个等待进入信号以及一个合成完成信号。S-mode TW 陷入也使用这种双回复序列。Sail 侧监控器会将完成的下一个 PC 值和陷入位合并到 WFI 回复中，并重新发送已消耗的操作指令包。意外的回复以及陷入等待状态的 WFI 会导致比较失败。Zawrs 使用了模型的 nop 设置。S-mode 中的 Sail 中断具有与 TW 陷入相同的 `insn=0`、`trap=1`、`intr=0` 完成形状，因此只有与 DUT 的比较能够检测出差异。

该引擎会比较标准化的 WFI 与后续指令。被测设备还会记录等待进入、由于待处理源或超时导致的唤醒，以及 WFI 在唤醒或之后的退休操作。该检查要求，在 WFI 唤醒和退休之前，没有较晚的指令进行退休操作。 `mip` 和 `sip` 的读回操作、等待时间、计时器的确切到期时间、从 M 级中断线中唤醒、唤醒时的中断传递，以及调试和单步唤醒路径均不在本次比较范围内。SEIP 和本地计数器溢出源没有直接的 WFI 案例。

<a id="the-a-extension"></a>

## A 扩展

FROST 和 Sail 会在 hart 自己的存储或 AMO 中冲刷掉对 SC 的 LR 预约，并在复位时取消该预约。FROST 还会在陷入、xRET 或 FENCE 类冲刷（`fence.i`、`sfence.vma` 或 translation CSR 写操作)时取消该预约，而 Sail 则保留该预约。该规范允许两者同时发生，但在此类事件发生后，SC 在 Sail 上成功，在 FROST 上失败。QuickCheckVEngine 的原子模板会在 LR 和 SC 之间设置陷入和屏障，因此默认运行会忽略这些屏障，而 `--atomics N` 会重新执行 [`atomics.py`](atomics.py) 中的 N 次测试。

该生成器使用随机的 `aq` 和 `rl` 位来采样字和双字的 LR、SC 以及 AMO。它还执行加载、存储、整数运算、分支、跳转、边界检查、`ecall` 操作以及错误访问操作，包括未对齐访问、设备访问以及未映射地址的访问。在 LR 和关闭它的 SC 之间，只有那些不会陷入或冲刷的操作才能执行：整数运算、分支指令、JAL 和 JALR、FENCE、另一个 LR，以及加载、存储和 AMO 操作，这些操作可以执行到有效的对齐地址，有些则执行到保留的线路上。 SC 使用最后一个 LR 的精确地址和宽度，或者使用不同的 32 字节行。该模型通过预留集与 SC 相匹配。FROST 要求在 BRAM 和 DDR 中，物理地址和宽度都完全一致。在保留的缓存行内，不同的 SC 宽度和偏移量由缓存和全 CPU 原子测试平台来处理。如果缓存行外的 LR 始终会出现故障，因此不存在可能发生陷入的预留区域。基础寄存器在 DDR 中保存固定地址、低 BRAM、设备象限以及未映射空间，只有它们的设置才会写入这些寄存器。每个窗口和每个设置都是一个 `.noshrink` 串，QuickCheckVEngine 的缩小操作会保持这个串的完整性，因此缩小的反例也遵循相同的规则。内存权限来自 `sail_frost.json`。

这些测试是从一个种子开始的：`--seed` 会重复运行一次，如果没有这个种子，运行程序会随机选择一个并对其进行打印。这些测试被写入到 `tests/testrig_logs/atomics/` 中。

## Svinval

`--svinval N` 会混合选择性无效化、实时页重映射、权限和 ASID 切换、格式错误的 SYSTEM 指令以及 Sstc 访问。ASIDs 1 和 2 共享一个页表根。每次重映射都会以 `sfence.w.inval` 对 PTE 存储进行排序，以 `sinval.vma` 使两个 ASID 无效，并以 `sfence.inval.ir` 结束。对当前 ASID 进行选择性无效处理后，再对另一个 ASID 进行无效处理，使用相同的 VA 过滤器。所有四种 VA/ASID 操作数形式都得到了处理。

仅使当前 ASID 无效可以让任一方保留另一 ASID 的旧映射，直到冲刷该映射为止。Sail 0.16 在 64 个条目的直接映射、带有 ASID 标签的 TLB 中缓存地址转换，这些条目仅由 `SFENCE.VMA` 和 `SINVAL.VMA` 进行冲刷。在另一个 ASID 中进行后续访问时，法律上的规定可能会有所不同，因为一方仍然使用旧的映射，而另一方则使用已更新的表。生成器必须使所有能够使用重新映射页面的 ASID 失效，而 `satp` 写操作并不能弥补缺失的排序。请参阅 [特权规范、SFENCE.VMA 与 Svinval](https://docs.riscv.org/reference/isa/v20260120/priv/supervisor.html) 和 [原始故障分析](svinval_failure_20261129.txt) 的相关内容。

每个生成的跟踪记录都是一条 `.noshrink` 链。移除栅栏、PTE 值指令或特权/ASID 转换可能会使生成器的排序保证失效。寄存器结果、存储内容、下一个程序计数器、陷入事件以及特权模式则继续按照正常的流程进行。有序错误追踪会同时检查完整的 Svinval 序列和 `sfence.vma`，套接字控制会运行真正的比较引擎，并且需要陈旧的数据或缺失的缺页异常才能使得任一序列失败。

<a id="scalar-floating-point-and-zcb"></a>

## 标量浮点运算与 Zcb

QuickCheckVEngine 的 `float`、`float64`、`double` 和 `double64` 模板会将浮点寄存器初始化为零，并且不会发出 Zfh 或 Zfa 指令。`compressed` 模板不会发出 Zcb、Zcmop、Zimop 或 Zihintntl 编码。`--fp-ext N` 会重新执行 [`fp_ext.py`](fp_ext.py) 中的 N 次测试，而 `--zcb N` 则重新执行 [`compressed_mops.py`](compressed_mops.py) 中的 N 次测试。

每个 `--fp-ext` 测试将 `mstatus.FS` 设置为“脏”状态，并初始化 `x9` 中的缓存 DDR 基础值。生成器执行 F、D、Zfh 和 Zfa 操作，操作数包括角点、次正规数、符号零、无穷大、NaN 以及格式不正确的 NaN 盒化操作数，并且会变化静态和动态舍入方式。它还对保留的舍入模式、非 `rtz` `fcvtmod.w.d` 模式、未对齐的浮点加载或存储操作，以及保留的半精度编码进行了采样。观察辅助函数将浮点结果移动到整数寄存器中，并使用 `fmv.x.d` 来比较所有 64 位数据，包括 NaN 处理，同时读取并清除 `fflags`。对齐的浮点存储通过 RVFI 存储记录和整数加载进行检查。非对齐的存储则无需单独的读取回读即可被检测到。

每个 `--zcb` 测试都会用角落值和随机的 64 位值初始化 `x1..x15`，并将两个 8 字节对齐的缓存 DDR 基地址存储在 `x8` 和 `x9` 中。生成器会采样 RV64 Zcb 加载、存储、一元变换以及 `c.mul`。它还会陷入 MOPs、NTL 提示、整数 ALU 操作以及被保留的邻居状态中。

Sail 0.16 版本中标量 FP 和 Zcb 排除情况的对比：

| 排除 | 原因 |
|-----------|--------|
| FP 目标寄存器 RVFI 通道 | Sail 0.16 和 FROST 在 RVFI-DII 模式下不会携带浮点寄存器写回信息，`--fp-ext` 通过 `fmv.x.d`、`fflags` 以及存储记录来观察每一个浮点结果。 |
| `fmvh.x.d` 和 `fmvp.d.x` | 仅适用于 RV32 架构的 Zfa 双精度寄存器对移动操作不适用于 RV64 架构。 |

<a id="misaligned-loads-and-stores"></a>

## 未对齐的加载和存储操作

`--misaligned` 重新执行来自 [`misaligned.py`](misaligned.py) 的五个确定性轨迹，这些轨迹涵盖了由陷入乱序访问引擎（`MISALIGNED_HW=1`、`Zicclsm`）在缓存的 DDR 中执行的乱序加载和存储操作，以及发生在缓存 DDR 之外的地址乱序或访问故障陷入情况：

- 在 8 字节双字、32 字节扇区、64 字节缓存行以及 4 KiB 页面边界处的所有未对齐偏移位置进行裸模式整数加载和存储（`lh`、`lhu`、`lw`、`lwu`、`ld`、`sh`、`sw`、`sd`，加上 `x0` 作为目标地址和源地址），并且每个边界的两侧都有对齐的回读操作。
- 裸模式标量浮点运算（`flh`、`flw`、`fld`、`fsh`、`fsw`、`fsd`）以及压缩模式（`c.lh`、`c.lhu`、`c.sh`、`c.lw`、`c.sw`、`c.ld`、`c.sd`、`c.fld`、`c.fsd`、`c.lwsp`、`c.ldsp`、`c.fldsp`、`c.swsp`、`c.sdsp`、`c.fsdsp`）的未对齐加载和存储操作，这些操作跨越了这些边界。
- Sv39 能够正确地处理在 8 字节、32 字节、64 字节范围内的加载和存储操作，但其中的一些操作存在对齐问题，以及 4 KiB 的页面边界（包括非相邻的物理帧，以及一个 2 MiB 的超级页面）。这些页面位于 MPRV S 区域、直接 S 区域中，此外还包含直接 U 模式操作，以及 `MXR=1` 和 SSnpm 7 位指针掩码功能。
- 在 M 模式下，加载在第二页上出现错位错误（无效的 PTE，仅执行而不包含 `MXR`，用户页不包含 `SUM`，U 模式下的主管页包含 `A=0`，保留的 `W=1/R=0`，非标准的上层 VA，以及未映射的上层 PA），同时还有第一页的错误。
- 在裸机和 Sv39 模式下，低 BRAM、MMIO、APLIC 和 IMSIC 的未对齐访问，以及未对齐的 DDR 原子操作（导致 4 和 6 类错误），还有未映射的物理地址（导致 5 和 7 类错误）。

对于存储系统在跨越 4 KiB 页面边界时的操作，Sail 0.16 会在页面边界处分割访问操作，并在其单个 RVFI-DII 存储记录中报告上层的物理基地址、上层的字节掩码以及右对齐的数据。其他存储系统则报告其起始的物理地址、全宽度掩码以及右对齐的数据。 `hw/sim/frost_rvfi_dii.sv` 在引擎完成脉冲时报告相同的有效载荷，而跟踪设置则读取边界两侧的对齐数据位，以验证内存中的两个部分。

由于 Sail 0.16 无法模拟 FROST 的规则，因此这些案例被排除在这些追踪之外：

| 省略情况 | 原因 |
|--------------|--------|
| Sv39 在第二页出现存储错误 | 在写入任何数据之前，FROST 会验证这两页的数据，保持第 1 页不变，并在陷入记录上设置 `mem_wmask = 0`，Sail 0.16 在转换上页之前先写入下页，并在陷入记录上设置非零的 `mem_wmask`。对于 `sd`，[`--page-transitions`](#page-transitions) 会重新执行这一过程，并对每一侧进行单独的检查。 |
| 在或进入低 BRAM 环境或设备窗口时，Sv39 的跨页面访问 | Sail 0.16 在检查每个区域的 `misaligned_exceptions` 之前，会在 4 KiB 页面边界处分割出跨页面的访问路径。因此，自然地将数据分为几部分（对于 2 字节的数据，分为 `+0xFFF` 部分，对于 4 字节的数据，分为 `+0xFFE` 部分，对于 8 字节的数据，分为 `+0xFFC` 部分）。这些分割后的数据在 Sail 过程中会退休，而不是陷入异常状态。此外，对于上页的陷入异常，会将上页的基地址写入 `xtval`，而不是原来的虚拟地址。 |
| 裸模式、未对齐的访问，跨越 DDR 的上边缘，进入未映射的空间 | FROST 将上层扇区的基址写入 `xtval` 以应对访问错误，Sail 0.16 则写入起始地址。 |
| 裸模式未对齐访问，发生在低 BRAM 的上边缘或设备窗口处，进入未映射的空间 | FROST 首先检查下层，并报告地址错位（4/6）问题，Sail 0.16 则首先检查整个区域的包含情况，并报告访问错误（5/7）问题。 |

<a id="page-transitions"></a>

## 页面切换

`--page-transitions` 重新播放了来自 [`page_transitions.py`](page_transitions.py) 的四条确定性 Sv39 轨迹。每条轨迹都改变了两个实现中已经使用的地址转换内容，并在下一次可能使用这些更改的访问之前，使用“fence”来排序这些更改：

| 追踪 | 过渡 |
|-------|------------|
| `shared_tags` | 一个非全局叶子节点从帧 A 传输到帧 B，然后再返回，而 ASIDs `0x001` 和 `0x101` 共享一个根节点。两个标签都会读取每个映射，并且通过另一个标签以及物理地址来读取每个存储的内容。重新映射过程中使用了 `sfence.vma` 和 `sinval.vma` 的所有四种操作数形式，这些操作数形式存在于 `sfence.w.inval` 和 `sfence.inval.ir` 中。 |
| `execute_retry` | 一个可阅读的叶子会丢失 X。在两种标签下，从 `0x00605020` 处取指都会引发 12 错误，但从该叶子加载数据仍然可以成功。在恢复 X 之后，`sret` 会回到原来的程序计数器，而一个被插入的标记会在 `0x30100a13` 处退休，第二次被拒绝的取指携带了 `0x20200a13`。 |
| `gigapage_read_only` | 一个存储为 `0xc0300020` 的存储，通过只读 1 GiB 的叶子节点进行读取时，会引发 15 的异常，同时存储内容保持不变。然后，通过只读的叶子节点可以读取另一个根节点所允许的存储内容。一个大小为 1 GiB 的叶子文件，其 PPN 对齐方式不正确，会导致在加载过程中出现 13 个错误。 |
| `split_store` | 在页面边界处的 `sd` 存储出现了故障，所有七个分割点都出现了问题。3+5 分割点中，有一个遇到无效数据、只读数据以及 `D=0` 叶子节点，其余分割点则分别遇到了这三种情况中的一种。在修复了叶子节点之后，`sret` 在相同的物理地址处重新尝试进行存储操作。 |

执行器在前往引擎的过程中，会逐一将每个回复与 [`page_transitions_oracle.py`](page_transitions_oracle.py) 进行比较：每个字的 PC、下一个 PC、权限以及陷入情况，其指令位（除非发生取指错误），以及每个标记读取的实值。因此，这两种实现方式必须既符合预期的值，又彼此一致。

在 `split_store` 故障情况下，FROST 没有写入任何数据，而 Sail 0.16 则写入了下页数据。运行程序会将其自身的下页数据与存储字段进行比较。然后，仅在 Sail 的响应中，会清除存储字段中的 `sd` 数据，并将从下页读取回的值替换为 FROST 的值。重新尝试的存储操作必须在双方都保留相同的字节数，且这些回复不会发生变化。

`--page-transition-controls` 会重新播放这些记录的五份副本，并在每份副本中修改其中一个回复：

| 控制 | 修改后的数值 | 被拒绝 |
|---------|---------------|-------------|
| `stale-tag` | FROST 在第二次查看标签时，发现还是原来的框架 | 回复检查与引擎 |
| `fetch-cause` | FROST 的 `scause` 是 13 而不是 12 | 回复检查与引擎 |
| `refused-write` | FROST 的存储系统保存了被拒绝的存储数据的信息。 | 回复检查与引擎 |
| `split-frost` | FROST 的成像效果比 Sail 更出色 | 回复检查 |
| `split-sail` | Sail 拥有 FROST 更低的镜像质量 | 回复检查 |

只有当每个控制参数都选择了正确的回应时，运行才会成功。该回应是唯一被拒绝的回应。对于前三个控制参数，引擎会报告出一个不匹配的情况，而对于最后两个控制参数，则没有不匹配的情况。引擎无法看到后两个控制参数的值，因为它们已经被替换了。

每侧仅对第一次回放的记录进行统计。引擎会再次回放失败的记录两次以进行报告，但这些回放结果无法满足检查条件。两种模式下，每次检查完成后都会将 `page_transitions.json` 写入日志目录。

<a id="the-vector-extension"></a>

## 向量扩展

QuickCheckVEngine 没有向量模板，因此 `--vector N` 会像 `--atomics` 一样，以原始指令字的形式重新执行 [`vector.py`](vector.py) 中的 N 次测试。需要一个由向量单元构建的内核，运行器通过 `-GVECTOR=1 -GVLEN=<--vlen> -GVECTOR_ADVERTISE=1` 请求该内核，同时还需要一个与 `sail_frost.json` 长度相同的 Sail 配置：`sail_frost_vlen*.json` 覆盖层使得 V 处于开启状态，`misa.V` 为只读状态，而 `mstatus.VS` 可以访问所有四种状态。

每次测试都会使 FS 和 VS 处于激活状态，用混合掩码对 v0 进行初始化，用不同的值填充 v1 到 v31，清除 `vxrm` 和 `vxsat`。然后，在随机的 SEW、LMUL 和 AVL 值下，执行随机的向量运算（算术运算、逻辑运算、移位运算、饱和运算、乘法、除法和滑动运算），同时保持尾部和掩码不变。最后，读取状态数据。不同的实现方式下，不可知元素可能存在法律上的差异。测试在序言之后初始化向量状态，因为 Sail 不会复位向量寄存器，而第一个 `vsetvli` 必须使用非 `x0` 的 AVL 结构，同时 `vtype.vill` 被设置为某个值，这两种实现方式都会执行该操作。首先读取 `vl` 和 `vtype`，然后将 v0..v31 中的每个 64 位元素分别向 `vmv.x.s` 和 `vslidedown.vi` 中的标量寄存器移动一位，接着读取 `vxsat` 和 `vlenb`。这些操作会暴露出向量寄存器在 RVFI-DII 整数目标中的状态。 FROST 的追踪没有加载数据字段，运行程序会清除 Sail 的向量存储负载以便比较。设置和读取操作都是使用 `.noshrink` strands 进行的。设置还会独立于 AVL 初始化一个完整的 `.vx` 标量。掩码运算将 v0 排除在数据和处理目标之外。预留的别名由源宽度探测覆盖。

`--vector-source-widths` 选项会在相同的回放中添加有向整数、浮点数和内存跟踪。这些跟踪会检查保留的源数据之间的重叠情况以及控制权限是否合法。内存跟踪在访问数据之前会检查是否存在陷入情况。[整数](vector_source_widths_integer.S) · [浮点运算](vector_source_widths_fp.S) · [内存](vector_source_widths_memory.S)

`--vector-directed` 选项会重新播放 32 条有向基础 V 和 Zfa 轨迹（有向线段轨迹 `vector_segment.S` 与 `--vector-segments` 一起运行）：

| 追踪 | 指令族和覆盖率 |
|-------|---------------------------------|
| [`vector_state_results.S`](vector_state_results.S) | `misa.V`，向量 CSRs，`mstatus.VS`、`vsetivli`、`vsetvl`、`vcpop.m`、`vfirst.m`、`vfmv.f.s`，以及部分陷入结果 |
| [`vector_fractional_lmul.S`](vector_fractional_lmul.S) | `vl`/`vtype` 的运算，`e8/mf8`、`e16/mf4` 和 `e32/mf2` 的算术运算，数据扩展，`tu`/`ta`/`ma` 的读出功能，以及处理 `e64/mf2` 和 `e32/mf8` 时的异常处理机制，还包括 `vill` 的恢复功能。 |
| [`vector_fp_results_flags.S`](vector_fp_results_flags.S) | 单精度和双精度向量加法、乘法和除法结果，规范性的 NaN 值，所有五个 `fflags` 值，以及掩码 sNaN 标志的抑制 |
| [`vector_fli_h.S`](vector_fli_h.S) | 所有 32 种 Zfa `fli.h` 编码、NaN 装箱、`frm` 独立性、`mstatus.FS` 污染，以及非零的 `funct3`/`FS = Off` 陷入 |
| [`vector_fma.S`](vector_fma.S) | 单宽 FP32/FP64 向量-向量及向量-标量 FMA 单次舍入、`RNE`/`RUP` 舍入、掩码 `0 * inf` 标志抑制，以及规范 NaN 处理 |
| [`vector_fp_compare.S`](vector_fp_compare.S) | 通过掩码回读、qNaN/sNaN 标志以及掩码处理的 NaN 抑制，对 FP32/FP64 向量与向量-标量进行比较 |
| [`vector_fp_convert.S`](vector_fp_convert.S) | FP/整数运算与扩展/缩小型 FP 转换，包括向奇数舍入的舍入模式、溢出处理，以及未受掩码影响的 NaN 处理 |
| [`vector_cached_load.S`](vector_cached_load.S), [`vector_cached_store.S`](vector_cached_store.S) | 与标量初始化和回读相结合的对齐的缓存 DDR 向量加载和存储 |
| [`vector_misaligned_ddr.S`](vector_misaligned_ddr.S) | 一种未对齐的缓存式 DDR 向量加载和存储操作，跨越扇区边界进行，通过整数读取可以观察到两者的结果 |
| [`vector_unit_stride.S`](vector_unit_stride.S) | 对齐的缓存 DDR 单元加载/存储操作（`e8..e64`，掩蔽/解掩蔽）以及掩码传输操作（`vlm.v`、`vsm.v`），分数/多寄存器 EMUL、页面交叉处理以及标量存储的读取操作 |
| [`vector_strided.S`](vector_strided.S) | 对齐的缓存式 DDR 串式加载/存储（`e8..e64`），支持正步长、负步长以及零步长，包含掩蔽/解掩蔽传输、页面切换以及标量存储回读操作 |
| [`vector_indexed.S`](vector_indexed.S) | 对齐的缓存式 DDR 无序和有序索引加载/存储（`8..64` 位索引）、跨宽度 EMUL、重复索引排序、就地聚合、页面交叉以及标量存储回读 |
| [`vector_segment.S`](vector_segment.S) | 在 `--vector-segments` 中运行：对齐的缓存式 DDR 单元步长传输（`vlseg`/`vsseg`）和步长分段传输（`vlsseg`/`vssseg`），用于跨 `e8..e64` 的 `nf = 2..8` 操作，包括掩蔽/解掩蔽、页面切换以及标量存储的读取操作。 |
| [`vector_fof.S`](vector_fof.S) | 在 `0xC0000000` 缓存的 DDR 上边界处对齐 `vle{8,16,32,64}ff.v` 加载：对后续元素 `vl` 进行修剪，保留被屏蔽的故障，并避免元素 0 陷入 |
| [`vector_vstart_resume.S`](vector_vstart_resume.S) | 在逐字节索引、索引式存储（包括就地修改的 `vd == vs2`）、段存储以及仅用于故障处理的加载和存储中，实现非零 `vstart` 值的恢复：在启动前保留 `vstart >= vl` 值，在 `i > vstart` 和 `i == vstart` 处进行仅用于故障处理的修剪操作，在故障触发时恢复操作，以及进行标量存储的读取操作。 |
| [`vector_uncached.S`](vector_uncached.S) | 在低 BRAM、MMIO、APLIC 和 IMSIC 窗口之间进行未缓存的向量加载和存储（单位步长 `e8..e64`，掩码 `vlm`/`vsm`，在 `vill` 下的整寄存器，按步长进行，有序和无序索引，混合 DDR/BRAM/MMIO/APLIC 聚合，单位步长和按步长分割的段，仅在发生故障时进行裁剪，裁剪位置为 `0x40000` 和 `0x40031000`） 对齐与未映射的 PMA 故障、部分元素-1 `vstart` 陷入、非零-`vstart` 恢复以及标量存储回读 |
| [`vector_scalar_nc_io_order.S`](vector_scalar_nc_io_order.S) | 已退休的存储向量之后紧接着是标量 NC/IO 加载和存储操作，中间没有 屏障指令 或 CSR 写入操作，同时有标量值和向量存储值的回读。Sv39 NC/IO 映射使用固定设备的影子 RAM，固定的 BRAM 写入路径不支持标量 NC/IO 存储。该设备并未对 DDR 别名传输进行建模，而 DDR 别名传输是 LQ/SQ 边界测试所涵盖的内容。 |
| [`vector_page_reuse.S`](vector_page_reuse.S) | 加载、索引以及向量加载，其元素会重复出现在之前的页面中，同时还有标量通道的读取操作：一个页面，两个通道的段交叉并共享页面，两个页面交替排列，第三个索引的段中，第一页的内容会替换第二页所读取的内容，一个无效的 PTE 被一个没有 屏障指令 的存储机构使其生效，然后从 `vstart` 重新尝试，一个在写入权限被移除后触发陷阱的存储机构，在 supervisor 页之后对 supervisor ones 的用户模式加载，元素与 NC 页交替出现，以及在非规范化的第二页或第一页上发生的加载错误，该页面的 27 位页码是由之前的某个段或元素转换而来的。 |
| [`vector_posted_order.S`](vector_posted_order.S) | 已退休的存储向量内存操作，内存单元可能会重叠，每个操作会紧接着下一个操作进行，无需使用屏障：将存储单元刚刚写入的字节加载到另一个寄存器中，将加载单元刚刚读取的字节存储到另一个寄存器中，在一个扇区内进行两个具有不同字节掩码的存储操作，存储向量操作之后进行未缓存的向量加载和存储操作，在存储之前进行缓存存储，然后在缓存存储之后使用 AMO，并在其字节上使用 LR/SC 对进行缓存。每个存储的字都会被读取出来，而每个加载的字也会再次被存储并读取出来。 |
| [`vector_prepare_pte_order.S`](vector_prepare_pte_order.S) | 一个缓存的向量存储可以在加载地址转换向量之前立即使无效的 Sv39 叶节点变得有效，无需使用 屏障指令 或 CSR 写入，完整的 PTE、依赖/独立的算术运算，以及从缓存到非缓存的回退值都有标量读取回读功能。 |
| [`vector_int_compare.S`](vector_int_compare.S) | 向量、标量以及在 `SEW = 32` 和 `64` 处的即时整数比较、未受掩码影响的保留方式，以及有符号/无符号排序 |
| [`vector_int_widen_narrow.S`](vector_int_widen_narrow.S) | 陷入加/减/乘/乘加运算、`vzext`/`vsext` 操作、右移运算的缩小、移位量掩蔽、合法重叠以及不合法的宽度/LMUL 运算的陷入 |
| [`vector_fixed_point.S`](vector_fixed_point.S) | 在所有四种 `vxrm` 模式下，陷入饱和加/减运算、平均加/减运算、`vsmul`、缩放位移以及缩小剪辑，还有粘性 `vxsat` 和重叠陷入。 |
| [`vector_fp_single.S`](vector_fp_single.S) | 在所有五种 `frm` 模式下，支持单宽 FP32/FP64 的加/减/乘/除/除/平方根/rec7/rsqrt7、求最小/最大值、符号注入、`vfclass.v` 操作、合并操作，以及标量-向量操作，同时支持 `fflags` 操作、NaN 装箱功能，以及陷入处理。 |
| [`vector_whole_reg.S`](vector_whole_reg.S) | 所有 16 次整寄存器加载（`vl{1,2,4,8}re{8,16,32,64}`）和 4 次存储（`vs{1,2,4,8}r.v`），`vill`/`vl` 的独立性，页面切换，`vstart` 的故障恢复，标量存储的回读，以及非法陷入 |
| [`vector_fp_widen.S`](vector_fp_widen.S) | 所有 5 种 `frm` 模式、次正规数、溢出、NaN 装箱、重叠以及陷入中，所有 18 种 FP32 到 FP64 的扩展加/减/乘/浮点数学运算编码 |
| [`vector_permutes.S`](vector_permutes.S) | `vslideup`/`vslidedown`, `vslide1*`/`vfslide1*`, `vrgather`/`vrgatherei16`, `vcompress.vm`, 和 `vmv{1,2,4,8}r.v`：超出范围的归零、掩码、重叠以及陷入异常 |
| [`vector_reductions.S`](vector_reductions.S) | 在所有五种 `frm` 模式下，共有 16 种基础单宽度操作方式，以及多种整数和浮点运算的优化方法。这些优化方式按照浮点运算的优先级进行排序，隐藏的身份，`vl == 0`，重叠，以及触发陷阱 |
| [`vector_carry_borrow.S`](vector_carry_borrow.S) | 所有 15 种基于 V 的 `vadc`/`vmadc`/`vsbc`/`vmsbc` 编码在 `e8..e64` 上，进位/借位传播、多分支链、`tu`/`ta`、重叠以及陷入 |
| [`vector_mask_ops.S`](vector_mask_ops.S) | 所有 15 种基于 V 的掩码-寄存器操作（8 种逻辑操作，`vcpop.m`、`vfirst.m`、`vmsbf.m`、`vmsof.m`、`vmsif.m`、`viota.m`、`vid.v`）、多块掩码、重叠情况以及陷入情况 |
| [`vector_int_mul_add.S`](vector_int_mul_add.S) | 所有 8 种基于 V 的整数乘加编码（`vmacc`、`vnmsac`、`vmadd`、`vnmsub` 在 `.vv`/`.vx` 中）都存在于 `e8..e64` 中，采用环绕处理、掩码操作、重叠处理，并避免陷入各种陷入。 |
| [`vector_int_vx_merge.S`](vector_int_vx_merge.S) | 剩余的 18 种基于 V 的单宽整数编码方式（包括 16 种 `.vx` 算术逻辑单元/乘法/除法/取余运算形式，以及 `vmerge.vvm` 和 `vmerge.vxm`）分布在 `e8..e64`、除法角点、掩码、重叠区域以及陷入中。 |

在 RVV 1.0 下，FROST 和 Spike 中的两种陷入向量重叠编码会被视为非法指令，而 Sail 0.16 则允许这种编码，因此在 TestRIG 中不会进行此类比较：

- 进位输出和借位输出掩码操作（`vmadc`、`vmsbc` 与 `LMUL > 1`），其目标掩码寄存器与多寄存器源组的最高寄存器（`vs2` 或 `vs1` 中的最低寄存器之后的寄存器）重叠，
- 带有 `LMUL > 1` 的 `viota.m`，其源掩码寄存器是目标组中的上一个寄存器（例如，在 `m2` 处的 `viota.m v8, v9`）。

其他向量扩展行为并未与 Sail 0.16 进行比对：

- `fli.h` 与 `mstatus.VS = Off`：向量 Sail 的叠加使得 `Zvfh` 和 `Zvfhmin` 能够与 `VECTOR=1` 内核相匹配，同时 Sail 0.16 的门在 `mstatus.VS != Off` 上连接 `Zvfh`，因此 `vector_fli_h.S` 使 `VS` 与 `FS` 保持激活状态。`vec_fp_test` 程序在 RTL 和 Spike 上用 `VS = Off` 覆盖 `fli.h`。
- `Zvkt` 数据独立的执行时序：Sail 0.16 是一种指令级功能模型，没有周期计数，因此 TestRIG 无法观察时序。[关系执行证明](../../formal/operand_independence.md) 用于检查独立操作数的完成和握手过程，包括 FP 单步操作和离头 VMV.X.S，在 VLEN 为 128/256/512 的情况下。在 TestRIG 之外，还进行了不同单元平台之间的直接比较，这些平台包括 `vec_integer_exec_v{128,256,512}`（`verif/cocotb_tests/vector/test_vec_integer_exec.py:zvkt_arithmetic_latency`）、`vec_crypto_exec_v{128,256,512}`（`verif/cocotb_tests/vector/test_vec_crypto_exec.py:crypto_families`），以及 `vec_int_lane` 和 `vec_mul_lane` 单元平台。
- `Zvknha`/`Zvknhb` (`vsha2ms.vv`, `vsha2cl.vv`, `vsha2ch.vv`)与 `vl == 0` 和 `LMUL * VLEN < EGW`（位于 `VLEN = 128` 处：`e32, mf2` 或 `e64, m1`）：Sail 0.16 会在不陷入任何异常的情况下让这些组件退休，而 RVV Crypto 1.0、FROST 和 Spike 则会引发非法指令陷入。该案例在 TestRIG 之外，由整个系统级测试 `vec_crypto_exec_test_v128`（`sw/apps/vec_crypto_exec_test/main.c`）以及 Spike 合法性比较器 `tests/test_vector_legality_reference.py --forms crypto` 负责处理。
- `Zvbc`（`vclmul`/`vclmulh`），其中 `vstart > 0` 和 `OP-VE` 的加密指令为非零值，且 `vstart >= vl`（例如 `vstart == vl == 4`）：Sail 0.16 按照 RVV 1.0 的规范将此类情况视为陷入，而 FROST 则支持在 `Zvbc` 上进行元素重启，以及在 `OP-VE` 上进行空组重启。在 TestRIG 中，以 `vstart < vl` (`vstart == 4, vl == 8`)开始的合法 `OP-VE` 会被进行比较，而被排除的 `vstart` 情况则由 `vec_crypto_exec_test_v{128,256,512}` (`sw/apps/vec_crypto_exec_test/main.c`)、`vec_crypto_exec_v{128,256,512}` (`verif/cocotb_tests/vector/test_vec_crypto_exec.py`)和 `tests/test_vector_legality_reference.py --forms crypto` 在 TestRIG 之外进行处理。
- 那些在执行一个或多个元素之后陷入存储中的向量：`verif/testrig/run_stats.py` 仅清除 Sail 的内存负载，用于 retiring（`trap == 0`）存储向量。在陷入存储的向量上，Sail 0.16 会输出最后执行的元素存储字段，而 FROST 的 RVFI 则不会输出任何内容，因此 TestRIG 无法检查在存储过程中陷入的向量存储。这些情况在 TestRIG 之外由 `vec_vstart_irq_test_v{128,256,512}`（`sw/apps/vec_vstart_irq_test/main.c`）和 `vec_debug_partial`（`verif/cocotb_tests/vector/test_vec_debug_partial.py`）来处理。

`--vector-ext` 选项会重新播放八条有方向的 RVA23 向量扩展轨迹：

| 追踪 | 覆盖率 |
|-------|------------------------|
| [`vector_zvfhmin.S`](vector_zvfhmin.S) | Zvfhmin 的 FP16/FP32 转换（`vfwcvt.f.f.v`, `vfncvt.f.f.w`）以及所有 6 种基础-V `SEW = 16` int16/FP32 转换，涵盖所有 5 种 `frm` 模式、子正常值、溢出、NaN 值、标量 `Zfhmin` NaN 装箱，以及陷入情况 |
| [`vector_zvbb.S`](vector_zvbb.S) | 所有 16 种 Zvbb/Zvkb 助记符（17 个编码槽位：`vandn`、`vbrev8`、`vrev8`、`vbrev`、`vclz`、`vctz`、`vcpop.v`、`vrol`、`vror`、`vwsll`）在 `e8..e64`、移位/旋转掩码、`imm[5] = 1`、重叠以及陷入中都有应用 |
| [`vector_zvbc_zvkned_zvkg.S`](vector_zvbc_zvkned_zvkg.S) | 所有 4 种 Zvbc（`vclmul`/`vclmulh`）方式、11 种 Zvkned AES-128/256 向量以及 2 种 Zvkg GHASH 编码方式、符合 FIPS-197 和 NIST GCM 标准的向量、`vstart = 4 < vl = 8` 群重启方式，以及 `OP-VE`/EGW 陷入机制 |
| [`vector_zvknhb.S`](vector_zvknhb.S) | 所有 3 种 Zvknhb SHA-2 编码方式（`vsha2ms.vv`、`vsha2cl.vv`、`vsha2ch.vv`），适用于 SHA-256（`SEW = 32`）和 SHA-512（`SEW = 64`），FIPS-180-4 向量，`vstart = 4` 的重新启动，以及 EGW/重叠陷入 |
| [`vector_zvfh_arith_fma.S`](vector_zvfh_arith_fma.S) | 29 种 Zvfh `SEW = 16` 模式：包括 13 种算术/除法/平方根运算模式，以及 rec7/rsqrt7 编码方式。此外，还有 16 种单宽度 FMA 编码方式，适用于所有五种 `frm` 模式，FP16 子正常数、规范性的 NaN、`fflags`、掩码以及触发陷阱的情况 |
| [`vector_zvfh_cmp_misc_red.S`](vector_zvfh_cmp_misc_red.S) | 33 Zvfh `SEW = 16` 模式：17 种最小/最大/单组/类别/合并/移动/滑动 1 模式，10 种比较模式，以及 6 种压缩编码方式，这些编码方式适用于所有 10 个 `vfclass.v` 类别，还包括 NaN 装箱、`frm` 模式以及陷入情况。 |
| [`vector_zvfh_widen.S`](vector_zvfh_widen.S) | 所有 5 种 `frm` 模式、子正规数、NaN 装箱、掩码、重叠以及陷入中，所有 18 种 Zvfh 的 FP16 到 FP32 的扩展加/减/乘/仿精度运算模式 |
| [`vector_zvfh_cvt.S`](vector_zvfh_cvt.S) | 19 种 Zvfh 转换模式：其中 13 种在 `SEW = 16` 处生效（包括 `vfncvt.rod.f.f.w`），所有 6 种 `SEW = 8` int8/FP16 模式在所有 5 种 `frm` 模式下均生效，还包括归约到奇数、饱和、掩码以及陷入等模式。 |

在标记为 `run-ci` 的主推力和拉取请求上，CI 会在 VLEN 为 128、256 和 512 的情况下，分别运行三个向量 TestRIG 分片（`core`、`segment` 和 `ext`），每个向量长度使用一个预构建的模拟器。在 `main` 上，则使用一个输入未改变的分片 [再次使用最后一次传递的内容](../../tests/README.md#reusing-simulation-results)。 `core` 分片重新执行了 12 条生成的轨迹，这些轨迹来自 20 个操作组，种子值为 42，还包括源宽度轨迹、有向状态、分数型 LMUL、浮点运算、缓存的 DDR 数据、未缓存区域、整数比较、整数扩展与缩小操作、定点运算、单宽度浮点运算、整寄存器内存操作、浮点运算扩展操作、排列操作、简化操作、进位/借位操作，以及掩码寄存器操作，整数乘加运算以及整数标量/合并追踪。 `segment` 分片由 `--vector-segments` 运行，它在 CI 时刻从种子确定的生成器 [`vector_segments.py`](vector_segments.py) 生成五条跟踪数据（默认种子为 `0x5e600013`，每文件的 SHA-256 摘要存储在 `tests/test_testrig_vector.py` 中），同时还有由 [`vector_segment.S`](vector_segment.S) 引导的跟踪数据。这六条段迹涵盖了所有 252 种基 V 段加载和存储编码（`vlseg`、`vsseg`、`vlsseg`、`vssseg`、`vluxseg`、`vloxseg`、`vsuxseg`、`vsoxseg` 以及 `vlseg*ff`，这些编码适用于 `nf = 2..8` 以及 8/16/32/64 位宽度），这些段迹的字段排序与 `SEW` 无关，还包括掩码/解掩码执行（`tu`/`mu` 以及 `ta`/`ma`）、`vl == 0` 和 `VLMAX`，对于每个存储的字节，立即进行标量回读，仅在处理故障时进行 `vl` 级的调整，针对元素 0 与后续元素以及中间段边界进行调整，非仅处理故障时进行 `vstart` 级的故障报告与恢复处理，以及 `nf * EMUL <= 8` 级、寄存器封装、`vd` 级组的重叠处理、`v0` 级掩码处理、对齐处理以及 `vill` 级陷入处理。 `core` 和 `segment` 共同退休了所有 627 种基数为 V 的机器编码。 `ext` 分片运行 `--vector-ext`，重新播放所有八条 RVA23 向量扩展轨迹（`vector_zvfhmin.S`、`vector_zvbb.S`、`vector_zvbc_zvkned_zvkg.S`、`vector_zvknhb.S`、`vector_zvfh_arith_fma.S`、`vector_zvfh_cmp_misc_red.S`、`vector_zvfh_widen.S` 和 `vector_zvfh_cvt.S`），其中 `Zvfhmin`、`Zvfh`、`Zvbb`、`Zvbc`、`Zvkg`、`Zvkned`、`Zvknha`、`Zvknhb` 和 `Zvkt` 在 `sail_frost_vlen*.json` 中处于启用状态。在 CI 中，每个 TestRIG 向量任务都有 80 分钟的时限：`core` 分片允许 55 分钟用于重放，50 分钟用于处理 VLEN 为 128 的结果控制，`segment` 分片允许 30 分钟用于重放，15 分钟用于结果控制，`ext` 分片允许 16 分钟用于重放，11 分钟用于结果控制。这两种实现都必须返回所有预定的跟踪信息和指令。在 VLEN 128 的情况下，`core`、`segment` 和 `ext` 这三个分片各自使用各自的模拟器，在每次控制重放时，对 FROST 整数目标中的一个位进行翻转。 `core` 分片会检查 `vmv.x.s` 中的整数源宽度、分数形式的 LMUL、基础浮点结果、融合乘加运算、浮点转换、单位步长内存、步长内存、索引内存、仅容错加载、整数比较、扩展和缩小整数运算、定点运算、单宽度浮点运算、整寄存器内存，扩展浮点运算、排列、简化、进位/借用、掩码寄存器、整数乘加运算以及整数标量/合并运算，同时检查 `vcpop.m` 的状态、标量结果以及浮点运算的比较结果。 `segment` 分片检查 `vmv.x.s` 中的有向段跟踪 (`segment`) 以及生成的单元段控制加载 (`segment-matrix`) 中的字段 1。`ext` 分片检查 `vmv.x.s` 中的所有八个扩展跟踪 (`zvfhmin`、`zvbb`、`zvbc-zvkned-zvkg`、`zvknhb`、`zvfh-arith`、`zvfh-misc-red`、`zvfh-widen` 和 `zvfh-cvt`)。 TestRIG 必须报告每个目标值的不匹配情况。

`tests/test_testrig_vector.py` 中的单元测试会检查重放输入，并将生成的字与汇编代码进行比对。它们会验证 Sail 配置，并使用两个 Sail 实例来检查不同向量长度下的追踪一致性以及宽度差异对追踪结果的影响。

<a id="sv39-mmu-cache-block-operations-and-sstvala"></a>

## Sv39 MMU、缓存块操作以及 Sstvala

QuickCheckVEngine 的默认 `pte` 和 `csr` 模板以 M 模式运行，仅将零写入 `satp.ASID`，仅输出全局 `sfence.vma x0, x0` 形式，且不输出 Zicbom、Zicboz、`prefetch.w` 或 Zawrs 编码。`--mmu N` 会重新执行 [`mmu.py`](mmu.py) 中的 N 次测试，而 `--cmo N` 则重新执行 [`cmo.py`](cmo.py) 中的 N 次测试。

每次 MMU 测试都会在缓存的 DDR 中构建两个 Sv39 页表层次结构，使用 4 KiB 的页、2 MiB 的百万页、1 GiB 的吉页、全局叶子节点、非叶子全局指针、负的规范上半部分虚拟地址、映射的设备页，以及发生错误的 PTE（`V=0`、`A=0`、`D=0`、`U=1` 位于 `SUM=0`/`1` 之下，`X` 仅位于 `MXR=0`/`1` 之下），保留的 `W=1,R=0` 和位 54 的 PTEs、未对齐的超级页、非叶 `D/A/U`、缓存 DDR 之外的非叶指针，以及未映射或超出范围的叶 PPNs）、非规范化的虚拟地址，以及 `mstatus.TVM` 和 `mstatus.TSR` 的陷入拦截位。在 M（`MPRV=1`）、S 和 U 模式下，Strands 陷入相应的状态，将陷入的情况选择性地分配给 S 模式，并将 `mtval`/`stval`、`mepc`/`sepc` 以及 `mcause`/`scause` 的值读取到整数寄存器中。每个测试都包含一个没有 `SFENCE.VMA` 的 ASID 开关，同时会将 L1 DTLB 的内容 spill 到 S1 的 4 KiB 缓存和 L2 TLB 中，还会发生 PTE 的突变和错误。在测试中，该生成器会改变围栏的形式（`(x0, x0)`、`(va, x0)`、`(x0, asid)` 和 `(va, asid)`），并且能够切换根节点，并包裹 32 个元素的超级页面侧数组。在发出围栏指令之前，Svvptc 策略会重新尝试访问操作。

每个 CMO 测试包括设置、原始和地址转换的 CMO 文本，以及 Zawrs 和 Sstvala 错误文本。生成器会调整 `menvcfg` 和 `senvcfg` 的设置，包括预留的 `CBIE` 合法化选项。其存储体采样 `cbo.clean`、`cbo.flush`、`cbo.inval`，并预取提示以存储到缓存的 DDR、低 BRAM 以及设备窗口中。它们还采样 `wfi`、`wrs.sto`、`wrs.nto`，以及陷入点，其中跟踪检查 `mtval` 或 `stval`。

`mmu.py` 和 `cmo.py` 中的每一根线都被标记为 `.noshrink`，因此 QuickCheckVEngine 不会将反例缩小到少于整根线的大小。在 `--mmu` 或 `--cmo` 运行结束时，运行程序会检查每条链路的 RVFI 记录片段，以确认预期的特权模式、预测的陷入或指令退休、异常原因以及故障值 CSR 的回读结果。它会打印出每种字符串类型的表格，但在未命中目标目标或发出的字符串类型未能达到其目标行为时会出现错误。当进行至少 11 次 MMU 测试或 6 次 CMO 测试时，还需要确保相应目录中的每种字符串类型都能达到其目标。

一些架构和验证框架的规则确保了比较的确定性：

- 在缓存存储/加载序列中，领先的 `cbo.inval` 之前有 `cbo.clean`。这使得两种实现在无效后重新加载时具有相同的数值。定向缓存测试会模拟丢弃一个脏块的情况。
- Sail 0.16 的缓存位于一个 64 个项的直接映射、带有 ASID 标签的 TLB 中，该 TLB 仅由 `SFENCE.VMA` 和 `SINVAL.VMA` 进行冲刷操作。而 FROST 的缓存则分布在 L1 ITLB、L1 DTLB、256 个项的 S1 4 KiB 数据缓存、2,048 个项的 L2 TLB、超级页面数组以及寻址缓存中，在没有覆盖无效化机制的情况下，任何一方都可以合法地保留旧的映射。每个非零的 ASID 与一个根表绑定，有效的 PTE 编辑与相应的 `SFENCE.VMA` 配对，而 `Svvptc` 则用于将无效数据升级为有效数据，并将存储数据安装到故障处理器中，同时通过 `mret` 或 `sret` 进行存储数据的清除操作，且无需使用 fencing 机制。
- 当一条 32 位指令跨越页面边界，进入未映射的第二个页面时，FROST 会将 `PC + 2` 写入 `xtval`，同时 Sail 0.16 的 `rvfi_fetch` 会将 `PC` 传递给 `F_Error(e, PC)`。这些线路比较 `xepc` 和 `xcause`，并清除 `xtval`，位于 `0xFFE` 处的 16 位数据包，随后在 `0x1000` 处出现一个故障，接着直接比较 `xtval`。
- Sail 0.16 的 RVFI-DII 写入记录器规定最大写入宽度为 16 字节（`core/rvfi_dii.sail`）。因此，如果尝试写入 64 字节的 `cbo.zero`，会导致 Sail 程序中断。`cmo.py` 会触发 `cbo.zero` 在 `CBZE` 权限门控下的操作，同时还会发生 Bare 和 Sv39 访问异常以及缺页异常。对于 64 字节的清零操作，则会通过 Zicboz cocotb 测试平台进行验证。
- 在 Sv39 下，FROST 和 Sail 在报告错位时都会对标量访问进行地址转换，包括使用原子操作以及在没有错位访问引擎的情况下进行的构建操作。地址转换后的字符串会在有效页面上执行对齐检查。

## 保存的反例

`traces/` 保存了有向回归序列，每个文件对应一个序列。CI 的 TestRIG 作业中的第一个作业会在随机运行之前重新播放所有这些序列。

| 追踪 | 检查项 |
|-------|--------|
| [`access_fault_tval.S`](traces/access_fault_tval.S) | 在加载项、存储项、高级存储项以及 LR 中发生的访问错误会将错误地址写入 `mtval`，包括 Bare 存储项和 Sv39 存储项，这些存储项存储在一个设备象限间隙中 |
| [`cbo_pending_stores.S`](traces/cbo_pending_stores.S) | `cbo.clean`、`cbo.flush`、`cbo.inval`（包括 S/U `CBIE=01` 的冲刷无效性和确定性 `CBIE=11` 后状态），以及具有待冲刷的缓存 DDR 存储的缓存行上的与 Sail 兼容的故障路径 `cbo.zero`，此外还有低 BRAM 级别的 `cbo.inval`、设备窗口故障 `cbo.zero`，以及待冲刷的缓存 DDR 存储后的未映射 PA 故障 `cbo.zero` |
| [`clint_window_load.S`](traces/clint_window_load.S) | 在 1 GiB 默认配置下，加载量略低于 2^35 次错误，而在 64 GiB 配置下则达到 DDR，Sail 将其 CLINT 重新定位到物理映射之上的位置，这两种配置下都是如此。 |
| [`envcfg_fiom.S`](traces/envcfg_fiom.S) | `menvcfg.FIOM`、`senvcfg.FIOM` 以及两个 CBZE 位都是可写的 |
| [`fence_r0.S`](traces/fence_r0.S) | `fence r,0` 退休了 |
| [`fp_csr_fs.S`](traces/fp_csr_fs.S) | 对 `fflags`、`frm` 和 `fcsr` 的纯读取操作能够保留初始状态及干净的文件系统状态，即使数值没有发生变化，写入操作也会将文件系统状态设置为脏状态。 |
| [`hpm_counters.S`](traces/hpm_counters.S) | 可写入的机器计数器 3、仅零的机器计数器/选择器 31，以及用户别名 11（M 模式下的零读取和写入陷入，S 模式和 U 模式下的访问也会引发陷入） |
| [`imsic_window_load.S`](traces/imsic_window_load.S) | 在 IMSIC 窗口中进行的对齐双字加载能够在不产生访问故障的情况下到达 TestRIG 设备的 RAM |
| [`instret_nops.S`](traces/instret_nops.S) | NOP 和 C.NOP 在 `minstret` 中的计数 |
| [`lr_reserved_rs2.S`](traces/lr_reserved_rs2.S) | 保留的 `LR.W`/`LR.D` 编码，如果 `rs2` 为非零值且未创建预留，则视为非法，合法的 `rs2 = 0` 形式仍然需要与 `SC` 配对。 |
| [`lrsc_amo.S`](traces/lrsc_amo.S) | 对保留行的前两个双字进行 AMO 操作会取消该保留，对下一行进行 AMO 操作则会保留该保留。 |
| [`lrsc_jump.S`](traces/lrsc_jump.S) | A JAL、JALR，或者在 LR 和 SC 之间的分支跳转可以保留预留资源 |
| [`lrsc_older_store.S`](traces/lrsc_older_store.S) | 较早的存储在预留的双字的另一侧，会在 LR 之前被释放，并允许后续的 SC 操作进行。 |
| [`pte_nonleaf_dau.S`](traces/pte_nonleaf_dau.S) | 一个非叶 PTE，其设置包含 D、A 或 U，会引发缺页异常 |
| [`pte_store_load.S`](traces/pte_store_load.S) | PTE 存储功能在有序重新映射过程中会加载相应的数据（所有四种 `sfence.vma` 形式），在共享根 ASIDs 上完全使用 Svinval 技术，采用延迟数据存储方式，处理非叶节点以及 2 MiB 大小的超级页面更新，通过 `mret` 将无效状态转换为有效状态，以及有效的到无效的映射/只读故障，还有无序的从有效到有效的重新映射（无需设置边界条件，部分 Svinval 操作等），单 ASID 无效，以及仅使用全局-leaf ASID 的隔离机制 |
| [`svinval_sstc.S`](traces/svinval_sstc.S) | Svinval 编码、`mstatus.TVM`/U 模式合法性、预留的 `SYSTEM` 和 `funct3=000` 字段，以及 Sstc `stimecmp` 在 `menvcfg.STCE` 和 `mcounteren.TM` 之间的控制机制 |
| [`svinval_shared_root.S`](traces/svinval_shared_root.S) | 共享叶映射在切换回之前会使两个 ASID 无效，保留了原始的 seed-1885204601 测试，并添加了缺失的无效化操作 |
| [`svinval_ordered_faults.S`](traces/svinval_ordered_faults.S) | 加载有效的地址转换，清除其 PTE，并在完整的 Svinval 序列或选择性 `sfence.vma` 之后要求加载缺页异常 |
| [`svpbmt_nc_io_order.S`](traces/svpbmt_nc_io_order.S) | 在 M（`MPRV=S`）、S 和 U 模式下，对相同的物理 4 KiB 页面、2 MiB 兆页、1 GiB 吉页以及低 BRAM 页进行加载和存储操作后，会执行指定的标量 Svpbmt NC 和 IO 加载与存储操作。 |
| [`svpbmt_pbmte.S`](traces/svpbmt_pbmte.S) | PBMTE 回读和 PBMT 缺页异常（`svpbmt_nc_io_order.S` 检查按规范排序的 NC 和 IO 数据路径） |
| [`svnapot_leaf.S`](traces/svnapot_leaf.S) | 一个 64 KiB 的 NAPOt 页（N，PPN[3:0] = 1000）会将其中的两页转换为另一页，其中两页的 PPN[3:0]分别为 VA[15:12]，而 N 则与另一页的 PPN[3:0]对应。这种操作可以在 2 MiB 的页表中进行，或者通过一个指针来指示该页的地址，这种情况下就发生了页错误。 |
| [`ssu64xl_uxl.S`](traces/ssu64xl_uxl.S) | 当以 3、0 和 1 进行写入时，`mstatus.UXL`/`SXL` 和 `sstatus.UXL` 分别读取 2 并保留 2 的值（UXLEN 为 64）。 |
| [`ssnpm_pmm.S`](traces/ssnpm_pmm.S) | `senvcfg.PMM` WARL（01 保持旧值），当 MPRV 和 MPP 等于 U 时，存储的加载、存储和 AMO 在 Bare（PMLEN 为 16 和 7）和 Sv39 下，带有经过转换的 `mtval` 的掩蔽故障，且不使用 MXR 设置或 PMM 等于 00 的情况下。 |
| [`sstvala_illegal.S`](traces/sstvala_illegal.S) | 非法的 32 位和 16 位指令会将它们的指令位写入 `mtval` 和 `stval` 中。 |
| [`va_alias_store_load.S`](traces/va_alias_store_load.S) | 通过一个 VA 进行存储，通过另一个 VA 进行加载，同一物理页面在不同页面颜色之间进行映射，支持延迟数据和延迟地址存储、混合宽度、跨行和跨页面未对齐访问、负规范 VA、4 KiB/2 MiB 别名、跨 ASID 切换、低 BRAM 以及 S/U 转换 |
| [`zawrs_ops.S`](traces/zawrs_ops.S) | `wrs.sto` 和 `wrs.nto` 在 M、S 和 U 模式下退休，并保留活跃的 `LR.D` 保留权 |
| [`zcb_zimop_zcmop_ntl.S`](traces/zcb_zimop_zcmop_ntl.S) | M 模式下的 Zcb、Zcmop、Zimop 和 Zihintntl 编码与 Sail 编码进行比较，同时考虑那些仍保持非法状态的相邻编码。 |
| [`zicbom_ops.S`](traces/zicbom_ops.S) | 在缓存的 DDR 内存、低 BRAM 内存、设备窗口以及未映射地址中，`cbo.clean`、`cbo.flush` 和 `cbo.inval` 的值，其中 `CBIE`/`CBCFE` 为 WARL 检查值 |
