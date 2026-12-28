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

# FROST Buildroot 外部树（`BR2_EXTERNAL`）

这个外部树使用 Buildroot 2026.08.1 来构建 FROST 的 OpenSBI 固件以及一个小型的 BusyBox/musl 测试用户空间。这些组件包含了 Debian 固定的内核、FROST 的网卡模块以及内存错误模块。在这里，Buildroot 不会编译内核代码。在启动过程中，测试初始文件系统会加载这两个模块，并在登录提示符出现之前运行 FROST 的用户空间压力测试。

关于启动界面、内存映射以及内核需求，请参阅 [Linux 参考手册](../README.md) 文档。关于完整的 Debian 系统，请参阅 [NFS 根目录设置指南](../../docs/debian_nfsroot.md) 文档。

## 布局

| 路径 | 用途 |
| --- | --- |
| `external.desc`, `external.mk`, `Config.in` | Buildroot 外部树注册 |
| `configs/frost_rv64_defconfig` | OpenSBI 以及使用 Bootlin riscv64 `lp64d` 工具链构建的 musl 测试用户空间 |
| `package/frost-stress/` | 启动压力、信号返回、ISA 发现、超级指针掩码，以及 NIC 回环程序 |
| `board/frost/busybox-mmu.fragment` | BusyBox 配置（静态链接） |
| `board/frost/rootfs-overlay-mmu/` | 启动脚本与登录配置 |
| `board/frost/post-image-mmu.sh` | 构建固件，部署 Debian 的内核和驱动程序模块，并打包这些镜像文件 |
| `board/frost/frost_boot_image.py` | 为 JTAG 加载器打包固件、内核、设备树以及可选的 initramfs 文件。 |
| `board/frost/frost,net10g.yaml` | NIC 设备树绑定 |
| `board/frost/frost,memory-error.yaml` | 内存错误与设备树绑定问题 |

<a id="toolchain"></a>

## 工具链

Buildroot 和 Docker 镜像使用了 Bootlin 的 2026.08-1 最新版本 musl 指令包，并配备了 GCC 16.2.0 和 Linux 6.12 的用户空间头文件。

在原生构建之前，需要初始化子模块。defconfig 的工具链 URL 和 `patches/toolchain-external-custom/` 中的哈希值必须与 Dockerfile 中的 Bootlin musl 存档名称一致。在修改 Buildroot 或编译器之后，需要使用新的输出目录：Buildroot 无法在现有的目录内更换编译器。

<a id="build"></a>

## 构建

从仓库根目录开始，将构建结果输出到单独的目录中：

```bash
./scripts/frost.py run make -C linux/buildroot O=/workspace/linux/build-mmu \
  BR2_EXTERNAL=/workspace/linux/buildroot-external frost_rv64_defconfig
./scripts/frost.py run make -C linux/buildroot O=/workspace/linux/build-mmu \
  BR2_EXTERNAL=/workspace/linux/buildroot-external
```

首次构建时会下载外部工具链。输出文件会存储在 `linux/build-mmu/images/` 目录下：

| 文件 | 用途 |
| --- | --- |
| `Image-debian` | 扁平化、未压缩的 Debian 内核 |
| `rootfs-frost.cpio` | 使用 NIC、内存错误模块及其启动脚本测试初始文件系统。 |
| `rootfs.cpio` | 基础 BusyBox/musl 初始化文件系统，未压缩 |
| `fw_jump.bin` | OpenSBI 固件 |
| `frost.dtb` | 为选定的时钟和内存大小生成的设备树 |
| `sw.mem` / `sw.txt` | 低内存带宽引导层 |
| `sw_ddr.mem` / `sw_ddr.txt` | 包含固件、内核、设备树和初始化文件系统数据的 DDR 镜像 |

## 为电路板打包镜像

加载器会构建任何缺失的组件，并打包适用于板的时钟和 DDR 大小的映像：

```bash
./fpga/load_software/load_software.py x3 linux_boot
```

打包器从向量宽度和有效的 Zvvm 开关中选择矩阵名称。在为较早的向量配置准备 Linux 启动镜像时，传递 `FROST_LINUX_ZVVM=0` 以省略这些名称。

它设置 `FPGA_CPU_CLK_FREQ` 和 `FROST_LINUX_MEM_SIZE` 的值（X3 上为 1 GiB）。独立构建的时钟来自 `FROST_LINUX_BOARD`（默认值为 `x3`）和 `FROST_LINUX_VECTOR`。VCU118 在标量构建中使用 200 MHz 的时钟，在向量构建中使用 162.5 MHz 的时钟。独立镜像默认使用 64 MiB 的 DDR 内存。

```bash
./scripts/frost.py run make -C sw/apps/linux_boot
```

对于使用 NFS 协议的 Debian 系统，需要提供相应的导出文件、对应的内核文件以及初始化文件系统文件：

```bash
FROST_LINUX_NFSROOT=192.0.2.1:/srv/nfs/debian \
FROST_LINUX_KERNEL=/srv/nfs/debian/boot/vmlinux-<version> \
FROST_LINUX_INITRD=/srv/nfs/debian/boot/initrd.img-<version> \
  ./fpga/load_software/load_software.py x3 linux_boot
```

请使用绝对路径，在 `./scripts/frost.py run` 下，这些路径必须位于 `/workspace` 内，即检查点挂载的位置。`FROST_LINUX_IP` 用于设置内核的 `ip=`（默认值为 `dhcp`），而 `FROST_LINUX_MAC` 则用于设置主 10G 端口的 MAC 地址，这些地址会在一个生成的树结构中定义。在共享网络中，每个接口应使用唯一的 MAC 地址。 [NFS 根选项](../README.md#nfs-root) 描述了派生出的 VCU118 RJ-45 地址以及内核的 NFS 需求。

要加载从其他地方构建的镜像，需要为 BRAM 和 DDR 准备两种镜像格式，并设置 `FROST_LINUX_PREBUILT=1`。Makefile 使用 `.mem` 文件，而 JTAG 加载器读取 `.txt` 文件。

```bash
image_dir=/path/to/packed-images
cp "$image_dir"/{sw.mem,sw.txt,sw_ddr.mem,sw_ddr.txt} sw/apps/linux_boot/
FROST_LINUX_PREBUILT=1 ./fpga/load_software/load_software.py x3 linux_boot
```

加载器的清洁步骤会保留已分阶段的文件，同时跳过 Buildroot 的构建过程。加载器会检查每个已分阶段的 BRAM 垫片所传递的地址处的 DTB 文件。使用与电路板相匹配的镜像，启用 hart 的向量配置、时钟以及 DDR 容量。

## 内核和驱动程序模块

[`debian_kernel.py`](../debian_kernel.py) 负责获取并验证已固定的 Debian 内核，根据其头文件构建 [NIC](../frost-net10g/README.md) 和 [内存错误](../frost-memerr/README.md) 模块，并将这些模块添加到测试的初始文件系统（initramfs）中。[内核](../README.md#kernel) 和 [模块](../README.md#driver-modules) 部分在 Linux 参考文档中描述了相关的命令。

CI 在 QEMU 环境下构建这些仿真镜像并进行启动。当 NFS 和镜像覆盖功能未启用时，`fpga/linux_boot_soak.py` 会反复在 X3 和标量 VCU118 上启动测试镜像。`hw_regression.py` 阶段的 `linux_boot` 阶段则通过 NFS 从该树中的 OpenSBI 启动 Debian 系统。RTL 仿真则不会启动 Linux 系统。

## 测试程序

| 程序 | 用途 |
| --- | --- |
| `frost_stress` | 信号、进程和内存操作的启动时间压力，以及 futex 和原子操作，输出 `FROST_USERSPACE_STRESS_PASS` 或 `FROST_USERSPACE_STRESS_FAIL` |
| `frost_stress --counters` | 在子进程中运行固定的工作负载，并报告其循环次数、指令数（从子进程的启动到退出，通过 `perf_event_open` 进行计数）、经过的时间以及进程间通信量，此镜像中 `perf stat` 被替换了。 |
| `frost_sigprobe` | vDSO 信号返回探测 |
| `frost_isa_probe` | 查询内核通过实时设备树 `/proc/cpuinfo`、`riscv_hwprobe`、`AT_HWCAP` 和 `prctl` 暴露的 ISA 扩展，检查这两个设备树 ISA 属性在 Zfbfmin、Zvfbfmin、Zvfbfwma 及其前提条件上的一致性，并运行匹配的发现与寄存状态验证矩阵（`FROST_ISA_PROBE` / `FROST_ISA_PROBE_SUMMARY`） |
| `frost_supm_probe` | 验证 Supm 发现（`riscv_hwprobe` 和 `/proc/cpuinfo`），在 PMLEN 7 和 16 时通过 `prctl(PR_SET_TAGGED_ADDR_CTRL)` 启用用户指针掩码，执行标记加载、标记存储以及系统调用去标记操作，并在标记功能被禁用（`FROST_SUPM_PROBE` / `FROST_SUPM_PROBE_PASS`）时验证 `SIGSEGV` 在标记加载和存储上的故障 |
| `frost_nettest` | 驱动程序回环测试，可选的接口参数用于选择网卡。输出 `FROST_NET_LOOPBACK_PASS` 或 `FROST_NET_LOOPBACK_FAIL <reason>`，并关闭该接口，同时禁用回环功能。 |

`frost_nettest` 在断开链接之前，会打开接口的系统文件目录、数据包计数器、错误计数器以及传输层相关参数。同时，它会将打开的文件读取到零偏移量处，这样在回环操作时就不会经过 NFS 根目录。当根进程使用被测试的接口时，从 tmpfs 中加载一个静态副本，并打开所有需要用于恢复接口的文件，然后再开始测试。NFS 根阶段在测试之前会清除 dentry 和 inode 缓存，并设置 `FROST_NETTEST_EXPIRE_NFS_CACHE=1`。在首次读取计数器之前，缓存会保持该接口关闭状态 65 秒，这超过了 NFS 的默认目录属性缓存寿命。该阶段在恢复 MTU、标志和 IPv6 后，会检查根写入、同步和删除操作。

在启用回环功能的情况下，两次连续的载波读取必须成功。如果超过五秒的超时时间，测试会输出网络接口的连接寄存器及接收计数器，然后关闭该接口。测试还会继续观察 30 秒，并报告从最初的等待时间开始，首次出现的延迟上升情况。延迟的启动或诊断读取错误会导致超时判断保持不变。在禁用回环功能时，测试会跳过此检查。

在 NFS 根节点上，内核可能会在接口循环回传时发送自己的帧，通常每秒一次向服务器发送 ARP 请求。这些帧像测试帧一样通过 NIC。该测试捕获了第二个数据包套接字上的流量，并检查了空闲时间间隔以及验证过的流量峰值。发送和接收的数据包差值必须等于测试帧数加上捕获到的内核帧数。接收过滤器期望的每个内核帧必须完整返回一次，并携带其发送时携带的字节数据，直到 MAC 地址的填充部分。该测试在未经请求的帧、来自其他窗口的测试帧以及捕获中断的情况下也会失败。接收过滤器可以接受广播、多播以及接口自身的地址。对于其他站点的帧，比如发送到服务器的 TCP 段，被视为已发送，不得返回。在链路断开的空闲间隔期间，如果驱动程序在 `tx_dropped` 时刻统计到了某个内核帧未返回的情况，才会将其计入统计中。空闲间隔期间不会发送测试帧，也不应移动错误计数器。当出站内核帧数量超过 16 个时，检查窗口会失败，当出站帧的大小超过 MTU 加上头部的总大小时，也会失败，当出站帧的校验和不完整时，也会失败。如果捕获套接字无法打开，测试会显示相应的提示，此时空闲间隔期间可能根本不会记录任何帧。

在每个窗口的判决之前，测试会为除该窗口自身的帧之外的每个帧打印两条 `foreign frame` 行，每个窗口最多可打印 12 条这样的帧。第一行包含方向、长度、地址和协议类型，第二行则负责解码 ARP 数据包，支持使用 TCP、UDP 或 ICMP 进行 IPv4 通信，或者识别过时、重复或其他已运行的测试帧。`kernel frames` 行会报告内核处理过的帧数量，`capture` 行则显示窗口的统计信息以及套接字的丢包情况。 `frost_nettest --selftest` 负责检查解码器以及合成帧的核算工作。

在 MTU 为 1500 的情况下，队列在接收帧之前会先回填 600 个帧，这些帧的长度分别为 60、255、256、257、1023、1024、1025 和 1514 字节。系统会检查这些帧的内容以及它们在 RX 队列回填过程中的顺序，包括驱动程序默认的复制中断阈值的两侧情况。该设备随后选择 MTU 9000，用于短帧、全尺寸帧和巨型帧的传输，还用于队列中的突发传输，以及处理未完成的流量。测试报告分别记录了突发传输的次数，并在回环模式关闭时忽略了捕获统计信息。在回环测试期间，如果 RX 或 TX 错误计数器发生任何变化，则测试将失败。

`fpga/linux_boot_soak.py` 在通过压力测试后启动失败，但报告结果为 `counters=unavailable`，请参阅 [计数器访问](../README.md#counters-and-mcounteren)。

## 说明/注释

- 在 `busybox-mmu.fragment` 和 `rootfs-overlay-mmu/` 中自定义用户空间。当 VCU118 的 RJ-45 网卡没有 IPv4 地址时，测试初始化镜像会启动 DHCP。QSFP 网卡可用于回环测试。`frost_nettest` 使用数据包套接字。
- Buildroot 不会注意到经过编辑的软件包源代码。在修改了 `package/frost-stress/src/` 之后，需要使用 `frost-stress-rebuild` 进行重新构建，并重新生成镜像文件，而 `sw/apps/linux_boot` Makefile 会自动完成这两步操作。硬件回归构建过程会为 Debian NFS 根目录生成这些程序的静态副本。
- Buildroot 的输出目录记录了绝对路径，因此不要在 Docker 构建和原生构建之间，或者在不同版本之间共享同一个输出目录。后续的构建会重用由 defconfig 步骤保存的 `BR2_EXTERNAL` 路径。
- 从配置中移除软件包后，重新创建输出树。单独重新运行 defconfig 命令后，根文件系统中的旧软件包仍然存在。
- 镜像打包需要 `dtc`。`frost` 镜像已经具备该值，在其他地方，需要安装该值或设置 `BR2_PACKAGE_HOST_DTC=y`。
