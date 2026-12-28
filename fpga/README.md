# FPGA 构建与部署

在 Linux 主机上运行这些工具。构建使用 Vivado 2025.2、Python 3.12+以及 [RISC-V 工具链](../docs/tooling.md#shared-risc-v-toolchain) 版本。编程和软件加载使用 JTAG 电缆。这些工具支持 X3 和 VCU118。

[耦合的断点固定装置](ooc/README.md) 具有独立的源清单、前端扫描以及原生检查点工作流程。它们的模板和生成的文件会保留在板级构建之外。

<a id="quick-start"></a>

## 快速入门

```bash
./fpga/build/build.py x3                            # 构建比特流（需要数小时）
./fpga/program_bitstream/program_bitstream.py x3    # 对 FPGA 进行编程
./fpga/load_software/load_software.py x3 coremark   # 构建并加载应用程序
```

X3 镜像开始执行“Hello World”程序。VCU118 镜像则开始加载闪存引导 ROM。默认情况下，加载器会在加载低容量 BRAM 之前重新构建应用程序，并将应用程序的 DDR 数据写入内存。加载器仅写入镜像中的有效区域。加载器会跳过空 DDR 镜像，即使存在单个字的数据，也会将其传输到内存中。 UART 控制台以 **115200 波特，8N1** 速度运行。

X3 块设计将 1 GiB 的 DDR 加载到 CPU 中。该设计将 `FROST_DDR_CAPACITY_LOG2_BYTES=30` 从该加载中得出，并将其传递给 RTL 和应用程序 C 标志。应用程序加载使用相同的加载方式，因此诸如 `dma_torture` 之类的测试会在板的 DDR 边界处检查溢出情况。会拒绝与继承的容量值或 C 标志相冲突的情况。板卡封装层会检查 FROST 的 DDR AXI 地址宽度是否与其 30 位端口相匹配，确保没有地址切片可能会将高地址请求映射到低端的 DDR 上。从较早的综合检查点恢复是被拒绝的，除非其容量被记录并且与电路板相匹配，在更改 DDR 映射后，在综合阶段重新启动。

缓存层次结构使用一个连贯的 hart 和一个 S/M 归属节点。`netlist_config.json` 使用模式 `x3_netlist_config_v8`。检查点重用需要这种模式以及匹配的 FP 通道数量、CPU 时钟分频器、DDR 容量、GTY 接收端均衡（`FROST_GTY_RX_EQ` / `--gty-rx-eq`），以及 [向量与浮点运算开关](#vector-and-floating-point-switches)。

在修改了板级 RTL 中固定的参数后，例如 X3 DDR 指令的缓存大小（`L1I_CACHE_BYTES`，64 KiB），需要重新从综合阶段开始。保存的配置文件会忽略该参数，因此仍然可以使用旧的缓存配置来重用检查点。记录的 `normal_fetch_lines` 控制独立的普通内存指令缓存。

<a id="programming-the-fpga"></a>

## FPGA 编程

```bash
./fpga/program_bitstream/program_bitstream.py x3 --list-targets
./fpga/program_bitstream/program_bitstream.py x3 --target '<serial>'
./fpga/program_bitstream/program_bitstream.py x3 --bitstream path/to/image.bit
```

程序员和加载器共享这些选项：

| 选项 | 行为 |
|--------|----------|
| `--list-targets` | 列出与板卡供应商匹配的目标 |
| `--target PATTERN` | 通过列表索引或不区分大小写的名称/序列子字符串进行选择 |
| `--target-exact NAME` | 要求使用完全且区分大小写的目标名称 |
| `--non-interactive` | 当目标不明确时，直接失败，无需提示 |
| 位置型主机名 | 连接到该主机上的 `hw_server`，端口为 3121 |
| `--hw-server-url HOST:PORT` | 使用已经运行的服务器，而不是重新启动一个 |

这两种工具在应用选择选项之前都会按供应商进行筛选，并自动选择一个匹配的解决方案。它们会打开与目标完全匹配的选项，并且只需要一个 FPGA。在编程或访问加载器的 AXI 主设备之前，两者都会在该会话中检查设备的 `PART` 与请求使用的开发板（`xcu26_ux35` 对应 X3，`xcvu9p*` 对应 VCU118）。Python 加载器将开发板作为第七个参数传递给 `load_software.tcl`。直接使用 Tcl 调用的话，如果省略了这个参数，则无需进行这部分检查。

对于远程主机，首先在该主机上启动 `hw_server -d`。关闭 Vivado 连接并不会停止服务器运行，也不会释放连接线。

<a id="loading-software"></a>

## 加载软件

```bash
./fpga/load_software/load_software.py x3 hello_world
./fpga/load_software/load_software.py x3 hello_world --ddr
./fpga/load_software/load_software.py x3 coremark_pro_core -v1
./fpga/load_software/load_software.py x3 coremark_pro_radix2 -v0
./fpga/load_software/load_software.py x3 vec_state_test
./fpga/load_software/load_software.py vcu118 vec_state_test
```

使用 `--help` 可以查看应用程序列表。CoreMark-PRO 需要 `-v1`（验证）或 `-v0`（性能测试，采用注册表配置的迭代次数）。VCU118 的迭代预算是根据 X3 设置得出的估算值。单次性能测试会提示如果样本持续时间少于十秒的情况。关于完整的提交流程，请参考 [收集 CoreMark-PRO 测试结果](#collecting-coremark-pro-results) 部分。在写入 DDR 和低 BRAM 数据时，加载器会将 CPU 复位。在写入两个镜像后，加载器会发送释放命令。[加载协议](../boards/README.md#jtag-based-software-loading) 部分解释了 CPU 何时从复位状态恢复，以及如果加载过程被中断会发生什么情况。加载器通过单元名称或协议来区分两个 JTAG-AXI 主处理器，无需进行写入操作。如果它们无法区分彼此，加载器会停止工作。Tcl 加载器会跳过空行。任何不是恰好八个十六进制数字的行都会被阻止，仅保留文件名和行号。在打开目标之前，它会检查整个 BRAM 文件，并且会拒绝那些没有数据字或数据字超过 BRAM 的 65,536 个的加载。在将 CPU 复位后，但在进行第一次 DDR 写入之前，它会检查整个 DDR 文件。因此，损坏的 DDR 文件会使 CPU 像其他失败的加载一样处于复位状态。在 X3 上，JTAG 内存窗口可存储 1 GiB 的数据，在 VCU118 上则可存储 2 GiB 的数据。如果镜像的大小超过 1 GiB，则需要使用经过验证的 VCU118 设备，即使是在没有板名的情况下直接进行 Tcl 调用也是如此。加载器会拒绝超过该窗口大小的镜像，并且在传输过程中如果字数量发生变化，加载器也会停止传输。 DDR 辅助功能将每个突发数据量限制为 256 个字，或者更低的请求限制，并在 4 KiB 的边界处进行分割。

| 选项 | 行为 |
|--------|----------|
| `--ddr` | 构建一个可以从缓存的 DDR 中运行的合格应用程序。`bootrom` 从 BRAM 中运行，以保持复位状态。`ddr_test`、`ddr_walk` 和 `x3_ecc_capture_order` 也从 BRAM 中运行，以保留它们的 DDR 测试区域。加载程序从 BRAM 中运行 `irq_take_hold_test`。 |
| `--debug` | 调试版本（`-Og -g3` 表示 C 语言版本） |
| `--build-only` | 无需连接电缆即可进行构建。对于单 ELF 应用程序，请验证 ELF 文件、构建设置以及 JTAG 镜像，并打印出它们的构建配置哈希值。 |
| `--skip-build` | 在检查了现有构建的镜像和构建设置后，加载该构建。 |
| `--expected-build-config-sha256 HASH` | 对于单个 ELF 应用程序，需要 `--build-only` 报告的配置哈希值，其中 `--skip-build` 为相关参数。 |
| `--vlen BITS` | 在向量宽度应用中覆盖 `VEC_VLEN`（`128`、`256` 或 `512`，`vec_state_test` 也接受 `0` 用于标量）。当 `linux_boot` 位于 VCU118 上时，使用 `build.py --vlen` 构建的 `--vector` 镜像，设备树中的名称从 Zvl32b 到 Zvl<BITS>b。 |
| `--vec-advertise` / `--no-vec-advertise` | 为 `vec_state_test` 覆盖 `VEC_ADVERTISE`（`1` 或 `0`） |
| `--vector` / `--no-vector` | 选择 VCU118 的向量或标量配置。向量模式选择向量时钟，启用向量单元应用程序（除了 `vec_bf16_test`，该应用程序仅会在 X3 时被 Python 加载器选择），将 `VEC_ADVERTISE` 默认设置为 `1`，并在生成的 Linux 设备树中声明 V 和实现的 Zv 扩展。对于 X3 版本，加载器始终使用向量配置，没有用于构建基于 `build.py x3 --no-vector` 的映像的选项。 |

`--debug` 和 `--skip-build` 适用于单个 ELF 应用程序。使用 `--build-only` 时，复合应用程序 `linux_boot` 和 `opensbi_smoke` 会跳过对单个 ELF 的检查，并省略配置哈希值以及 `FROST_ELF`。

使用 `common.mk` 构建的应用程序需要与主板相匹配的 `CFLAGS` 容量的 DDR 内存。而使用 `standalone_asm.mk` 构建的应用程序则采用汇编器标志进行记录。预构建的镜像必须适应其 BRAM 和 DDR 的占用空间。密集的 `sw_ddr.txt` 从 `0x80000000` 开始，必须到达 ELF 文件中最后一个初始化的 DDR 字节，包括各个部分之间的间隙。即使是一个字也需要一个可用的 DDR 主设备。长度检查并不将文件内容与 ELF 进行比较。`--skip-build` 并不检查源代码是否发生了变化。重新构建以加载当前源文件。请保持构建文件的位置不变，直到加载过程完成，然后使用加载的 ELF 文件进行调试。CoreMark-PRO 工作负载共享一个构建目录，因此重新构建会替换这些文件。

加载器的 [`VEC_VLEN_APPS`](load_software/load_software.py) 集合中的应用程序使用板的向量宽度和广告默认设置。对于 VCU118，编程器通过目标名称和服务器端点来记录镜像轮廓。在没有元数据的情况下对镜像进行编程会清除该目标的轮廓。对于具有 `--vector` 的连接的 VCU118 加载程序，加载器在编译或验证应用程序之前会先选择目标。它使用该目标记录的 VLEN 来为列出的应用程序 `linux_boot` 和 `opensbi_smoke` 提供数据。

对于离线构建，`--build-only --target-exact NAME` 在同一服务器上读取目标的信息，无需进行电缆发现。位置信息由端口 3121 提供。无论是连接状态还是离线状态，对特定目标的查找都仅使用其自身的记录，即使该目标的信息缺失。如果没有 `--target-exact`，`--build-only` 会读取单独的离线记录，并且只有当该记录不存在时，才会检查默认工作镜像的已验证元数据。而 `--target` 模式则需要进行发现操作，无法在离线状态下选择配置文件。

由于未知向量宽度，默认值为 256 位。可以使用 `--vlen` 来选择不同的向量宽度，或者使用 `linux_boot`。明确的宽度必须与所选配置文件的 VLEN 相匹配。在标量内核上，可以使用 `--vlen 0` 代替 `vec_state_test`。这会将 `VEC_ADVERTISE` 清零，并拒绝 `--vec-advertise`。加载器将 `-DVEC_VLEN`（以及 `vec_state_test` 的 `-DVEC_ADVERTISE`）传递给 `EXTRA_CFLAGS`，因此 `.frost-build-config.bin` 及其 SHA-256 哈希值可以区分不同的宽度和广告配置。`--skip-build` 则会拒绝不匹配的预构建镜像。在继承的 `EXTRA_CFLAGS` 环境变量中存在冲突的 `VEC_VLEN` 或 `VEC_ADVERTISE` 定义时，也会被拒绝。

<a id="collecting-coremark-pro-results"></a>

## 收集 CoreMark-PRO 测试结果

使用已初始化的 CoreMark-PRO 子模块进行干净的加载操作。首先对电路板进行编程。提供与已加载的镜像及其源版本相匹配的文件（默认值为 `HEAD`）。扫描功能会哈希该文件，但无法验证正在运行的是哪个镜像。请检查板卡配置是否与图片中的内容一致，如果设置了 `FROST_CPU_CLK_HZ`，则也需要进行核对。

```bash
./fpga/sweep_coremark_pro.py --board x3 --official ~/private/run1 \
    --image "$IMAGE" --image-commit "$REVISION" --iteration-multiplier 3
```

选择一个位于 Git 之外的新目录。该测试会使用完整的参考数据和原始的 MITH 入口点，对九个工作负载进行验证。对于 VCU118 向量配置，需要添加 `--loader-extra=--vector`。每次测试都会对一个验证任务（`-v1`）进行执行，然后对每个工作负载进行三次时序测试（`-v0`）。 SingleCore 和 MultiCore 都使用单个内核上的一个上下文和一个工作线程。第二次测试分别测量了最佳的并发能力。

该机制确保每个工作负载都有独立的 UART 日志记录。只有完整的运行记录才会写入 `result.json`，其中包括镜像和源标识符、时钟、内存、编译器、标志、采样率、中位数以及两个标记。与上游的 Perl 工具类似，这些工具的计算结果显示为两位小数，之后才会进行每中值点的处理。请将这些文件保密，直到所有者提交结果为止。每个新的图表都需要单独提交。

每个样本必须至少包含 1,000 个时间片。每个时间段的持续时间也必须至少持续十秒。验证过程总是进行一次迭代。注册表的数量符合回归扫描的要求，但对于 X3 的提交来说则显得过于简短，因此示例中将注册表的数量增加到了三个。如果加载时间仍然较短，则重新进行加载，使用更大的 `--iteration-multiplier`。`--timeout` 用于涵盖每个样本的构建、加载和运行过程，包括未定时的输入准备。如果加载器出现故障、缺少报告或验证错误，则加载过程将中断。

<a id="divided-clock-builds"></a>

## 分时钟架构

`--cpu-clock-div N` 将 CPU 时钟除以 N 以进行功能测试。UART、定时器、加载器以及 Hello World 程序都遵循被分割的时钟，DDR 和以太网则保持自己的时钟。默认情况下，构建过程中每个路由步骤使用一个 `RuntimeOptimized` 进行放置，使用一个 `RuntimeOptimized` 进行运行。如果在第一次尝试后优化未能产生最终的检查点，那么可以尝试第二种方法。分时钟构建方式则跳过根 README 文件的更新。

加载和硬件回归假设使用全速率时钟。对于分频构建，将 `FROST_CPU_CLK_HZ` 设置为实际时钟。这也会在 Linux 设备树中设置时钟。[CoreMark® 对比](#coremark-results) 用于 DDR 工作负载，使用配置的 CPU 时钟和板卡设计指定的 DDR 时钟。在运行以下示例之前，从选定的构建配置中设置 `actual_hz` 为赫兹单位（或将参数展开替换为该整数值）。

```bash
./fpga/build/build.py x3 --cpu-clock-div 2
./fpga/program_bitstream/program_bitstream.py x3
FROST_CPU_CLK_HZ="${actual_hz:?Set actual_hz from the selected configuration}" ./fpga/load_software/load_software.py x3 hello_world
FROST_CPU_CLK_HZ="${actual_hz:?Set actual_hz from the selected configuration}" ./fpga/hw_regression.py --board x3 hello_world itlb_test
```

<a id="misaligned-accesses"></a>

## 错位访问

默认情况下，X3 和 VCU118 在硬件中执行对缓存 DDR 的纯未对齐加载和存储操作。`./fpga/build/build.py vcu118 --no-misaligned-hw` 在综合阶段禁用该引擎。这些访问操作随后会被陷入，由固件来处理。`misaligned_test` 程序需要该引擎来运行。

<a id="vector-unit"></a>

## 向量单元

X3 包含了一个 256 位的向量单元，默认情况下 `misa.V` 被启用。`./fpga/build/build.py x3 --no-vector` 在没有该单元的情况下合成 X3（`VECTOR=0`、`VECTOR_ADVERTISE=0` 也是如此）。该设置通过合成的检查点进行记录：重新启动构建时必须保持相同的选择，因此单纯的 `x3` 命令无法恢复 `--no-vector` 检查点的状态。 `--no-vector` 构建不会更新顶层 README 中的利用率表。加载器与 `hw_regression.py` 没有匹配的选项，并且将每个 X3 镜像视为向量配置，包括它们为 Linux 构建的设备树。因此，对于向量应用程序和 Linux，应使用默认镜像。

[通道构建指南](build/README.md) 为每个目标的 `--vector-fp-lanes` 选项和默认值。当 Linux 设备树没有提供向量长度时，ISA 探测可以从 VCU118 镜像选择或板的向量参数绑定中获取该长度。

VCU118 默认情况下不启用向量单元，`./fpga/build/build.py vcu118 --vector` 可以启用它（`VLEN=256`、`VECTOR=1`、`VECTOR_ADVERTISE=1`），将 `gen_vector_unit.u_vec_unit` 放置在其自己的 SLR1 块中（`pblock_vec_slr1`，通过 `boards/vcu118/constr/vcu118_vector.xdc`），在 MMCM、DDR 模块设计和启动 ROM 中选择匹配的 VCU118 向量时钟配置，然后执行 `AggressiveExplore` 的初步路由，之后再进行最多三次 `AggressiveExplore` 的物理优化路由。加载软件，并对该 FPGA 镜像进行回归分析，使用 `--vector`（在非默认宽度构建时也可以使用 `--vlen 128` 或 `512`）。VCU118 的闪存工具支持所有三种向量宽度以及标量配置。详见 [VCU118 指南](../boards/vcu118/README.md)。

对于 X3 版本，`--normal-fetch-lines 256` 保留默认的 8 KiB 指令缓存，用于普通内存。`--normal-fetch-lines 512` 选择 16 KiB 的缓存，同时不改变 DDR L1I 的容量。该容量会在合成的检查点中记录，重新构建时必须请求相同的容量值。仿真展示了相应的 `NORMAL_FETCH_LINES` 顶层参数。

<a id="vector-and-floating-point-switches"></a>

## 向量与浮点运算开关

`build.py` 将这些环境变量传递给两个板上的综合过程。每个变量都必须是 `0` 或 `1`，而未被设置的变量则使用其默认值：

| 变量 | 默认值 |
| --- | --- |
| `FROST_VEC_FP_ROLLING` | 使用 256 位向量的 `1`，否则为 `0` |
| `FROST_VECTOR_DOT4` | `1` |
| `FROST_DOT_FP_PAIR` | `1` 使用 256 位向量，而 `FROST_VECTOR_DOT4=1` 则使用 `0` |
| `FROST_ZFBFMIN` | `1` |
| `FROST_VECTOR_ZVFBFMIN` | `1` |
| `FROST_VECTOR_ZVFBFWMA` | `1` |
| `FROST_VECTOR_BF16_ROLLING` | `1` 使用 256 位向量，而 `FROST_VECTOR_ZVFBFMIN=1` 则使用 `0` |
| `FROST_VECTOR_ZVFH` | `1` |
| `FROST_VEC_EARLY_LOAD` | `1` |
| `FROST_VEC_STRIDE_SPAN` | `1` |
| `FROST_VEC_FAST_TURN` | `1` |
| `FROST_VEC_SUM_UNIT` | `1` |
| `FROST_VECTOR_ZVVM_STATE` | `0` |
| `FROST_VECTOR_ZVVM_TILE` | `1`，当向量位于 VLEN 128 或 256 时，否则为 `0` |
| `FROST_VECTOR_ZVVM_INT` | `1`，当向量位于 VLEN 128 或 256 时，否则为 `0` |
| `FROST_VECTOR_ZVVM_BF16` | `1`，当向量位于 VLEN 128 或 256 时，否则为 `0` |

要执行覆盖操作，需要在已检出的 CPU 或向量包中设置相应的指令。注释或字符串中的示例并不能使该开关生效。

```bash
FROST_VEC_FP_ROLLING=0 ./fpga/build/build.py x3 --stop-after synth
FROST_VEC_FP_ROLLING=0 ./fpga/build/build.py x3 --start-at opt
```

生成的树状图列出了每个启用的 BF16 扩展在 ISA 属性中的通道及通道数。在 VLEN 为 256 时，有两条通道被专门用于 BF16 读前处理，四条通道可以使用一般的 FP 读前处理。设置 `FROST_VECTOR_BF16_ROLLING=0` 会禁用两条通道的专用读前处理，而四条通道则不会受到影响。在构建和打包过程中使用相同的开关。

在 VLEN 128 和 256 时，向量构建功能默认会启用所有三个矩阵数据路径以及上方的 `vtype` 字段。每个被启用的数据路径都会请求这些字段。将 `FROST_VECTOR_ZVVM_STATE=1` 设置为请求那些在三种数据路径下都不可用的字段。将四个 `FROST_VECTOR_ZVVM_*` 开关都设置为 `0`，以进行基础向量配置。显式的 `1` 需要向量在 VLEN 128 或 256 时生效。有关设备树名称、封装覆盖以及 ISA 探测的详细信息，请参见 [Linux 发现](../linux/README.md#integrated-matrix-extension)。

Python 加载器和回归 CLI 仅在 X3 上提供 `vec_bf16_test` 功能。固件需要 `VLEN=256`。直接 Tcl 加载则使用提供的镜像和应用程序名称。调用者选择相应的宽度。程序期望每条 BF16 指令都能按照编译进其中的开关进行运行或陷入。如果没有 `EXTRA_CFLAGS`，则期望启用三个默认的 BF16 扩展（`Zfbfmin`、`Zvfbfmin`、`Zvfbfwma`）以及二进制 16（`Zvfh`），从而匹配一个默认的 X3 镜像：

```bash
./fpga/load_software/load_software.py x3 vec_bf16_test
```

对于在禁用 BF16 的情况下构建的镜像，请在 `EXTRA_CFLAGS` 中传递匹配的 `=0` 定义：

```bash
EXTRA_CFLAGS="-DFROST_ZFBFMIN=0 -DFROST_VECTOR_ZVFBFMIN=0 -DFROST_VECTOR_ZVFBFWMA=0" \
  ./fpga/load_software/load_software.py x3 vec_bf16_test
```

对于用 `FROST_VECTOR_ZVFH=0` 构建的镜像，添加 `-DFROST_VECTOR_ZVFH=0`。`FROST_VECTOR_BF16_ROLLING` 不会改变程序预期的结果。`--skip-build` 的情况下，更改 `EXTRA_CFLAGS` 既不会重新构建程序，也不会将其与这些设置进行比对。

[向量单元指南](../hw/rtl/cpu_and_mem/cpu/vector/README.md) 描述了他们选择的硬件。`build.py` 拒绝使用 checkout 中 RTL 包无法读取的非默认值，因为综合过程会忽略这些值。`FROST_DOT_FP_PAIR=1` 需要能够运行浮点指令的 RTL，并且该 RTL 还需要能够处理打包点。

`build_step.tcl` 使用环境值或默认值，如果 Vivado 文件集包含冲突的定义，则停止操作。在缺乏所需硬件的目标上，可以省略未设置的滚动或配对宏，这样 RTL 将选择有效的默认值。

该合成的数据记录中，X3 平台上的 `netlist_config.json` 值被记录为 `x3_netlist_config_v8`，而 VCU118 上的 `vcu118_netlist_config.json` 值则被记录为 `vcu118_netlist_config_v3`。在构建向量时，将 `vector_fp_lanes` 记录为 2 或 4，而在构建标量时，则记录为 0。只有未命中的 `FROST_VECTOR_DOT4` 情况会使用历史值 `1`。这两种架构模式都记录了已解决的 NIC GTY 接收均衡器（`gty_rx_eq`）的设定。默认模式下，该模式为 `LPM`，即使 `FROST_GTY_RX_EQ` 未设置或为空时也是如此。模式名称 `LPM` 和 `DFE` 是区分大小写的。`--gty-rx-eq` 必须与 `FROST_GTY_RX_EQ` 保持一致，只有当两者都被设置时才能生效。在打开或复制该综合文件或启动 Vivado 之前， resumes、fork (`--snapshot-physopt-from`)、sweep、报告晋升或 FPGA 镜像传输等操作必须与检查点的 FP 通道数量、交换机以及 `gty_rx_eq` 相匹配。那些没有记录 `gty_rx_eq` 的较早检查点被视为未知，需要重新进行综合操作。使用非默认开关 `--vector-fp-lanes 2` 或 `FROST_GTY_RX_EQ=DFE` 的 X3 版本不会在顶层的 README 文件中更新利用率表。

## 集群内存链接

`./fpga/build/build.py vcu118 --memory-link-stages N`（0 到 3，默认值为 0）在综合阶段设定了集群内存中各个寄存器的层次结构。`--split-cluster-slr1` 还将集群内存置于 SLR1 状态，并在布局完成后检查 SLR 的交叉点。至少需要两个或更多的层次结构。X3 则用于拒绝非零层次的计数以及分割操作。请查看 [VCU118 指南](../boards/vcu118/README.md#cluster-memory-in-slr1) 和 [链接协议](../hw/rtl/cpu_top/README.md#hart-and-cluster-memory-links)。这种分割仅在网表模型上进行了验证。Vivado 尚未对这种布局进行测试。

<a id="profiling-counters"></a>

## 性能分析计数器

`--perf-counters` 包含 `mperf*` 综合计数器。默认情况下，这些计数器在任何时钟下都不会被启用，因此计数器寄存器中的数值会被读取为 0。该设置是在综合阶段固定的。详见 [参考计数器](../hw/rtl/cpu_and_mem/cpu/cpu_ooo/perf/README.md) 部分。

这些计数器是机器模式的 CSRs，因此 Linux 无法读取它们。`debug/cache_counters.py` 通过 JTAG 读取缓存计数器的值，同时让其他程序继续运行，通过 OpenOCD 暂停 hart，以便获取每个快照并读取数据。 `window` 先执行快照操作，然后运行某个命令或等待一段时间，接着再次执行快照操作，并从缓存块的两个快照库中读取数据，最后输出差异以及 L2 的写入成本。它会使用 `time` 的 CSR 来计算窗口的周期数，因为 Linux 的 perf 支持可以暂停并预加载 `mcycle`。当支持时，Tcl 辅助程序会请求 `riscv autofence off`。如果 OpenOCD 在恢复之前执行 FENCE.I，它会清空已提交的存储数据，使 L1I 无效，并同步指令复制操作。脏的 L1D 数据仍然可用于连贯的归属节点探测。首先停止 Vivado 的 `hw_server` 操作，`FROST_JTAG_SERIAL` 会为 `debug/openocd_x3.cfg` 选择相应的电缆：

```bash
./fpga/debug/cache_counters.py window -- ssh root@192.0.2.2 'dd if=/root/big of=/dev/null bs=1M'
./fpga/debug/cache_counters.py window --seconds 30
./fpga/debug/cache_counters.py window --load-waits --seconds 30
```

`window --load-waits` 也可以包含 `-- COMMAND`。在每个边界处，一次捕获会将索引 79、80 和 120 固定在一起。读者在请求之后会采样 `time` CSR，并将它与这三个值一起保存，然后再继续处理 hart。 `FROST_LOAD_START` 和 `FROST_LOAD_END` 行包含这些值，而 `FROST_LOAD_WINDOW` 则包含它们的差异以及内核使用的循环次数。索引 79 和 80 根据重排序缓冲区头部的加载操作是否未完成，以及加载队列是否有任何内存响应待处理，来划分这些循环次数。索引 120 汇总了占用的归属节点填充槽数，因此多个填充操作可以在一个周期内产生贡献。所经过的循环时间包括调试器在捕获数据之间的暂停时间。如果某个 banks 缺失或索引未找到，则会产生 `FROST_LOAD_WINDOW unavailable` 和退出状态 1。如果数值出现孤立的下降，则可能表示发生了 64 位溢出。如果数值多次下降，则可能表明需要复位。无论哪种情况，都会使该窗口无效。

当 OpenOCD 的进程在暂停和继续之间因超时或 Ctrl-C 而停止时，可能会导致 hart 处于暂停状态，`cache_counters.py resume` 可以恢复该进程。

裸机程序直接读取计数器的值。使用 `COREMARK_PRO_CACHE_COUNTERS=1` 构建的 CoreMark-PRO 会以 `FROST_CACHE_COUNTERS` 行的形式打印出时间区间内的差异，这些数据由加载器从环境中传递过来，而 `cache_counters.py summarize` 则报告一次扫描的日志信息：

```bash
COREMARK_PRO_CACHE_COUNTERS=1 ./fpga/sweep_coremark_pro.py --board x3 -v0 | tee sweep.log
./fpga/debug/cache_counters.py summarize sweep.log
```

<a id="vs-code-debugging"></a>

## VS Code 调试

[FROST 扩展](../tools/vscode-frost/README.md) 负责编程、加载、调试、串行控制台操作，以及处理 Vivado 与 OpenOCD 之间的数据交换。在安装完成后运行 **FROST: Configure Target**。

要从命令行进行调试，需要加载一个 `--debug` 版本。当加载器退出后，CPU 仍然处于运行状态，不过对于仅包含发布计时器的 FPGA 镜像来说则不是如此。此时，调试模块可以继续处于复位状态一段时间，因此需要等待镜像复位操作完成，才能释放 CPU（以全速计算为 1.9 秒，以半速计算为 3.6 秒）。请停止负责连接线的 Vivado `hw_server` 程序，然后继续执行后续操作：

```bash
openocd -f fpga/debug/openocd_x3.cfg
riscv64-linux-gdb sw/apps/hello_world/sw.elf \
  -ex 'mem 0 0x40000 rw' -ex 'mem 0x80000000 0xc0000000 rw' \
  -ex 'set mem inaccessible-by-default on' \
  -ex 'target extended-remote :3333'
```

`mem` 命令将 GDB 限制在 BRAM 和 DDR 中运行，因此它不会读取会产生读操作的副作用的设备寄存器，例如 UART 接收寄存器。软件断点可以在 BRAM 和 DDR 中工作，而硬件断点和观察点则不可用。调试器的内存访问速度较慢，因此应使用 JTAG 加载器来加载整个镜像，而不是通过 GDB。请参阅 [调试器限制](../tools/vscode-frost/README.md#debugger-scope) 文档。

[`.vscode/launch.json`](../.vscode/launch.json) 还包含一个手动配置选项 **FROST: X3 loaded hello_world**，该选项可以连接到当前已加载的镜像上，并附带一个匹配的 OpenOCD 任务，该任务会将日志记录到 `.vscode/openocd.log` 中。为了将电缆归还给 Vivado，需要暂停操作，输入 `-exec detach`，停止会话，然后结束 OpenOCD 任务。在调试器崩溃后或需要恢复初始的 DDR 数据时，重新加载镜像。

<a id="hardware-regression"></a>

## 硬件回归测试

运行程序会为目标选择裸机测试项。它会执行已配置的调试端口测试、九种裸机 CoreMark 测试变体、所有九种 CoreMark-PRO 工作负载，以及从 NFS 根目录获取的 Debian 系统。CoreMark-PRO 阶段会为每个工作负载提供一个性能样本，用于回归测试。在 Debian 的提交过程中，会依次执行四种 CoreMark 变体的测试。如果支持的话，DDR ECC 检查会作为最后一步进行。请准备好 [Debian 导出](../docs/debian_nfsroot.md#hardware-regression)，并在被 Git 忽略的 `fpga/site.env` 中对其进行描述：

```text
FROST_LINUX_NFSROOT=192.0.2.1:/srv/nfs/debian
FROST_LINUX_IP=192.0.2.2::192.0.2.1:255.255.255.0:frost:eth0:off
```

```bash
./fpga/hw_regression.py --board x3                       # 默认阶段
./fpga/hw_regression.py --board x3 linux_boot            # 选定阶段
./fpga/hw_regression.py --board x3 copy_pair dram_timing  # 自愿参与的测量
```

默认的 `irq_take_hold_test` 阶段会检查在待处理的未缓存存储条件操作之前，是否可以有机器定时器中断进入，并且该操作的恢复和重试是否会使 BRAM 字恰好增加一次。同一镜像还会检查读取缓存的 BRAM 时 LR/SC 和 AMO 的结果。

使用独立的加载器以及交互式夹具程序来处理 [ECC 需求读取诊断](../sw/apps/x3_ue_each_ddr_read/README.md)。

当选择 `linux_boot` 时，运行程序需要本地访问导出文件，对其 `usr/local/bin` 进行写入操作，并且需要使用 Linux 交叉编译器（`FROST_LINUX_CROSS_COMPILE` 会覆盖默认配置）。运行程序会启动带有匹配初始化文件系统的固定 Debian 内核。`FROST_LINUX_KERNEL`、`FROST_LINUX_INITRD` 和 `FROST_LINUX_DTB`（或 `--linux-dtb`）会覆盖打包后的输入参数。环境变量会覆盖 `site.env`。在第一个阶段之前，运行程序会构建或重用测试用空间及固件，并检查 `dtc`、NFS 设置以及任何提供的 DTB 头信息和大小。如果预检查失败，程序将以状态 1 退出。当 `--keep-going` 满足条件时，其他阶段会运行，而 `linux_boot` 会报告 `ENV_FAIL` 的结果。当机器人到达 `linux_boot` 位置时，所提供的 DTB 向量设置会被检查。这种不匹配的情况会导致比赛就此终止。该运行程序还会为固定内核构建内存错误驱动程序（`linux/frost-memerr`）。不过，如果 `FROST_MEMERR_MODULE` 指定了某个预构建的模块，那么就不必再为固定内核构建该驱动程序了。它会将该模块作为 `/usr/local/bin/frost_memerr.ko` 加载到导出文件中，而无需考虑源文件名。登录后，它会加载驱动程序，并且不会出现内存错误。在 X3 版本中，需要有一个活跃的 ECC 读取器，且其轮询次数需要不断增加且未饱和。如果轮询次数达到饱和状态，则读取器的活跃性将无法确定。在 VCU118 上，由于控制器的 ECC 寄存器是通过 JTAG 访问的，因此预计不会进行任何 CPU 可感知的 ECC 轮询操作。该阶段会执行 debugfs scrub 自测试，并且需要其通过线和计数器。使用 `patrol_seconds=10` 时，需要在 150 秒的等待时间内完成巡逻并顺利通过，之后模块会按照每日默认时间重新加载。

`debug_port` 阶段在 `hello_world` 之后，通过 OpenOCD 读取 `dtmcs` 和 `dmstatus`（`debug/hw_debug_check.tcl`）。它开始一个原始的 DMI 读取操作，并在收集响应之前发出 `dmihardreset` 信号。它检查复位捕获情况，并使用下一个 DMI 访问来读取 `hartinfo`。它会停止正在运行的 hart，读取 `dpc`，然后重新启动它，继续读取 `dtmcs`，同时保留其 sticky 状态不变。接着，在 DMI 空闲时，重复复位操作和检查 `hartinfo`。那些在 `dmihardreset` 期间保留 DMI 地址或数据的早期设计，虽然能够顺利通过此检查，但仍然会让 hart 继续运行。在原始扫描过程中，背景轮询是关闭的，因此相关指令会被保留。脚本会在每个退出路径上重新启用轮询功能。[RTL 调试指南](../hw/rtl/README.md#debug) 表示 DMI 捕获、抽象命令以及恢复确认操作。

该脚本会在标准输出上打印固定序列的 `FROST_DEBUG key=value` 行，然后打印 `FROST_DEBUG_DONE` 行，OpenOCD 的日志信息则显示在标准错误输出上。只有当 OpenOCD 以 0 退出，且标准输出中没有任何 `Error:` 或 `FROST_DEBUG_ERR:` 行，标准输入完全符合该序列（标准输入中任何文本，无论是缺失、重复、重新排序还是格式错误的行都会导致未命中），且 `dtmcs` 和 `hartinfo` 的值一致，`dtmcs` 的版本为 1，地址位为 7 时，检查才通过，没有粘性错误，且保留位为零，`hartinfo` 是调试模块的常量，`dmstatus` 表示单个可用 hart 的停止状态以及运行状态，同时没有其他设置，`state_left` 与 `running` 相同。

每当启动 OpenOCD 检查流程时，该阶段总是会在主机电缆锁仍然被持有的情况下结束，包括当该阶段被 `SIGINT`（Ctrl-C）或 `SIGTERM` 中断时。在启动 OpenOCD 检查流程时，会运行一个单独的 OpenOCD 进程（`frost_debug_recover`，限制时间为 30 秒）。在该阶段，`SIGTERM` 被转换为中断异常，退出时之前的处理程序会被恢复，确认完成后，中断会被重新触发。如果第二个进程因中断而暂停，它会恢复运行并打印其状态。只有当第二个进程及时完成、退出 0、不在 stdout 或 stderr 上打印任何错误标记，并且打印出确切的 `FROST_DEBUG state_left=running` 后面跟着 `FROST_DEBUG_DONE` 时，确认才成功。第一个进程在任何路径上都不会决定 hart 的状态。任何其他确认结果，或在确认过程中发生的中断，都会将 hart 的状态报告为 `UNKNOWN`（正常返回时为 `FAIL`），并打印出手动恢复命令：

```bash
FROST_JTAG_SERIAL=<cable serial> ./fpga/debug/cache_counters.py resume
```

在运行该手动恢复命令之前，停止 Vivado 的 `hw_server` 操作。

`debug_port` 阶段的结果为 `PASS`（主要检查通过，且单独的过程确认了 hart 正在运行）、`SKIPPED`（`FROST_JTAG_SERIAL` 未设置，既不是通过也不是失败，不过仅跳过某些阶段会导致失败）、`ENV_FAIL`（`OPENOCD` 缺失或无法启动，或者无法打开主机锁定文件）， `TIMEOUT`（主要检查超过 60 秒，且确认过程确认 hart 正在运行），以及 `FAIL`（`hw_server` 将电缆持持了三分钟以上，主要检查失败，发生了意外异常，或者确认未能证明 hart 正在运行）。阶段内的任何非信号异常都会被标记为 `FAIL`，并附带一个被屏蔽的消息，而不会显示完整的回溯信息。该阶段不使用 UART，因此仅选择 `debug_port` 和 `ddr_ecc` 并不能确保 UART 处于空闲状态。`OPENOCD` 表示 OpenOCD 可执行文件，如果它在 `PATH` 上不是 `openocd` 的话。 OpenOCD 和 Vivado 的 `hw_server` 模块无法共享同一根电缆，因此该阶段需要等待最多三分钟，直到 `hw_server` 模块完成操作为止，在最后一个客户端之后，系统会自行执行该操作，如果未能执行该操作，则系统会失败。运行程序时打印出的所有内容，以及每次设置失败所引发的文本信息，都会将电缆相关的故障以 `<cable serial>` 这样的无感知方式隐藏起来，因为日志信息会被直接插入到发射中。

Linux 预检查还会将 initramfs 中的 `frost_net10g` 版本与 `linux/frost-net10g/frost_net10g.c` 中的 `MODULE_VERSION` 进行比较。回归测试主机需要在 `PATH` 上具备 `unmkinitramfs`（来自 `initramfs-tools-core`）和 `modinfo`（来自 `kmod`）。在飞行前，系统会将 initramfs 解压到一个私有的临时目录中，目录名为 `unmkinitramfs`。接着，系统会查找所有名为 `frost_net10g.ko`、`frost_net10g.ko.xz`、`frost_net10g.ko.zst` 或 `frost_net10g.ko.gz` 的普通文件。对于每一个这样的文件，系统会使用 `modinfo -F version` 来读取其版本信息。最后，系统会始终删除这个临时目录。 `unmkinitramfs` 仅解包早期部分和第一个压缩文件（`update-initramfs` 生成的布局文件），预检查成功提示说明了这一范围。`unmkinitramfs` 解包时至少存在一个副本，并且每个副本都报告了树的精确版本，此时预检查才会通过。一个未命中的工具，即该工具返回非零结果、超时或打印不出版本信息、没有换行符，或者打印出多个版本信息，模块名称下的条目不符合规范，没有该模块的 initramfs 文件，版本不匹配，或者模块检查过程中出现其他错误，这些都可能导致预检查失败。该消息指出了出现问题的检查项，并提供了在 `docs/debian_nfsroot.md` 步骤 3 中所需的版本和重建步骤。如果版本不匹配，则还会显示在 initramfs 中找到的版本。如果没有 `--keep-going`，运行过程会打印出 `ERROR: linux_boot: ...` 这条消息，并在任何阶段之前就退出程序，而如果使用 `--keep-going`，其他阶段会继续运行，`linux_boot` 在总结信息中会以 `ENV_FAIL` 的形式出现。

作为内核实际加载模块的权威检查，Linux 阶段在到达其 shell 提示符后，但在运行网络测试之前读取 `/sys/module/frost_net10g/version`，并且需要与树的 `MODULE_VERSION` 进行精确匹配。未命中、文件缺失或输出不可读的情况会导致立即失败，需要按照相同的步骤 3 重新构建指令来解决问题。

Linux 阶段接受 systemd `running`，或者当每个失败的单元都是具有 `Result=resources` 的 `session-N.scope` 时接受 `degraded`。它会记录被容忍的 scopes。任何其他失败的单元或结果都会导致该阶段的失败。在 NIC 回环之前，该阶段会丢弃 dentry 和 inode 缓存，并将静态测试数据复制到 `/dev/shm`。它通过内核的 `ip=` 参数传递接口信息，并检查每个回环运行所报告的接口信息。测试在链接处于活动状态时会打开其 sysfs 描述符，然后将其保持不动长达 65 秒，以使 NFS 的默认目录属性缓存失效。该 shell 在测试之前会打开其恢复文件，通过这些描述符恢复 MTU、标志和 IPv6 配置，然后写入、同步并删除一个根文件，以检查 NFS 的恢复情况。

阶段选择遵循 `--board` 步骤。`bootrom` 阶段是 VCU118 特有的。`memerr_readback` 阶段需要 X3 的 CPU 可识别的 ECC 读取器。`bootrom` 阶段需要 FSBL、OpenSBI、设备树以及存储在闪存中的 U-Boot。这需要按照以下顺序进行：ROM 的 FSBL 校验、经过验证的 FSBL 启动链和传输过程，然后是 U-Boot 启动标志以及 `frost=> ` 提示符。提示符必须保持在一秒钟的 UART 静默状态下位于捕获文件的末尾。进度信息属于最新的 ROM 启动过程。 HALT 消息、验证失败以及陷入诊断都会导致任务失败。其超时时间至少为 600 秒，包括编译、加载、数据准备以及闪存读取等过程。如果 `--timeout` 值更大，则超时时间会进一步延长。

在 X3 和向量 VCU118 版本中，当支持 tile 传输时，默认列表会包含 `vec_tile_lsu_test`，而当镜像采用整数或 BF16 矩阵运算时，默认列表会包含 `vec_matrix_test`。每个阶段都作为一个裸机程序运行，并自行检查其结果。若要在默认扩展的 X3 上仅运行这些阶段，请使用 `./fpga/hw_regression.py --board x3 vec_tile_lsu_test vec_matrix_test`。对于 VCU118，传递 `--board vcu118 --vector`。记录的宽度和矩阵选项决定了该镜像对应的测试内容。如果明确要求执行无法使用的阶段，则会在加载程序之前就失败。即使程序是从 BRAM 启动的， tile 测试仍然会使用缓存的 DDR、页表以及未缓存的 BRAM。

在 X3 上，`vec_crypto_exec_test` 使用缓存的 DDR 作为其向量操作数。若也想将程序放置在缓存的 DDR 中，请选择包含 `./fpga/hw_regression.py --board x3 --loader-extra=--ddr vec_crypto_exec_test` 的阶段。`vec_state_test` 同时被寄存用于 X3 和 VCU118。将 `--vector` 与 `--board vcu118` 组合使用，以获得 VCU118 的向量镜像。该运行程序会添加向量单元阶段，除了 `vec_bf16_test` 阶段，该阶段仅由 X3 执行，并且使用向量构建的时钟。默认列表包括 `vec_dot4_q4_bench` 阶段，该阶段在 VLEN 256 和 512 模式下运行。在 128 位构建中，需要指定要运行的阶段，例如 `./fpga/hw_regression.py --board vcu118 --vector --vlen 128 hello_world vec_state_test`。可以直接使用 `./fpga/sweep_coremark_pro.py --board vcu118 -v0 --loader-extra=--vector` 来运行 CoreMark-PRO 扫描程序。当运行程序在 VCU118 上开始扫描时，它会将明确的 `--vector` 或 `--no-vector` 作为单个参数传递，或者传递 `--loader-extra=--vector` 或 `--loader-extra=--no-vector`。

独立的运行程序使用离线 VCU118 记录以及 [加载软件](#loading-software) 中描述的默认镜像查找功能。如果记录无法获取，可以使用 `--vlen` 来指定向量的宽度。该处理器将记录的 VCU118 向量镜像中的显式宽度与向量宽度进行比较，将其转发给向量宽度处理阶段以及 VCU118 向量 `linux_boot`，并将 `--vec-advertise` 或 `--no-vec-advertise` 仅转发给 `vec_state_test`。它会拒绝 `--vlen 0` 以及向量单元处理阶段或 VCU118 向量 `linux_boot`。

交互式的 `debug_target` 和 [X3 ECC 捕获诊断](ddr_ecc/README.md) 以及外部链接的 `nic_echo` 和 `nic_bench` 应用程序被排除在默认序列之外。仅运行带有 JTAG 和 UART 驱动程序的 `x3_ecc_capture_order`。在 VCU118 上，分别加载 `bpred_probe`、`fplat_probe`、`mispen_probe`、`print_clock_speed` 和 `tomasulo_perf` 以进行诊断。这些应用程序报告了对该目标的观察结果，但并未设定接受限制。`perf_off_test` 检查了是否没有使用相关计数器进行性能分析，因此对于使用 `--perf-counters` 构建的比特流来说，该测试会失败。`--timeout` 涵盖了构建、加载以及无时间限制的输入准备过程，以及基准测试的执行。以标准时钟的一半速度运行的时钟流需要 `--timeout 4200 --linux-timeout 3600` 来运行每个应用程序、基准测试工作负载以及 Linux 检查。

对于每一个 UART 应用和 CoreMark-PRO 工作负载，加载器必须在超时时间内成功退出。只有在加载器打印出 `FROST_LOAD_COMPLETE` 行之后，才进行 UART 输出计数。如果在截止时间之前加载器没有退出，且没有打印出该行，则会立即返回 `LOAD_FAIL`。加载器故障和超时会显示捕获到的加载器输出。摘要中显示的是 `loader_exit` 代码。负的代码标识了导致加载器终止的信号。

在覆盖主板默认设置时，将 `FROST_CPU_CLK_HZ` 设置为构建体的 CPU 频率。无论 `FROST_CPU_CLK_HZ` 是否被设置为该值，CoreMark-PRO 都会使用标准 X3 频率作为其评分阈值。

<a id="coremark-results"></a>

### CoreMark® 测试结果

X3 以及包括标量型和向量型在内的 VCU118 配置都能运行所有十三种变体。[CoreMark 指南](../sw/apps/coremark/README.md#measuring) 列出了每对变体的运行环境和编译器选项。

```bash
./fpga/hw_regression.py --board x3 coremark
./fpga/hw_regression.py --board x3 --coremark-variant sv39-tuned
./fpga/hw_regression.py --board vcu118 --coremark-variant linux-o3
./fpga/hw_regression.py --board x3 --skip-coremark
```

`coremark` 选择包含一次 Debian 引导过程及其相关检查的全表。使用 `--coremark-variant bram-pgo` 仅进行片上检查，或使用 `--coremark-variant linux-o3-rvc` 在 Debian 环境下进行压缩指令的纯 GCC 优化。可以重复此选项以处理更多对。在 `--keep-going` 中，每对失败的组件都会以名称显示在摘要中，而其他组件仍然可以运行。控制台超时会导致 Linux 测量结果失效，因为运行程序无法确认 shell 是否已准备好。其他阶段仍可以继续运行。Debian 检查失败会导致所有 Linux 评分结果失效。 `--skip-coremark` 省略了那十三对内容，同时保留了 CoreMark-PRO 以及 Debian 的常规检查。

整个测试包含 26 个加载环节，每个环节至少持续十秒。请为程序的编译、加载以及 Debian 系统的启动预留额外的时间。这八个 Linux 系统的测量数据共用一个启动过程。

使用 Buildroot 的 GCC 16.2 来编译静态 Linux 程序。如果使用其他版本的 GCC，默认选项会标记那些无法构建或安装的程序为 `SKIPPED`，并继续尝试。如果使用参考版本或明确选择 `coremark` 或 `--coremark-variant`，则视为构建失败。这些测量的编译器、数据集和内存设置未设置。使用 `--skip-coremark` 来保留其他阶段的自定义设置。

两个官方数据集都必须通过参考 CRC 校验，并且每个数据集的运行时间至少持续十秒。应用程序会检查上游源清单。在裸机环境下，运行程序会检查报告的内存分配情况、构建设置以及配置的 CPU 时钟。在 Debian 系统中，它会将来宾可执行文件的摘要信息以及报告的编译器标志与构建结果进行比对。

该测试人员将裸机时钟的计数与配置的时钟进行比较，同时将 Linux 的经过的秒数与 POSIX 的毫秒数进行比较。它会将每个持续时间与从开始到报告时的主机时间进行比较。如果差异超过 20%，则测量失败。如果报告的时间与实际经过的时间不一致，请检查 `FROST_CPU_CLK_HZ`。

运行器会打印出适用于此次运行的 FROST 修订版文件，以及所测量的参考数据。该算法通过 CPU 的 MHz 值来划分每秒的迭代次数，并将每个数据集与 [X3 记录](../sw/apps/coremark/scores.json) 中的相应条目进行比对。默认的允许降额率为：对于裸机系统为 0.5%，而对于 Debian 和 CoreMark-PRO 系统则为 1%。`--score-tolerance PCT` 会覆盖上述所有设置。它接受一个从零到 100 的有限百分比的未命中情况。在预期变更之后，需要重新运行以替换参考值，因为未达到阈值时只会保留部分记录。

片上 RAM 以 CPU 时钟运行，因此对于同一个目标，片上的阈值在任何 CPU 时钟下都适用。DDR 的延迟以周期为单位，取决于 CPU 时钟和内存时钟的比例。因此，缓存的 DDR、Sv39 和 Debian 需要与参考设备使用相同的时钟，且偏差不得超过百万分之一。即使无法比较速率，运行器也会报告编译器或程序哈希值的变化。Linux 还包含了中断处理和时间调度所花费的时间。如果没有相应的记录，运行器会报告得分，并解释为何跳过该比较。使用 `--coremark-baseline PATH` 以及来自同一目标、相同向量配置和适用时钟的完整记录，以便在 VCU118 或其他 X3 时钟上进行这些检查。不匹配的显式引用则属于错误。

成功完成运行后，会生成 `sw/apps/coremark/coremark-results-BOARD.json` 文件，其中 `BOARD` 为加载目标。该文件会打印两个 Markdown 表格，每个表格按性能得分降序列出所有十三个构建结果。第一个表格显示 CoreMark/MHz 值，第二个表格还显示了验证吞吐量。`--coremark-json PATH` 文件则用于指定输出位置。

一个子集或失败的运行会生成摘要文件，该文件会包含兄弟文件 `*.partial.json`。如果在各个阶段发生中断，则只有在收集到数据后才会生成摘要文件。早期的设置失败可能会导致两个文件都保持不变。只有成功的完整运行才能替换完整的记录。要更新 X3 参考文档和两份 README 文件，请参阅 [发布命令](../sw/apps/coremark/README.md#measuring)。

### DDR ECC 状态

`ddr_ecc/ddr_ecc_status.py [x3|vcu118]` 负责读取 DDR 控制器的 ECC 寄存器。它会从所选板的 DDR 模块设计中获取 DDR JTAG 窗口信息。在发出事务之前，ECC 辅助程序和 JTAG 编程器会检查硬件管理器的设备名称。X3 的名称实际上是 `xcu26_ux35`。VCU118 设备的名称则以 `xcvu9p` 开头。 ECC 报告需要在预期地址处提供完整的 32 位数值。回归阶段会检查 ECC 的启用状态、状态信息以及应用流量后的可纠正错误数量。使用 `--clear` 来进行报告，清除状态信息和错误数量，然后再进行读取。在 NFS 和镜像覆盖功能未启用的情况下，`linux_boot_soak.py` 反复在 X3 和标量 VCU118 上启动 Buildroot 测试镜像。

<a id="ddr-walk"></a>

### DDR 行走

明确选择 `ddr_walk`。它会覆盖测试线路，并在任何其他选定的应用程序之前运行。在 X3 模式下，从刚刚编程好的镜像开始运行 Hello World 程序。如果 CPU 被复位或 BRAM 被重新加载，旧的 DDR 数据仍然会保留在原地。在 VCU118 模式下，让闪存启动过程先完成。在向量 VCU118 上使用相应的 `--vector` 设置。

```bash
./fpga/hw_regression.py --board x3 ddr_walk ddr_ecc
./fpga/hw_regression.py --board vcu118 ddr_walk ddr_ecc
```

代码、堆栈和数据都存储在 BRAM 中，加载器不会为这个应用程序写入任何 DDR 内存。除非单元名称或协议标识同时指定了两个主设备，否则加载过程会停止。在 X3 版本中，程序在第一次进行 DDR 存储之前，会读取所有 16,777,216 条初始化行中的每一字节数据。然后，它会遍历每一条线路上的所有 512 个位置，这些线路分布在两个银行组、四个银行、列与行的转换区域以及区域末端。CPU 必须看到连续的 ECC 轮询操作，且不存在内存错误。

这两块板分别写入四行不同的字节标签，使用 `cbo.flush` 进行冲刷，并在使用任何结果之前发射四个独立的加载操作。当启用性能分析时，L2 缓存的未命中必须相互重叠。VCU118 使用 `FROST_DDR_CAPACITY_LOG2_BYTES=31` 以及 CPU 地址 `0x80000000`、`0xbfffffc0`、`0xc0000000` 和 `0xffffffc0`。其启动方式可以写入 DDR 数据，因此可以跳过零扫描和行走位操作。UART 摘要中包含了容量、零线和模式计数、256 个标签、周期数以及从 `<<PASS>>` 开始经过的微秒数。如果出现不匹配或陷入异常的情况，则会打印出 `<<FAIL>>`。

执行器总是在行走之后立即执行 `ddr_ecc --check-walk` 操作（该选项属于 `ddr_ecc_status.py`）。在同一 JTAG 会话中，它会读取每个半部分的首尾 64 字节数据，这些数据分别位于控制器偏移量 `0`、`0x1fffffc0`、`0x20000000`、`0x3fffffc0` 处，在 X3 上，或者位于 `0`、`0x3fffffc0`、`0x40000000`、`0x7fffffc0` 处，在 VCU118 上。在所有字节匹配之前，必须达到常规的干净 ECC 判定。如果在额外应用程序之后仍被选中，则会进行单独的结束 ECC 检查。

## 构建

`build/build.py` 将 `hello_world` 在 X3 上或 `bootrom` 在 VCU118 上编译为初始 BRAM 内容，其中 `MEM_CONFIG=bram` 甚至处于 DDR 壳层中，然后运行 Vivado：`synth`、`opt`、`place`、`post_place_physopt`、`route`、`post_route_physopt`、`second_route` 和 `post_second_route_physopt`，最后是比特流。每一步都会保存一个检查点，因此 `--start-at` 和 `--stop-after` 可以在任何步骤处恢复或停止，`--start-at bitstream` 则从现有的 `final.dcp` 中读取一个比特流。恢复操作会保留综合后的设计，因此需要对 RTL 进行更改时重新进行综合。推进一个阶段会移除旧的检查点，并从该阶段开始的 `work/` 中报告状态。当某个阶段提前写入 `final.dcp` 时，同样适用。在重新进行综合后，从 `opt` 处继续。整体复制构建目录。重新验证保存的配置文件、检查点哈希值、Tcl 脚本以及约束条件，然后将其恢复到综合阶段。如果输入发生变化或阶段记录缺失，则通过综合重新构建。VCU118 继承其记录的向量模式、宽度、时钟、未命中策略、链接阶段以及簇布局规划。冲突的选项会停止构建过程。两个开发板都不继承 [向量与浮点运算开关](#vector-and-floating-point-switches) 值：将其设置为综合时的原始值。 `build.py --help` 描述了每一个步骤、选项以及默认设置。

```bash
./fpga/build/build.py x3 --stop-after place    # 通过布局构建
./fpga/build/build.py x3 --start-at post_place_physopt  # 从 post_place.dcp 恢复
```

该路由器更倾向于采用一种能够传递设置、保持和脉冲宽度的设计。每个检查都要求有非负的最坏情况裕度和总裕度，并且失败端点的数量为零。在路由之后，如果某个路径或第一个物理优化方案通过，则剩余的阶段可以跳过。如果路由器在写入检查点后，路由或总线偏斜仍然出现故障，请查看 `work_route_*` 或 `work_second_route_*` 中的诊断信息。该构建不会将该检查点提升为 `work/`。

在编写镜像之前，Vivado 会重新打开最终检查点，要求所需的部件和顶层模块都已完成，所有三个时序检查都通过，路由也已完成，并且两个板上的总线偏斜也符合要求。X3 还要求时钟符合预期，内部时序覆盖率满足要求，并且所有预期的偏斜约束也得到满足。 X3 CPU 数据路径不存在虚假路径或多周期异常。

VCU118 的约束条件对两个调试 BSCAN 引脚都定义了 `cpu_dtm_tck`。在 VCU118 中，如果 CPU 时钟、内部覆盖率以及偏斜覆盖率检查出现故障，将会产生警告。内部覆盖率警告会列出缺失的结果，以及所有计数不为零的检查结果。

在取指之前， resumes 会检查所需的输入时钟点及其祖先信息。在 X3 版本中，它会根据保存的网表配置，检查时钟、DDR 映射、取指能力、向量设置以及向量和浮点开关等参数。在放置步骤之后，X3 会验证放置证据和检查点链。恢复默认的 X3 放置需要在优化时间报告中有一个非负的最坏设置裕度。

在预飞行后，开始构建过程，包括部分运行，会将之前的镜像及其相关文件移动到 `work/previous-*` 目录下。如果运行失败，之前的镜像会被存档保存。这些目录可以包含完整的检查点，并会一直保留，直到您将其删除。编程员的默认路径仅在新的报告生成后、所有必要的调试探测程序、板载元数据以及包含产品哈希值的 `.complete.json` 文件准备就绪时才会被填充。在选择目标之前，程序员会检查镜像哈希值，并将记录的 GTY 均衡模式与 VCU118 镜像配置文件进行比对。如果完成记录中列出了网表配置，且该文件与镜像文件并存，那么程序员还会验证其哈希值和均衡模式。一份复制的镜像可以独立于其原始构建目录来携带其完成记录。

### 接近临界路径报告

从保存的时钟检查点中收集设置路径和时钟交互信息，然后根据启动和捕获时钟对信息进行汇总：

```bash
vivado -mode batch -source fpga/build/near_critical.tcl -tclargs work/design.dcp near_critical
python3 fpga/build/near_critical.py near_critical_paths.csv \
  --clock-interaction near_critical_clock_interaction.rpt
```

该导出功能会为每个端点选择一条在 1.0 纳秒以下的最差设置路径。该摘要统计了已导出的行数，并显示了每对排序后的时钟对应的签名最小值，以及严格低于 0、0.4、0.7 和 1.0 纳秒的情况。那些空白的时钟字段会以 `<unknown>` 的形式出现。交互列显示了 Vivado 的时钟交互表中的约束、最差裕度以及端点数量。`Asynchronous Groups` 中的一对可以包含交互端点，同时也可以包含零个导出路径。请使用来自同一检查点及设置的路径和交互文件。

该汇总工具还接受一个包含 `start_clock`、`end_clock` 和 `slack_ns` 列的 CSV 文件。对于用于收集一对数据的三列 `report_timing -path_type summary -no_header` 文件，需要传入 `--summary-pair LAUNCH CAPTURE`，其中包含用于收集数据的两个时钟信息。

### X3 布局

全速率的 X3 构建方式会将多个来自同一后验检查点的候选者纳入考虑范围，并保留其中一个：

- 一个被引导的候选者。测量了预留站中的引用放置（`ExtraNetDelay_high`，0.325 纳秒的设置不确定性，时钟根 `X1Y9`，以及整数预留站和内存站中的源 2 操作数单元上的 `MEDIUM` 单元膨胀），将关键寄存器移动，并在最多八轮中交换 LUT 输入，只有当设置和保持的松弛情况没有恶化时才进行更改，最后的 `Quick` 放置会固定这些选择。需要满足优化后的 WNS >= 0。
- 在六个设置不确定性条件下，有四条放置指令的网格，此外还有一些固定变体（`--directives` 和 `--num-uncertainties` 会改变网格，并排除被引导的候选方案）。

本地指导会持续扩展端点查询的数量，直到获得完整的计数结果。注册和配对试验会拒绝增加该数量的行为。

当在放置后，每条路径的松弛时间立即变为零，且不确定性增加不超过-0.201 纳秒时，该候选方案即视为合格（Vivado 不会检测到松弛时间低于-0.2015 纳秒的路径），同时其拥塞水平低于 5。最多有三个探测可以通过 `RuntimeOptimized` 快速路由，而一个探测必须完全路由完毕，且不得出现错误。没有路由拥塞警告的探测优先被处理，其次是已路由的 WNS 和 TNS。如果没有探测符合标准，则构建过程将停止。 `work/post_place_selection.json` 记录了每个候选人的结果，后续步骤只有在 `post_place.dcp` 旁边的选择证据完整且未发生变化时才会开始。

开发板的约束规定使得网卡内核和 MAC 部分没有受到保护。即使是比较温和的布局调整，也可能会影响 CPU 的布局以及系统的整体性能。因此，在评估任何新的布局方案时，都需要将新的布局与当前未受保护的布局进行对比。

### 物理优化与路由

每个物理优化步骤通常会在指令扫描结束时仅进行一次重新计时操作，并在设置条件改善后继续重复该过程。在 VCU118 的 `--vector` 路径上，默认情况下可以执行最多三次 `AggressiveExplore` 操作，而无需重新计时。如果一次扫描修复了最后一次的路由、保持、脉冲宽度或总线偏斜问题，那么下一次扫描将从最佳合法检查点开始，即使设置情况变得更糟。这种情况仅适用于设置失败的情况下，重复扫描功能被启用，并且扫描限制允许进行另一次扫描。

在全速率 X3 模式下，两个路由步骤都会尝试四种路由器指令（`Explore`、`AggressiveExplore`、`NoTimingRelaxation`、`AlternateCLBRouting`），并保留最佳结果，而 `--route-directives` 则选择任何支持的路由器指令列表，分时制 X3 默认使用 `RuntimeOptimized`，而 VCU118 则每个路由步骤运行一个指令（`--route-directive` 和 `--second-route-directive`）。 `--jobs N`（默认值为 12）限制并发工作线程的数量，包括非上下文相关的 IP 综合操作。它并不设定单个工作线程内的线程数。在优化或路由之前，下游步骤会释放任何临时锁和单站点 p 块，并移除输入检查点中存在的增量重用历史记录。

当最后的 X3 物理优化扫描出现停顿时，构建过程还会对出现问题的 CPU 端点进行优化，同时预留 30 皮秒的临时调整余地。如果最多有 24 个 CPU 端点出现故障，系统还会尝试对单个端点进行时钟优化，加快关键路径上的 LUT 输入引脚速度，并将共享网络重新路由，使关键节点优先得到处理。它仅保留那些能改善整体设计时序的更改，并确保路由、保持、脉冲宽度以及总线偏斜时序的合法性。比特流生成功能会节省 `final_bus_skew.rpt` 资源，并拒绝出现总线偏斜违规的情况。`FROST_PHYSOPT_SWEEP_ORDER` 则取代了指令列表的功能。该构建会从自定义列表中移除所有重新计时条目，并添加一个仅用于重新计时的步骤。这一点也适用于 VCU118 向量构建。在 X3 版本中，自定义列表会省略最后的终点步骤。

| 变量 | 默认值 | 效果 |
|----------|---------|--------|
| `FROST_PLACE_CONGESTION_VETO_LEVEL` | `5` | 拒绝那些拥塞估计达到此水平的满速率候选者，如果所有候选者都失败，则不会有其他替代方案。 |
| `FROST_PLACE_QUICK_ROUTE_COUNT` | `3` | 快速筛选出多达这个数量的合格候选人。`0` 会禁用探测功能（默认情况下为分时钟模式：`0`），并且在恢复时必须重新启用该功能。 |
| `FROST_PLACE_CELL_BLOAT` | 未设置 | 对于每个网格候选，使用 `LOW`、`MEDIUM` 或 `HIGH` 单元格填充，或者留空表示无填充。设置此选项或下一个选项可以仅选择网格，并跳过自动生成的 `LOW` 变体。 |
| `FROST_PLACE_CELL_BLOAT_CELLS` | `*u_tomasulo/u_int_rs` | 用于填充的单元格名称模式 |
| `FROST_PHYSOPT_SETUP_UNCERTAINTY` | 放置后 0.5 纳秒，布线后 0 纳秒 | 仅适用于 X3。在每次 phys_opt 步骤中，会增加从 CPU 时钟到自身之间的路径的设定不确定性。 |
| `FROST_GTY_RX_EQ` | `LPM` | NIC 收发器接收均衡器（`LPM` 或 `DFE`，区分大小写，未设置或为空时选择 `LPM`）。该参数会保存在网表元数据中的相关信息，并在重新启动、分叉、扫描、报告升级以及 FPGA 镜像转移时生效（也可以通过 `--gty-rx-eq` 进行选择）。 |

升级后的报告和检查点始终使用零增加的不确定性。只有全速率参考 X3 构建会在默认目录中更新根 README 文件中的利用率表。该构建会将刚刚完成的阶段传递给摘要脚本。当直接运行时，`./fpga/build/extract_timing_and_util_summary.py` 会使用 `completed_reports.json` 中记录的最后一个已完成阶段。这包括路由后的优化处理，以及即使结果仍停留在该阶段时的第二次路由处理。在这两种情况下，配置、检查点以及报告哈希值必须与记录中的内容一致。如果没有任何报告或记录，独立脚本将成功退出。如果找到报告或记录，但无法验证参考版本，则脚本将以错误方式退出。

在原始构建继续进行的期间，对完成的 phys_opt 扫描进行路由处理时，将其拆分成一个新的构建目录：

```bash
./fpga/build/build.py x3 --start-at route --stop-after route \
  --snapshot-physopt-from fpga/build/x3/work \
  --build-dir fpga/build/x3/work_early_route --jobs 2
```

目标目录尚不存在。该分支将其报告和比特流保存在自己的目录中，而 README 目录则保持不变。继续进行，执行 `--build-dir` 步骤和 `--start-at` 步骤，不要执行 `--snapshot-physopt-from` 步骤。如果路由时间到了，该分支会写入 `final.dcp` 以及比特流，即使有 `--stop-after route` 的情况也是如此。

## ILA 捕获

`--debug-ila` 在取指、地址转换、提交和陷入信号上添加了一个 Vivado ILA，并在比特流旁边写入了一个探测文件。将其与 `--cpu-clock-div 2` 结合使用，可以加快构建速度。使用此选项时，镜像生成需要最终检查点中的取指调试内核。

```bash
./fpga/build/build.py x3 --cpu-clock-div 2 --debug-ila
./fpga/program_bitstream/program_bitstream.py x3
./fpga/debug/capture_fetch_ila.py x3 hook --offset 5e4   # 触发: 在此页面偏移处发生取指错误
FROST_ILA_ARM_HOOK=fpga/build/x3/work/ila_arm_hook.tcl \
  FROST_ILA_COLLECT_HOOK=fpga/build/x3/work/ila_collect_hook.tcl \
  FROST_CPU_CLK_HZ="${actual_hz:?Set actual_hz from the selected configuration}" ./fpga/hw_regression.py --board x3 linux_boot
./fpga/debug/fetch_ila_report.py fpga/build/x3/work/fetch_ila.csv --before 200 --only if_ fp_
```

在运行 `hw_regression.py` 之前，将 `actual_hz` 设置为所选配置中的时钟频率（以赫兹为单位），或者直接输入整数速率。

`hook` 在加载器自身的硬件管理器会话中设置取指状态，开启单独的会话会复位内核并导致取指失效。`capture` 是独立形式。默认的取指状态会在发生取指错误之前保留 3072 个样本中的 4096 个样本。

## 故障排除

| 症状 | 需要检查的内容 |
|---------|---------------|
| 未找到目标 | 电源、电缆、`hw_server` 和 `--list-targets` |
| 错误或含义模糊的目标 | 选择带有 `--target` 或 `--target-exact` 的选项 |
| 时序故障 | `build/<board>/work/final_timing.rpt`; 尝试其他指令。更改时钟意味着改变板的时钟生成方式（`x3_cpu_clock_gty.sv`，或者 `--cpu-clock-div` 3 和 4 所使用的 MMCM），以及构建和加载器的时钟设置。 |
| `Synth 8-11241` 或 `Synth 8-6901` 错误 | 某个名称在声明之前未被声明，或者在使用之前就已被使用。应在首次使用之前对其进行声明。Vivado 可以将使用与后续的声明绑定，或者创建一个隐式的网络，在生成块内部，单独的网络可以独立于声明而存在。 |
| `Synth 8-605` 错误 | 该构建将这一 Vivado 警告视为一个错误。在使用信号的任何生成的原始类型实例之前，必须先声明该信号，否则，该原始类型可能会处于未驱动的隐式网络状态。 |
| `Synth 8-324` 错误 | 数组或向量索引超出了范围。构建过程会拒绝此操作，因为综合可以将读取的值替换为“不关心的值”，而仿真则会默默地截断索引。检查索引宽度，对于由 `int p` 循环变量索引的包含两个元素的向量，使用 `p ^ 1` 作为另一个元素，因为 `~p` 是负数 |
| `Synth 8-327` 或意外的子系统锁定 | 检查组合逻辑是否将输出分配到了每条路径上。构建过程还会检查综合后的 FROST 子系统中是否存在 `LDCE*` 和 `LDPE*` 单元。 |
| `Synth 8-6859` 或 `Synth 8-3352` 错误 | 检查同一网络是否存在多个驱动因素，包括切片之间的重叠分配。 |
| 步骤“异常结束” | Vivado 步骤的退出结果不是零，日志中既没有 `ERROR:` 行，也没有 `Exiting Vivado` 行，因此该进程可能是由外部因素导致的终止（例如其他会话或内存不足导致的终止），也可能是程序崩溃。消息中列出了最后的日志行，请检查 `dmesg` 的值并释放内存，然后从该步骤重新运行程序。 |
| 应用程序无法运行 | CPU 时钟设置（`FROST_CPU_CLK_HZ`），程序加载到较小的 BRAM 中，并且已经加载了任何 DDR 镜像 |

该构建过程在顶层综合过程中将这些诊断信息视为错误，适用于所有电路板。这包括通过顶层综合生成的模块设计逻辑。在脚本设置这些规则之前，脱离上下文的 IP 综合就已经完成了。 [严格详述检查](../tests/README.md#strict-systemverilog-elaboration) 还检查了 X3 和 opt-in VCU118 向量配置，X3 板的顶部部分（不包括向量单元），以及仿真向量长度 128、256 和 512 的情况。

要添加一块电路板，请按照 [检查清单](../boards/README.md#adding-support-for-new-boards) 进行操作。要添加应用程序，请参见 [sw/CONTRIBUTING.md](../sw/CONTRIBUTING.md#adding-a-new-application)。

## 许可证

Copyright 2026 Two Sigma Open Source, LLC

Licensed under the Apache License, Version 2.0 (the "License"); you may not use this file except in compliance with the License. You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software distributed under the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the License for the specific language governing permissions and limitations under the License.
