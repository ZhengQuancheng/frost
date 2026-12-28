# CoreMark®指令计数与性能分析训练

该目录在 [Spike](https://github.com/riscv-software-src/riscv-isa-sim) 的 RISC-V 参考模拟器上，针对 `../coremark/` 的小型端口层，构建了未经修改的 CoreMark®源代码，并运行了这些工具于结果之上：

- `count_instructions.py` 统计了 CoreMark 计时区域中退休的指令数量，这区分了“编译器发出更多指令”和“内核以更慢的速度执行这些指令”这两种情况。其他一切都无法依赖于它。
- `generate_profile.py` 训练了由 `../Makefile` 默认构建的轮廓引导优化（PGO）数据（`COREMARK_PGO=1`）。其输出被提交，并作为构建的输入。

这些工具会检查上游的源清单，需要已退休的工具链和 Spike，因此需要在镜像内运行它们。Spike 会统计已退休的指令数量，但不会模拟 FROST 的循环次数、缓存、分支预测或指令宽度。在 RTL 仿真中测量循环次数，并在硬件上测量 CoreMark 得分。

## 计数指令

```bash
./scripts/frost.py run sw/apps/coremark/iss/count_instructions.py --matrix    # 固定的标志集矩阵
./scripts/frost.py run sw/apps/coremark/iss/count_instructions.py             # 仅基础标志
./scripts/frost.py run sw/apps/coremark/iss/count_instructions.py --seed-set validation
./scripts/frost.py run sw/apps/coremark/iss/count_instructions.py \
    -- --param max-inline-insns-auto=200                                    # 基础标志加上你自己的
```

该脚本是基于固定的 Bootlin GCC 构建的，因此会随着编译器的变化而变化。

### 测量极限

端口层取代了 FROST 的 UART 和定时器。程序的仅有的两个 `cycle` CSR 读取标记了定时区域的开始和结束，脚本在 Spike 的提交日志中统计了这两个点之间的指令数量。

- `uart_printf` 是一个汇聚点，因此工具永远不会看到 CoreMark 的 CRC 校验或错误报告。同时看到这两个标记只能证明执行过程已经超出了时间限制。在分析中，将每个计数器与相应的 cocotb 或板运行程序相结合，以打印并验证所需的 CRC 值。
- 该矩阵使用固定的标志集，而不是 Makefile 当前的 `APP_TUNE_FLAGS` 值。每一行都保留了 C 扩展名，而默认情况下，发布的构建版本会省略这一扩展名。
- 端口层略微移动了时间区域的边界，因此绝对计数只是估算值。

## 基于配置优化的训练

CoreMark 的跑规则允许在配置文件来自官方配置文件集时使用 PGO：`TOTAL_DATA_SIZE` 为 1200，种子为 8/8/8，其中 `../core_portme.h` 选择 `PROFILE_RUN` 作为配置。`generate_profile.py` 则构建完全相同的配置：

```bash
./scripts/frost.py run sw/apps/coremark/iss/generate_profile.py
```

该脚本使用 `-fprofile-arcs` 编译基准测试，并在 Spike 环境下运行。该端口在将计数器通过 Spike 的主机接口传输之前，会检查训练输入以及基准测试的 CRC 结果。脚本使用 `riscv64-linux-gcov-tool merge-stream` 对传输的数据进行转换，并接着在 `../Makefile` 旁边安装 `sw.elf-<source>.gcda` 文件。边缘计数属于架构层面的指标，因此 Spike 与 RTL 的计数保持一致，不过 `core_main.c` 对经过时间的检查除外：Spike 的端口始终报告为 1 秒，而 FROST 则采用不同的测量方式。此外，Spike 还避免了 FROST UART 在打印配置文件时需要模拟的数千万次循环操作。

所测量的构建结果仅包含边缘计数（`-fbranch-probabilities`），因此训练过程省略了值分析，而值分析会调用 libgcov 的 Linux TLS 运行时。加载器 `pgo_dump.c` 会用存根替换 libgcov 中未使用的合并函数和 `mmap` 钩子，这些存根会显式地终止程序，从而确保程序不会链接 libgcov 的文件系统运行时库。此外，该脚本会拒绝包含 TLS、动态加载或 Linux 系统调用的训练 ELF 文件。

每当上游源代码、编译器或训练标志发生变化时，使用 `generate_profile.py` 重新生成这五个已提交的配置文件。其 `EXTENSIONS` 值与 Makefile 中的 `FROST_MARCH_EXTENSIONS` 值相匹配，且压缩指令处于禁用状态。在更改了 ISA 字符串之一后，更新另一个字符串，然后运行该脚本。 `--` 之后的参数会替换训练标志。已提交的配置文件使用 `COREMARK_BASE_TUNE` 和 `-mtune=sifive-7-series` 进行训练。[两个调校好的基准测试版本](../README.md) 则使用与 `COREMARK_BASE_TUNE` 相同的 `-mtune=generic-ooo`。只有默认构建版本会读取这些配置文件。

这些训练构建的细节很容易出错：

- 从应用目录中编译基准测试源代码，使用相同的相对路径 `../Makefile`。GCC 将源代码路径合并到每个函数的行号校验和中，因此绝对路径会导致每条记录在 `-fbranch-probabilities` 以下出现不匹配的情况。
- 首先搜索 `iss/`，这样编译器会在训练构建过程中使用 UART 插件的声明。
- GCC 会在链接输出之后为每个 gcda 文件命名，因此训练链接会写入 `sw.elf`，而安装后的文件则会被命名为 `sw.elf-<source>.gcda`。

只有这五个基准地址转换单元会生成配置文件。`uart.c`、`core_portme.c` 和 `tomasulo_profile_cache.c` 位于时间限制之外，因此无需生成配置文件，而 `../Makefile` 会传递 `-Wno-missing-profile` 的参数，并自行检查这五个预期的文件。

重新生成的内容是可以重复的，但逐字节的重新生成是不可能的：GCC 会在每个 gcda 文件中写入一个新的构建标记。在得出重新生成的配置文件已经改变的结论之前，请先与移除标记后的文件进行比较：

```bash
riscv64-linux-gcov-dump -l sw.elf-core_state.gcda | sed '/stamp/d'
```

要验证新配置文件是否不会改变基准测试结果，请重新构建默认的 PGO 配置，并比较其 `sw.bin` 值。不要比较 `sw.elf` 值：即使是在完全相同的构建过程中，其哈希值也会有所不同，因为其符号表会命名一个临时的 `ccXXXXXX.o` 对象文件。
