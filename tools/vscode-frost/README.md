# FROST FPGA 调试器

此 VS Code 扩展可以编程 FROST X3 板卡，通过 JTAG 方式构建和加载软件，通过 GDB 和 OpenOCD 调试裸机程序，并提供一个双向 UART 控制台。它通过 Linux 主机运行，使用 FPGA 电缆，可以在本地或通过远程 SSH 进行连接，并调用仓库自带的构建和加载脚本。

需要官方版本的 VS Code 1.106 或更高版本，一个可信的 FROST 工作区，Microsoft 的 C/C++扩展程序，以及 FPGA 主机上的原生 Vivado、OpenOCD、Python 和 RISC-V GDB 工具。

常规 CI 会在执行 `npm ci` 和 `npm test` 的同时，进行 Linux 串行桥接测试。使用 `./scripts/frost.py run python3 tests/ci_required.py bridge` 从仓库根目录执行桥接检查。

## 本地构建和安装

从仓库根目录开始，使用固定的 Docker 镜像进行构建并安装：

```bash
./scripts/frost.py run bash -c 'cd tools/vscode-frost && npm ci && npm run check && npm test && npm run package'
code --install-extension tools/vscode-frost/frost-0.3.0.vsix
```

对于 Remote-SSH，在连接的窗口中运行 **Extensions: Install from VSIX**，以便扩展程序能够在 FPGA 主机上安装。安装或升级后重新加载窗口。如果不使用 Docker，则在 `tools/vscode-frost` 中运行相同的 npm 命令，并使用 Node.js 22 或更高版本。打包过程会创建一个本地 VSIX，并不会发布任何内容。

然后运行 **FROST: Configure Target**，接着运行 **FROST: Load Software** 或 **FROST: Load Software and Debug**。**FROST Serial** 终端会自动打开，**FROST: Show Output** 会显示构建和工具日志。

## 目标设置

**FROST: Configure Target** 请求获取 FT4232H 的 JTAG 串行端口信息以及精确的 Vivado 目标文件，此外还需要应用程序的详细信息、其布局信息，以及当应用该目标时所需的 CoreMark-PRO 模式。Vivado 目标是指 Vivado 所报告的完整路径，`127.0.0.1:3121/xilinx_tcf/Xilinx/<serial+channel>`，仅提供 FTDI 串行端口信息是不够的。如果仅用于连接操作，则可以将该字段留空。该扩展程序在端口 3121 上运行自己的硬件服务器，在端口 3333 上运行 OpenOCD，且这两个端口都必须处于空闲状态。

时钟和工具路径是机器范围的用户设置，因此设置同步不会复制这些设置。应用程序、放置方式以及时钟选择会更新现有的工作空间设置，或者直接修改用户设置。取消“配置目标”操作不会保存任何内容。

如果某个工具不在宿主机的 VS Code 的 `PATH` 目录下，请将其路径设置在 **Settings → FROST** 下（`frost.pythonPath`、`frost.openocdPath`、`frost.gdbPath`、`frost.vivadoPath`、`frost.hwServerPath` 也可使用）。只需提供可执行文件的路径，无需提供参数。GDB 的默认路径为 `riscv64-linux-gdb`。

| 设置 | 默认值 | 行为 |
|---------|---------|----------|
| `frost.repoRoot` | 工作区文件夹 | 相对于工作区文件夹的仓库根目录，或绝对路径下的仓库根目录 |
| `frost.cpuClockHz` | `322265625` | 编程后的比特流的时钟频率，对于 `--cpu-clock-div 2` 版本，用 `161132812` 表示 |
| `frost.bitstream` | 空无 | 用于程序命令的 `.bit` 文件，空文件会打开文件选择器 |
| `frost.elf` | 空无 | 用于附加的 ELF 文件，在应用程序的构建目录中使用了 `sw.elf` |
| `frost.loadTimeoutMs` | 2 小时 | 加载软件的超时时间，足以完成第一次的 Linux 版本构建 |
| `frost.toolTimeoutMs` | 5 分钟 | 调试加载和编程的超时时间 |
| `frost.startupTimeoutMs` | 20 秒 | 启动调试器或硬件服务器的超时时间 |

相对路径是相对于仓库来解析的。附件需要加载到的镜像的 ELF 文件，调试加载命令则使用它们刚刚生成的 ELF 文件。CoreMark-PRO 工作负载共享 `sw/apps/coremark_pro` 构建目录。

## 命令

| 命令 | 用途 |
| --- | --- |
| FROST：配置目标 | 保存电缆、Vivado 目标和应用程序设置。 |
| FROST：加载软件 | 使用仓库加载器支持的常规构建配置文件，构建任何 X3 应用程序，然后运行它。 |
| FROST：附加调试器 | 将 `cppdbg` 加载到已经加载的应用程序上。 |
| FROST：加载软件并调试 | 选择并保存一个调试应用程序，对其进行构建和加载，然后对其进行调试。 |
| FROST：程序比特流 | 对 FPGA 的易失性配置进行编程。 |
| FROST：程序比特流、加载与调试 | 选择并保存一个调试应用程序，对 FPGA 进行编程，然后加载并调试它。 |
| FROST：断开连接后重新启动 | 请求一个可以保持程序运行的分离操作，然后停止 OpenOCD。 |
| FROST：显示输出 | 打开 FROST 操作日志。 |
| FROST：开放串行控制台 | 打开或重新连接 UART 终端。 |
| FROST：关闭串行控制台 | 关闭终端并释放 UART 接口。 |
| FROST：应用聚焦布局 | 应用一个更安静的布局选项，同时保留之前的用户设置。 |
| FROST：恢复布局 | 恢复保存的设置，保留您自上次修改以来的所有更改。 |
| FROST：切换禅模式 | 进入或退出 VS Code 的禅模式。 |

<a id="loading-software"></a>

## 加载软件

FROST：Load Software 为所有应用程序提供仓库加载器支持的 X3 版本，包括 Linux 和基准测试，同时让 CPU 保持运行。它不会改变应用程序的调试命令设置。它要求对应用程序进行布局调整：

| 布局 | 效果 |
|---|---|
| BRAM / 默认应用程序布局 | 应用程序自身的布局，可能包括 DDR |
| DDR 重定位 | 通过 `--ddr`，采用固定布局的应用程序会保持该布局不变 |

CoreMark-PRO 工作负载还要求采用验证模式（`-v1`）或性能模式（`-v0`）。加载器对应用程序、板和布局的限制仍然适用。在再次进行操作之前，必须等待加载器退出，并且镜像复位完毕。如果加载操作被取消或中途失败，那么 CPU 及其调试模块将进入复位状态，除非 FPGA 镜像中仅包含释放计时器。在附加操作之前，需要重新加载加载操作。

## 串行控制台

**FROST Serial** 是一个原始的双向 UART 终端，接口类型为 8N1，不支持流控制或本地回显功能。因此，只有当程序进行回显操作时，输入的字符才会显示出来。停止 CPU 会阻止应用程序写入新的字符。此时，UART 会继续传输已经排队中的字节。可以通过 **FROST: Close Serial Console** 键关闭控制台，或者使用终端的关闭按钮 **Ctrl+]**。如果断开调试器连接，控制台仍然会保持打开状态。

| 设置 | 默认值 | 行为 |
|---------|---------|----------|
| `frost.serial.autoOpen` | `true` | 打开控制台以执行程序、加载代码和调试命令 |
| `frost.serial.port` | `auto` | 优先选择稳定的 `/dev/serial/by-id` 版本的 FT4232H `if02` 设备，该设备与 `frost.jtagSerial` 相匹配，如果不匹配，则使用仓库中的默认设备 `/dev/ttyUSB3`。不匹配或冲突的设备将被拒绝，请明确指定路径。 |
| `frost.serial.baudRate` | `115200` | 波特率 |

在更改这些设置后，请关闭并重新打开控制台。同时关闭那些会先读取该端口的其他程序：当控制台检测到有另一个读取器存在时，会拒绝使用该端口。在 JTAG 操作期间，该端口会保持开启状态，即使自动连接失败也不会停止 FPGA 的运行。粘贴的输入限制为 64 KiB，等待发送时无法使用。无需安装 pyserial。

## 焦点布局

**FROST: Apply Focus Layout** 会隐藏活动栏、状态栏、小地图和聊天按钮，并设置禅模式相关偏好设置。**FROST: Restore Layout** 会恢复保存的用户设置，但保留用户自上次修改以来的所有更改。[FOCUS.md](resources/FOCUS.md) 会列出各项设置，并解释如何将 [FROST 代码分析工具](resources/FROST.code-profile) 作为单独的 **FROST Debug** 配置文件导入。

## 调试

“Attach”会暂停当前正在加载的程序。调试加载命令以 `--debug` 开头，用于加载镜像，并为调试器提供该会话的 ELF 文件的私有副本。应避免同时构建共享构建目录的应用程序。调试加载过程会在加载器运行之前和之后检查 ELF 文件、镜像文件以及构建配置。如果出现不匹配的情况，调试器的启动将会被中断。如果加载器已经写入了镜像文件，那么在调试之前需要重新加载该镜像文件。

`linux_boot` 和 `opensbi_smoke` 是复合镜像，可以加载，但不能进行调试。FreeRTOS 程序支持对 CPU 和源代码进行调试，但不支持任务视图的调试。从调试构建的基准测试中的时间数据并非有效的得分，请使用 **FROST: Load Software** 进行测量。

在加载过程中，调试模块会保持复位状态，此时调试器的访问可能会丢失。加载器的最后一次写入操作会结束复位过程。而缺乏加载器中的 [命令词](../../boards/README.md#jtag-based-software-loading) 的 FPGA 镜像则会在定时器触发时结束复位过程。该扩展无法判断正在运行的是哪种类型的加载程序，因此管理的加载程序需要等待该计时器触发后才会开始启动 OpenOCD。等待时间为 `ceil(4 * 2^27 * 1000 / CPU_clock_Hz) + 250` 毫秒，在标准 X3 版本上大约相当于两秒。以其他方式加载这样的镜像后，在进行连接操作之前需要等待一段时间。

第一个站点取决于构建好的镜像：

| 构建镜像 | 初步调试停止 |
| --- | --- |
| BRAM 的条目处于零状态，`main` 存在，未初始化且不可写入的 DDR 数据 | 复位并停止程序，检查 PC 是否为零，然后执行到 `main` 处的临时断点。 |
| 相同的 BRAM 条件，不包括 `main` | 在 PC 零处进行复位和停止操作，适用于汇编源代码或指令步进情况。 |
| DDR 执行、初始化可写入的 DDR 数据，或另一个入口地址 | 在电缆交接后，当前 PC 的负载暂时减少。 |

在默认的 BRAM 布局中，应用程序仍然可能包含已初始化的 DDR 数据。程序可以在数据传输过程中进行更改，而复位操作无法恢复这些数据，因此当您需要更新这些数据时，需要重新加载镜像。 `isa_test` 在压缩指令测试中击败了 `s0`，因此帧指针解引用在这里不起作用。

## 电缆切换与清理

当主机上其他 OpenOCD 或 `hw_server` 进程正在运行，或者端口 3121 或 3333 正在被使用时，该程序、加载操作和调试命令将无法运行。该扩展不会接管或停止其他会话的服务器，因此请通过启动这些会话的方式来终止它们。它一次只执行一个操作，自行在 Vivado 和 OpenOCD 之间传输电缆，并在进度通知中提供取消功能。

以 **FROST: Disconnect and Resume** 结束会话，该目标请求断开连接，使程序继续运行。如果断开连接未被确认，扩展将回退到 VS Code 的通用停止功能，该功能可以请求终止目标，并无论如何都会停止 OpenOCD。在调试器崩溃或未确认的解离之后，请重新加载镜像，因为扩展无法保证软件断点已从内存中移除。

如果扩展程序无法确认其本机进程已停止，它会阻止新的操作。请检查 **FROST: Show Output**，确认电缆是否空闲，然后关闭并重新打开窗口。此清理操作不会阻止其他工具使用电缆。

<a id="debugger-scope"></a>

## 调试器范围

支持的功能包括：软件断点、源代码与指令步进、寄存器操作、局部变量以及调用栈。不支持的功能包括：硬件断点、监视点、Linux 调试、实时操作系统任务视图、性能分析或 ILA 视图，以及持久性闪存编程。 GDB 只能访问 BRAM 和 DDR，因此它永远不会读取会产生读取副作用的设备寄存器。

## 已知问题

- 该扩展版本是预览版。在测试板上，已经对 `hello_world` 和 `debug_target` 进行了调试测试，但其他应用程序的测试尚未进行。
- 如果对于像 `vcsr` 这样的可选 CSR，寄存器视图无法正常工作，请将 `frost.registerDescription` 设置为 `core`，以使用内置的 CPU 和 FPU 寄存器描述（[细节](resources/README.md)）。
- MIEngine 可以报告它假设为 `x86_64`，尽管 GDB 报告为 RV64。
- 反汇编视图可以尝试在 BRAM 起始位置以下进行读取，或者显示过时的断点字节。在调试控制台中，`-exec x/16i $pc` 和 `-exec info registers pc sp ra a0` 显示了实际的状态。
