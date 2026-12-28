# 开发工具

`frost` Docker 镜像固定了 CI 使用的构建、静态检查、仿真、综合检查和形式验证工具的版本。在仓库根目录构建镜像并检查环境。

```bash
docker build -t frost .
./scripts/frost.py doctor      # 对 Docker、镜像、子模块、文件所有权以及缓存进行只读检查
./scripts/frost.py check       # 运行 CI 的静态检查和快速 Python 测试（包括严格的 RTL 展开检查）
```

镜像的构建输入发生变化时需要重新构建。FPGA 工具在主机上运行，加载器也在主机上构建软件。ASIC 流程在 `frost` 中准备源码，随后在按镜像摘要固定版本的 OpenROAD-flow-scripts 镜像中完成物理设计。参见[ASIC 指南](../asic/README.md)。

<a id="tool-versions"></a>

## 工具版本

[Dockerfile](../Dockerfile) 固定了镜像中工具的版本和下载文件的校验和，[`.pre-commit-config.yaml`](../.pre-commit-config.yaml) 固定了检查钩子的版本，[`pyproject.toml`](../pyproject.toml) 和[扩展锁文件](../tools/vscode-frost/package-lock.json) 则固定了各语言的依赖版本。[README](../README.md#toolchain) 汇总了这些版本信息。镜像中的 Cocotb 2.1.0 使用 Python 3.14 运行。

C/C++ 格式化钩子使用镜像中的 clang-format。

通过 `tests/Makefile` 构建的 Cocotb 模型和[原生运行器](../hw/sim/native/README.md)（`hw/sim/native/Makefile`）默认都使用镜像中的 `clang++`。CI 中的 `test-native` 固定使用 `FROST_NATIVE_CXX=g++`，而 `tests/net10g/` 下的独立以太网测试平台保留各自使用 `g++` 的 Makefile，因此完整的 CI 流程仍会用两种编译器构建设计。

要改用 GCC 构建 `tests/Makefile` 中的 Cocotb 模型，请设置 `FROST_SIM_CXX=g++`。若要让原生运行器切回 GCC，在 `scripts/frost.py` 和 CI 中均可设置 `FROST_NATIVE_CXX=g++`。直接执行 `make -C hw/sim/native` 时，命令行参数 `CXX=g++` 会覆盖继承的 `FROST_NATIVE_CXX`。环境变量 `CXX=g++` 的优先级较低，`scripts/frost.py` 也不会转发它。详见[环境变量与输出](../tests/README.md#environment-and-output)。

Boolector 链接 Lingeling rel-1.0.0 和 btor2tools 1.0.4，具体提交由 Dockerfile 指定。QuickCheckVEngine 使用 GHC 9.10.3 和 cabal-install 3.18.2.0 构建。riscv-vector-tests 生成器在独立阶段构建。运行时镜像包含生成器、配套的合并工具和 `pspike`。VS Code 扩展要求 VS Code 1.106 或更高版本。

## 工作流程

```bash
./scripts/frost.py cocotb hello_world
./scripts/frost.py pytest -m cocotb_unit -v
./scripts/frost.py formal --target trap_unit
./scripts/frost.py synthesis --target generic
./scripts/frost.py lint
./scripts/frost.py run python3 sw/apps/build_all_apps.py
./scripts/frost.py shell
```

包装程序以您的用户身份运行容器，因此它创建的文件仍属于您。容器入口点通常会初始化缺失的子模块。在运行 `check` 之前，请先初始化由 lint 使用的子模块，因为此时会跳过自动初始化过程。`doctor` 负责报告子模块的状态。缓存工具在 `$XDG_CACHE_HOME/frost/container` 下下载（默认是 `~/.cache/frost/container`）。`cocotb` 和 `pytest` 会先在 `tests/` 中运行 `make clean`，`pytest` 则运行在 `tests/test_run_cocotb.py` 中经寄存的目标。

以 `COCOTB_` 或 `FROST_` 开头的变量，以及 `WAVES`、`DDR_MODEL_LATENCY` 和其他一些构建和代理变量，都会传递到容器中。`FROST_CI_PROFILE` 从 `tests/ci_config.py` 中选择一个已经寄存的建筑结构构建配置文件（默认情况下，未设置/空白的配置文件将采用活动的 Tier-0 配置文件，详见 [多配置分层 CI](../tests/README.md#multi-configuration-tiered-ci)）。在独立的 `.github/workflows/multi-config-sweep.yml` 工作流程中，每周会对启用的次级配置和 purecap 配置进行全面的扫描，该流程由 `.github/workflows/multi-config-weekly.yml` 触发。`check` 在某一阶段失败后仍会继续运行，除非添加了 `--fail-fast`，其检测机制可能会修改文件。每个选项都需要运行 `./scripts/frost.py --help`。

该快速 Python 套件、专用的前端 CI 作业以及手动的 `slang-frontend` 钩子都遵循 [严格详述矩阵](../tests/README.md#strict-systemverilog-elaboration) 规范。它会检查默认配置、X3 和可选的 VCU118 向量配置、仿真向量长度 128、256 和 512，以及形式验证的源代码视图。声明必须在每次使用之前进行，包括在仅使用向量的分支中的引用。[前端等价性指南](../tests/README.md#automatic-frontend-equivalence) 描述了源选择、内存端口配对以及证明资源限制。

为每种具有两种状态的寄存器提供一个显式的初始化值，包括 `bit`、`int` 以及具有两种状态的枚举类型。Slang 会应用语言的零默认值，而原生 Yosys 则可以让寄存器保持未初始化状态。前端等价性检查会对比这些初始值。将参数化原语的输出连接到向量上，而不是连接到解包数组的元素上：Yosys 会忽略这种连接，并将数组视为未定义。 Native Yosys 还会减少用 packed struct 类型声明的变量的数组维度，因此，由记录组成的数组实际上就是普通的向量。对于四状态向量来说，超出范围的位选择会读取 `X`，而 Native Yosys 和相关的术语可以围绕这一点进行不同的逻辑处理。为每一个编码的索引赋予一个定义好的值，就像向量内存单元通过将其六个槽位标志填充到八个条目来实现的那样。顶级综合还会拒绝隐式的网络（`Synth 8-11241`）以及在声明之前使用的名称（`Synth 8-6901`）。这些消息保护是在供应商的 IP 综合运行完成后才被设置的。

<a id="shared-risc-v-toolchain"></a>

## 共享 RISC-V 工具链

该工具包是 Bootlin 的 2026.08-1 最新版本 musl 包，包含 GCC 16.2.0、binutils 2.46.1 以及 GDB 17.1。

一款编译器，Bootlin 的 `riscv64-linux-` musl 工具链，用于构建裸机应用程序、OpenSBI 以及 Linux 用户空间。其调试器为 `riscv64-linux-gdb`。该镜像包含了该调试器。对于原生 FPGA 开发，请将经过校验和的 Bootlin 压缩包添加到 Dockerfile 的 PATH 中，或者使用从 Buildroot 构建过程中生成的文件：

```bash
export PATH="$PWD/linux/build-mmu/host/bin:$PATH"
riscv64-linux-gcc --version
riscv64-linux-gdb --version
```

裸机 Python 构建和加载辅助工具会首先查找 PATH 路径，然后在 `linux/build-mmu/host/bin` 中查找。对于裸机 Make 构建，使用 `RISCV_PREFIX`。`FROST_LINUX_CROSS_COMPILE` 用于选择独立 OpenSBI 和 Debian 模块构建以及 Linux 回归程序的前缀。独立辅助工具还接受 `--cross` 参数。 Buildroot 的 defconfig 功能会为用户的空间配置外部工具链。`linux_boot` 更倾向于使用工具链来构建固件和模块。对于启动阶段，`linux_boot` 会尝试 PATH 中的 `RISCV_PREFIX` 和 `riscv64-linux-`，然后是 Buildroot 的工具链。Linux 镜像打包工具默认使用的是预先构建好的 Debian 内核。 VS Code 扩展程序的 `frost.gdbPath` 设置明确指定了调试器的名称。

裸机程序在静态链接时，无需 PIE 机制，就与 FROST 自身的启动代码、链接脚本以及运行时环境进行链接。CoreMark-PRO 的数学运算函数来自 musl 的 `libc.a` 库，但它自创了最小化的运行时环境，它不使用 Linux 的启动代码或系统调用。

## 保持形象

请保持 Dockerfile、持续集成工作流程、代码检查配置以及语言锁定文件的一致性。有一些容易出错的约束条件需要特别注意：

- cocotb 需要一个作为共享库的 Python 版本。该镜像在 `/usr/local/bin/python3` 环境中构建这个共享库，用于仓库命令，同时保留发行版的 Python 版本用于系统工具。
- Buildroot 需要 GNU `install`，而 Clang 构建过程，包括 `tests/Makefile` cocotb 模型以及 `hw/sim/native` 构建过程，使用的是安装在 `/opt/gcc` 中的 GCC。
- Yosys 和 SymbiYosys 版本必须保持兼容。重排序缓冲区的证明使用了 Boolector 的 `btormc` 函数。Boolector 需要 Dockerfile 中的 CMake 策略设置，而 Lingeling 则使用 C17 版本。
- Docker 和 Buildroot 必须使用相同的经过校验和处理的 Bootlin 压缩包。在编译器发生更改后，需在新的输出目录中重新构建 Buildroot。
- `opensbi_smoke` 和正常的 `linux_boot` 在每次 `make` 时都会检查 OpenSBI 的配置、源代码、构建选项以及工具链。如果输入发生更改或缺少构建标记，则会导致构建结果输出到空的固件目录中。使用 `FROST_LINUX_PREBUILT=1` 时，`linux_boot` 会检查分阶段生成的镜像，并生成 `sw64.mem`，同时不会调用固件构建工具。`opensbi_smoke` 的 `clean` 会继续匹配固件。`distclean` 则将其移除。
- Debian 内核及其头文件必须与驱动程序模块的应用程序接口规范相匹配。
- OpenOCD 是 Ubuntu 的一个软件包，`OPENOCD_VERSION` 则是它必须报告的上游版本。当基础镜像发生变更或归档文件更新导致版本发生变化时，镜像构建会失败，此时需要更新 ARG 和 README 文件，然后运行 `debug_openocd_test`。
- riscv-vector-tests 在单独的构建阶段使用 `GO_VERSION` 中指定的 Go 版本，归档文件校验和为 `GO_SHA256`。测试套件通过 `go.sum` 固定 Go 模块版本，`RISCV_VECTOR_TESTS_COMMIT` 则固定套件版本，并通过子模块条目固定所用的 riscv-test-env 版本。 `pspike` 是内置在最终镜像中的，它会与自己的 Spike 进行关联，因此 Spike 的更新会重新构建它。该套件的 Go 代码需要 C 编译器来处理其 TestFloat 案例，而 C 编译器会在构建阶段被安装。更新完成后，运行 `./scripts/frost.py run python3 tests/test_riscv_vector_tests.py --pattern '^vadd\.vv$'`。
- QuickCheckVEngine 在自身阶段中使用了 Ubuntu 的 GHC，该工具必须报告 `GHC_VERSION` 状态，`QCVENGINE_HACKAGE_INDEX_STATE` 则修复了 Haskell 的依赖问题。Sail 版本的发布可以更改配置模式或默认设置：快速测试会验证 [`sail_frost.json`](../verif/testrig/sail_frost.json) 状态，而 [TestRIG](../verif/testrig/README.md) 运行则用于检查其余部分。

为了验证更新效果，需要运行 `doctor` 和 `check`，对内存层中的形式验证和综合结果进行仿真，重新生成 Spike 参考结果，执行扩展部分的测试，然后从零开始重新构建 Linux 镜像。 CI 在 QEMU 环境下启动 Linux 镜像，使用 QEMU 自带的 OpenSBI 以及 FROST 的模块，初始的镜像大小为 256 MiB，之后会扩展到 3 GiB。每次启动过程中，系统必须输出 `FROST_NET10G_MODULE_PASS`、`FROST_MEMERR_MODULE_PASS` 和 `FROST_USERSPACE_STRESS_PASS` 信息，并成功进入登录提示符。在 3 GiB 的启动过程中，内核节点数据的分配量必须超过 4 GiB。为了检查编译器更新对基准测试的影响，可以使用 [Spike 指令计数验证框架](../sw/apps/coremark/iss/README.md) 以及匹配的基准测试运行。QEMU 和仿真不会替代 [硬件回归](../fpga/README.md#hardware-regression)。
