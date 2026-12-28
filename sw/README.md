# FROST 软件

本目录包含 FROST RV64 内核的裸机软件。`lib/` 提供精简的独立 C 运行时，`common/` 包含共用的构建规则、链接脚本和启动代码，`apps/` 存放应用程序，包括 Hello World、CoreMark®、CoreMark-PRO 和定向测试。许多测试都是复现特定硬件缺陷的最小用例。操作系统镜像见 [Linux 指南](../linux/README.md)，添加应用程序或库的方法见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 构建

仿真流程和 FPGA 加载器会按需构建应用程序。若需手动构建，请通过 `scripts/frost.py` 调用[固定版本的工具链](../docs/tooling.md#shared-risc-v-toolchain)。

```bash
./scripts/frost.py run python3 sw/apps/compile_app.py hello_world                   # 一个应用程序，低 BRAM
./scripts/frost.py run python3 sw/apps/compile_app.py hello_world --mem-config ddr  # 一款应用程序，缓存的 DDR 内存
./scripts/frost.py run python3 sw/apps/build_all_apps.py                            # 普通的应用程序
./scripts/frost.py run python3 sw/apps/build_all_apps.py --list                     # 它构建和跳过的内容
```

`compile_app.py` 总是先进行清理操作，然后构建仿真变体（例如，CoreMark 会运行一次迭代）。 `build_all_apps.py` 负责清理和构建每个应用程序的目录，并生成 Makefile 文件。不过，那些需要参数化的合规性和测试套件则由 [测试运行程序](../tests/README.md) 负责处理，而 `linux_boot` 则负责首次构建时下载工具链和内核的工作（`--include-linux-boot` 会在此基础上进行补充）。每个应用程序中都会运行 `clean_all_apps.py`，而 `make clean` 则负责执行相应的操作。

在您的 PATH 中安装了工具链后，`make -C sw/apps/<app>` 可以原生运行。增量构建会跟踪编译器命令、标志、内存层、链接器脚本、CoreMark-PRO 工作负载，以及 `CFLAGS` 检测到的依赖项中的非系统头文件。在系统头文件发生变化后，或者仅在通过 `APP_TUNE_FLAGS` 引入头文件后，重新构建之前先进行清理。

### 构建选项

| 变量 | 默认值 | 用途 |
|----------|---------|---------|
| `RISCV_PREFIX` | `riscv64-linux-` | 工具链前缀 |
| `MEM_CONFIG` | `bram` | 程序放置：`bram` 或 `ddr` |
| `OPT_LEVEL` | `-O3` | 优化级别 |
| `UNROLL_LOOPS` | `-funroll-loops` | 将“Set empty”设置为空以禁用循环展开 |
| `MABI` | `lp64d` | ABI |
| `FPGA_CPU_CLK_FREQ` | `sw/common/common.mk` 默认值 | CPU 时钟以赫兹为单位，FPGA 加载程序通过主板或 `FROST_CPU_CLK_HZ` 来设置它，其中 [分时钟构建](../fpga/README.md#divided-clock-builds) 表示特定的设置。 |
| `FROST_DEBUG` | `0` | `1` 的构建依赖于 `-Og -g3` 来进行源代码调试 |
| `FROST_DEBUG_FRAME_POINTER` | `1` | 在调试版本的 C 语言中保留帧指针 |
| `APP_TUNE_FLAGS` | 空白 | 编译器标志位于默认标志之后，因此它们会覆盖默认标志的值。 |
| `EXTRA_CFLAGS` / `EXTRA_LDFLAGS` | 空白 | 额外的编译和链接标志 |
| `EXTRA_ASM_SRC` | 空白 | 与 C 语言启动代码链接的汇编源文件 |
| `LINKER_SCRIPT` | 由 `MEM_CONFIG` 设置 | 替代常见的链接脚本 |
| `GENERATE_IMEM_INIT` | `0` | `1` 还负责为 Vivado 编写分割指令-BRAM 初始化文件。 |

`-march` 是 `rv64` 后面跟着 `FROST_MARCH_EXTENSIONS`，默认情况下是 `imafdc_zicsr_zicntr_zihpm_zifencei_zicbop_zicboz_zfa_zfh_zimop_zcb_zba_zbb_zbc_zbs_zicond_zbkb_zbkc_zihintpause_zawrs`。应用程序可以在包含 `common.mk` 之前设置它，或者设置为 `APP_TUNE_FLAGS`。`FROST_DEBUG=1` 标志位于调整标志之后，因此调试版本仍然可以进行调试。那些自行构建标志的后端系统会采用 `common/arch.mk` 中的名称：`FROST_XLEN_PREFIX`（`rv64`）、`FROST_INT_ABI`（`lp64`）、`FROST_FP_ABI`（`lp64d`）以及 `FROST_LD_EMULATION`（`elf64lriscv`）。

### 向量配置

该向量加密中断应用程序在扫描中断边界时，将 AES、CLMUL 和 SHA 的结果与独立的预期值进行比较。

[FPGA 指南](../fpga/README.md#vector-unit) 列出了向量配置。有关设备树中的扩展和向量长度的信息，请参见 [声明的 ISA](../linux/README.md#advertised-isa)。在使用向量寄存器或 CSRs 之前，裸机向量代码需要启用 `mstatus.VS`。

FPGA 加载器为选定的 [矩阵交换机](../fpga/README.md#vector-and-floating-point-switches) 构建矩阵测试。`vec_tile_lsu_test` 需要 tile 传输。`vec_matrix_test` 需要整数或 BF16 矩阵乘积。

`vec_smoke` 和 `vec_state_test` 程序使用 `VEC_ADVERTISE` 来表示预期的 `misa.V` 位，仿真运行程序从 `VECTOR` 和 `VECTOR_ADVERTISE` 中提供该位。直接构建默认情况下，`vec_smoke` 和 `vec_state_test` 的值为广告中给出的值，而 `VEC_VLEN` 的值为非零值，使用 `EXTRA_CFLAGS=-DVEC_ADVERTISE=0` 来表示一个未公开的单位。

Cocotb 为 `VEC_VLEN` 到 `vec_smoke`、`vec_vsetvl_test` 和 `vec_device_shield_test` 提供独立的宽度期望值。FPGA 加载器将选定的宽度提供给 [`VEC_VLEN_APPS`](../fpga/load_software/load_software.py) 中的程序，包括 `vec_vsetvl_test`、`vec_matrix_test` 和 `vec_tile_lsu_test`。在没有宏的情况下，直接构建 `vec_smoke` 时会使用精确的 Makefile `VLEN`（默认值为 128），而 Spike 参考可移植性构建（`-DVT_SPIKE`）则会检查 `vlenb >= VLEN/8` 并根据运行时情况进行调整 `vlenb`。使用 `make VLEN=256` 或 `make VLEN=512` 可以实现更广泛的 FROST 单元。在无需宏的直接构建中，`vec_vsetvl_test` 和 `vec_device_shield_test` 使用运行时变量 `vlenb`。

在 [向量剖面检查](../tests/README.md#vector-profile-checks) 构建版本 `vec_crypto_irq_test` 中，将 `ARCH_VLEN` 设置为 128 或 256。该固件还接受 `ARCH_VLEN=512` 的值，并记录每个结果寄存器的全部 64 个字节数据。cocotb 测试平台会检查 BRAM 的长度、加密签名以及 UART 的结果。

<a id="packed-4-bit-kernels"></a>

### 打包的 4 位内核

`vec_dot4_q4_bench` 在 VLEN 256 和 512 时，将一个打包的 4 位矩阵与 8 位激活值进行相乘。这些内核使用 [`q4_kernels.h`](apps/vec_dot4_q4_bench/q4_kernels.h) 中描述的布局。基准测试会逐一检查每个 FP32 结果以及 FP 标志，并与标量参考值进行比较。在 VLEN 256 时，`dot4_32` 在 32 列的点完成其 FP 计算工作。 `dot4_split` 负责处理接下来 32 列之间的浮点运算。使用 `FROST_DOT_FP_PAIR=1` 构建的内核可以执行一个浮点指令，该指令位于一个点上。

在 VLEN 为 512 的情况下，基准测试每 32 行权重块调用一次 `mv4_512`。它会在激活词被缩放之前将其打包。

在 VLEN 为 256 的情况下，默认情况下，启动时会同时选择两个内核，并且会优先使用速度更快的那个内核。在构建时，可以使用 `FROST_Q4_KERNEL` 来指定使用哪个内核。

| `FROST_Q4_KERNEL` | 内核计时 |
|-------------------|--------------|
| `auto`（默认） | 在 VLEN 256 时运行更快的内核，或在 VLEN 512 时运行更快的面板内核 |
| `dot4_32` 或 `dot4_split` | 名为 VLEN 256 的内核 |
| `mv4_512` | VLEN 512 面板内核 |
| `both` | 所有选定宽度的内核，包括在 VLEN 256 处进行的选择检查 |

每个设置首先会将选定宽度的内核与一个标量参考值进行比较。两种内存配置都将矩阵存储在缓存的 DDR 中。要比较使用 FP 端口共享的 256 位内核，请运行以下命令。

```bash
FROST_DOT_FP_PAIR=1 FROST_Q4_KERNEL=both ./scripts/frost.py cocotb vec_dot4_q4_bench_v256
```

本地模拟器在默认 DDR 配置下，经过预热后，测量了两次调用的经过周期。在 VLEN 为 256 的情况下，两个内核的运行时间相同。而在 VLEN 为 512 的情况下，共享面板内核的运行时间更长。

| VLEN | 内核 | 128 行 × 288 列 | 64 行 × 768 列 |
| ---: | --- | ---: | ---: |
| 256 | `dot4_32` | 14,536 | 18,844 |
| 256 | `dot4_split` | 13,031 | 16,650 |
| 512 | `mv4_512` | 12,413 | 15,729 |

<a id="useful-macs-per-cycle"></a>

### 每周期有用的 MAC 地址数

`vec_dot_macs` 将 32 行权重数据（每行包含 288 或 768 列）与 1 或 4 行 Q8_0 输入数据相乘。每组 32 个样本都有自己的 FP16 缩放比例。以下命令通过 Verilator 在 cocotb 中运行相同的 BRAM 程序。这些命令从仓库的根目录执行。

```bash
./scripts/frost.py cocotb vec_dot_macs_v256
./scripts/frost.py cocotb vec_dot_macs_v512
DDR_MODEL_LATENCY=160 ./scripts/frost.py cocotb vec_dot_macs_v512
```

一个有用的 MAC 是所需权重乘以一个激活值。将 `32 × K × inputs` 除以呼叫过程中发生的所有周期，包括加载、Q4 解包、减少、转换、缩放以及最终的存储消耗。分子排除了所有额外的工作。打包、加温、校验以及 UART 输出均不在该区间内。生成器在打包符号化样本之前，会计算预期的 FP32 字长。它使用八分之一的缩放比例，因此求和结果非常精确。Q8_0 数据包含相邻的−128 × −128 对。每次传输拍都会检查每一个结果字，每侧有 16 个保护字，同时还会计算乘积。在 VLEN 为 512 的情况下，一个传输拍可以处理 32 个乘积，如果有 4 条乘法通道的话，或者 8 条通道的话，则可以处理 64 个乘积。

在温暖激活条件下，**768 列，冷权重** 通道每周期的模拟有效 MAC 值。这些测量使用了原生的 Verilator 运行环境（`frost-native`）、BRAM 代码、缓存的 DDR 数据、默认的 80 周期 DDR 延迟（无抖动、无重排序、无压力），以及四个整数乘法通道和两个浮点运算通道。

| 内核 | 输入 | 256 时的 Q4_0 | Q4_0 位于 512 位处 | 256 时的 Q8_0 | Q8_0 位于 512 位处 |
|---|---:|---:|---:|---:|---:|
| GGML 行点 | 1 | 0.231 | 0.231 | 0.275 | 0.275 |
| ggml 16×1 | 1 | 1.051 | 1.052† | 0.550 | 0.568† |
| 打包点 MV | 1 | 4.851 | 5.248 | 3.019 | 2.917 |
| 封装点毫米 | 4 | 7.316 | 8.354 | 7.877 | 8.564 |

† 行点模式和重新打包的 16×1 功能使用来自 llama.cpp 修订版 `08c00f2becc85024ef5cb4d705e402bf9a65b0a0` 中的 ggml 的 RVV 路径。其调度器在 VLEN 为 256 时选择 16×1 模式，在 VLEN 为 512 时则回退到行点模式。被标记的调用在 VLEN 为 512 时强制使用 16×1 模式，从而利用了 32 个元素中的 16 个。

这些加载好的内核使用四字节的权重面板、`vdot4a` 以及 32 位累加器。每个内核在完成当前块的加载之前，会为下一个块加载权重。它们的布局和时间安排各不相同。

- 在 256 时，使用 Q4_0 进行 MV 操作，并调用 [分裂内核](#packed-4-bit-kernels)。它交替使用整数累加器，以与上一个块的浮点运算重叠。此外，还额外使用串行控制来读取原始的 Q8_0 块，每个输入字需要两次半字加载。在 512 时，内核交替使用两个 512 字节的权重库，并使用一个 32 输出累加器。这两种宽度都通过定时调用中的标量求和来纠正低八位字节的偏差。
- 512 位的 Q4_0 MV 内核和 Q8_0 MV 内核都使用对齐的输入字，随后是 FP16 的缩放。Q8_0 在 256 的位置交替两个 256 字节的权重库，在缩放之前回填这两个库。在 512 的位置，它旋转三个 512 字节的库，在其中一个库进行回填的同时使用另外两个库。
- 这两种 MM 内核都会对对齐的输入字进行交错处理，并将结果扩展到四个输入上。它们在处理过程中会加载缩放因子，并在转换之前开始下一个权重加载过程。在 256 的情况下，一次八寄存器转换和一次融合乘加运算可以处理四组 16 个输出。在 512 处，四个双寄存器组各自覆盖 32 个输出。两种宽度可以一起清除所有八个累加寄存器。

每行 `MAC` 列出计算内核、格式、列数、输入数、权重位置、有效 MAC 数、乘法和点积拍数、DDR 预取和按需读取次数、浮点拍数、端口冲突、总周期数、VMU 饥饿周期数，以及 **1000 倍** 每周期有效 MAC 数（舍入到整数）。 [向量计数器事件](../docs/vector-pmu.md) 可以重叠。第一次调用会读取未修改的 DDR 权重。第二次调用则使用由向量读取加热后的独立副本，并将其存储到 L2 中。第三次调用同样通过标量读取加热该副本，并将其存储到 L1D 中。即使标量副本存储在 L1D 中，向量加载仍然会使用连贯的缓存行客户端。

<a id="short-row-groups"></a>

### 短行组

`vec_dot_rows` 使用一个 Q8_0 输入端口，并拥有 1、2、4 或 8 行输出端口。列计数分别为 288 和 768。32 行控制结构使用上述的 MV 内核。从仓库的根目录运行原生模拟器。将 512 替换成 256，即可使用更宽的寄存器运行相同的软件。

```bash
./scripts/frost.py run make -C hw/sim/native run APP=vec_dot_rows \
    ASSERTIONS=1 RUNTIME_DDR=1 FROST_VERILATOR_EXTRA_ARGS="-GVECTOR=1 -GVLEN=256" \
    MAX_CYCLES=3500000
```

每个 `ROW` 记录都包含了传输拍数、功能、权重位、列数、输出行数、权重预热时间，以及从传输拍数到 VMU 饥饿状态的八个计数器，顺序如上所述。将列数乘以行数，再除以经过的循环次数。输入数据在计时之前会被打包。该调用包括解析各个通道的 FP16 缩放乘积、FP32 累加以及完成存储操作。检查过程使用四个物理乘法通道，并比较每个输出位及其周围的保护字。最终的状态为 `<<PASS>>` 或 `<<FAIL>>`。

这些不断扩大的向量按字节进行权重交错，并将每个有符号乘积累加到 32 位的子总数中。打包的向量按四字节的词进行交错。两个交替的缓冲区存储连续的块。两个独立的点链在缩放之前共享一个向量加法操作，每次处理 32 列数据。 FP32 累加器在多个块中保持在一个寄存器中。在 VLEN 为 256 时，八个输出会填充一个寄存器，因此一个完整的寄存器组加载可以提供整个块的所有权重字。较短的前缀则使用单独的加载操作。

在 warm 输入、冷权重、四个乘法通道、四个浮点通道以及默认的 80 周期 DDR 延迟条件下，768 通道的通道每周期模拟出的有用 MAC 值。短前缀可能会浪费通道和加载带宽。在 VLEN 为 512 时，八行数据已无法完全填充一个寄存器。较窄的 Q8_0 范围加载效果得益于将八个字组合在一起加载。

| 行与核心 | 256 时的 Q4_0 | Q4_0 位于 512 位处 | 256 时的 Q8_0 | Q8_0 位于 512 位处 |
|---|---:|---:|---:|---:|
| 8 扩展 | 0.345 | 0.345 | 0.280 | 0.280 |
| 8 个打包的 | 1.703 | 1.886 | 1.541 | 1.426 |
| 32 位打包 | 5.480 | 5.257 | 2.982 | 3.051 |

<a id="attention-and-vector-reductions"></a>

### 注意力与向量缩减

`vec_decode` 检查一个包含 48 个特征的注意力头，采用 FP16 或 FP32 格式进行键值存储。四个点积运算通过逐对相加的方式实现。FP16 存储方式支持 FP32 格式的输入和查询，以及舍入到 FP16 的概率值。求和运算则使用 FP32 格式进行。在 VLEN 为 512 的情况下，每个键的第一个子寄存器是活跃的。将这四个寄存器连接在一起，可以避免部分填充的组出现滑动现象。这些检查涵盖了部分组、非单位行填充、延迟的 softmax 最大值、完全掩蔽的行、层和 RMS 归一化、具有两个非零乘积的旋转对以及首次最大值贪婪选择。简短的测试用例分别保护了每个输出的两端和就地缓冲区。这些检查会与标量结果进行比较，并输出 `<<PASS>>` 或 `<<FAIL>>`。

使用舍入的方式处理，对于相等的情况也采用舍入。Softmax 在应用缩放之前会减去最大值，并忽略指数项低于 exp(−87)的情况。它会将最大值和指数和保留在通道中，直到最后一步。每次处理结束后，都会对通道中的数值进行缩减，使其比第一次处理时的通道数量有所减少。这些内核假设输入值在范围内，除了被屏蔽的分数。浮点加法的顺序可能会影响结果。有关参数约定，请参见 [`decode.h`](apps/vec_decode/decode.h)。每一行 `HEAD` 分别报告了关键产品的模式、重复标志以及模拟周期，还包括 softmax、值累积及其总和。模式 0 使用 FP16 存储，进行 FP32 类型的查询和概率计算。模式 1 也会将这两个输入数据舍入到 FP16。模式 2 则全程使用 FP32。驱动程序会以 288 为步长，处理 128 个实时位置，进行热查询操作，每种模式都分别使用独立的键和值数组，并且共享一个得分行数据，输出结果存储在缓存的 DDR 中。每次首次处理之后，都会对相同的数组进行重复处理。各个阶段的耗时包括向量消耗、 屏障指令 操作以及时钟读取时间。每次处理后的结果都会与双精度参考值进行比对。

在 VLEN 为 256 时运行，或替换为 512。

```bash
./scripts/frost.py run make -C hw/sim/native run APP=vec_decode \
    ASSERTIONS=1 RUNTIME_DDR=1 FROST_VERILATOR_EXTRA_ARGS="-GVECTOR=1 -GVLEN=256" \
    MAX_CYCLES=3500000
```

<a id="memory-configuration"></a>

### 内存配置

缓存的 DDR 原子自测试会检查符号扩展的字加载预留，并验证每次成功的存储条件操作所带来的内存变化。

| `MEM_CONFIG` | 链接脚本 | 布局 |
|--------------|---------------|-----------|
| `bram` | `common/link.ld` | 代码和数据存储在低容量的 BRAM 中，只有选择使用的 `.ddr_*` 部分以及存储在 DDR 中的堆内存会被使用。 |
| `ddr` | `common/link_ddr.ld` | 整个程序在 DDR 中运行，通过低内存容量的启动 stub 进入，因此代码和静态数据会经过缓存处理。 |

常见的链接脚本默认将栈放置在低端的 BRAM 中。使用 `MEM_CONFIG=ddr` 时，如果 `FROST_MARCH_EXTENSIONS` 的单个字母扩展中包含 `v`，或者包含 `zve` 子集，则 `common.mk` 会在缓存的 DDR 程序和堆之间预留 `FROST_DDR_STACK_BYTES`（默认为 1 MiB）的空间。 Scalar CoreMark 需要与 `COREMARK_DDR_STACK=1` 相同的预留空间。常见的 DDR 链接脚本会将栈放在那个空间里。Makefile 使用 `FROST_MARCH_EXTENSIONS` 来做出这个决定，即使 `APP_TUNE_FLAGS` 覆盖了 `-march` 的情况也是如此。自定义的 `vec_perf_bench` 链接脚本会在预留区域中放置一些代码，并且至少需要 64 KiB 的堆栈空间。

向量加载和存储支持在缓存的 DDR 中的未对齐访问。低 BRAM、设备窗口以及 Svpbmt NC/IO 映射需要自然对齐。作为 NC 或 IO 映射的 DDR 使用板的连贯 DDR 别名。VCU118 将该别名置于 4 GiB 以上。使用 `MEM_CONFIG=bram`，可以使用 `.ddr_*` 部分或堆来存储需要未对齐访问的向量数据。在仿真中选择带有 `FROST_COCOTB_MEM_CONFIG=ddr` 的层，或在 FPGA 加载器上选择 `--ddr` 层。一些中断和陷入测试会在它们的 Makefile 中强制使用 `MEM_CONFIG=ddr`，而拥有自己链接脚本的应用程序，比如 `opensbi_smoke`，则保持固定的布局。

<a id="build-outputs"></a>

### 构建输出结果

应用程序构建文件会被写入应用程序目录。对于最初的 BRAM 程序，`fpga/build/build.py` 会将所有镜像文件、配置标记以及依赖文件都放在构建文件的 `work/hello_world/` 目录中，包括程序处于 `bootrom` 状态时的情况。这样一来，预构建的加载器镜像及其设置就都集中存储在应用程序目录中了。

| 文件 | 内容 |
|------|----------|
| `sw.elf` | 可执行文件，在 `FROST_DEBUG=1` 情况下包含 DWARF 格式 |
| `sw.mem` | `$readmemh` 的 Low-BRAM 镜像，以 32 位字节为单位 |
| `sw64.mem` | 同一镜像以 64 位字长表示，适用于 64 位数据 BRAM |
| `sw.txt` / `sw.bin` | 用于 JTAG 加载器的低内存占用镜像/原始二进制文件 |
| `sw_ddr.mem` / `sw_ddr.txt` / `sw_ddr.bin` | 用于仿真的 DDR 镜像 / JTAG 加载器 / 相对于 `0x80000000` 的原始数据 |
| `sw.S` | 拆卸 |
| `sw_imem_*.mem` | 适用于 Vivado 的分割指令-BRAM 初始化文件，其中 `GENERATE_IMEM_INIT=1` |

当程序在 DDR 中没有任何数据时，`sw_ddr.mem` 会保存一个零字，因此 `$readmemh` 总能找到一个文件，而 `sw_ddr.txt` 则保持为空。JTAG 镜像是密集的 32 位十六进制字，且没有地址记录。

<a id="memory-map"></a>

## 内存映射

仿真和硬件平台使用相同的地址映射。默认的 [链接脚本](common/link.ld) 分配方式如下：

| 地区 | 地址 | 大小 | 使用 |
|--------|---------|------|-----|
| ROM | `0x00000000` | 95 KiB | 代码与只读数据 |
| DEBUG | `0x00017C00` | 1 KiB | 预留用于调试模块的执行区域 |
| RAM | `0x00018000` | 160 KiB | 数据、BSS 区域以及堆栈 |
| DDR | `0x80000000` | 默认情况下为 1 GiB，在仿真模式下为 64 MiB | 缓存代码和数据，然后使用堆内存 |

常见的链接器采用 `FROST_DDR_USABLE_LOG2_BYTES`（30 至 37）。需将其控制在硬件的可用范围内，并确保在安装容量之内。`compile_app.py` 还限制了常见镜像及其堆的大小，这些大小以 2 的 `DDR_MODEL_BYTES` 次方为基准。而稀疏的宽 DDR 测试模型则使用选定的物理地址窗口。独立合规和折磨运行程序至少需要 64 MiB 的内存空间，除非它们的链接器区域也被减少了。对于手动仿真的构建，需要执行与模型匹配的 `FROST_SIM_DDR_BYTES` 阶段。DDR 代码、堆、页表遍历以及缓存数据则需要 `ENABLE_CACHED_TIER=1` 阶段的处理。 128 KiB 的独立版本或 ASIC 版本无法运行标准的 256 KiB 低内存版本程序。请保持低内存限制、PMA 以及堆栈/签名限制的一致性。

`bootrom`、`fsbl`、`ddr_test` 和 `ecc_scrub_test` 需要采用 BRAM 布局。它们的 Makefile 忽略了继承的 DDR 层，并拒绝显式的 `MEM_CONFIG=ddr`。后两者在 DDR 启动时会依赖其测试数据。DDR 中的向量堆栈必须具有能被 16 整除的正数大小，并且要在区域结束之前完成布局。 FreeRTOS 和物理 RISC 测试基准至少需要保留 8 KiB 的 BRAM 堆栈空间。

ROM、DEBUG 和 RAM 构成了 256 KiB 的低 BRAM。FROST 的缓存负责存储指令读取和普通数据加载操作，同时支持窄范围的写通存储。包含 DEBUG 的 4 KiB 页面会绕过数据读取缓存。这种可选策略不会产生脏的 BRAM 缓存行， 屏障指令 仍然会等待存储响应。独立的 CPU 默认使用严格的无缓存普通内存。参见 [CPU 接口](../hw/rtl/cpu_top/README.md#optional-normal-read-caching-and-write-through-stores)。指令取指仅能访问前 128 KiB 的内存，该内存包含 ROM 和 DEBUG 数据，超过此范围的取指会引发指令访问错误。链接器为栈预留了 112 KiB 的 RAM 空间，如果数据和 BSS 变量超出了这个空间，链接过程将会失败。DRAM 内存中存储着 `.ddr_text`、`.ddr_rodata`、`.ddr_data` 和 `.ddr_bss`，之后是堆内存，堆内存一直延伸到区域的末尾。加载最低的 DDR 部分必须从 `0x80000000` 开始，因为 JTAG 映像在该区域是密集的。将大对象通过 `.ddr_*` 部分属性移动到 DDR，例如 `__attribute__((section(".ddr_rodata")))`，或者使用每个对象的链接规则。

低 BRAM 策略会分别存储指令和数据副本，因此普通的存储操作不会改变正在取指的代码。自修改代码必须存在于 DDR 中，并在写入后运行 `fence.i`，`fence.i` 会释放已提交的存储内容，并使 L1I 和取指缓冲区失效。通过归属节点的探测来回填脏的 L1D 字节。在调试模式下存储的内容，例如调试器的软件断点，会被复制到 BRAM 指令副本中。FENCE.I 在完成之前会等待这些指令副本的回填操作。

### 外围地址

| 外围设备 | 地址 | 说明 |
|------------|---------|-------------|
| UART_TX | `0x40000000` | UART 发送寄存器（仅写入） |
| UART_RX_DATA | `0x40000004` | 当 `UART_RX_STATUS[0]` 表示数据可用时，读取一个字节 |
| FIFO0 | `0x40000008` | 32 位 FIFO。存储一个字（或双字存储的低字）会加载一个字。加载操作会弹出一个字，当存储空间为空时则返回零。 |
| FIFO1 | `0x4000000C` | 32 位 FIFO。存储一个字时，存储单元会推送一个字。加载一个字时，如果存储单元为空，则会返回零。 |
| MTIME_LO | `0x40000010` | 机器计时器，低 32 位 |
| MTIME_HI | `0x40000014` | 机器计时器，高位为 32 位 |
| MTIMECMP_LO | `0x40000018` | 定时器比较，低 32 位 |
| MTIMECMP_HI | `0x4000001C` | 定时器比较，高位 32 位 |
| MSIP | `0x40000020` | 机器软件中断待处理 |
| UART_RX_STATUS | `0x40000024` | 位 0：可接收数据 |
| UART_TX_STATUS | `0x40000028` | 位 0：传输准备就绪，传输 FIFO 中至少还能容纳 64 字节的数据 |
| NS16550 | `0x40001000` | [16550 兼容 UART 寄存器](../hw/rtl/README.md#memory-map)、`0x40001000` 到 `0x4000101C`。DLL 和 DLM 保留用于读取的写入数据。串行引擎使用固定的 115200 波特率。 |
| CLINT | `0x40010000` | SiFive：与 CLINT 兼容的 MSIP 别名，包括 `mtimecmp` 和 `mtime`，适用于 Linux 系统。 |
| 直接内存访问测试引擎 | `0x40020000` | 连贯的 DMA 复制与填充引擎（[传输行为](../hw/rtl/README.md#dma-test-engine)） |
| 内存错误单元 | `0x40021000` | DDR ECC 计数和最后报告的地址，AXI 读写错误计数，以及最后一次 AXI 错误的方向、响应和 ID |
| RJ-45 NIC (VCU118) | `0x40022000` | 4 KiB 的页面，用于 1G 以太网控制、描述符环和计数器，APLIC 源代码 2 |
| 闪存启动（VCU118） | `0x40023000` | SPI 闪存、启动状态以及通过 `0x40023014` 访问的启动 SRAM 寄存器 |
| SYSRESET | `0x4002F000` | 在该地址进行存储操作，同时设置低字节脉冲，并将低 16 位 `0x7777` 设置为请求 CPU 复位，包括双字存储，上位数据位被忽略，读取结果为零 |
| NIC | `0x40030000` | 10G 以太网控制、描述符环和计数器 |
| IMSIC | `0x48000000` | 2 MiB 的设备窗口，在+0/+0x100000 的情况下，每页包含 4 KiB 的 hart 步长，共有 63 个身份 |
| APLIC | `0x44000000` | AIA 直接传输和 MSI 交付：4 MiB 窗口，M 域为+0，S 域为+0x8000，每个 hart 0 对应一个 IDC |

推送一个 32 位字需要设置目标字的四个字节 strobes。字节和半字存储不会进行推送操作。FIFO0 处的双字存储只会将低字推送到 FIFO0 中。每个 FIFO 可以存储 512 个字，并且不会向软件报告任何满状态标志。向 FIFO 中推送数据时会覆盖最旧的数据，并使计数递增至超过容量限制。进一步的推送可能会使计数归零。软件在每个 FIFO 中最多只能排队 512 个数据项。

[`mmio.h`](lib/include/mmio.h) 定义了以原生寄存器命名的 `volatile` 访问器，以及 `UART_TX` 到 `UART_TX_STATUS`。使用自然对齐的访问方式。在 `cpu_top` 和整个 SoC 中，无论 `mtvec` 的值如何，都会始终进行对齐检查。使用 `MISALIGNED_HW=1` 配置（即 X3、VCU118 以及默认的仿真设置）时，对缓存的 DDR 数据进行简单的未对齐加载和存储可以在硬件层面完成，而对低 BRAM、设备和原子操作的未对齐访问则会导致地址陷入异常。有关访问宽度、排序以及设备读取的副作用，请参阅 [RTL 总线协议](../hw/rtl/README.md#data-tier-bus-contract) 配置。

## 启动序列

`common/crt0.S` 设置 `sp` 和 `gp`，将 `.data` 和 `.sdata` 合并复制，将 `.sbss`、`.bss` 和 `.ddr_bss` 置为 0，并调用 `main()`，如果返回则执行旋转操作。BRAM 链接器在 ROM 加载映像中保留了 `.sdata` 之前的 RAM 对齐间隙。 A DDR 构建是原地复制的，需要重新加载以恢复修改过的初始化器。`.ddr_data` 是原地加载的，不会进行复制。对于 `MEM_CONFIG=ddr`，位于地址 0 的启动 stub 会跳转到 `0x80000000` 处的 `_start`。独立的汇编应用程序会提供自己的 `_start`。这些合规套件、FreeRTOS 和 OpenSBI 在相同的内存映射上使用各自的链接脚本。

FreeRTOS 演示使用仅整数类型的 ABI，因为其上下文切换会保留整数寄存器。将 `FROST_MTIME_HZ` 设置为有效定时器频率，当该频率与 `FPGA_CPU_CLK_FREQ` 不同时，则执行相应的操作。截止日期会累积定时器计数的小数部分。调度器启动时仅启用 MTIE 功能。

<a id="libraries"></a>

## 库

[lib/include/](lib/include/) 中的每个头部都描述了其对应的 API。运行时是独立的。将相应的 `lib/src/*.c` 文件添加到 `SRC_C` 中，以用于 `uart`、`string`、`ctype`、`stdlib`、`memory`、`sprintf` 和 `fix`。对于 `perf_capture.h`，将 `perf_capture.c`、`tomasulo_profile_cache.c` 和 `uart.c` 链接起来，就像在 [copy_pair](apps/copy_pair/Makefile) 中那样。关于 `tomasulo_profile.h` 的源文件要求，请参考相关分析库文档。其余的头文件都是独立的。`stdlib.c` 调用 `ctype.c`，`memory.c` 和 `sprintf.c` 调用 `string.c`，而 `strdup` 需要 `memory.c`。

| 标题栏 | 用途 |
|--------|---------|
| [uart.h](lib/include/uart.h) | 控制台输入/输出和 `uart_printf`，硬件 UART 的波特率为 115200，数据位率为 8N1 |
| [string.h](lib/include/string.h), [ctype.h](lib/include/ctype.h) | 字符串与内存功能、字符分类 |
| [stdlib.h](lib/include/stdlib.h), [limits.h](lib/include/limits.h) | 数值转换与 LP64 整数限制 |
| [memory.h](lib/include/memory.h) | 竞技场分配器以及 DDR 中的合并式 `malloc`/`free` 堆 |
| [sprintf.h](lib/include/sprintf.h) | 不使用标准输入/输出接口的 `sprintf`/`snprintf`，与 `EXTRA_LDFLAGS := -lgcc` 连接 |
| [aplic.h](lib/include/aplic.h) | AIA 应用域、源地址和 MSI 地址配置寄存器 |
| [cache_evict.h](lib/include/cache_evict.h) | 缓存几何常数、哈希后的 L2 冲突地址以及用于测试程序的缓存行逐出辅助函数 |
| [flash_boot.h](lib/include/flash_boot.h) | VCU118 启动阶段的共享闪存镜像头部的布局与偏移量 |
| [imsic.h](lib/include/imsic.h) | IMSIC 间接寄存器、声明以及机器级和监管文件的相关 MSI 存储 |
| [timer.h](lib/include/timer.h), [csr.h](lib/include/csr.h) | 周期时序、计数器以及 CSR 访问 |
| [trap.h](lib/include/trap.h) | 陷入处理程序、中断使能、`mtime`/`mtimecmp`，以及软件中断 |
| [sync.h](lib/include/sync.h) | `fence` 和 `fence.i` |
| [mmio.h](lib/include/mmio.h) | 外围寄存器名称 |
| [fifo.h](lib/include/fifo.h) | 两个 MMIO FIFO |
| [nic.h](lib/include/nic.h), [dma_engine.h](lib/include/dma_engine.h), [memory_error.h](lib/include/memory_error.h) | 网络接口控制器、直接内存访问测试引擎以及内存错误单元寄存器 |
| [fix.h](lib/include/fix.h) | 修正时间戳和价格解析 |
| [tomasulo_profile.h](lib/include/tomasulo_profile.h) | [性能计数器 API](../hw/rtl/cpu_and_mem/cpu/cpu_ooo/perf/README.md); 遍历 `uart.c`，报告与缓存计数器函数需要 `tomasulo_profile_cache.c` |

图书馆限制：

- `uart_printf` 负责处理 `%c`、`%s`，有符号和无符号十进制数，以及十六进制数（通过 `l` 和 `ll` 表示）。其右对齐宽度可达 255，并且可以对整数进行零填充。`%f` 需要 `-DUART_PRINTF_ENABLE_FLOAT=1` 作为辅助参数，其精度上限为 9。对于 2^64 或更高精度的数值，会以 `ovf` 或 `-ovf` 的形式进行表示。
- `snprintf` 支持整数、浮点数、字符串、字符和指针的转换，标准标志，`*` 支持宽度和精度设置，而 `hh`/`h`/`l`/`ll`/`z`/`t` 则支持修饰符。浮点输出会正确地舍入到最接近的整数（即偶数）。`frm` 中的动态舍入模式并不会改变这一点。如果完整输出长度超过 `INT_MAX` 所能容纳的范围，`snprintf` 会返回-1，同时仍然会终止一个非空缓冲区。
- `strtol` 可以接受 0 或 2 到 36 的基数，并在溢出时饱和。如果基数无效或字符串中没有任何数字，则返回 0，并将 `endptr` 设置为输入值。
- 失败的 `arena_alloc` 会返回 `start == NULL` 且容量为零。对于零大小、溢出或过大请求，`malloc` 会返回 `NULL`，且不会消耗堆内存。
- `aplic_enable_machine_source()` 要求在机器 APLIC 和 hart 处进行直接传输。它在 MSI 模式下不会重新配置源，而是返回零。在启用中断或等待传输之前，请检查其结果。使用 `aplic_select_machine_direct()` 进行有意的域切换，然后配置直接目标。
- CSR 和中断辅助程序在编译时安排普通内存访问。使用 `rdcycle64_after(value)` 可以在指定的时间间隔内包含仅包含寄存器的结果。设备排序仍然需要适当的硬件边界。
- `rdcycle()`、`rdtime()` 和 `rdinstret()` 分别返回低 32 位数据，而 `*64()` 则用于读取整个计数器的值，对于长时间间隔的数据，建议使用 64 位形式，以避免 32 位数据溢出导致测量数据失真。RV64 系列没有类似 `cycleh` 的 CSRs，读取其中一个会导致陷入错误。 `time` 读取 `mtime`，软件可以重写这部分内容，而仿真可以加快处理速度，因此使用 `cycle` 来测量时间间隔。

## 测试与调试

ISA 自测试会检查全宽度算术运算、打包操作以及符号扩展操作，并且需要每个指令组满足预期的指令数量要求。内存自测试则负责检查不相交的活块、释放地址的重复利用情况，以及溢出情况的排除。

如果测试应用程序失败，它会打印出 `<<FAIL>>` 字样作为提示。仅需要在每次检查之后，将 `<<PASS>>` 打印一次，即打印在最后一个 UART 行的末尾。[应用程序测试平台](../verif/README.md#application-bench) 功能用于检测在有限时间内发生的延迟失败情况。达到终点所需的默认预算为 500,000 次循环次数。应用程序可以拥有自己的预算安排。`COCOTB_MAX_CYCLES` 会更改默认设置。 Hello World 使用了其问候语。`memerr_test` 和 `ecc_scrub_test` 都必须达到致命的写回停止状态。执行延迟探测使用由专用测试平台检查的完成进程号。

`uart_echo` 仿真会检查注入的输入信号产生的回声，并使用 `UART_ECHO_RX_TEST` 进行仿真，以分别处理有效帧和中断情况。在仿真过程中，固件会在提示出现之前启用 RX 中断。仿真程序会在 SoC 定时器上等待 32 个 UART 位时间，然后再读取 16550 寄存器的数据。该运行程序从仿真的 `CLK_FREQ_HZ` 和 `SIM_TIMER_SPEEDUP` 参数中获取等待时间。测试平台会在每次测试中检查一次 RX 中断，同时使用 LSR.FE 和 LSR.BI 来检查是否有零字节出现。在读取 RBR 之前，请先读取 LSR，以便获取当前字节的 [中断状态](../hw/rtl/README.md#memory-map) 值。

`vec_arith_test` 将向量结果与独立的标量镜像以及代数恒等式进行比较。`vec_mem_reserved_forms_test` 则检查整个寄存器传输所需的精确传输范围、邻近的向量寄存器以及内存保护字节，以及部分字节掩码的长度。

在 BRAM 层级中，验证框架会多次运行大多数程序，期间会进行复位操作，但不会重新加载程序状态。因此，程序必须重新初始化自己的状态。`crt0.S` 会恢复 `.data` 的状态并清除 BSS 段，但 `.ddr_data` 并未被重新初始化，因此仍可能保留第一次运行时的写入数据。 DDR-tier 程序会运行一次，[tests/README.md](../tests/README.md#test_run_cocotbpy) 列出的注册表条目也会运行一次，其中包括长时间的 CoreMark-PRO 仿真。

`hello_world_period` 仿真检查了问候语 0 和 1、报告的周期差以及 UART 写入之间的间隔。FreeRTOS 演示检查了队列发送是否成功、有序的数据以及竞争状态下的独占 UART 所有权。

在 BRAM 回归分析中，`coremark_pro_core` 在大约 2,700,000 次模拟循环中达到成功标记，`coremark_pro_nnet` 则在大约 2,400,000 次模拟循环中达到成功标记。

[仿真设置](../tests/README.md#environment-and-output) 列表包含了 CoreMark-PRO 的循环预算以及进度追踪功能。

```bash
./scripts/frost.py cocotb hello_world                               # 从低 BRAM 状态开始模拟
FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb hello_world   # 从缓存的 DDR 内存中模拟
./fpga/load_software/load_software.py x3 hello_world --debug        # 在板上进行调试构建（原生版本）
```

调试版本（`FROST_DEBUG=1`，或加载器的 `--debug`）使用 `-Og -g3`，不要使用它们的基准测试成绩。`isa_test` 版本没有帧指针，因为其测试会破坏 `s0`，而手工编写的汇编代码、陷入处理程序以及 FreeRTOS 的上下文切换可能会导致追踪路径变短。 [调试指南](../tools/vscode-frost/README.md) 列出了可以调试的应用程序，以及每个应用程序首先会停止的位置。

<a id="applications"></a>

## 应用程序

DDR 基准测试会初始化并检查每个源地址和目的地址，这些地址来自不同的模式。探测功能会针对每个报告的行，检查其已执行的指令数量以及最小周期数。依赖的加载探测还会检查最终地址及其后续地址，而浮点探测则检查确切的结果位或环指针。

`./scripts/frost.py cocotb --list-tests` 列出了仿真目标，`load_software.py --help` 列出了 FPGA 加载器可以接受的应用程序。

| 应用程序 | 说明 |
|-----|-------------|
| `alulat_probe/` | 在一系列依赖的加法、减法、逻辑运算、位移操作中，每个操作的周期数。需要检查两个结果寄存器、已退休的周期数以及最小周期数。使用 `-DALULAT_LIMITS`（在 CI 中），每个包含位移操作的链，每个操作的周期数最多为 1.1 个周期，两个独立的链则最多为 1.05 个周期。 |
| `ad_fault_test/` | Sv39 A/D 错误：在活跃的 PTE 中，如果 A 或 D 位被清除并隔离后，下一次需要该位的访问操作必须产生页错误（因为访问者永远不会设置 A 或 D 位）。 |
| `rva23_priv_test/` | RVA23 Sstvecd 基于模式的调度和直接/向量化分派、精确的 Sstvala 陷入值、Ssu64xl U 模式算术，以及 Sscounterenw 监督程序写入和计数器访问门。[可选的 DDR 配套产品](apps/rva23_priv_test/README.md) 检查特权状态、计数器和监督程序陷入。 |
| `rva23_u_exec/` | RVA23U64 基础版本和 33 个强制扩展在 U 模式下使用，包含 Sv39、计数器与缓存门、标记指针以及陷入恢复功能。[cocotb 检查器](../verif/cocotb_tests/rva23_u_exec.py) 用于验证指令退休操作以及每次启动时的签名验证。Linux 发现过程则单独进行。 |
| rva23_u_edge/ | 陷入与重新启动检查会绑定原始包裹，分割取指，向量页面修复，仅处理故障情况，以及部分字符串加载计时重试。 |
| rva23_u_mem/ | 分割标量访问与向量访问、原子排序、缓存策略、一致的 COPY 和 FILL 操作，以及两种受保护的代码发布方式，都使用同一个有序陷入日志。 |
| rva23_u_state/ | 三种 U 上下文必须在陷入时保留寄存器堆，同时需要精确的 FS、VS 和标记地址控制。 |
| rva23_dma_progress/ | 一种连贯的 DMA 加载方式，通过一种被重新定位的别名（AMOOR.W.AQ 轮询，普通的加载 payload）将有效载荷传递给 hart，在加载缺页异常修复后，会重新加载 LR.W 和 LR.D，此外，还会发生一次真正的 HPM 溢出，之前还有 STIMECMP 操作，以及通过 APLIC 和 IMSIC 进行的引擎中断处理，这些都在一个 SRET 时间内完成，最终将任务交给主管程序和用户程序继续处理，一个有序的陷入记录大全。 `FROST_RVA23_SLICE` 选择切片 0（默认，由 CI 使用）或手动配置的仅 DDR 的切片 1 到 3。[cocotb 检查器](../verif/cocotb_tests/rva23_dma_progress.py) 用于验证每个启动器的签名。 |
| walk_epoch_cross/ | 在 ASID 复用、MODE 9 和 10 的取指中，对 Bare 和 Sv39 根进行了修改，使得 `satp` 保持不变。在全局和 VA 与 ASID 无效的场景中，`0x401f0000` 处的 64 KiB Svnapot 组被替换。Svade 修复了十六个条目，处理了嵌套的主管和机器陷入，其中包含了较晚出现的非法指令。此外，还进行了取指分割操作，从 M 到 M 的 `MRET`，以及在根节点变更后标记的指针，使用了一个有序的陷入日志。 `FROST_RVA23_SLICE` 选择切片 0（默认，由 CI 使用）或手动配置的仅 DDR 的切片 1 到 3：ASID 和规范边缘加载、所有无效化操作以及标志变体扫描。[cocotb 检查器](../verif/cocotb_tests/rva23_walk_epoch.py) 则用于验证每次启动时的签名。 |
| parcel_publish_16_32/ | 在页面末尾对齐半字和字级代码，相同的地址 PBMT、PMA、NC 和 IO 更改，缓存块所有权以及使用一个有序的陷入日志的隔离 RAM 门铃。`FROST_RVA23_SLICE` 选择切片 0（默认，由 CI 使用）或手动配置的仅 DDR 的切片 1 到 3。 [cocotb 检查器](../verif/cocotb_tests/rva23_publish.py) 用于验证每个启动设备的签名。 |
| operand_retirement/ | 检查指令退休、溢出请求、溢出阴影以及待处理位，这些检查是基于两个计数器的模型进行的，该模型能够退休隔离的主管程序体和使用者体。在两个启用掩码下，从两种模式下读取计数器值。比较五个相关配对的操作数集的退休时间，在身份确认和溢出请求尚未处理完毕时，管理员中断了该文件的操作，导致文件被撤销。 `FROST_RVA23_SLICE` 选择切片 0，这是唯一的切片。[cocotb 检查器](../verif/cocotb_tests/rva23_retirement.py) 用于验证每个启动器的签名。 |
| `rva23_vm_test/` | RVA23 适用于 S/U 加载、存储和获取操作的矩阵，精确的 Sstvala 缺页异常，以及按 Ssccptr/Svinval 顺序重新映射数据/指令，适用于所有三个 Sv39 级别 |
| `vm_retry_test/` | X3 DDR Svade 的修复与重试功能、连贯的行走操作、范围化的 Svinval、Svvptc、Svpbmt 别名，以及使用向量重启实现的 S/U 指针掩码功能。需要 [Cocotb 签名验证](../verif/cocotb_tests/vm_signature.py) 才能得出判断结果。 |
| `amo_irq_torture/` | 检查每个缓存的 DDR AMO 计数器以及定时器中断下的填充字。Cocotb 会检查每个返回的值，并要求由未完成的 AMO 导致的定时器陷入被延迟 |
| `arch_test/` | 已保存了 riscv-arch-test 测试案例，以及用 `TEST_SRC` 工具构建的本地配套文件。测试平台会读取低 BRAM 的签名，并将其与 Spike、Sail 进行比对，以检查 DDR 的错位情况，或者根据 X3 的预期来检测 Sv39 和 FLI.H 的情况。请查看 [架构测试运行器](../tests/README.md#test_arch_compliancepy) 这个选项。 |
| `bootrom/` | 第一阶段 VCU118 SPI NOR 闪存引导 ROM：初始化 UART 和 SPI 闪存，验证并将 FSBL 加载到片上 SRAM 中，并进行 CRC-32 验证，然后跳转到该地址 |
| `branch_pred_test/` | 检查 45 种分支、循环、调用和间接跳转情况中每种情况都恰好通过一次 |
| `btb_mode_alias_test/` | 同一地址在 Sv39 S 模式取指时是跳转的 `beq`，在裸地址 M 模式取指时是 `addi`，或二者对调。在 S 模式训练后触发陷阱，或在 M 模式训练后执行 `mret` 或 `sret`。另一模式的 BTB 表项不得使 `addi` 发生重定向。 |
| `fast_btb_contract_test/` | 在全系统仿真中完全执行快速-BTB 和后备-BTB 契约，采用每案例断言方式：同侧 M 模式陷入/返回，以及 `mstatus` 写入存活状态，冲刷内部半字遍历操作，Sv39 中 `SFENCE.VMA` 和 `satp` 的 BTB 无效化，以及 `FENCE.I` 上的后备-BTB 清除操作，通过重写跳转来实现。 |
| `c_ext_test/` | 通过混合的 16 位和 32 位调用、RV64C 算术，以及压缩的加载和存储方式，对有序的访问和链接 PC 进行了交叉验证，并与普通的访问方式进行了对比。 |
| `cache_counter_target/` | 通过 DMA 进行 L2 写填充，从自己的快照中打印缓存计数器，然后在 `wfi` 中休眠，不接触缓存，直到 UART 发送一个字节触发第二次运行，此时 JTAG 读取器（`fpga/debug/cache_counters.py`）会进行测量，在任一内存配置下，从低 BRAM 开始运行 |
| `cached_store_burst_test/` | 缓存式 DDR 存储突发和子词合并（`sd`、`sb`、`sh` 后跟 `ld`），并包含陷入检查 |
| `call_stress/` | 使用压缩指令构建的重复且嵌套的调用，其访问顺序、计数以及格式化的 UART 线路在仿真中均经过验证 |
| `cbo_mgmt_test/` | Zicbom 的 `cbo.clean`、`cbo.flush` 和 `cbo.inval`：存储在缓存的 DDR 中的数据完好无损（先进行了冲刷操作），BRAM 的利用率较低，M 模式下的无效操作导致存储操作在即将执行前被中断，设备窗口是一个无操作操作，S 模式和 U 模式下的 CBCFE 和 CBIE 门存在脏数据，两种无效策略均被启用，CBIE 的 WARL 读回操作针对的是 `EXPECT_CBIE`（默认值为 3，仅冲刷操作为 1） 加载权限转换（仅读取，D 清除和 X 带 MXR 页面可执行），存储页面和访问故障，其中 `mtval` 等于 `rs1`，以及程序顺序，包括加载、存储、DMA、LR/SC、AMOs 和重复刷新操作，这些操作会被定时器中断 |
| `cbo_zero_bench/` | 需要清除的缓存行数量为 64 KiB 和 1 MiB 的冷缓存与温缓存的 DDR 内存，采用 `sd` 循环方式处理，并支持 `cbo.zero` 参数，每次循环会打印出一行 `FROST_CBO_BENCH` 信息。 |
| `cbo_zero_pages/` | S-mode Sv39 Linux 风格的 `clear_page` 循环，使用来自缓存的 DDR 的 64 字节 `cbo.zero` 块，通过 1 GiB 的线性映射和 4 KiB 的页表映射实现，每一轮循环至少使用八个位于冲突哈希 L2 集合中的页，并且必须将第一个页的标记块写回 DDR。 |
| `cbo_zero_test/` | Zicboz `cbo.zero`：包含未对齐 `rs1` 的 64 字节块，存储于缓存的 DDR 和较低的 BRAM 中，相邻区域保持不变，较晚的加载和存储操作按程序顺序进行，当两个缓存区域都成功执行无零值控制时，LR/SC 预留无效，相邻的环境-CSR 写入和特权返回操作通过 CBZE 门进行处理，禁止使用具有精确故障信息的低权限存储访问，并将存储访问和缺页异常记录为 `mtval` = `rs1` |
| `cf_ext_test/` | 压缩双精度浮点加载和存储（Zcd） |
| `clint_test/` | 字节级到双字级的写入操作能够到达被别名化的计时器，而 mtime 的读取操作则落在原生样本之间。此外，计时器中断会遵守预先设定的截止时间。 |
| `copy_pair/` | 成对缓存的 DDR 复制、写入、读取、步幅和追逐测量，可选使用连续或周期性 DMA。 |
| `coremark/` | EEMBC CoreMark v1.02，默认情况下不包含 C 扩展。请参阅其 [README](apps/coremark/README.md) 和 [Spike 工具](apps/coremark/iss/README.md) 版本。 |
| `coremark_pro/` | 所有九种 EEMBC CoreMark-PRO 缓存行负载，加载为 `coremark_pro_<workload>`，堆内存和大型数据集存储在 DDR 中。`COREMARK_PRO_CACHE_COUNTERS=1` 以 `FROST_CACHE_COUNTERS` 行的形式输出在指定时间段内缓存计数器的变化量。 |
| `csr_rmw_test/` | `csrrw`/`csrrs`/`csrrc` 的旧值与新值，包括 OpenSBI 的陷入条目所使用的相同寄存器 `mscratch` 的交换操作 |
| `csr_test/` | 在清除并设置 MIE 后，检查 `mstatus.MPP` 和 `MIE` 的值，同时确保所有源都被屏蔽。涵盖了 M 模式计数器控制功能，包括 `mcountinhibit`、64 位 `mcycle`/`minstret` 写入、HPM 计数器存储以及固定事件选择器。同时，还会检查纯读取操作是否与独立的计时器/指令退休计数一致。此外，还有 Zicsr 规则规定，`minstret` 写入可以替代写入指令自身的递增操作。 |
| `ddr_atomic_test/` | 在缓存的 DDR 上运行 Word LR/SC 和 AMOs，在每一步之前打印进度报告 |
| `ddr_bench/` | 在缓存不足的冷缓存 DDR 区域上运行的缓存内核（顺序、分段、交错、同一缓存集内的交错、随机、依赖、复制、写入），在缓存内核执行周期读取操作期间，分别记录两次性能分析快照。指令和缓存计数的差异贯穿了所有快照，包括起始快照中的读取循环，`DDR_BENCH_SHIFT` 缩小了仿真所需的内核大小 |
| `ddr_exec_test/` | 在 DDR 中编写代码：调用 BRAM，递归，多行直线结构，冷运行与温运行 |
| `ddr_heap_test/` | 从 DDR 堆中获取多 MiB 的 `malloc` 数据，检查地址别名情况 |
| `ddr_hpm_refill_test/` | 缓存 DDR 上的全系统 HPM 回填事件（`mhpmevent3=19` L1I 回填，`mhpmevent6=20` L2 需求未命中，`mhpmevent5=21` L2 预取未命中) |
| `ddr_mlp_test/` | 独立的冷加载操作必须在其 L1D 缺失时触发逐出操作，这一情况是通过分析计数器来测量的，指针追逐就是实现这一控制机制的方式。默认的逐出窗口针对的是 4 KiB 的缓存。 `DDR_MLP_FULL_CACHE=1` 用于生成 128 KiB 的 L1D 缓存和配置好的 L2 缓存的哈希冲突（默认情况下为 2 MiB 的 `FROST_L2_CACHE_BYTES`），本地 `ddr_mlp_test_full_cache` 诊断工具会选择这种模式用于单次启动。 |
| `ddr_smc_test/` | DDR 中的自修改代码：存储 `fence.i`，然后冷启动和热启动执行 |
| `ddr_test/` | 缓存式 DDR 字节和半字脉冲、双字存储以及通道回读、相邻数据、逐出操作、预加载的 `.ddr_rodata` 镜像以及 AMO |
| `ddr_walk/` | 仅包含 BRAM 的 [DDR 行走](apps/ddr_walk/main.c)，带有 X3 的零冲刷以及行走位，且冲刷后的字节标签分布在 X3 和 VCU118 DDR 的兩半部分中 |
| `debug_target/` | 带有已知符号的调试器，用于 JTAG 标志的写入操作，以及用于暂停和恢复检查的 WFI 循环机制 |
| `device_shield_test/` | 通过硬件的 L2 复位扫描（`SIM_FAST_MAINT=0`），位于 ROB 头部的存储设备会在中断屏蔽下等待扫描过程中缓存的 DDR 存储数据，并等待后续存储的缓存未命中情况。在存储设备等待期间，会触发一次定时器中断，之后数据会完好无损地被读取回来，以及 1,024 个探测设备，在中断关闭的情况下，始终保持在存储保护的范围内，`-DSTALL_EXTERNAL_WINDOW` 将存储数据发送到外部的 AXI4-Lite 窗口，而测试平台从未回应过该窗口，因此进行了存储保护的负面探测。 |
| `dma_torture/` | 针对 CPU 缓存的 DMA 测试引擎，包括可见性、重叠的复制顺序、带有保护机制的字节掩码多行填充、原子操作以及逐出竞争引擎写入、完成中断、无需 ACK 的重新启动、中止与重用。在存储未命中时，直接循环检查局部加载结果，并在缓存替换和直接内存访问之前及之后进行交替存储。 |
| `drain_trapframe_test/` | 在定时器中断期间，陷入的存储体存储到 DDR，必须能够承受 L1D 的清除操作，从而不会清除其缓存行。 |
| `dram_timing/` | DDR 指针追踪、行命中与冲突、每跳时间样本以及银行级并行处理。 |
| `ecc_scrub_test/` | 在仿真中，八次原子无操作写操作可以保留一个模式化的行。随后的 `cbo.clean` 操作会强制进行一次 DDR 写回操作，而无需逐出内存。逐出一个干净的行则不会写入任何内容。 |
| `fencei_bench/` | `fence.i` 以及采用 JIT 风格的代码生成的重新获取成本，适用于缓存中的 DDR 内存 |
| `fencei_jit_bench/` | `fence.i` 和 JIT 风格的重新获取成本，`fence.i` 和调用循环：补丁大小扫描、直线布局以及每跳一条线的布局，以及在未修改的热点区域内的小型补丁 |
| `fetch_align_probe/` | 8 KiB 直线路径的循环，由缓存的 DDR 和可执行文本区域（默认链接中的 BRAM 较低）中的独立 32 位操作组成，这些操作从字 0、字 1、字 7 以及 32 字节行中的半字 28 和 30 开始。两次运行都检查四个求和结果、已退休的指令以及最小缓存周期。在 `-DFETCH_ALIGN_LIMITS` 模式下（在 CI 中），每个缓存条目必须在偶数条目的 1/16 + 48 个周期之内完成运行。 |
| `fetch_lead_repro/` | 调用一个冷缓存的缓存行，该缓存行的第一个指令包增加了 6 个字节，随后是一个分布在多个取指字中的 32 位指令 |
| `fetch_stall_repro/` | 从 DDR 冷取靠近缓存行边界的 32 位指令。若误走到 PC+2，则触发陷阱。 |
| `fp_dyn_rm_test/` | F、D、Zfh 和 Zfa 指令在保留的动态和静态舍入模式下包含 `rm` 字段，会导致陷入异常。静态模式以及有效的 `frm` 字段可以正常工作，没有该字段的指令则会忽略 `frm` 字段，而保留的半精度编码则会导致异常。半精度加法和转换操作可以区分 RNE 和 RMM。非法指令会保留清除标志和预设标志 |
| `fplat_probe/` | 每操作所需的浮点运算周期：依赖于 FADD/FSUB、FMUL、FMA（通过加数以及被乘数）、FDIV、FSGNJ 和 FMIN/FMAX 链的操作，依赖于半精度、单精度以及双精度平方根的计算，依赖于 FSQRT/FADD 对的操作，以及两种精度下的独立 FADD、FMUL 和 FMA 运算流，还包括从加载到使用的浮点运算（`fld` + `fmv.x.d` 每环节点，针对 `ld`），已经寄存的 `-DFPLAT_LIMITS` 构建检查了依赖性的加法、乘法和 FMA 操作（每操作 7.50 个周期），独立的加法、乘法和 FMA 流操作（1.50 个周期），依赖性的快速流水线符号注入和最小/最大值计算（2.50 个周期），依赖性的除法操作（16 个单精度和 26 个双精度），以及双精度浮点数据的加载到使用过程（每个节点 9.50 个周期） |
| `fpu_assembly_test/` | 检查 FADD.D 和 FSGNJ.D 位，以及四种加载使用情况和错误路径情况下剩余的加载内容。Cocotb 驱动会触发数据丢失预测，因此在每次启动时都需要对分支和 JAL 进行解码后的 FLD 处理。 |
| `exec_latency_probe/` | 线性依赖和独立的 MUL、MULW、FADD.D、FMUL.D 和 FMADD.D 序列，包含算术检查，并设有用于循环追踪的命名范围，显式的 `exec_latency_probe` 目标适用于有限正常输入情况，而 `exec_latency_short` 则用于选择零、无穷大、NaN 以及抵消链 |
| `fpu_test/` | 次正常数、融合多倍加法、舍入、XLEN 转换结果，单独或跨操作时发出 NaN 信号以及所有五个异常标志 |
| `fsbl/` | 第二阶段 VCU118 闪存引导程序。查询 DDR4 校准和 ECC 校验，在验证之前清空 DDR 地址探测数据，并从 SPI NOR 闪存中将 OpenSBI、U-Boot 和设备树负载加载到 DRAM 中 |
| `freertos_demo/` | FreeRTOS V11.3.2 仅支持整数类型的 LP64 任务，这些任务通过队列传递数据，并在互斥锁的保护下共享 UART。同时，工作任务使用 `amoadd.w` 递增一个计数器，1 毫秒的计时间隔会将这些任务进行分割。在临界段内的某个计时点，必须推迟任务切换操作。 |
| `vec_state_test/` | 向量复位状态、VLEN 以及向量配置复位值、`vstart` 宽度、`vxrm`/`vxsat`/`vcsr` 混淆、VS 和 SD 更新、只读 CSR 写入陷入，以及向量内存的合法性和故障，包括未对齐、低 BRAM 对齐、单寄存器和双寄存器数据以及保护字，以及未映射的访问。该程序通过 `mstatus` 和 `sstatus` 清除 VS，检查向量 CSR 形式和来自 M、S、U 的向量指令的异常情况，并在重新启用 VS 后检查状态。`VEC_VLEN=0` 则检查没有向量单元的内核。 |
| `vec_cfg_recovery_test/` | 在 CDB 争用下，一个未损坏的 `vsetvli` 和一个被压缩的 `vsetvl` 在 ROB 上无法使用。测试平台会检查放置情况以及是否会发生数据丢失的情况。程序会检查结果、消费者、保留的目的地以及向量 CSR。 |
| `vec_vsetvl_test/` | 在 VLEN 128、256 和 512 的范围内，`vsetvli`、`vsetivli` 和 `vsetvl` 根据参考模型对 `rd`、`vl`、`vtype` 和 `vstart` 进行验证。Cocotb 会验证每一个连续的结果以及分派结果，同时 x19 会等待指令退休。在 VLEN 256 时，它会检查所有策略中授予资源的有序校验和，包括上 AVL 边界的双方。该程序会检查 `vl` 保持形式、VS 脏态、VS-Off 状态以及保留的指令码陷入，还会检查用于设置特定状态的保留立即位。在 VLEN 为 128 和 256 时，默认构建会检查 Zvvm 字段的上限，并检测陷入禁用组的陷入。 |
| `vec_arith_test/` | 单宽度向量整数运算、逻辑运算、移位运算、求最小/最大值运算、比较运算、掩码-标量指令（`vmv.x.s`、`vcpop.m`、`vfirst.m`）以及由代数恒等式验证的 Zvbb 指令 |
| `vec_csr_order_test/` | CSR 读取、写入后清除、舍入模式快照以及状态位更新，这些操作都是按照队列中的向量工作顺序进行的。检查在 VLMAX 时的最终元素饱和度，包括陷入处理和分支恢复，以及来自掩码缩小转换中最后一个活跃元素的 NX 值。 |
| `vec_order_test/` | 向量存储之后是指令 屏障指令、地址转换屏障 以及 SoC DMA START 门铃，同时进行的 DMA 复制和向量加载/存储操作发生在共享的以及独立的缓存行上，包括在较晚的向量存储之前，在冷扇区上开始的 DMA 读取操作 |
| `vec_mem_test/` | 在 `VLEN` 128 中，采用单元步长、整寄存器操作以及向量存储方式来进行加载和存储操作，缓存中的 256 和 512 字节 DDR：所有宽度，以及符合规范的多扇区、多行和多页边界的 EMULs，掩蔽技术，`vstart`，存储状态未受干扰，活动指针为零，`mstatus.VS` 的合法性，按照较早的标量存储进行排序，能够存储较晚的重叠标量加载和存储数据，以及栅栏/原子等待、Zicbom/Zicboz、Sv39 `MPRV` 错误和请求分页恢复、推测性破坏、未对齐的标量交错以及计时器中断。 masked aligned 16 B 和 32 B 加载功能会检查活动、非活动以及尾部元素，包括一个扇区的上半部分。在 VLEN 为 256 的情况下，基本检查会涵盖 `x0` 步长、狭窄索引扩展区域，以及 BRAM 边界处的段。 |
| `vec_crypto_exec_test/` | AES 加密和解密轮次的已知寄存器镜像，包括 AES 密钥 Schedule、SHA-256 和 SHA-512、GHASH、GMUL 以及无进位乘法所涉及的 32 种直接编码方式。检查功能可重新启动，针对不支持的 SM3 和 SM4 形式提供了精确的异常处理机制，同时考虑了分组容量、VS 关闭以及每个向量长度下的 FS 独立性。注册镜像在两种链接器布局中均使用缓存的 DDR 内存。 |
| `vec_crypto_irq_test/` | 机器计时器中断会依次遍历向量加密 ROB-head 服务以及指令退休后的执行流程。在 `grant.c` 中的单独通道 6 扫描中，会检查 SHA-512 和 GHASH 在双通道竞争和标签重用情况下的性能。 |
| `vec_device_shield_test/` | 在发射队列已满时，FIFO0 会在 ROB 头部进行每次退休时的发射和弹出操作。每个阶段都会在 warmed 指令序列中启动一个计时器，该计时器会排队七个相关的除法操作。程序会在 FIFO 访问之后的分支处检查 `mepc`，并检查每一个商元素。 Cocotb 检查指令退休和处理器退出的队列压力 |
| `vec_mem_reserved_forms_test/` | 对 8,192 种单位步长类（`mop = 00`）向量加载和存储编码（全部为 32 个 `lumop`/`sumop`、8 个 `nf`、两个 `mew`、四种向量宽度、两个 `vm`）进行全面的合法性检查，这些编码需要与 470 种包含瓦片的组合以及 214 种不包含瓦片的组合进行比对，同时确保所有 256 个整寄存器在 `v0..v31` 到 `vill = 1` 范围内的对齐情况，以及每个保留类别的状态保持检查（`vstart`、`mstatus.VS`、内存和目的寄存器保持不变），除了合法转移之外 |
| `vec_mem_source_eew_test/` | 那些需要加载一个寄存器、存储两个元素宽度的向量加载和存储操作（掩码形式的数据或索引组包含 `v0`，索引存储的数据与其索引在不同的 EEW 处重叠），会在内存和目标不变的情况下引发非法指令陷入，合法的相邻操作则能够正常执行。 |
| `vec_page_reuse_test/` | 加载、存储以及向量加载和存储操作，其元素会在更早的页面中重复使用。地址转换内容如下：一、二、三页，每元素一页，每个索引宽度，2 MiB 的叶子节点，通过无栅栏的存储操作使无效的 PTE 变为有效，然后从 `vstart` 重新尝试，丢失的写权限，元素与 Svpbmt NC 页面交替出现，以及通过标量访问来检查的规范边界。在 Sv39 和 Bare 中，打印相同页面的表单的加载周期统计。在 VLEN 为 256 时，S 模式加载检查数据，并针对低规范边界处的 CSRs 和 `vstart` 进行故障处理。 |
| `vec_stride_test/` | 在 `VLEN` 上进行的向量加载和存储操作，支持 128、256 和 512 个向量：每个元素的宽度都相同，并且采用 EMUL 方式进行处理，支持正数、负数等情况，零步长、错位步长以及页级步长，掩码、`vstart` 元素和尾部元素，在部分过程中出现错误，使用 `vstart` 进行修复，`mtval` 以及恢复机制，在双方的元素地址上进行标量访问，指针掩码操作，非法形式等，在长时间元素运行期间发生定时器中断，且以 8 字节为步长的 32 位加载操作被解除屏蔽 |
| `vec_index_test/` | 索引向量加载和存储，有序与无序：数据范围为 8 到 64，支持所有合法的索引宽度，支持反向、分散、跨页和重复偏移，支持掩码和 `vstart` 操作，支持目标与索引组之间允许的以及预留的重叠区域，支持中途中断后继续操作，支持标量排序，支持指针掩码，以及非法形式的处理，以及定时器中断，同样在将其归为同一索引组的过程中 |
| `vec_segment_test/` | 使用单位步长、步长和索引寻址方式对段进行加载和存储：在每个 EEW 中从 2 到 8 的 NF，单寄存器和多寄存器字段，跨页面边界的段，掩码和 `vstart`，在故障段的任何字段之前报告故障并恢复操作，以及预留的字段组布局 |
| `vec_ff_test/` | 仅针对已映射页面的故障加载，随后是对未映射页面的加载：当元素 k > 0 发生故障时，将 `vl` 设置为 k，且不会陷入故障，当元素 0 发生故障时，会陷入故障，同时保留 `vl` 和 `vstart` 为 k，这些元素不会加载任何内容，并将 `vl` 设置为 k，未映射页面上的被屏蔽元素会保留 `vl`，段形式以及 `vl` 的读取操作，这些操作都发生在修剪加载之后。检查从 v8 到 v15 的所有字节数据，这些数据分布在 m8 寄存器的各个边界上，操作位置为配置的 `VEC_VLEN`。 |
| `vec_bf16_test/` | 对原始标量向量进行 BF16 转换以及扩展融合 MAC 操作。会检查封装问题、精确的非法指令陷入情况、重新启动、无效字节、高低位重叠以及独立构建开关下累积的标记。在通过检查后，会将三个经过验证的 BF16 开关作为 `BF16 ISA` 行输出。这些向量案例需要 `VLEN=256`。在其他任何宽度下，程序都会报告不匹配的情况，并在达到该宽度之前停止。 |
| `vec_fp_test/` | 在 SEW 16、32 和 64 架构中，浮点运算、融合运算、比较运算、求最小/最大值运算、符号注入运算、分类运算、估算运算、合并运算、移动运算、滑动运算、转换运算以及简化形式均通过已确定的引擎实现。寄存器数据通过标量移动操作读取，并且每条指令执行后都会检查 `fflags` 的值。涵盖了 f-寄存器标量依赖关系以及被丢弃的消费者、有界 softmax 和层归一化数值情况，比较了自行编写 `v0` 掩码、`vfmv.f.s` 装箱、精确插入重启陷入、仅活动标志及其顺序、VS 脏化、来自提升向量标志和 `vfmv.f.s` 的 FS 更新，一些标量 FP CSR 读取操作能够保留初始状态或干净状态，并将这些状态标记为“脏”状态。同时，这些读取操作还能检测到 FS 或 VS 关闭的情况，以及动态 `frm` 和一元编码、宽度以及几何形状的相关问题，并触发相应的异常处理机制。该检查会确保，当调用已经变脏的 NV 时，会污染干净的 FS，并且该操作会保留干净的 FS 和 NV。每个寄存器的输入内容不同，可以用来揭示被跳过操作。`VEC_VLEN` 可以选择 128、256 或 512。 |
| `vec_dot4_test/` | 覆盖打包字节点积的 vv 和 vx 形式、标量参考模型、寄存器重叠、掩码、m8 指令边界上的定时器中断、从指定的 `vstart` 恢复和精确陷阱。使用 `MEM_CONFIG=ddr` 执行整寄存器扫描。要检查使用 `FROST_VECTOR_DOT4=0` 编译的内核，请使用 `-DDOT_DISABLED=1` 构建。 |
| `vec_integer_test/` | 149 个整数，采用固定小数点格式，通过已提交的引擎进行掩码处理和排列操作，同时通过标量移动读取寄存器中的数据。每个寄存器中的输入数据会有所不同，这可以用来揭示被跳过操作的细节。`VEC_VLEN` 用于选择 128、256 或 512 个数据项。 |
| `vec_vtype_handoff_test/` | 复位后立即进入寄存器形式 `vsetvl`，随后从复位 `vill` 处进入 `vadd.vv`，在 VLEN 128、256 和 512 时进行检查 |
| `vec_vstart_irq_test/` | 在采用线性访问、索引访问、段访问以及仅处理错误的向量加载和存储操作中，机器和委托监督器定时器中断会在加载/存储过程中发生：`vstart` 边界捕获、预启动的非重写操作、有限制的单元素延迟时间、通过 `mret`/`sret` 进行恢复操作、仅处理错误的修剪操作，以及与同步缺页异常的一致性处理。 |
| `vec_uncached_test/` | 向低 BRAM 的向量加载和存储操作，会对 MMIO 设备（`FIFO0`、`FIFO1`、`MTIME`）产生副作用，并且会影响所有寻址方式的 Svpbmt NC/IO 页面：元素顺序、零重复设备读取、交错式的标量-向量 MMIO 顺序、错误路径的非推测执行、低 BRAM L0 一致性以及 LR/SC 无效性、与 `vstart` 相关的对齐/PMA/权限错误 混合的缓存/未缓存的穿越操作，以及运行中的定时器中断 |
| `vec_uncached_grant_test/` | 加载后立即存储低内存带宽的标量数据，随后进行不同形式和宽度的未缓存向量数据的加载和存储（在适配器中进行缓冲写入的同时，会执行已经寄存的未缓存端口授权操作），接着进行向量内存操作的执行，最后进行未对齐的标量数据对缓存型 DDR 的访问。 |
| `vec_vstart_reload_test/` | 配置和 vstart 写入操作，随后是掩蔽/解掩蔽的加载/存储操作以及算术运算，包括延迟重新加载、重启值 1 和 vl-1，以及分支恢复过程中存活的、被丢弃的加载清除操作 |
| `vec_source_eew_test/` | 针对被屏蔽的 v0 数据源、混合宽度累加器以及保留的 FP 广播的精确陷入机制，同时保留目标地址、`vstart` 和 `mstatus.VS` |
| `vec_alloc_fault_test/` | 针对 `VARITH`、`VARITH_C`、`VARITH_F`、`VTOX`（`vmv.x.s`、`vcpop.m`、`vfirst.m`）以及 `VTOF`（`vfmv.f.s`）的分配错误陷入，同时检查精确的 `mcause`、`mtval`、`mepc` 和 `vstart`。随着较早的发射陷入队列中，程序会检查陷入状态以及由标量除法产生的 `.vf` 形式的保留结果，还包括合法的滑动和比较控制。`VEC_VLEN` 可以选择 128、256 或 512。 |
| `vec_common/` | 以下由向量引导的程序共同发挥作用：位于 `vec_test.h` 中的检查和陷入记录辅助程序（在 FROST 上的 UART 输出，在 Spike 上的 HTIF 控制台，使用 `-DVT_SPIKE`），以及位于 `spike/` 中的 Spike 启动程序、链接脚本和 makefile。 |
| `vec_smoke/` | `vsetvli`、`vsetivli` 和 `vsetvl` 分别用于每个 SEW 和 LMUL，其余的 `vtype` 设置、`vill`、`vstart`、`vxrm`、`vxsat` 和 `vcsr`、`mstatus.VS` 状态，以及陷入只能进行只读写入和 VS 关闭操作的异常。合法的重新配置检查涉及 `vstart`、`vl`、`vtype` 以及目标设备。 |
| `vec_ldst/` | 单位步长、掩码、整寄存器、步长加载和存储、仅错误处理、掩码形式以及精确的错误报告 `vstart` 和 `mtval` |
| `vec_string/` | 向量 `memcpy`、`memmove`、`memset`、`memcmp`、`strlen`、`strchr` 和 `strcpy`，其中包括映射页面末尾的字符串。`-DVT_QUICK` 使主副本、填充和字符串循环增加 7。页面结束字符串的循环长度可达 200，移动和比较操作各自使用自己的长度调度机制，而定向边界情况则扩展到 513 字节。 |
| `vec_string_sweep/` | 使用共享的 `vec_string` 例程进行字符串正确性扫描，对规则 CI 进行了分区处理。包括所有早期偏移量，共 80 个，七个填充值，以及在第 21 个位移处进行的 63、64 和 65 字节的 `memmove` 调用。 |
| `vec_dot_int/` | int8、uint8、混合符号、int16、int32 以及全宽 int64 的点积运算以及每通道的乘法累加运算，采用尾部未受干扰的策略 |
| `vec_dot_fp/` | 与标量模型以及固定签名相比，bit-exact float32 和 float64 的点积运算。对于 float16 的点积运算，采用整数融合取整方法，仅适用于 Zvfh 或 `-DVT_NO_ZVFH` 转换的情况。 |
| `vec_crypto/` | AES-128 和 AES-256 密钥调度、加密与解密、AES-GCM，以及基于 SHA-256 的块加密，针对已公开的解决方案以及标量实现进行攻击。 |
| `vec_zvbb/` | Zvbb 和 Zvbc：`vandn`、旋转、位与字节反转、计算前导零和后导零的数量、人口计数、`vwsll`，以及无进位乘法 |
| `vec_tile_lsu_test/` | Zvvm 支持加载和存储操作，包括转置、掩蔽、地址转换、故障处理以及计时器重启。使用 DDR 和未缓存的 BRAM。 |
| `vec_matrix_test/` | 整数和 BF16 矩阵在 e32 模式下进行累积操作，使用 LMUL 参数为 1、2、4 和 8。此外，还支持标量引用、尾部检查、源地址检查、非法的 `vstart` 操作，以及机器定时器中断。独立构建的默认值是 VLEN 256。在托管构建中，宽度会被设置，并且程序会在启动时进行相关检查。 |
| `vec_matrix_bench/` | 在 VLEN 128 和 256 时，对 int4、int8 以及 BF16 矩阵乘积进行校验，对点数据进行打包处理，并进行扩展的乘法加法操作。普通整数向量核使用 `FROST_MATRIX_COMPARE=rvv` 进行运算。详情请参阅 [模拟吞吐量](../hw/rtl/cpu_and_mem/cpu/vector/README.md#simulated-matrix-throughput)。 |
| `vec_util_matrix/` | 在 VLEN 为 256 和 512 的情况下，[向量 HPM 利用率](apps/vec_util_matrix/README.md) 使用共享的基础硬件和 Linux 内核，并采用精确整数分级方案。 |
| `vec_perf_bench/` | [向量/标量性能测试套件](apps/vec_perf_bench/README.md): 内存和字符串、整数与浮点运算、 Reduction 操作、axpy 函数、GEMV/GEMM 算法、小模型推理与加密技术，此外还包括原始引擎的探测代码，在 VLEN 为 128/256/512 时，数据存储在缓存的 DDR 内存中。 |
| `vec_perf_bench_shapes/` | 在 VLEN 为 128、256 和 512 的情况下，对 FP32 版本的 GEMM 和 softmax 方法进行了验证，并依据标量参考结果进行了比较，同时按照循环次数进行了对比。 |
| `vec_stream_bench/` | 在缓存的 DDR 内存中进行的流式向量内存基准测试：使用 256 字节和 4096 字节的向量副本，在 `m1` 模式下（每次迭代使用一个寄存器，两个寄存器），以及 `m4` 和 `m8` 模式下。同时，还使用了 64 元素和 1024 元素的 i32 向量数组，每个数组包含两条加载指令、一条加法指令和一条存储指令。所有测试都在预热运行之后进行，以评估性能。该区间没有完成屏障，在最终计数器读取之后，会检查每个目标字节。 |
| `vec_dot4_q4_bench/` | 在 VLEN 为 256 和 512 的情况下，采用 4 位向量矩阵内核。该基准测试会针对一个到四个 32 列的数据块，在所有五种舍入模式下，对每个 FP32 字、FP 标志以及向量 CSRs 进行比对测试。测试会同时测试两个矩阵。[`FROST_Q4_KERNEL`](#packed-4-bit-kernels) 用于选择要测试的内核 |
| `vec_dot_macs/` | 对于 Q4_0 和 Q8_0 矩阵-向量以及矩阵-矩阵乘积，[每周期有用的 MAC 地址数](#useful-macs-per-cycle) 在 VLEN 256 和 512 处 |
| `vec_dot_rows/` | 使用扩展乘法和打包点结构，将 Q4_0 和 Q8_0 转换为 [短行组](#short-row-groups) |
| `vec_decode/` | 带有 FP16 和 FP32 输入以及每阶段循环计数的 [注意力与向量缩减](#attention-and-vector-reductions) |
| `fs_off_test/` | F、D、Zfh 和 Zfa 指令在 `mstatus.FS` 关闭的情况下：访问前出现非法指令以及未对齐错误， trapping FP 加载过程中没有进行设备读取，`mstatus.FS` 写入操作通过 `mstatus` 或 `sstatus` 进行，这些写入操作从下一条指令开始生效，包括保留 NaN 负载以及 `fcsr` 关闭和初始值。对每条半精度指令检查其脏状态，处理半字存储转发，处理 Zcd 拒绝情况，并且在启用 FS 的情况下，还处理 FCLASS.H、保留的半精度编码以及 FCVTMOD 舍入控制。 |
| `full_line_test/` | 无填充且无重叠存储队列写入的全线缓存 DRAM 存储：存在间隙、未对齐以及部分内存初始化和复制流的情况，当因分支预测错误或加载错误导致存储被压缩在单个缓存行内时，排序顺序为重叠存储之后的顺序（存储到加载的转发、`fence`、`fence.i`、`cbo.clean`/`flush`/`inval`/`zero`，LR/SC） 并且 DMA 读写操作与无填充窗口同时进行 |
| `hello_world/` | 默认情况下，每秒钟会打印出一个编号的问候语以及周期计数变化量。可选的周期性仿真则使用更短的周期。这是最初的 BRAM 程序（VCU118 启动 `bootrom`） |
| `ifread_test/` | 在 Sv39 下，回填和使地址转换无效的回填操作 |
| `instret_test/` | `minstret` 用于统计 NOP 指令、`mret`、`fence.i`、`sfence.vma`、定时器结束时的 `wfi` 以及设备加载过程中的定时器占用时间，在四个填充阶段中，有 96 个 WFI 截止时间点和 48 个设备加载截止时间点，这些时间点共同覆盖了 AXI 的延迟时间，每个定时器占用时间的统计结果等于 `mepc` 之前的指令数量。 |
| `irq_mie_window/` | 当存在待处理的 MTIP 时，单个 `csrsi`/`csrci` 脉冲必须恰好触发一次定时器陷入，同时需设置 MPIE，并且 `mepc` 处于清除状态。 |
| `irq_take_hold_test/` | 在存储中的设备循环内，以及在未缓存的 BRAM 上，如果在 500 个滴答时间内被获取了机器定时器中断，则需要在 SC 处进行获取操作，在返回后重试时再次进行获取操作，并增加一次计数。同时，还会在读取缓存的 BRAM 时检查 LR/SC 和 AMO。 |
| `irq_take_latency/` | 委托的 STI、LCOFI 和 SEI 在 S 模式下会测量设备、原子操作、围栏机制、SIE 切换、数据读取未命中以及 WFI 循环中的延迟情况。在 BRAM 中，普通模式允许进行 200 次循环操作，而在 DDR 中，这种模式则适用于 `200 + max(0, R - 80)` 阶段。其中，`R = latency + jitter + (reorder ? 7 : 0)` 阶段则负责处理一个待处理的指令填充问题。Chase 和混合型的设备都拥有 100 个循环的限制。存储流允许为单调上包络 `M` 设置 `ceil(1.4 * M)`：在启动种子、较低延迟、抖动和重新排序设置方面实现最大值，随后在延迟方面采用一个上壳来弥补阶段波动。它还保留了 L2 预取重叠（提前八个缓存行，三个请求同时进行）。测量到的填充减速检测门槛为：在所有三个 DDR 控制节点（80/0/1、154/0/1、160/31/1）下，每次 DDR 读取时额外需要 175 个周期或更长时间来进行检测，这一数值至少比所有三个控制种子的上限高出 2%，详见 [测试极限](../tests/README.md) 部分。 |
| `isa_test/` | 对 RV64IMAFDCB、Zicsr、Zicntr、Zifencei、Zicond、Zbc、Zbkb、Zbkc、Zbkx 和 Zihintpause 进行自我检查，同时执行 M-mode CSR 回读、屏蔽的 `mip.MSIP` 转换以及异常处理 |
| `itlb_test/` | S-和 U 模式下的 Sv39 指令地址转换：超页处理、跨页指令、取指错误、`sfence.vma` 和 `satp` 的变化。设置 `L1I_TEST_BYTES` 以调整从 L1I 中清除存根的代码大小。命令行中的 `EXTRA_CFLAGS` 用于添加编译器选项。 |
| `jal_target_seam/` | 在 dword 偏移量 4 处，一个 4 字节的 `jal` 被作为取指分支目标输入，需要缓存的取指路径 (`FROST_COCOTB_MEM_CONFIG=ddr`) |
| `linux_boot/` | Debian 的 riscv64 内核、OpenSBI 以及 Buildroot 的初始化文件系统，已打包以便加载，详见 [Linux 指南](../linux/README.md) |
| `linux_clksrc_faithful/` | 在 DDR 传输环境下，M-mode Linux 内核的 CLINT 计时器序列（最初是 RV32 风格的 `mtimecmp` 写操作，处理器重新启动）。该计时器处于 `wfi` 状态，且中断已启用。 |
| `linux_irq_active_ddr_test/` | 定时器中断陷入处于活动状态的 DDR 代码中，并产生了类似 Linux 风格的异常帧，`ra` 必须保持有效 |
| `linux_irq_ddr_test/` | Linux 风格的定时器中断路径，从 `wfi` 空闲状态开始，代码、数据和堆栈都位于 DDR 内存中 |
| `linux_irq_find_next_slot_test/` | 定时器中断在形如 `_find_next_bit` 的循环结构中触发，该循环结构中的保存 `ra` 的槽位已被置为无效状态 |
| `linux_irq_stack_slot_test/` | 一个被调用函数的内部定时器中断，其保存的 `ra` 堆栈槽位之前已被破坏 |
| `l1i_set_test/` | 对每个 L1I 缓存行进行填充、命中、修补和清除操作。检查驻留地址、一个上层缓存行中的五条线路、一个 Sv39 页面交叉点以及同一物理线路的两个虚拟地址。`L1I_TEST_BYTES` 可以选择 16384（默认值）、32768（VCU118）或 65536（X3）。命令行中的 `EXTRA_CFLAGS` 选项可以附加到此设置中。 X3 采用 48 KiB 的占用空间以及 16 KiB 的冲突步长。它还读取了第四个区域两次，分别在 32 KiB 和 64 KiB 的读取过程中检查该区域的 데이터。 |
| `l2_capacity_chase/` | 在经过检查的 64 字节线路随机循环上执行加载操作。`L2CC_SIZES_KIB` 选择 1 到 16384 KiB 的工作集（默认值为 1024、3072、4096、5120）。本地 `l2_capacity_chase` 测量会依次使用这四个默认值。 CI 检查具有 4 MiB L2 缓存的短环，并统计每次启动时加载已退休指针以及低于和高于降低后的 L2 缓存容量的 DDR 读取操作次数。 |
| `ldlat_probe/` | 在加载状态下，依赖负载的环在 Sv39 条件下，分别进行 1 次、2 次加载使用循环测试，且测试过程中负载处于关闭状态，4 页和 16 页：每页包含一个节点，这些节点的位置可以不同，也可以保持相同的位置，以及随机的 64 字节缓存行（16 页的随机环形缓冲区占用 64 KiB 的空间，而默认的 L1D 缓存空间为 128 KiB），使用 `-DLDLAT_LIMITS` 作为标识参数，每个环必须满足其循环限制：L0 时命中次数为 3.1 次，L1D 时命中次数为 9.1 次，每例 Sv39 病例额外增加一个周期，适用于每一页计数。 |
| `lq_stale_slot_probe/` | 加载结果必须在两次部分刷新过程中达到正确的加载状态，并重新使用 ROB 标签，同时 DDR 响应速度较慢且顺序混乱，逐出功能能够保留哈希后的集合，并遵循 `FROST_L2_CACHE_BYTES` 规则（默认 2 MiB，VCU118 模式下为 4 MiB） |
| `mem_divergence_probe/` | 对缓存的 DDR 数据进行冷读和温读（both dword halves, 64-bit reads, 存储转发） |
| `x3_ecc_capture_order/` | BRAM UART 合作伙伴，适用于 [X3 ECC 注入](../fpga/ddr_ecc/README.md) 接口，具有数据校验功能、精确的读取故障检测功能，以及每次轮询后的捕获检查功能。 |
| `memerr_readback/` | X3 上的内存错误单元：ECC 读取器处于活动状态并进行轮询，对 DDR 进行两次读取操作，每次读取的数据量超过 L2 的大小，但并未检测到任何错误。 |
| `memerr_test/` | 仿真中的内存错误单元：模型注入的 DDR 错误响应以及测试平台提供的 ECC 报告会触发其计数器、地址以及 APLIC 中断，在 FENCE.I 之后，依赖冲突读取会清除致命写回行 |
| [`x3_ue_each_ddr_read/`](apps/x3_ue_each_ddr_read/README.md) | X3 DDR 响应检查显示有两个无法纠正的读取请求，以及一个已纠正的读取，同时出现了固件故障和计数器检查问题。 |
| `memory_test/` | 竞技场分配器以及 `malloc`/`free`/`calloc`/`realloc`，在合并和成功与失败增长过程中都保留了完整的邻居信息。 |
| `misaligned_test/` | 加载和存储在缓存的 DDR 中的数据，逐字节进行检查（所有大小、浮点形式和压缩形式，跨越双字、扇区、缓存行和页面边界），对 `x0` 的加载和存储操作，`minstret` 计数，低 BRAM 中的地址陷入异常，Sv39 页面穿越以及更低级别的…… 在 MPRV 模式下，以及 S 和 U 模式下，由于物理帧不相邻导致的上下页陷入，直接陷入和委托陷入，`SUM`、`MXR` 以及 S 和 U 模式下的全局空闲页，在不同阶段下，由计时中断引起的访问，需要 `MISALIGNED_HW` |
| `mmu_reach/` | Sv39 TLB 容量、页表遍历深度以及地址空间切换的延迟循环 |
| `mmu_resident/` | 在超页流量将 4 KiB 的工作集推出 DTLB 之前和之后，Sv39 对 32 KiB 指针的跟踪，以及对存储每个读取到的字的 4 KiB 堆栈页进行的巡逻式扫描 |
| `mret_drain_deadlock/` | Count 16 返回到编程的 `mepc`，并检查四个缓存的 DDR 字。模拟器要求在 ROB 的头部有一个已提交的存储释放等待时间。 |
| `mret_timer_resume_test/` | 一个处于 `mret` 状态的计时器降至 U 模式时，必须在 `mepc` 中保存 U 模式的入口点。 |
| `mtimer_stress/` | 在包含 20,000 次迭代的内存/算术逻辑单元循环中，对仿真机器的时间中断进行处理。检查 `mcause` 的值，以及第一次和最后一次循环中的数据传递情况、循环进度以及累加器在 2,000,000 次仿真周期内的状态。 |
| `nic_bench/` | 适用于外部回环电缆或收发器回环模块的全双工网卡回环吞吐量测试 |
| `nic_dma_stress/` | 两种模式下，每轮有 15 个队列，每个队列包含 1518 字节和 64 字节的 NIC 回环帧，采用纯模式和突发模式时，每次循环都会覆盖 4 KiB 的 DMA 副本。在第一次接收完成时，需要 DMA 处于忙碌状态，会检查每个帧的字节和复制的字，并且 MAC 接收溢出为零。 |
| `nic_echo/` | 仿真驱动的以太网回显，需要一个链接伙伴，该链接伙伴由测试平台提供 |
| `nic_cmo_loopback/` | 在 CPU 处理同一数据包时，NIC 处于回环状态，同时包含帧数据、接收保护机制以及描述符检查 |
| `nic_loopback/` | 网卡在每次接收缓冲区之前有一个 16 字节的防护区，在填充后的帧之后有一个 32 字节的防护区，同时支持描述符环、中断处理、过滤功能，并在传输过程中进行复位操作。 |
| `nic_rate/` | 仿真 TX 速率基准测试，正在运行带有冷缓冲区的 `nic_sg_loopback` 速率场景 |
| `nic_sg_loopback/` | Scatter-gather 与卸载功能测试，通过 MAC 或 PMA 回环方式，将每个接收到的字节与固定的 DDR 环进行比较。 |
| `node_reuse_test/` | 对十六个大小为 256 字节的缓存型 DDR 节点进行类似模块式的重用，这些节点具有不同的物理标签，并且其哈希生成的 L2 集合也各不相同。这些节点与 `memset`、`memcpy`、`cbo.zero` 以及部分存储进行混合。同时，还需要对采样得到的读取结果进行检查（`+0x80` 表示空闲指针，每份副本包含 0-11 个目标字，并且需要随机进行 8 个字的加载操作）。最后，还需要对所有节点进行全面的扫描，以与影子副本进行比对。 |
| `ns16550_irq_console_test/` | 仿真中，每当机器发生外部中断时，会写入一个字节的控制台输出，同时严格遵循 APLIC 的要求，读取 IER，并确保在仿真过程中对完整的串行数据进行了检查。 |
| `ns16550_test/` | Linux 8250 初始化、寄存器回读、LSR.THRE 和 LSR.TEMT 时序，以及通过串行引脚解码的标题信息和判决结果 |
| `odd_halfword_pred_test/` | 缓存行对齐的奇数缓存行 32 位循环分支以及由插槽 1 预测的 `jal ra` 调用，偶数跳转至 32 位的奇数目标，跨缓存行和 Sv39 页范围的调用（在出现 `xtval = P + 2` 故障且进行 RAS 检查后，第二个页面被映射，然后重新尝试），奇数 BTB 条目之间重叠的 32 位指令 以及一个 32 位字中的两个压缩分支，它们大多走向相反的方向，此外，Sv39 页面之间还存在固定且交替的间接调用，这些调用的低 32 位地址位都是相同的。案例 6 采用算术方式选择目标。案例 7 则通过交替的条件分支来测量相同的调用。 |
| `opensbi_smoke/` | OpenSBI 启动一个基本的 S 模式加载程序，该程序会检查 SBI 服务、原始的 PMU 事件查询、APLIC 委托、精确的 DBCN 控制台输出以及未对齐的访问操作，包括半精度加载和存储。向量构建还会检查低 BRAM 条件下的掩码处理和整寄存器仿真（在本地仿真中用 `opensbi_smoke_vector_v256` 表示）。使用固定的布局，忽略 `MEM_CONFIG` |
| `pa_dma_test/` | 使用 `FROST_WIDE_DDR_TEST` 实现全端 64 位 MMIO 和连贯的 DMA 传输到高带宽 DDR。检查独占端和超出宽度的别名问题，并检查 2 至 32 GiB 最终缓存行中的所有缓存行。 |
| `pa_nic_mmio_test/` | 全宽 NIC 环式基架构下的 MMIO 读取功能。在 2 到 32 GiB 的范围内，系统会检查对超出最大容量的写入操作的拒绝情况，并同步 RX 基数与 TX 基数，确保两者保持固定不变。 |
| `pa_nic_packet_test/` | 全拓扑高 DDR 网络描述符、一致性网络 DMA 功能，以及使用 `FROST_WIDE_DDR_TEST` 实现 MAC 回环功能 |
| `pa_vm_fetch_test/` | 在 `FROST_WIDE_DDR_TEST` 模式下，对 DDR 内存的较低层与最终层进行取指操作，两者的结果各不相同，即 Sv39 4 KiB 取指操作的结果也有所不同。 |
| `pa_width_test/` | 裸的 CPU 数据、原子操作以及从 1 GiB 到 128 GiB 的 DDR 内存区域中的取指操作。中间的计算复杂度扫描也需要在第一个被排除的地址（`FROST_PA_CHECK_BOUNDARY`）处发生加载访问错误。 |
| `packet_parser/` | 从 MMIO FIFOs 中解析 FIX 消息，按顺序检查所有 32 个标签，以及已填充的字段（包括订单 ID、时间戳和价格），并报告解析所需的时间（以周期为单位） |
| `pause_test/` | Cocotb 的入口需要配置分析计数器，并检查 `pause` 的零阻塞周期以及七种 FENCE 编码下的非零周期。在禁用分析时，独立构建可以跳过这些检查。 |
| `pde_return_hazard/` | 在尾声之前，从 `s1` 计算出的返回值会恢复 `s1`（Linux 中的 `pde_subdir_find` 形态） |
| `perf_off_test/` | 在性能分析功能禁用的情况下，`misa.X` 的值很明确，所有 `mperf*` 的 CSR 值都为零。`mperfsel` 和 `mperfctl` 会忽略写入操作。对 `mperfcount`、`mperfdata` 和 `mperfdatah` 的写入操作会陷入，并会记录下确切的导致此情况的原因、程序计数器值以及指令位信息。`cycle` 和 `instret` 则继续计数。 |
| `ssstateen_test/` | Smstateen/Ssstateen 的复位和 WARL 掩码，M/S/U 通过所有 CSR 写形式进行访问，独立的状态门，AIA 选择器，不存在的 H/高半部分以及被拒绝访问的副作用 |
| `imsic_csr_test/` | Smaia 和 Ssaia 负责选择合法性、间接寄存器、写入意图声明、虚拟待处理别名，以及使用实时中断进行 SEIP 的读取-修改-写入操作。同时，还会处理重大中断的优先级以及每次访问时的 S/U 权限检查。 |
| `imsic_msi_test/` | MSI 的存储采用字节序表示，重复的声明具有更新的较低标识，忽略访问大小、转换访问、传递掩码、阈值、WFI 以及陷入声明 |
| `imsic_aplic_coexist_test/` | 在复位时采用 UART 和 DMA 直接传输方式，同时与机器 MSI、锁定的 MSI 目标以及 APLIC 转发一起使用 |
| `imsic_collision_test/` | 检查 APLIC MSIs 与 IMSIC 声明之间的重叠情况，以及待处理的清除操作，并合并身份信息 |
| `aplic_test/` | APLIC 直接传输，涵盖两个领域、委托、级别声明、阈值、强制中断、机器中断进入以及 32 位访问强制实施 |
| `pm_test/` | U 模式的 Ssnpm 指针掩码：`senvcfg.PMM` 读取 00、10 和 11，并将其值保留在预留的 01 位上，在 Sv39（低半页和高半页）以及 Bare 模式下，对 PMLEN 为 7 和 16 的 U 模式中的存储、加载、AMO、LR/SC 以及 `cbo.zero` 到标记指针进行加载和存储操作，通过不同的标签对指针进行顺序处理。掩蔽故障会报告转换后的地址，有符号指令偏移会跨越保留字段的边界，分片访问会检查上层页面的故障，定时器中断会围绕模式变化，而中断会处理真正的 U 模式存储循环（仿真还需要一个中断等待状态，存储操作被排队在每个 PMLEN 中），委托故障会检查 `stval`，被标记的错误权限检查会设置为只读模式，而超级用户则可以继续访问这些资源。实际上，处于 S 模式下的访问仍然可以正常进行。此外，被标记的非连续/输入映射仍然能够保留数据，并且会报告经过转换后的原子错误地址。S、M、MXR 以及取指状态保持不变，其中，`misa.V` 是已设置好的值（采用 `pm_test_v256` 配置时，需要依赖 `VEC_VLEN=256` 的配置），这些值被标记为 `vle64.v`、`vse64.v`、`vlse64.v`， `vluxei32.v` 和 `vle32ff.v` 在 U 模式下运行，并且在 Sv39 和 Bare 条件下使用 MPRV：通过两个标签，第一页和页面边界都会受到影响，如果第二页或某个元素出现故障，`vstart` 会报告该故障，`mtval`（或委托的 `stval`）也会受到影响，`vle32ff.v` 则会在出现故障的元素处对 `vl` 进行修剪。如果没有 `misa.V`，则跳过向量部分 |
| `pma_fault_test/` | 取指、加载、存储、AMO 和 LR 在物理映射之外的访问故障（包括低 BRAM 代码区域上方的取指以及设备象限间隙中的加载和存储），以及 AMO、LR 和 SC 到设备寄存器的访问故障，其精确的 `mepc` 和 `mtval` 值如下。在设备窗口内没有寄存器的偏移值读取为零，且存储的数据会丢失，因为无法访问相邻的寄存器。 |
| `print_clock_speed/` | 打印构建设置 `FPGA_CPU_CLK_FREQ`。测试平台会在通过标记之前检查 UART 频率线是否准确。 |
| `probe_zero_twin/` | 在第二个 `cbo.zero` 记录等待时，清理上层存储的加载内容，然后检查整个 64 字节的存储块、相邻的存储单元以及之前存储的三个数据项 |
| `ptw_bus_fault_test/` | 在一级和零级页表中注入 DDR 读取错误，并检查确切的故障原因、虚拟地址，以及修复后的恢复情况。 |
| `bus_error_test/` | 利用模拟的 DDR 读取错误来检测取指、未对齐的页表遍历以及向量页表遍历，同时还会检查 L2 预取错误计数器以及后续的需求故障 |
| `ptw_coherence_test/` | Sv39 的存储必须查看那些已经耗尽但仍然处于 L1D 中的脏状态的页表存储，且不包含 `sfence.vma` |
| `ptw_recovery_test/` | 采用推测性分支，并丢弃 `sfence.vma` 中的推测性页表遍历操作，这些操作会在不同的分辨率周期中进行 |
| `raytrace/` | 在 64 位定点运算中使用的光线追踪算法，演示镜像的第一个程序（一个日落场景，包含一种有光泽的红色和一种有光泽的蓝色球体，使用 `scene_sunset.inc` 格式，8 位颜色通道）：先进行粗略的渲染，然后将每一行像素数据发送到 UART，并对比帧的 CRC-32 值与主机上计算出的 `host_reference.c` 值，使用 `RAYTRACE_SIZE=small`（24x12，默认设置）或 `full`（76x44） |
| `ras_repair_bench/` | 冲刷修复：一个被误预测的分支，其错误路径会返回后调用，从而覆盖正确路径返回所需的条目，校准后的冲刷次数必须保持在控制寄存器（`PERF_COUNTERS=1`）的 25 个周期以上。 Cocotb 会观察被覆盖的插槽，并在恢复过程中检查保存的链接、堆栈指针以及深度。 |
| `bpred_probe/` | 前端预测探测：在调用重定向后，第一个取指数据包中出现的不准确预测（`mhpmcounter4`）以及需要返回或跳转的情况，一个条件分支 2，一个跳过表格的跳转（间接目标预测器），以及一个与之前的分支相关的跳转。每个首次数据包调用阶段会检查 256 次调用的指令计数，并最多允许 32 次未命中，包括预热阶段。 |
| `mispen_probe/` | 报告周期、已退休的指令以及针对不同分支、跳转、调用和返回目标的误预测情况，包括较早的间接转移操作。 Cocotb 会检查所有 30 行的数据，以判断循环和指令的进度。与可预测的情况相比，它会出现更多具有不同结果的条件性失败情况。 |
| `pd_itt_slot2/` | 一个未被使用的槽 1 重定向操作会保留其跳转路径，并通过训练有素的间接调用在第二个被终止的槽中进行处理。会检查 1,000 次调用以及每一个返回地址。 |
| `bpred_trap_pair_test/` | 在 `ebreak`、`c.ebreak`、`ecall`、`mret`、`sret`、`dret` 这些分支点进行取指配对和分支预测，对陷入的 `wfi` 进行处理，并对两个半字位置、两个指令顺序以及 ITTAGE 和 TAGE 命中情况进行压缩和 32 位编码处理，验证没有发生虚假的 ITLB 访问，并且捕获的异常元数据准确无误。 `satp` 会围绕每个探测进行写入操作，同时清除两个 BTB |
| `fefuzz/` | 前端模糊测试工具：`fe_gen.py` 为 `FE_SEED` 编写了一个程序（大约涉及 `FE_TARGET` 次操作），该程序包含条件分支、直接调用与间接调用、跳转表、返回语句以及循环结构，这些元素都以混合的编码方式和对齐方式呈现，同时还需要包含程序必须返回的签名信息。真正的测试平台会检查 UART 报告的种子值，并统计生成代码中出现的预测错误、重定向以及提前恢复的情况，这些都在每次启动时都会被统计。 |
| `ras_slot_bench/` | 通过取指和返回在指令包的任意一个 slot 中进行冲刷预测，并通过 12、16 和 24 个嵌套调用的链条进行验证，通过冲刷恢复周期进行检查（分析计数器 3，强制返回重定向必须首先进行，`PERF_COUNTERS=1`）。控制和四个槽位阶段（每阶段 200 对）的总周期数必须少于 50 个，而 12 个和 16 个调用链（每个 32 次迭代）的总周期数必须少于 16 个。在 24 次调用的链中，每次调用都会覆盖返回栈中的 8 个条目，因此总数至少应为 256，每个调用对应一个周期，且数值应低于 272。 |
| `ras_stress_test/` | 回信地址堆栈压力测试：包含调用、分支、函数指针，对内存/调用次数进行校验，并针对固定 CRC 进行两次 50 次迭代的校验。 |
| `ras_test/` | 回信地址栈：深度嵌套、溢出与下溢、协程交换、压缩回信方式，以及半字偏移处的调用 |
| `restore_window_stress/` | 定时器中断在 800 次 Linux 风格的 M 模式异常返回中发生，在 `csrci` 和 `mret` 之间无法触发任何异常。仿真允许在冷状态下的 DDR 下进行 3M 次循环，以恢复延迟。 |
| `riscv_tests/` | 基于测试构建的向上流 riscv-tests ISA 套件，使用 `TEST_SRC` 构建（包括 DDR p Svnapot 适配器），以及使用 `Makefile.bench` 构建的基准测试，同时还会为 `tests/test_riscv_vector_tests.py --rtl` 构建生成的 riscv-vector-tests |
| `riscv_torture/` | 使用 `TEST_SRC` 构建的随机程序，并针对寄存器、浮点状态以及最终数据进行 Spike 检测。分页运行探测到不同的 Sv39 别名。 |
| `rv64_amo_test/` | 双字 AMO、LR.D/SC.D 以及位于双字单元上的字 AMO，包括适用于有符号和无符号最小/最大运算的操作数顺序，并支持 64 位回读功能 |
| `rv64_smoke/` | 最小的 RV64I 程序：W 形操作、6 位位移量以及 64 位加载和存储 |
| `satp_drain_test/` | 在 `satp` 或 `mstatus` 写入操作之前进行的存储操作必须在该写入操作退休之前完成，并清空流水线。 |
| `sum_toggle_test/` | 检查每个 SUM 和 MXR 故障的原因、物理地址和虚拟地址，验证切换活动位是否能保留驻留的 TLB 条目，并报告切换成本。 |
| `asid_test/` | S 模式 `satp.ASID`，全局页，SFENCE.VMA 与驻留的 TLB 条目之间的关联，以及立即的 `Svvptc` 无效到有效的叶 PTE 存储，这些存储会在下一个指令中被取指，而取指操作是在仅重试的处理器下进行的：两个地址空间为同一个 VA 保留独立的条目，当这两个地址空间都处于驻留状态时，上下文切换不会生效，全局页面为每一个 ASID 提供服务，每个 SFENCE.VMA 形式会刷新那些特权规范名称，而 ASIDLEN 的汇报方式与 Linux 的探测方式一致。该交换机还用 ADDI 替换了经过训练的非返回 JALR，且操作发生在相同的虚拟 PC 上。页表遍历包括地址空间切换或页无效化，每个窗口进入和离开代码页时都会使用 SRET，因此没有间接跳转操作在其内部进行，而间接目标预测器的功率上升内容也无法增加页表遍历的次数。 |
| `svinval_test/` | 使用 `sinval.vma` 进行选择性取指，并通过 `sfence.w.inval`/`sfence.inval.ir` 对驻存 DTLB 和 ITLB 条目进行批量 PTE 更新，在多次取指过程中对 ITLB 进行遍历计数，并对驻存代码页进行零遍历检查，在保持两种栅栏形式合法性的同时，使用 `mstatus.TVM` 触发 `sinval.vma` 异常，处理 U 模式异常，以及保留的寄存器字段 |
| `served_window_resteer/` | 一个由 BTB 预测的循环分支指向上半部分的目标，`served_window_resteer_fetch_fuzz` 使用未缓存的 Normal 获取方式，并且在每次复位运行时都需要 AXI 延迟和预测目标等待时间，同时需要在 2,000 次迭代中进行计数/求和检查。IF 阶段的测试平台明确检查了陈旧窗口的拒绝处理以及重试机制。 |
| `slot2_fault_test/` | 在取指对中的第二条指令上发生取指错误，该指令的字节中包含了一个 NOP 指令，此时必须在该指令处陷入，且 `mepc` 和 `mtval` 的值必须精确一致。 |
| `slot2_tage_bench/` | 在第二个指令包插槽中，对历史相关的条件分支进行统计，统计 3:1 未命中与 3:1 命中 4 步周期的情况，同时检查已退休分支以及双向中的未命中情况。强制返回重定向必须在低未命中阶段之前推进 `mhpmcounter4` |
| `smc_fencei_test/` | 在存储到存储的间隙中，具有 `fence.i` 的自修改代码，适用于热和冷 L1D 环境，以及紧密循环 |
| `smc_predict_test/` | 一个 `ret`，一个直接跳转，一个非返回间接跳转，以及一个始终被取走的 `beq`，这些都被训练过，然后被重新写为 `addi`。在 `fence.i` 之后，它们不得遵循旧的预测。该驱动程序默认从低级别的 BRAM 运行，并将重新写入的目标缓冲区缓存到 DDR 中（需要支持 DDR 的目标）。 |
| `smc_stale_test/` | 在较早的 L2 副本上，L1D 中较旧的脏重写代码在 `fence.i` 之后运行 |
| `smc_torture/` | 在训练有素的预测器下进行随机代码变异：首先训练 DDR 中的叶函数，然后将其修补到位或重新生成新的布局。每次执行 `fence.i` 后，解释器会检查这些代码，`-DSMC_SEED=<n>` 则会改变数据流。 |
| `smode_test/` | S 模式：委托、`sret`、M 和 S 中的 TSR/TVM/TW、`fence.i` 在 S 和 U 中、监督者 CSRs、计数器权限、CSR 的存在性（包括 M、S 和 U 中所有十个缺席触发器和上下文 CSRs 的六种 CSR 形式）、可写入的机器 HPM 计数器 3、仅为零的计数器 31、用户别名权限以及中断 |
| `spanning_test/` | 跨越取指字边界的 32 位指令 |
| `split_fetch_stall_test/` | S 模式循环从一页的最后一个字开始，一直延续到下一页的起始位置。其中，一部分数据存储在低成本的 BRAM 中，另一部分数据则存储在高速的 DDR 内存中。这种循环可以在两个方向上发生。取指队列在交叉点处因指令数量过多而满了，每个循环必须以精确的数量结束 |
| `sprintf_test/` | 344 `sprintf` 和 `snprintf` 检查输出、返回值、截断、缓冲区保护以及 `%n` 存储。某些浮点运算的校验允许一个字符与另一个字符相差一个单位。仿真预算为 2 百万个周期。 |
| `sstc_test/` | Sstc：通过 `stimecmp` 实现的 `menvcfg.STCE`、`stimecmp` 访问规则，以及 S 模式定时器中断，此外，还有可写入的 `menvcfg` 和 `senvcfg` 位。 |
| `hpm_perf_event_test/` | 在 `mhpmcounter3` 至 `10` 区间内的性能分析事件：代码 `0x100 + index` 在 `PERF_COUNTERS=1` 区域内的性能分析计数器与【MINH】过滤后的结果相匹配，不可选代码读取的值为零，而如果没有计数器，则读取的值也为零，且不会进行任何计数。 |
| `sscofpmf_test/` | Sscofpmf：`mhpmevent` 字段用于记录 OF/MINH/SINH/UINH 操作，`mip.LCOFIP` 字段用于记录计数器的值，LCOFI 数据被带入 M 阶段并委托给 S 阶段处理，`scountovf` 字段用于按 `mcounteren` 进行过滤，指令和周期的数量统计按权限进行划分，`mip` 字段用于处理待清除的竞争状态，`sip` 字段用于处理中断优先级，该优先级是通过启用待处理的 SSI 来确定的，具体通过 `mie`/`sie` 字段实现。 |
| `sstvala_fault_test/` | 针对来自故障总线的响应中的访问故障的 Sstvala（注册表使一条 DDR 线路产生 SLVERR 响应）：双字、字和字节加载、LR 和 AMO、未对齐的加载由未对齐访问引擎处理，从线路中取指，以及一条指令的第二个半字以 M、S 和 U 表示，包括委托的和非委托的，在虚拟地址与物理地址不同的位置，即 bare 和 through Sv39 处，每个位置都有明确的原因，`xepc` 和 `mtval` 或 `stval`。测试平台提供了预期的 `MISALIGNED_HW` 设置。包括探测设备在内，有 34 个案例需要运行时配备发动机，而 28 个案例则不需要配备发动机。 |
| `sstvala_test/` | Sstvala：M、S 和 U 中的每一个非法指令源，无论是委托的还是非委托的，都将错误指令的位写入 `mtval` 或 `stval`（压缩指令的 16 位零扩展形式），其中包括取指对中的第二个指令、跨越行或页面边界的指令，以及因误预测分支而到达的指令。 |
| `store_fill_bench/` | 循环次数、`mhpmcounter7` L1D 权限未命中，以及 `mhpmcounter8` 存储-队列已满的停顿次数，用于写入 64 KiB 的冷缓存和 L2 中驻留的 DDR 缓存，`memset`（`sd` 和 `sw`）、48 字节的局部缓存行、`memcpy`（`8x ld` 然后是 `8x sd`）、交错加载 `memcpy_ld`，以及 `cbo.zero` 流，之后检查已写入的字节和已知的背景信息，每次处理时打印一行 `FROST_STORE_BENCH` 信息。这些周期包括内核的最终存储清理机制。L2 准备阶段会两次读取 256 KiB 逐出区域的每个 32 KiB 缓存行，通过重复利用这些缓存行来加速逐出操作，同时保留目标在 L2 中的状态，源数据的复制则单独进行。所有准备工作都保持在周期间隔之外。cocotb 测试支持 `STORE_BENCH_CHECK_RESIDENCY` 和性能分析计数器：在每次 L2 循环中，对目标进行探测时至少需要 95% 的 L1D 缺失和 95% 的 L2 命中，然后重复逐出过程，直到测量到合适的内核为止。 |
| `strings_test/` | `string.h`、`ctype.h` 和 `stdlib.h` 函数，以及位于块边缘的 `memcpy` 和 `memset`，每个源/目标偏移量从 0 到 7 时都会使用防护字节（`tests/test_libc_memcpy.py` 在 Spike 模式下对从 0 到 80 的所有长度以及 1,048,113 的所有长度执行相同的检查）。 |
| `svnapot_test/` | Svnapot：在 64 KiB 范围内进行加载、存储和 AMO 操作，测量二级 TLB 的驻留时间，所有保留的 0 级 N 编码、超级页和指针，每页的重新映射，Svade 和 RSW 的保留，在 4 KiB 和 64 KiB 的边界处将加载、存储和取指分开处理，并使用上页陷入值，NC/IO NAPOT 别名 |
| `svpbmt_test/` | Svpbmt：PBMTE 和保留的 PTE 错误、NC 和 IO 一致性以及混合视图排序、U 模式数据访问、4 KiB/2 MiB/1 GiB 的分配、原子/零/取指访问错误、TLB 属性保留、别名 PMA 保护，以及在清除 PBMTE 后的 `sfence.vma`。 `svpbmt_test_2g` 变体以 2 GiB 运行，其别名超过 4 GiB，并且会检查 DDR 两端的所有尺寸的 NC 和 IO 页面，包括 PMA 覆盖、拒绝离开、页面权限优先级以及设备 PBMT，`svpbmt_bus_error` 则会注入别名读取和写入错误，并检查陷入值中的原始虚拟地址。 |
| `svpbmt_cmo_test/` | 通过 Svpbmt 处理：`cbo.inval`、`cbo.clean` 和 `cbo.flush` 通过缓存行、非缓存操作以及 DDR 缓存行的 IO 映射来执行。其中，缓存行中的脏数据需要退休处理，且不会引发陷入现象，在它们完成之前，需要将缓存行写入 DDR 进行冲刷和清理（每个 CBO 的窗口都会与 DDR 模型进行比对），并确保在每个视图中都能保留数据。 Inval 什么都不写，所有的视图都只是读取 DDR 的基准数据，或者以 `CBO_INVAL_AS_FLUSH` 模式进行刷新处理，在存储之后，再有一个 CBO，就会进入下一个可缓存的加载阶段。 `EXPECT_CBIE` 选择预期的策略并读取回读结果（默认值为 3，仅冲刷时为 1）。每个操作码都位于加载操作之前，且在这九对 PMA、NC 和 IO 映射之间没有任何中断间隔，九个逐出窗口会检查被标记的 DDR 字、 strobes、地址、响应以及重新加载后的所有八个字。 |
| `sysreset_test/` | 无效的键、字节写入以及相邻的写入会使内核继续运行，字和半字复位请求会重新启动程序，同时复位 `mscratch` 以及 `mtimecmp` 的每一半，并且能在复位过程中保留其 BRAM 标记，每次加载映像都会清除该标记 |
| `tick_torture/` | CLINT 计时器在 DDR 流量下的重新启动和丢失时钟检测，要求计时器在 `wfi` 之后唤醒，并独立检查 DDR 的减少情况。 |
| `timer_replay_test/` | 定时器中断与连贯的 DMA 加载同时发生，导致存储操作被延迟 |
| `tomasulo_perf/` | 加载/AMO 循环的依赖型和独立型整数及浮点指令链的 IPC，`-DTOMASULO_PERF_ENABLE_PROFILE=1` 会汇总性能计数器报告，如果头部加载计数器拆分后的总和与预留计数器读取的值不一致，则会导致运行失败。仿真允许对所有 14 个基准测试进行 750,000 次循环测试，并生成报告。 |
| `tomasulo_test/` | RAW/WAR/WAW 安全机制、寄存器重命名以及乱序执行，支持全宽整数结果、精确的 FP64 位运算，并具备异常标志功能 |
| `trap_s2l_fwd/` | 存储到缓存的 DDR 中的数据，必须对后续的加载操作可见（Linux `handle_exception` 模式） |
| `uart_burst/` | 连续将数据存储到空闲的发送器中。测试平台在写入端口和串行 TX 上需要完全相同的 23 个字节的数据。 |
| `uart_echo/` | 使用 `echo`、`hex` 和 `count` 命令进行交互式 UART 接收演示 |
| `umode_test/` | 检查 U 模式的特权、原因、PC 值以及陷入值 `ecall`，计时器抢占、非法的 CSR 以及 `mret` 的访问，`mcounteren` 的门控操作 |
| `vm_test/` | 通过 MPRV 进行 Sv39 数据转换：页面大小、权限、Svade、损坏的 PTE、`sfence.vma`、原子操作、MMIO，以及在同一未映射设备地址上进行精确存储，在 Bare 模式和 Sv39 模式下均适用 |
| `wfi_drain_mepc_test/` | 当缓存存储被清空时，位于 `wfi` 的定时器中断必须使 `mepc` 的值超过 `wfi` 的值。 |
| `wfi_lost_tick/` | Linux 空闲循环（`wfi`，伴随 MIE 的切换以及 CLINT 的重新加载）必须确保不会丢失计时器计数，24 到 535 个周期的截止时间覆盖立即重新进入循环以及在 AXI 处理程序访问后返回的过程。 |
| `wfi_mepc_test/` | `wfi` 处的定时器中断必须将 `mepc` 设置为下一条指令的值 |
| `wfi_seed_recovery/` | 较早的 WFI 直接持有 JAL，而其冲刷后的 WFI 则位于 ROB 中。测试平台唤醒较早的 WFI，并检查在较晚的 WFI 进行冲刷时，中断恢复后的 PC 是否仍然持有 JAL 目标。 |
| `walk_past_test/` | 重叠的奇数指令与偶数指令的起始，能够在 BTB 训练后保持一个非幂等性的后续结果，以及其后续的“空执行”情况。 |
| `window_skip_repro/` | 在分支训练后，当取指结果不是取指结果时，取指不得跳过空指针窗口，所有 6,000 次取指都在 4M 周期的仿真预算下运行（在取指延迟模糊处理下为 8M 周期） |
| `writecount_probe/` | 在 Linux 的 `i_writecount` 序列中，`lr.w` 对两个双字半部分进行符号扩展操作，其中 `sc.w` 和 `amoadd.w` 也参与其中。 |
| `zawrs_test/` | Zawrs：在 M、S 和 U 中，`wrs.nto`/`wrs.sto`，围绕 `wrs.nto` 的 `mstatus.TW`、LR/SC，以及 Linux 中的 `__cmpwait` 循环 |
| `zfh_test/` | 每一条 Zfh 算术、比较、分类和转换指令，以及 Zfa 半精度形式。结果、NaN 框和标志与 literals（特殊值、次正常值、平局、饱和值、损坏的框以及所有 32 个 `fli.h` 常量）进行比较，同时与双精度算术结果进行比较，这些结果在五种舍入模式下会进行一次半舍入处理。依赖的半精度、单精度、双精度和整精度操作可以连续运行，并且可以匹配那些一次只运行一次的相同操作。 |
| `zicbop_test/` | Zicbop：`prefetch.i/r/w`（ORI，其中 `rd` = x0）在 M、S 和 U 状态下退休，无需进行任何异常处理，且状态也不会发生变化。适用于空地址、设备地址、超出 DDR 地址、非规范地址、未映射地址以及仅适用于主管程序地址的情况。 |
| `zihpm_test/` | Zihpm：`hpmcounter3`..`31` 权限控制由 `mcounteren`/`scounteren` 在 M、S 和 U 中执行，适用于 `mhpmcounter` 的阴影部分，仅适用于 M 和零计数器。 |
