# 原生 RTL 仿真

`hw/sim/native` 将完整的 `frost` SystemVerilog SoC 从 [`hw/rtl/frost.f`](../../rtl/frost.f) 编译成独立的 C++ Verilator 可执行文件（`frost-native`），且仿真循环中不包含 Python 或 VPI 层。

`frost-native` 以 [`tests/Makefile`](../../../tests/Makefile) 的默认参数实例化 `frost`：双发射无序的 RV64GCB 处理器、指令和数据 MMU、L0 加载-队列缓存、一致性 L1 指令和数据缓存、共享的 L2 归属节点、256 KiB 的片上 BRAM、行为级 AXI 内存模型、UART、CLINT 定时器、APLIC 和 IMSIC 中断控制器，内存错误单元，以及万兆以太网子系统。 [`main.cpp`](main.cpp) 将空闲端口和复位同步器初始化为与 [`verif/cocotb_tests/test_real_program.py`](../../../verif/cocotb_tests/test_real_program.py) 中的 `prepare_program_start` 匹配，在时间零点通过 RTL `$readmemh` 模块加载编译好的 `sw.mem`、`sw64.mem` 和 `sw_ddr.mem` 镜像，驱动时钟和冷复位序列，并将 UART 字节写入标准输出，由 CPU 负责生成这些字节。

[`frost_native.vlt`](frost_native.vlt) 仅暴露 [`main.cpp`](main.cpp) 可以访问的内部信号：CPU UART 写选通和字节、三个复位同步器寄存器、重排序缓冲区的指令退休日志文件描述符、NIC 访问和复位信号、`--stats` 的四个只读活动信号，以及 `--regions` 的两个只读重排序缓冲区头部 PC 信号。将架构的其余部分保持在内部，可以让 Verilator 在 C++地址转换单元之间直接处理组合逻辑和顺序逻辑，而无需使用 VPI 信号表。

在完整的 CI 运行过程中，`test-native` 使用 `g++`（`FROST_NATIVE_CXX=g++`）来构建原生运行环境，并比较 BRAM 和 DDR 的 `hello_world` 性能，同时对比 BRAM CoreMark 与未指定种子的 `clang++` 版本的 cocotb 运行结果。该工具通过 SHA-256 算法比较三种不同的内存映像，同时测量指令退休次数、CoreMark 得分以及 CPU 在 Run 1 中每字节的写入次数。此外，该工具还会检查程序的 verdict 和 summary。这些检查并不针对单个指令退休事件进行比较，也不确定最后一个串行位何时离开了 TX 引脚。 `test-demo-image` 负责构建并运行打包的演示容器。完整的本地套件会添加 DDR CoreMark 指标，并支持使用 BRAM 和 DDR 镜像进行缓存层的 `hello_world` 检查点重放。详情请参阅 [验证与可移植性](#verification-and-portability)。

[`tests/Makefile`](../../../tests/Makefile) (`TOPLEVEL=frost`) 和 `hw/sim/native/Makefile` (`ASSERTIONS=1`, 默认值) 都会通过 `--assert +define+FROST_SIM_ASSERTIONS` 来构建 [`hw/sim/sim_assertions.cpp`](../sim_assertions.cpp)。Cocotb 在启动时会使用 `+verilator+noassert`，并在复位后启用断言功能。而原生运行器在模型构建之前会禁用断言功能。冷启动时，在 `i_clk` 的第 18 个上升沿（从 0 计数时为第 17 个）之后启用断言。这是 `i_clk_div4` 的第 5 个上升沿，也是上电复位释放后的第 3 个上升沿。原生运行器使用 `--no-assert` 或 `+verilator+noassert` 时始终禁用断言。

这两种全芯片构建方式都使用 `+define+FROST_DDR_SOC` 来将 [`ddr_line_monitor.sv`](../ddr_line_monitor.sv) 绑定到 `soc_top`。在内存模型丢弃这些信号之前，它会检查完整的 DDR 请求，包括 WLAST、AxSIZE 和 AxBURST。

在多线程构建过程中，这两个 Makefile 还会运行 [`hw/sim/fix_verilator_mtask_ids.py`](../fix_verilator_mtask_ids.py)，以将每个以 0 为基数的 `*_mtaskK` 图的 `Verilated::mtaskId(K)` 调用次数，依次递增至以 1 为基数的 ID（`K + 1`），从而将 `mtask0` 排除在哨兵 `0`（“任何 mtask 之外”）之外，在 `VerilatedThreadMsgQueue::post()` 中保持不变。 `frost-native` 本身不受 `$stop` 死锁的影响，因为 [`main.cpp`](main.cpp) 会设置 `VerilatedContext::fatalOnError(false)`，所以 `vl_stop()` 永远不会调用 `vl_fatal()`、`runExitCallbacks()` 或 `threadPoolShutdown()`，`hw/sim/native/Makefile` 仍然会执行该操作，因此两种多线程流程都会统一处理 `mtask0`，即使该设置发生变化，系统仍然安全。

`frost` 顶层架构与 [`tests/Makefile`](../../../tests/Makefile) 和 [`tests/test_run_cocotb.py`](../../../tests/test_run_cocotb.py) 相比，剩余的构建和运行时差异：

- `hw/sim/native/Makefile` 构建了一个 C++ 可执行文件（`--cc`、`--exe`、`--MMD`、`-o frost-native`），其中将 `main.cpp` 与 `hw/sim/sim_assertions.cpp` 链接在一起，同时在 [`frost_native.vlt`](frost_native.vlt) 中实现了选择性信号可见性，并且内置了指令退休功能。`tests/Makefile` 则使用 `verilator.cpp`、`hw/sim/sim_assertions.cpp`、`-lcocotbvpi_verilator`、`+define+FROST_NO_RETIRE_TRACE`（除非 `FROST_RETIRE_TRACE=1`）以及 [`frost_cocotb_visibility.vlt`](../frost_cocotb_visibility.vlt) 和 `-fico-change-detect` 来构建 `--vpi -o Vtop`（在切换覆盖率时则使用 `--public-flat-rw`），探测工具，或称为 `FROST_FULL_VISIBILITY=1` 被选中了。
- `hw/sim/native/Makefile` 将 `-O3` 传递给 Verilator，而 `tests/Makefile` 则让 Verilator 保持在默认的 HDL 优化级别。
- 当 `THREADS` 超过一时，`hw/sim/native/Makefile` 会传递 `--threads $(THREADS)` 的值，并加上 `-Wno-UNOPTTHREADS` 的值。在 `tests/Makefile` 中，选择性可见性 `frost` 在没有波形或覆盖率限制 `FROST_VERILATOR_THREADS` 的情况下构建，在 `NUMBER_OF_CPU_CORES` 和可用的 CPU 上。当有效计数超过一时，这个 Makefile 会传递这两个标志。使用 `WAVES=1` 或 `FROST_COVERAGE=1` 时，它使用一个仿真线程。
- `ASSERTIONS=1`（默认值）通过传递 `--assert +define+FROST_SIM_ASSERTIONS` 与 `tests/Makefile` 匹配，设置 `ASSERTIONS=0` 则省略了这两个标志位，并禁用整个运行过程中的运行时断言，而 `tests/Makefile` 则始终将 `TOPLEVEL=frost` 编译进去，并在 `COCOTB_PLUSARGS` 中传递 `+verilator+noassert` 以进行初始启动。
- 当 `SAVABLE=1`、`hw/sim/native/Makefile` 通过 `--savable`，并包含 [`checkpoint_serializers.h`](checkpoint_serializers.h) 与 `-FI` 时。头部提供了 Verilator 5.054 队列和宽元素所需的流操作符。检查点保留了待处理的 AXI 监控事务以及桥接检查器的可选稀疏内存历史记录。
- 当 `hw/sim/native/Makefile` 处于 `PATH` 状态时，默认会切换到 `clang++` 状态，在其他情况下则会回退到 `g++` 状态。 `FROST_NATIVE_CXX=g++` 是可以在 `scripts/frost.py` 和 `make` 之间进行回滚的临时机制，直接通过命令行传递的 `make CXX=g++` 会覆盖继承来的 `FROST_NATIVE_CXX`（除非在命令行中也传递了非空的 `FROST_NATIVE_CXX`），而当 `FROST_NATIVE_CXX` 未设置或为空时，环境变量 `CXX=g++` 会生效，且不会被 `scripts/frost.py` 转发。它传递 `-CFLAGS`（`-march=native`，或者当 `PORTABLE=1`、`-std=c++17`、`-DFROST_COMPILED_THREADS` 被定义，并且在使用 Clang 时为 `-Wno-unknown-warning-option -Wno-parentheses-equality` 时，则为 `-march=x86-64`），保留 `-Wall -Wextra`，同时 Verilator 的警告选项严格限制在 `main.o` 和 `sim_assertions.o` 上（Verilator 的包含路径被重写为 `-isystem`），以 `OPT_FAST=-O3`、`OPT_SLOW=-O0` 的方式编译 `Vtop.mk` 以及 `OPT_GLOBAL=-O2`（加上使用 Clang 时 Clang 的 `-include-pch` 和 `.gch` PCH 设置），并在 `STATIC_RUNTIME=1` 时静态链接 `libstdc++`、`libgcc` 和 `libatomic`。
- 一种 `frost-native` 实现方式在多个应用中使用 `tests/Makefile` 的默认参数，而 `tests/test_run_cocotb.py` 中的 `hello_world` 条目会传递 `-GCLK_FREQ_HZ=3686400` 以检查串行 TX 引脚的时序。
- `frost-native` 在仿真时刻零通过 RTL 的 `$readmemh` 初始化块加载 `sw.mem`、`sw64.mem` 和 `sw_ddr.mem`。主时钟第 0 个上升沿后置位 `i_power_on_rst`，第 7 个上升沿后清零，第 19 个上升沿后拉高 `i_rst_n`。热启动时，第一个上升沿安排 `i_rst_n` 进入复位有效状态，随后的 20 个上升沿均采样到低电平。复位时钟持续在 boots 之间运行。程序 boots 保持外部 `i_ddr_axi_rst_n` 为高电平。行为级 DDR 模型使用系统复位。当以 `RANDOM_START=1` 构建时，[`frost_native_random_start.vlt`](frost_native_random_start.vlt) 会暴露 `tdp_bram_dc_byte_en.sim_load_image` 和 `axi_behavioral_memory.sim_load_image`，因此 [`main.cpp`](main.cpp) 在冷复位写入在第 18 个上升沿消失后重新加载 `sw64.mem` 和 `sw_ddr.mem`。它还显示了指令存储器的各个存储库以及 `imem_predecode.init_mem`，以及从 `sw.mem` 获取的镜像。第一次评估会针对每个时钟周期的处理过程在随机寄存器中执行，因此可以在每个奇偶校验中存储一个随机的编程写入。`main.cpp` 则在同一边再次从该镜像中复制每一行数据。这样一来，就与 [`verif/cocotb_tests/test_real_program.py`](../../../verif/cocotb_tests/test_real_program.py) 中的 `load_program_images` 相匹配了。相同的可见性文件会暴露出仅在仿真阶段使用的断言探测，这些探测位于缓存层的 NIC 引擎和 DMA 桥上。共同的可见性文件则会暴露出 SoC 复位请求以及 DMA 前端的复位历史记录。 Cocotb 自行执行冷复位操作，并使用 `sim_load_image` 和 Python 指令-内存预解码加载器来加载内存。
- 复位会保持 NIC 的 MAC 时钟以及时钟确认输入处于低状态。复位后产生的 `soc.nic_access_q` 脉冲会立即导致启动失败，即使在 UART 观察窗口期间也是如此。需要 MAC 时钟的程序应使用带有 `FROST_NIC_MAC_CLOCKS=1` 的 cocotb。复位操作使时钟输入变为高电平，并且每 2,625 皮秒同时切换 TX 和 RX 信号。在缓存层上，复位操作和程序启动会在冷启动稳定后清除 `nic.u_front.reset_seen_q`，并检查系统复位请求。在释放之前，前端必须看到复位操作，即使随机初始化功能已关闭。复位操作会保留已保存的历史记录。
- 默认情况下（`RANDOM_START=0`、`RUNTIME_DDR=0`），`frost-native` 会省略 `+define+FROST_RUNTIME_DDR` 和 `+define+FROST_RANDOM_START`，从而在执行阶段（`DDR_MODEL_LATENCY=80`）固定 AXI 内存模型的时间行为，并采用确定性的启动状态（与未经过滤的本地 cocotb 运行相匹配）。而 `tests/Makefile` 则通过 `TOPLEVEL=frost` 与 `+define+FROST_RUNTIME_DDR` 进行编译，从而使 cocotb 能够传递每任务 DDR 时间参数（`+DDR_MODEL_LATENCY`、`+DDR_MODEL_LATENCY_JITTER`、`+DDR_MODEL_REORDER`），独立通道相位、请求停顿以及响应调度。 CI cocotb jobs 从 `FROST_DDR_MODEL_SEED` 和 `FROST_RANDOM_START_SEED` 中获取每作业的内存时序和启动种子值。设置 `RANDOM_START=1` 可以添加 `--x-assign unique --x-initial unique --x-initial-edge +define+FROST_RANDOM_START`，使用 `_r1` 为模型目录添加标签，在模型构建前默认设置 `VerilatedContext::randReset(2)`，并接受 `+verilator+rand+reset+<0|1|2>` / `+verilator+seed+<N>`（或通过 `make run` 的 `FROST_RANDOM_START_SEED` / `FROST_RANDOM_START_VERILATOR_SEED`）作为种子值，而无需重新编译。两位参赛者向 Verilator 传递了一个空实例名称。该范围名称为随机化寄存器的初始值提供了依据，其中包括可以更新第一边缘上表格的预测器写入控制。设置 `RUNTIME_DDR=1` 会添加 `+define+FROST_RUNTIME_DDR`，用 `_d1` 标记模型目录，并传递运行时 DDR 时序/附加参数(`FROST_DDR_TIMING_ARGS`、`FROST_DDR_PROFILE_ARGS` 或单独的 `+ddr_*` 设置)。在传递任何单个变量 `DDR_MODEL_STRESS`、`DDR_MODEL_MAX_STALL`、`DDR_MODEL_WATCHDOG` 或 `DDR_MODEL_SEED_*` 时，如果 `RUNTIME_DDR` 未被设置，则会启用相同的运行时 DDR 模式。而如果在传递 `RUNTIME_DDR=0` 时同时传递这些单独的运行时 DDR 参数，则会被 Make 拒绝。 `DDR_MODEL_LATENCY`（默认值为 `80`）始终作为无符号的 ASCII 十进制整数在 `0..65535` 中无条件验证，即使 `DDR_MODEL_LATENCY_JITTER` 和 `DDR_MODEL_REORDER` 未设置时也是如此。GNU Make 的命令行解析器会在将值传递给 Makefile 之前去除 `=` 之后的空白字符，而环境变量则保留空白字符，因此不会被接受。设置 `DDR_MODEL_LATENCY_JITTER` 或 `DDR_MODEL_REORDER` 会附加相应的 `-G` 详细说明，并强制执行 16 位的总延迟限制（`DDR_MODEL_LATENCY + DDR_MODEL_LATENCY_JITTER + 7*DDR_MODEL_REORDER <= 65535`）。当 `+define+FROST_RUNTIME_DDR` 被启用时，使用 `--uart-out` 捕获 UART 字节，这样内存模型的启动 `$display` 行会与 UART 输出分离。生成的向量运行程序（`tests/rvv_simulator.py`）会添加 `+define+FROST_RUNTIME_DDR` 到 `FROST_VERILATOR_EXTRA_ARGS`，因此共享的可执行文件在启动时会接受这三个时间参数，同时保留原生通道的默认设置以及 `--uart-out` 的捕获功能。

<a id="running-applications"></a>

## 运行应用程序

从仓库根目录开始，[`scripts/frost.py`](../../../scripts/frost.py) 编译 RISC-V 应用程序，如果需要的话，在 `frost` Docker 镜像内构建 `frost-native`，然后运行仿真过程：

```bash
./scripts/frost.py native hello_world
./scripts/frost.py native coremark --threads 4
./scripts/frost.py native hello_world --mem-config ddr
./scripts/frost.py native coremark --mem-config ddr --threads 4
```

要运行另一个裸机应用程序，请将其名称从 [`sw/apps/`](../../../sw/apps/) 中传入。选择一种能够提供应用程序所需硬件的模型。原生快捷方式会在不应用 cocotb 注册表的硬件设置的情况下构建和分阶段部署程序。

```bash
./scripts/frost.py native isa_test --threads 4
./scripts/frost.py native csr_test
./scripts/frost.py native ddr_heap_test --mem-config ddr --threads 4
./scripts/frost.py native freertos_demo --max-cycles 2000000
FROST_VERILATOR_EXTRA_ARGS='-GVECTOR=1 -GVLEN=128 -GVECTOR_ADVERTISE=1' \
    ./scripts/frost.py native vec_smoke
```

本地运行器和 `make stage-app` 会使用模型的 `VECTOR`、`VLEN` 和 `FROST_VECTOR_ZVVM_*` 设置来处理那些检查 `vtype` 的程序。要禁用矩阵支持，需要在环境中或将 `FROST_VERILATOR_EXTRA_ARGS` 设置为零，以关闭所有四个开关。如果存在冲突的设置，则构建将会失败。 X3 向量 OpenSBI 烟雾镜像需要 256 字节的 VLEN，并且 advertised V 值也符合要求。在 V 模式下，烟雾测试会利用标量载荷和设备树技术来进行操作。

`stage-app` 负责为 `bram` 或 `ddr` 编译应用程序，并将 `sw.mem`、`sw64.mem` 和 `sw_ddr.mem` 复制到 `hw/sim/native/sim_build/apps/<app>_<mem_config>/` 中。所有构建目录都位于 `hw/sim/native/sim_build` 下，与 `tests/sim_build` 分离。

Makefile 在 `Hello, world!` 之后运行 `hello_world` 到 10,000 次排水循环。运行程序需要恰好包含第一条带有时间戳的问候语句。其他应用程序必须输出一个终端标记 `<<PASS>>`。该标记可以开始输出，或者跟随一个空白字符，包括在标签之后的一个空格。仿真过程中，`--expect hello_world` 或 `--expect coremark` 步骤需要相应的问候语或报告。`--expect hello_world` 步骤需要 `--stop 'Hello, world!'`，而 `--expect coremark` 步骤需要 `--stop '<<PASS>>'`，后者是原始运行器的默认设置。如果在仿真开始前出现冲突的停止值，则会以状态 2 退出。

A PASS 启动了一个有界检查，用于立即获取后续输出。对于通用标记，该窗口为 32 个周期，对于 CoreMark，该窗口为 512 个周期。显式的排水操作也计入该窗口内。在通用标记之后，只能有 CR 和 LF 字节，其数量或顺序可以任意，以与 cocotb 程序测试平台的要求相匹配。 CoreMark 要求以精确的 `\r\n<<PASS>>\r\n` 结尾。运行程序会检查每个 CPU 的写入操作，并丢弃多余的字节。即使某个失败标记的开始时间早于某个检查点，而结束时间晚于恢复操作，该失败标记仍然会被识别。宾客必须在打印判决结果之前完成他们的检查，因为跑腿人在窗口关闭后无法观察写入操作。

在 UART 故障、HDL 错误、提前的 HDL `$finish` 或 verdict 完成前的超时情况下，运行程序会返回非零值。当 HDL 的结束与故障标记的最后一位字节同时发生时，运行程序会报告 UART 故障。默认限制为 5,000,000 个周期，包括所有恢复的前缀和观察周期。使用 `0` 可实现无限限制。对于仅设置限制的运行，需分阶段执行应用程序，并直接使用 `frost-native` 与 `--stop ""` 进行调用。这些捕获操作无需使用 `--expect`。仅限限制运行的场景，或者当 `--save-at` 等于 `--max-cycles` 时成功保存检查点，可以在 JSON 摘要中表现为 `"passed": false` 为零。

具有自定义 UART 完成字符串的应用程序可以通过 `frost` 镜像中的 `make -C hw/sim/native` 运行。

```bash
./scripts/frost.py run make -C hw/sim/native run \
    APP=hello_world MEM_CONFIG=bram THREADS=4 \
    STOP_MARKER="Hello, world!" DRAIN_CYCLES=10000
```

仿真线程将每个新的 CPU UART 字节写入并 flushing 到标准输出。`--uart-out` 保存着累积的二进制流，包括任何恢复的前缀。这些写入操作发生在 TX FIFO 之前。该独立模块“cocotb hello check”在较低的时钟频率下解码 8N1，等待 FIFO 和发射器空闲后，再比较整个解码后的序列。

| 创建/CLI 变量 | 默认值 | 含义 |
| --- | --- | --- |
| `APP` | `hello_world` | 传递给 `sw/apps/compile_app.py` 的应用程序名称 |
| `MEM_CONFIG` / `--mem-config` | `bram` | 内存层级（`bram` 或 `ddr`） |
| `THREADS` / `--threads` | `1`（或直接调用 `frost-native` 时的编译后的分区数量） | Verilator 分区与工作线程数量 |
| `MAX_CYCLES` / `--max-cycles` | `5000000` | 每次启动的循环限制（`0` 运行时不设循环限制） |
| `--runs <N>` | `1` | 在 `N` 个启动过程中重复该工作负载（`1..100`），每次启动之间执行 20 次热复位（保留 BRAM/DDR 映像、连续的 `i_clk_div4` 阶段，以及已激活的 RTL 断言），并对每次启动的结果进行验证。当 `--save`、`--restore`、`--stats`、`--regions`、`--startup-smoke` 或 `--stop` 为空时，该操作是不允许的。 |
| `--startup-smoke` | 关闭 | 在 `RANDOM_START=1 ASSERTIONS=1` 版本上执行指令退休操作，并继续进行 300 次复位循环，同时要求断言已武装状态。`reset_synchronized == 0` 在 300 次循环过程中没有陷入任何陷入情况，至少有两次指令退休，且前两次退休的 PC 值等于 `0`（`STARTUP_SMOKE_PASS`。 |
| `--startup-control <name>` | 关闭 | 使用 `--startup-smoke`，在复位释放后，注入缓存层中的 `bridge` 或 `nic_reset` 未命中情况。每种情况都必须触发其 RTL 错误。只有 `bridge-withheld` 不会触发武装操作，并且需要相同的探测注入才能顺利完成，而不会出错。缺少探测的探测会导致运行失败。 |
| `STOP_MARKER` | `<<PASS>>` (`Hello, world!` 代表 `hello_world`) | UART 停止文本传输。对于 `hello_world` 和 `coremark`，使用默认值。对于其他应用程序，可以通过 `MAX_CYCLES` 来捕获空字符串。 |
| `DRAIN_CYCLES` | `0` (`10000` 代表 `hello_world`) | 在 `STOP_MARKER` 出现后模拟的额外周期 |
| `ASSERTIONS` | `1` | 编译 SystemVerilog 断言（`1` 或 `0`） |
| `SAVABLE` | `0` | 编译 Verilator `--savable` 检查点支持（`1` 或 `0`） |
| `RANDOM_START` | `0` | 启用 Verilator 生成的随机启动状态（`--x-assign unique --x-initial unique --x-initial-edge +define+FROST_RANDOM_START`）、第 18 周期的指令、数据和 DDR 映像的重新加载，通过 `frost_native_random_start.vlt` 以及 `_r1` 模型标记（`1` 或 `0`）。使用 `FROST_RANDOM_START_VERILATOR_SEED`、`FROST_RANDOM_START_SEED` 或直接通过 `+verilator+rand+reset+2 +verilator+seed+<N>` 附加参数进行种子运行，无需重新构建。检查点（`--save`、`--save-at`、`--restore`）需要在循环 `>= 19` 之后保存（即在进行第 18 次循环加载之后）。 |
| `RUNTIME_DDR` | `0` | 使用 `+define+FROST_RUNTIME_DDR` 和 `_d1` 模型标记（`1` 或 `0`）进行编译，使得运行时 `+DDR_MODEL_*` / `+ddr_*` 加上参数（`FROST_DDR_TIMING_ARGS` 和 `FROST_DDR_PROFILE_ARGS`）能够选择 DDR 时序、停顿、监控器以及通道种子，而无需重新构建。将 `RUNTIME_DDR` 设置为未设置状态，当任何一个 `DDR_MODEL_STRESS`、`DDR_MODEL_MAX_STALL`、`DDR_MODEL_WATCHDOG` 或 `DDR_MODEL_SEED_*` 变量被设置时，该状态会被自动启用，而显式地传递 `RUNTIME_DDR=0` 给这些变量则会被 Make 拒绝。 |
| `DDR_MODEL_LATENCY` | `80` | 行为型 DDR 基础延迟（`-GDDR_MODEL_LATENCY`）。无论 `DDR_MODEL_LATENCY_JITTER` 和 `DDR_MODEL_REORDER` 是否设置，始终以无符号 ASCII 十进制整数形式在 `0..65535` 中无条件验证。 |
| `DDR_MODEL_LATENCY_JITTER`, `DDR_MODEL_REORDER` | 未设置 | 可选的扩展覆盖项（`0..65535` 中的 `-GDDR_MODEL_LATENCY_JITTER`，`0..1` 中的 `-GDDR_MODEL_REORDER`，需与 `DDR_MODEL_LATENCY` 一起验证，以符合 16 位的总延迟限制 `<= 65535`）。若未设置该选项，则默认构建保持不变。 |
| `DDR_MODEL_STRESS`, `DDR_MODEL_MAX_STALL`, `DDR_MODEL_WATCHDOG`, `DDR_MODEL_SEED_{RD,WR,AR,AW,W}` | 未设置 | 可选的运行时 DDR 压力测试、背压停顿、看门狗功能，以及非零的 16 位通道 LFSR 种子（`1..65535`），在设置时会被表示为 `+ddr_*` 加参数。这与 `FROST_DDR_PROFILE_ARGS` 是相互排斥的。 |
| `PORTABLE` | `0` | 使用基准值 `-march=x86-64`（`1`）而不是 `-march=native`（`0`） |
| `STATIC_RUNTIME` | `0` | 静态连接 `libstdc++`、`libgcc` 和 `libatomic`（`1` 或 `0`） |
| `FROST_NATIVE_CXX` | 如果处于 `PATH` 状态，则输出 `clang++`，否则输出 `g++` | 适用于 `frost-native` 的 C++编译器：仅包含一个纯可执行文件名称或绝对路径，不得包含空格或 shell 元字符。由 `scripts/frost.py` 转发（`FROST_NATIVE_CXX=g++` 为可移植的回滚路径）。对于直接的 `make` 调用，命令行中的 `CXX=g++` 会覆盖继承的 `FROST_NATIVE_CXX`（除非命令行中还传递了非空的 `FROST_NATIVE_CXX`），而环境变量 `CXX` 的优先级低于 `FROST_NATIVE_CXX`，并且不会通过 `scripts/frost.py` 进行传递。 |
| `EXTRA_RUN_ARGS` | 空白 | 额外标志被转发至 `frost-native`（`--uart-out`、`--summary-json`、`--save`、`--restore`、`--retire-trace`、`--stats`、`--stats-interval`、`--regions`、`--no-assert`、`+verilator+...`、`+DDR_MODEL_*`、`+ddr_*`） |

Verilator 将线程分区数量嵌入到每个生成的模型中（`Vtop::threads()`），因此 `Makefile` 会根据线程数量、断言模式、可保存模式、可选随机启动/运行时 DDR 模式、目标架构以及运行时链接信息来对每个构建目录进行命名，并记录 Verilator 版本、C++编译器等信息，以及 `.build-config` 中的编译器标志（当配置发生变化时，会自动清理过期的对象和预编译的头文件）。

## 完成与测量

`--summary-json <path>` 会写入一个 JSON 对象。成功的工作负载会满足 `stop_reason="marker"`、`passed=true`、`failed=false` 的条件，并且 `advanced_cycles` 的值为正数。同时，请检查退出状态。如果诊断捕获的退出状态为零，且两个布尔值均为 false，并且没有 CoreMark 计数，则视为失败。这包括在极限情况下达到 `--stop ""`（`capture`），使用自定义的停止文本 `custom_marker`，并在达到 `--max-cycles` 的 `--save-at` 处停止，最终完成 `checkpoint`。如果恢复过程没有推进任何周期，则会报告 `no_progress`，并且如果需要标记的话，则会导致失败。其他原因包括 `timeout`、`missed_save`、`interrupted`、`uart_failure`、`invalid_verdict`、`nic_access`、`nic_reset`、`hdl_error` 和 `hdl_finish`。

指令退休的测量终点为 `cycles = marker_cycle + drain_cycles`，表示运行成功。`reset_cycles` 表示配置的复位长度。`advanced_cycles` 排除了已保存的前缀信息。`verdict_check_cycles` 计算了测量终点之后的额外观测边数。检查点、指令退休跟踪以及活动计数在测量终点处停止。 UART 的捕获和等待时间包括观察窗口的时间。多启动运行会记录 `runs_requested`、`runs_completed` 和 `total_cycles`。顶层 `uart_bytes` 统计整个 `--uart-out` 文件的内容。`boots` 中的每个条目表示一段连续转录文本的长度。顶级标记和循环字段描述了最终的启动过程。`--startup-smoke` 将其摘要 JSON 中的 `reset_synchronized`、`total_retired` 和 `retired_pcs` 写入到摘要 JSON 中。启动控制设置匹配的 RTL plusarg，并在检查模拟器断言状态后驱动探测。该检查会针对每个武装故障进行 `hdl_error` 值的检测，并查看预期的诊断结果。如果通过，反向控制会报告 `assertions_armed=false` 和 `STARTUP_WITHHELD_ASSERTIONS_PASS` 的值。

在运行结束时，`frost-native` 会将摘要块写入标准错误输出（使标准输出保持为空，以便显示原始的 UART 字节）：

```text
--- FROST RTL simulation summary ---
Stop reason      : marker
Verdict check    : 512 extra cycles
Simulated cycles : <cycles>
CoreMark ticks   : <ticks>
RTL assertions   : enabled after reset
Wall time        : <seconds> s
Simulation speed : <rate> cycles/s (threads: <N>)
```

“判决检查行”仅适用于额外的观察边缘。对于包含后标记排水的运行，例如 `hello_world`、`Simulated cycles`，活动周期会在停止标记和排水窗口（`<total> (<active> to stop marker + 10,000 drain)`）之前结束。

| 摘要字段 | 含义 |
| --- | --- |
| `Simulated cycles` | 从时间零点开始到测量终点，`i_clk` 的上升边缘，包括 `i_rst_n` 释放之前的 20 个周期的冷复位序列（加上任何标记后的排水周期，以及从检查点恢复时的额外周期） |
| `CoreMark ticks` | 经过验证的 `Total 64-bit ticks` 值，来源于模拟的 CPU 周期计数器在定时循环中的计数结果，不包括 C 启动过程以及 UART 打印操作。 |
| `RTL assertions` | 运行时断言状态（在冷复位完成后为 `enabled after reset`，当通过 `--no-assert` 或 `+verilator+noassert` 时变为 `disabled`，当使用 `ASSERTIONS=0` 构建时变为 `disabled (not compiled)`） |
| `Wall time` | 仿真过程中主机所花费的时长，不包括软件开发和 Verilator 编译的时间 |
| `Simulation speed` | 每个主机时钟的模拟时钟周期（`Simulated cycles` 除以 `Wall time`，或高级周期除以 `Wall time` 后的结果，减去 `--restore`） |

在每个模拟的时钟周期中，主机软件会使用 C++语言来评估 SoC 中的组合逻辑和顺序逻辑，这一过程取决于主机处理器、线程数量以及内存层的活动情况。RTL 仿真的速度远远低于硬件仿真。

裸机 CoreMark 的打印结果为 `Baremetal Coremark 1 iterations, assuming 10000 Hz FPGA clock`，因为仿真在编译 CoreMark 时使用了 `ITERATIONS=1` 以及名义上的 10 kHz 恒定频率，以满足 CoreMark 在单次迭代中的最小时间要求。原始 UART 秒数和吞吐量数据也是基于该合成频率计算的。该运行器在检查单次迭代标志、上游验证行、参考 CRC、UART 计数以及最终的通过标志后，会在其文本和 JSON 摘要中报告 CoreMark 的计数。如果完成的 CoreMark 运行未能通过这些检查，则会产生错误。

## 独立演示镜像

已检查 [`demo/Dockerfile`](../../../demo/Dockerfile) 包，可移植的 `frost-native` 二进制文件（`1`、`4` 和 `8` 线程），演示程序 `frost-show`（[`demo/frost_show.cpp`](../../../demo/frost_show.cpp)），预构建的 `hello_world` 和 `coremark` 镜像（`bram` 和 `ddr`），以及光线追踪器（[`sw/apps/raytrace`](../../../sw/apps/raytrace)，76x44 和 24x12 像素），这些都被放置在一个小型的 `ubuntu:26.04` 容器中，该容器内部没有编译器、Python 运行时环境或仓库下载功能。演示仅运行裸机程序。该仿真器能启动 Linux，但到达 shell 提示符需要数千万个仿真周期，此后每条 shell 命令都需要几分钟，因此演示不提供交互式 Linux 会话。

构建 `frost-demo:local` 需要当地的 `frost` 开发镜像（`docker build -t frost .`）以及一个初始化的 CoreMark 子模块：

```bash
git submodule update --init --recursive sw/apps/coremark/coremark
docker build -f demo/Dockerfile -t frost-demo:local .
docker run --rm -it -e COLORTERM frost-demo:local
```

当至少有 4 个有效的 CPU 可用时，[`demo/run_demo.sh`](../../../demo/run_demo.sh) 会选择 4 个模拟器线程。在 CPU 亲和性和 cgroup 约束下，`--cpus` 会进行限制（`1` 则不会）。默认情况下，会启动 `frost-show`，它在 BRAM 中运行两个程序，每个程序都运行在自己的 `frost-native` 进程中，由 `--stats` 进行管理：

1. 光线追踪器（在日落时分，一个光滑的红色球体和一个光滑的蓝色球体位于奶油色和蓝绿色瓷砖铺成的地面上，每像素一条光线，每个颜色通道占用 8 位数据，这些信息存储在场景头部的 `scene_sunset.inc` 中）在终端中绘制其 76x44 像素的镜像，模拟的 CPU 通过 UART 将其传输出去：首先，每 4x4 块进行一次粗略的像素处理，当终端足够高时，会逐行详细重新绘制，并对比帧的 CRC-32 值与主机参考值。在终端上，图片下方的状态行会显示已接收的像素行数、根据测量到的仿真速率估算的剩余时间、最近一段时间内每个周期的指令数、预测正确的分支比例、重排序缓冲区的占用情况，以及已执行两个指令的周期数。如果最初几秒内的测量速率表明完整画面的呈现需要超过六分钟，那么 `frost-show` 会停止当前操作，转而显示小画面，而 `--full` 则继续显示完整画面。
2. CoreMark 会运行一次迭代，一旦 CoreMark 验证了其结果，`frost-show` 会打印出迭代次数、每个 CRC 是否正确的信息，以及 CoreMark 自身计数的周期次数。它不会计算得分：公布的得分信息位于顶层 README 文件中。

一份关于内核在每个程序中执行的各项操作的表格（指令数、周期数、每周期的指令数、双指令退休份额、32 个条目的平均重排序缓冲区占用率、分支处理以及预测正确的份额）用于总结运行结果。它计算射线追踪器的渲染结果（不包括启动过程，也不包括发送图片中的字符），以及 CoreMark 所报告的定时循环次数，所有程序的总计结果则显示在相应行上。每个数据图都来自客机的 UART 输出或 `--stats` 计数器。两个程序都必须以终端的“PASS”结果干净地退出，并且最后一个计数器样本必须准确无误。如果自检失败，程序将以退出状态 1 结束，并会显示一条消息。 `frost-show` 以 24 位颜色或 256 色调色板进行绘制（这是 6x6x6 立方体中最接近的颜色范围，也是 CIELAB 空间中的灰色渐变，无需进行抖动处理）。仅根据这些来决定，顺序如下：`--truecolor` 或 `--256`（`run_demo.sh` 也接受这个选项，`--color auto|truecolor|256|none` 是全称），`NO_COLOR`，`COLORTERM` 变量（`truecolor` 或 `24bit`，由 `docker run -e COLORTERM` 转发到容器中），一个表示直接颜色的 `TERM`（例如 `xterm-direct`），否则为 256 种颜色，在终端上，它会在该图片下方打印一行文字，说明如何获得全彩效果（而不是使用 `--256`）。它从不查询终端，也从不改变终端的模式。当设置 `NO_COLOR` 为任何非空值时，该命令会打印纯文本，不包含状态行、光标或删除命令，且不会添加颜色。`TERM` 不是已知的可以指向光标的类型之一（如 xterm 及其相关版本、screen、tmux、rxvt、vt100 及后续版本、linux、alacritty、kitty、foot、wezterm、ghostty、konsole、gnome、st、iterm 等）。未查询到 the terminfo 数据库，或者输出结果不是一个终端。比终端宽度更大的图片会被缩小一定比例（通过平均像素块来实现），所有文字也会被调整到终端的宽度范围内，在最小宽度下，图片可以绘制出来（76x44 像素，需要 39 列文字）。在这种情况下，一句话就会替代整个图片。该演示需要客户提供最终帧的校验和结果，以及经过验证的 CoreMark 报告，且这些报告的 CRC 码必须与演示中的相匹配。未命中或格式错误的最终计数器也会导致 `frost-show` 退出状态 1。`--quick` 则会显示 24x12 尺寸的图片。 `--raw` 运行 `hello_world` 以及单迭代的 CoreMark 测试，并输出未经过滤的 UART 数据以及测试者的总结。`--app` 则运行其中一项测试。`--mem-config` 和 `--max-cycles` 则适用于那些被测试的对象：

```bash
docker run --rm -it -e COLORTERM frost-demo:local --quick
docker run --rm -it -e COLORTERM=truecolor frost-demo:local --threads 8
docker run --rm -it frost-demo:local --256
docker run --rm -it frost-demo:local --raw
docker run --rm -it frost-demo:local --threads 1 --app hello_world
docker run --rm -it frost-demo:local --mem-config ddr --app coremark
docker run --rm frost-demo:local --help
```

在 `--raw` 或 `--app` 模式下，入口点会在启动模拟器之前，将标准错误输出端与标准输出端连接。UART 字节和摘要共享一个输出流水线，因此日志读取器会在收到摘要之前先接收到完整的 UART 标记。

这些演示二进制文件是使用 `ASSERTIONS=1`、`PORTABLE=1` 进行编译的（所有 C++文件中都包含 `-march=x86-64`，热模型文件和 C++运行程序源文件 `main.cpp` 和 `sim_assertions.cpp` 上使用 `-O3`，冷启动/初始化文件上使用 `-O0`，Verilator 运行时上使用 `-O2`）。同时，使用 `STATIC_RUNTIME=1` 确保 RTL 检查始终处于启用状态，并且 `libstdc++`、`libgcc` 和 `libatomic` 在 64 位 x86 Linux 主机上被静态链接。

## 断言、指令退休和检查点

| 机制 | 行为 |
| --- | --- |
| 断言（`ASSERTIONS=1`） | `hw/sim/native/Makefile`、`./scripts/frost.py native`、`demo/Dockerfile` 和 `tests/test_native_sim.py` 的默认情况。Verilator 会编译即时和并发的 SystemVerilog 断言（`--assert +define+FROST_SIM_ASSERTIONS`），并链接 [`hw/sim/sim_assertions.cpp`](../sim_assertions.cpp)，使其与 `tests/Makefile` 匹配（`TOPLEVEL=frost`）。 `main.cpp` 在每次运行开始时，都会在模型构建之前以及时间零点的评估之前将 `VerilatedContext::assertOn(false)` 设置为初始值，因此，在冷复位时处于未初始化状态并不会触发断言错误，在 `i_clk` 的第 17 个上升沿之后，会调用 `frost_sim_assertions_enable()`，而在 X1 上升沿之前的两个沿上，会调用 `i_rst_n`。在受检查的构建中，设置 `--no-assert` 或 `+verilator+noassert` 可以禁用运行时断言，在 `ASSERTIONS=0` 构建中，断言既不会被编译也不会被启用。 |
| 指令退休追踪 | 在综合之外，当 `FROST_NO_RETIRE_TRACE` 未定义时，`reorder_buffer.sv` 会在 `initial` 块中打开 `retire_trace.log`，并对每条已退休的指令调用 `$fwrite(retire_trace_fd, ...)`。 `main.cpp` 在私有临时 staging 目录中构建模型，关闭 `retire_trace_fd` 并将其设置为 `0`，然后进入第 0 个周期（对于描述符 `0`，Verilator 会丢弃 `$fwrite` 的输出，而不会写入文件），最后删除临时目录。除非传递了 `--retire-trace <path>`，否则不会写入 `retire_trace.log`，当与 `--restore` 结合使用时，跟踪文件会在检查点反序列化后打开。 |
| 活动计数器（`--stats <path>`） | 在复位释放后，`i_clk` 周期内，`main.cpp` 会累计 `cpu_ooo` 的已退休指令数、已退休分支数以及误预测次数（这些数值是 HPM 计数器 10、3 和 4 的输入），同时还会记录重排序缓冲区的占用情况（`count`）。这些是现有的 RTL 信号，`frost_native.vlt` 使它们变得可读，而 RTL 中的其他内容不会发生变化。每 `--stats-interval` 周期（默认为 10,000 个周期），在运行结束时，会记录一行累积计数：最后一行包含 `cycle`、`instructions`、`branches`、`mispredicts`、`rob_occupancy_sum`、`retired0`、`retired1`、`retired2`（已退休零次、一次或两次或更多条指令的周期），`uart_bytes` 和 `final=1`。在 `--restore`、`cycle` 和 `uart_bytes` 之后，会包含已保存的运行结果。活动和区域计数器会从零开始。对于恢复后的 IPC，应使用自检查点以来的循环次数。使用 `--regions <file>` 时，相同的数值也会在一个运行区域内被保留下来，并分别被写入 `region_cycles`、`region_instructions`、`region_branches`、`region_mispredicts`、`region_rob_occupancy_sum` 和 `region_retired0` 到 `region_retired2`，同时还会写入 `rob_depth`（重排序缓冲区的容量）。该文件包含 `start <pc>`（从该指令退休的循环之后开始计数）、`end <pc>`（该指令退休的循环是最后一个被计数的循环，在同一循环中开始和结束的退休操作会忽略一个空区域）、`skip <lo> <hi>`（在范围内以指令退休结束的循环会被忽略） 在一条指令被加载到该寄存器之前发生的停顿，以及 `rob_depth <N>`。 `frost_native.vlt` 还显示了重排序缓冲区的头部 PC 值（采样的时间点比它们被记录的指令退休计数早一个时钟周期），因此，宽度、分支事件以及选择该区域的 PCs 都来自同一个指令退休，当一对指令中的两个指令位于跳过范围的不同的侧边时，两个分支事件计为一次，而单个事件则与第一个事件一起发生，程序及其时序不会受到影响。 [`demo/make_regions.py`](../../../demo/make_regions.py) 在镜像构建时从程序的 ELF 符号中写入文件。`frost-show` 则读取这些行，用于生成状态行和关闭表。 |
| 检查点（`SAVABLE=1`） | 启用 `--save <path>`、`--save-at <cycle>` 和 `--restore <path>`。检查点包含经过序列化的 Verilator 模型及其 AXI 检查器状态、BRAM 以及行为性 AXI 内存、UART 前缀，以及带有结束边的停止请求。可保存的构建版本使用 OpenSSL libcrypto 进行 SHA-256 哈希处理，并使用 Linux 的 `/proc/self/exe` 来处理可执行文件身份信息。 |

### 恢复检查点

复用 **相同的可执行文件**、线程数、NUMA 设置、断言选项以及有序的加参数。运行器在恢复之前会检查格式版本、文件完整性、可执行文件、构建时的源代码以及配置摘要、断言状态以及下降沿时间。较早的检查点是不兼容的。仅使用可信文件。校验和可以检测文件是否损坏，但无法证明文件的真实出处。

该检查点记录了每个原始镜像的 SHA-256 哈希值。在恢复时，`--mem-dir` 会将这些哈希值与所有三个文件进行比对。如果不使用检查点，则可以直接运行，无需提供镜像文件。无论哪种情况，初始化过程都会使用占位符，因此只有检查点提供的数据会被用于恢复内存。允许临时存储一份检查点的私有副本。

- 保持 `--stop` 和 `--drain` 不变，以继续从保存的标记边缘进行未完成的排水操作。重新播放已经完成的停止操作会生成非零结果。更改任一选项都需要匹配结果以新生成的字节结束。标记可以跨越切割线，而 `<<FAIL>>` 始终具有优先权。
- `--max-cycles` 和 `--save-at` 从复位开始计数，包括已保存的循环次数。如果未命中目标或在规定标记和耗尽时间之前超时，则会导致非零退出结果。如果 `--stop ""` 或切割成功，且 `--save-at` 等于 `--max-cycles`，则未完成的运行可以以零退出。其 JSON 中的 `passed` 和 `failed` 均为 false。在 `RANDOM_START=1` 构建中，检查点（`--save`、`--save-at` 和 `--restore`）需要保存循环 `>= 19`，因此循环 18 的冷复位镜像重新加载已经完成，预重新加载的切割点或检查点（`<= 18`）以状态 2 退出。
- 使用 `--save` 时，省略 `--save-at` 或将其设置为零，可以在干净的停止状态下进行保存，包括使用 `--stop ""` 进行诊断运行。检查点记录了测量的终点位置。在停止操作及其结果检查完成后，运行程序会将唯一的临时文件重命名为目标目录中的正确位置。未命中的标记、未完成的排水系统、失败的裁决或在发布前的中断会导致已分阶段处理的文件被丢弃。
- `--uart-out` 包含了已保存的前缀以及新生成的 UART 字节。标准输出仅显示新生成的字节。使用新的 `--retire-trace` 和 `--stats` 路径。在恢复时，运行程序会截断这些路径上的现有文件，并从检查点重新开始记录。
- 一个经过检查的结果需要 `passed`、正值 `advanced_cycles`、武装断言以及 `unchecked_prefix=false`。如果重新启动一个已经超出武装边界且未经检查的前缀，则需要相同的禁用设置，并且会报告 `unchecked_prefix=true`。

将检查点文件保存在挂载的构建目录下，这样在另一个容器中运行恢复命令时就可以使用到该文件。

```bash
./scripts/frost.py run make -C hw/sim/native build SAVABLE=1 THREADS=4
./scripts/frost.py run make -C hw/sim/native stage-app APP=coremark MEM_CONFIG=bram
./scripts/frost.py run hw/sim/native/sim_build/model_t4_a1_s1_host/frost-native \
    --mem-dir hw/sim/native/sim_build/apps/coremark_bram \
    --threads 4 --max-cycles 150000 --stop "" \
    --save hw/sim/native/sim_build/coremark_150k.ckpt --save-at 150000
./scripts/frost.py run hw/sim/native/sim_build/model_t4_a1_s1_host/frost-native \
    --restore hw/sim/native/sim_build/coremark_150k.ckpt --threads 4 --stop "<<PASS>>"
```

<a id="verification-and-portability"></a>

## 验证与可移植性

[`tests/test_native_sim.py`](../../../tests/test_native_sim.py) 会检查 `hw/sim/native/Makefile` 是否与 `tests/Makefile` 的 `frost` 顶层参数相匹配，并且仅与 `tests/Makefile` 的 Verilator 标志在已记录的本地运行选项上有所不同。一个脚本测试通过延迟的容器日志继电器，对断言武装、HDL `$finish`、冲突的判决选项、分割标记、部分及双倍的 CR 尾部、更改的停止功能以及 UART 排序进行了测试。两种比较模式都能运行该测试。检查点涵盖了不兼容的存档、跨越存档和还原的 `<<FAIL>>` 标记，以及丢弃了分阶段存档的失败停止操作。重放还会检查队列中条目的顺序和完整宽度，以及检查在检查点之前填充的广泛关联数组条目。

每次实时运行都会将二进制数据 `cpu.uart` 和单个数据 `summary.json` 写入新的 `FROST_NATIVE_CAPTURE` 目录中。没有任何控制台文本被过滤或解码以重建 UART 字节。cocotb 程序的计数包括复位释放时刻，因此其标记必须等于该计数加上之前发生的 19 个时刻。该套件会检查复位、标记、排水以及额外的观察计数，并且对于每个选定的案例，都需要一个参考值和一个比较值，包括在优化不足的 Python 情况下。

- **CI 模式（`--ci`，由 [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml) 中的 `test-native` 负责，由 `FROST_NATIVE_CXX=g++` 执行）:** 运行未指定种子的 cocotb 仿真，分别针对 BRAM、DDR `hello_world` 以及 BRAM `coremark` 进行仿真。同时构建经过检查的 4 线程便携式静态二进制文件（`ASSERTIONS=1 SAVABLE=0 PORTABLE=1 STATIC_RUNTIME=1`，当可用 CPU 数量少于 4 个时则使用 1 线程版本）。随后检查 `readelf -d`，验证各循环的总量是否相等，在本地运行程序与那三个实时运行的 cocotb 程序之间，会进行 CoreMark 的计数以及 CPU UART 字节的传输。同时，每个程序还会根据自身的通过条件进行运行（`Frost: Hello, world!`，CoreMark 的 `2K performance run` 标志、所有五条 CRC 线路、`"Correct operation validated."`、`<<PASS>>`，以及一个非零的计数），并会执行总结性不变量操作，还会触发 `demo/run_demo.sh`（`--app hello_world`）的操作。在 `test-native` 的同时，`test-demo-image` 将 `demo/Dockerfile` 构建到 `frost-demo:local` 中，并运行快速演示（`--quick`，检查其自校验句子），未过滤的两种程序运行（`--raw`，使用 CoreMark 的 CRC 行），以及单一应用程序调用（`--threads 1 --app hello_world`）。脚本化的测试会检查 CI 中的检查点。 DDR `coremark` 和完整的 SoC 检查点以完全比较模式运行。
- **完全比较模式（`--all`，CLI 默认模式以及 `slow` pytest 目标）：** 在 `bram` 和 `ddr` 环境中，对 `hello_world` 和 `coremark` 进行未指定种子的 cocotb 仿真，构建已检查的本地运行程序，验证循环次数、CoreMark 计数以及 CPU UART 数据等参数与这四次实时仿真结果的一致性，同时与程序及摘要中的不变量进行比对，并比较 `ENABLE_CACHED_TIER=1 SAVABLE=1` 在执行中途和耗尽资源时的检查点重放与实时 BRAM 和 DDR 中的 `hello_world` 引用。

```bash
./scripts/frost.py run python3 -m tests.test_native_sim --all
```

分别进行 DDR 测试，使用固定的启动种子值，并采用两种 DDR 配置：一种包含停顿请求，另一种则不包含停顿请求。它会对每个配置文件的镜像哈希值、复位和 PASS 周期、观察窗口、验证过的时钟以及 CPU UART 字节进行校验，这些校验都是基于实时运行的 cocotb 进行的。

```bash
./scripts/frost.py run python3 -m pytest tests/test_native_sim.py::test_seeded_ddr_coremark_parity
```

可移植性范围：

- 在 Docker 中的 x86-64 Linux 系统上进行了测试（测试环境为 Ubuntu 26.04，使用 `frost` 开发容器和 `frost-demo:local` 运行容器）。
- 该计算机体系结构在 Docker 外部、`linux/arm64` 主机上、macOS 系统（使用 Docker Desktop Linux 虚拟机或 Apple Silicon 模拟环境）上，以及 Windows/WSL2 环境中均未经过原生测试。
