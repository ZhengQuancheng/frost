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

# `frost_net10g`: 网卡对应的 Linux 驱动程序

`frost_net10g` 同时驱动 10GBASE-R 网卡和 VCU118 的 1G RJ45 端口。两者都使用 `frost,net10g` 设备树绑定方式。该驱动程序是 Debian 系统中的非树状模块。DKMS 会在每个安装了相应头文件的内核时重新构建该驱动程序，而 `debian_kernel.py` 则负责为 FROST 测试初始化文件系统构建该驱动程序。 [网卡硬件参考手册](../../hw/rtl/peripherals/nic/README.md) 涵盖了寄存器、描述符、中断以及复位行为。

在硬件广告 `ABI_CTRL.EXTENDED_SUPPORTED` 模式下，驱动程序在每次网卡复位后请求一个 64 位连贯/流式 DMA 掩码，并选择扩展模式。它会在扩展的 16 字节描述符布局中发布完整的 64 位缓冲区地址，并且为每个环基址设置一个对齐的 64 位 MMIO 存储。此时，完成操作所使用的字是第 3 个字，而不是传统的第 2 个字。如果硬件或内核的 DMA API 不支持这种模式，驱动程序将保持复位默认的传统描述符布局，并使用 32 位 DMA 掩码。硬件仍然会拒绝超出其配置的内存地址范围的描述符，内核的内存映射必须仅描述已安装且可用的 RAM。

由 `ethtool -k <interface>` 报告的卸载任务：

| 特性 | `ethtool -k` 线 | 硬件的功能 |
|---|---|---|
| 分散-聚集 | `scatter-gather: on`, `tx-scatter-gather: on` | 一个帧是由一系列描述符组成的，每个描述符对应一个 skb 段。因此，栈在传递片段时不会进行复制操作。 |
| TX 校验和 | `tx-checksum-ip-generic: on` (`NETIF_F_HW_CSUM`) | 对于非 GSO `CHECKSUM_PARTIAL` 数据包，硬件需要有一个偶数起始值，以及一个偶数且非零的校验和偏移量，这两个值的范围均不超过 254 字节。驱动程序会在第一个描述符中编码这些参数，并在硬件无法处理该请求时使用 `skb_checksum_help()` 来表示这一情况。 |
| 接收校验和 | `rx-checksumming: on` | 网络接口控制器报告帧在以太网头部之后的总和，随后驱动程序设置 `CHECKSUM_COMPLETE`。 |
| RX 复制断点 | `ethtool --get-tunable <interface> rx-copybreak`, `ethtool --set-tunable <interface> rx-copybreak N` | 最多 N 字节的帧，包括以太网头部，会被复制到一个小的 skb 结构中，以便其接收片段能够立即返回到池中。默认值为 256，取值范围为 0 到 1024，值为 0 则禁止复制。这些更改在接口处于活动状态时会生效。 |
| TCP 分段 | `tcp-segmentation-offload: on`, `tx-tcp-segmentation: on`, `tx-tcp6-segmentation: on` | 一个参数描述符和一段最多为 64 KB 的数据，会生成具有精确头部的 MSS 大小段，驱动程序会使用伪头部之和来初始化校验和，而不包括长度信息，并将那些阶段无法处理的 SKB 数据（如超过 160 字节的头部数据）发送给软件 GSO。 |
| 中断调节 | `ethtool -c`, `ethtool -C <interface> rx-usecs N rx-frames N tx-usecs N tx-frames N` | NIC 采用每方向的延迟和完成计数。首次完成时，延迟为 0 会触发中断。计数为 0 时，计数阈值将被禁用。`tx-frames` 计数成功的描述符状态写入次数，包括 `PARAM` 以及所有散列描述符。使用 `tx-frames 2` 时，一个包含两个描述符的数据包可以达到阈值。 |
| 64 位直接内存访问 | `highdma: on` | 扩展描述符布局（当硬件支持时） |
| 环大小 | `ethtool -g`, `ethtool -G <interface> rx N tx N` | 从 64 到 4096 个条目的双幂次接收和发送环结构（默认情况下，接收环为 4096 个条目，发送环为 512 个条目），其他大小的数据结构也会采用类似的设置。在创建新的环结构时，需要关闭现有的接口，然后再重新打开。 |
| 流量控制 | `ethtool -a`, `ethtool -A <interface> rx on tx on` | IEEE 802.3 标准中的 PAUSE 功能适用于两个端口。当设置为 `rx on` 时，发射器会在接收到帧后暂停一段时间。当设置为 `tx on` 时，MAC 设备在接收端口占用率达到较高水平时发送 PAUSE 指令，安排以 advertised pause 时间的一半为间隔进行刷新操作，并在占用率降至较低水平时发送释放指令。传输模块会等待帧的边界（参见 [网卡刷新限制](../../hw/rtl/peripherals/nic/README.md#registers)）。以 8 字节为单位时，默认的低标记值是极限值除以 4 后向下取整的结果。默认的高标记值是极限值减去该四分之一值，但最高不超过极限值减去四个字节。MAC 模块会接收并计数传入的 PAUSE 帧（`rx_pause_frames`）。自动降频功能已关闭。需要 `ABI_CTRL` 位的第 5 位处于激活状态。 |
| 接收 FIFO 大小 | `devlink dev param set platform/<dev> name rx_fifo_bytes value N cmode runtime` | NIC 的 RX 入口 FIFO 的字节限制，以 8 为间隔，从 64 开始到内置深度为止。默认情况下，该限制为内置深度（SoC 中为 64 KiB）。FIFO 写入器会在超过该限制时报告两个 8 字节字的满状态。在 64 字节的限制下，写入器会在六个字处停止，自动暂停请求会在四个字处开始，使用 `tx on` 表示。`devlink dev` 列明了设备名称。运行中的接口会在新的限制下重新关闭和重新打开，与环形大小相同。如果没有 `RX_FIFO_LIMIT`，则硬件上不会显示该信息。 |
| 硬件统计信息 | `ethtool -S` | NIC 的 64 位计数器（帧数、字节数、过滤次数、截断次数、描述符错误次数、中断次数、MAC 溢出次数、错误帧次数、FCS 错误次数、PCS 错误块次数、传输失败次数、描述符不足导致的溢出次数、GMII 前导码及错误诊断、PCS 状态事件，以及 PHY 管理样本），有关名称与偏移量信息，请参阅硬件参考文档。不支持的计数器读数为零。每次开启时进行的复位操作会清除这些计数器。 |
| 回环 | `loopback: off` | MAC 或 PMA 回环模式，仅在接口关闭时更改 |

GMII 错误统计描述了每个启用字节周期时接收器的状态：

| 计数器 | 名称 | 含义 |
| --- | --- | --- |
| 16 | `rx_gmii_preamble_drop` | 在 SFD 之前被拒绝的帧，一次在进入 WAIT_END 时 |
| 17 | `rx_gmii_rx_er` | 在接受了 SFD 之后，RX_ER 以 RX_DV 的高值爆发在 DATA 中 |
| 21 | `rx_gmii_er_preamble` | 在 IDLE 或 PREAMBLE 阶段寻找 SFD 时，RX_ER 以 RX_DV 高电平状态持续输出脉冲 |
| 22 | `rx_gmii_er_carrier_ext` | RX_ER 以 RX_DV 的低电平状态爆发，包括载波扩展和虚假载波 |
| 23 | `rx_gmii_short_ifg` | 当空闲字节时间少于 12 次时，RX_DV 会上升，合法接收路径间隔的缩小也计入其中。 |
| 24 | `rx_gmii_preamble_er_accepted` | 在容忍了一次 0x55 错误之后，仍然接受这些 SFD，以严格模式进行生产调试 |

计数器 17 和 21 在传输过程中会省略突发数据，而 WAIT_END 则会在其 SFD 之前就丢弃已被拒绝的帧。突发数据指的是符合 RX_ER 条件的上升沿，而不是错误字节的计数。在 10G 端口上，所有这些 GMII 统计数据均为零。

DP83867 物理层不提供 FCS 错误计数。`phy_fcs_last` 和 `phy_fcs_sum` 统计信息被保留，读取值为零，其名称和位置仍保留在 `ethtool -S` 中。使用 `rx_mac_bad_fcs`，即 MAC 设备自身接收到的 FCS 错误计数器，来诊断帧检查失败的情况。

Scatter-gather 仅在 `ABI_CTRL` 位 6 标识的硬件支持描述符链时提供，较早的硬件则接收线性数据包。TX 完成和复位操作分别在其最终描述符位置释放映射，使用匹配的单个缓冲器或页面 DMA 解除映射操作。 TCP 分段同样需要第 3 位和第 4 位。带有扩展头部的 IPv6 数据包采用软件分段方式，因此路由头部能够保留其最终目的地的校验和种子值。该驱动程序需要 skb 线性部分中的完整 IP 和 TCP 头部，并将短小、格式错误或分割的头部发送给软件进行分段处理。在更改校验和种子值之前，该机制使得固定的 TCP 头部可以被写入。

在设置中断调节延迟之前，需要打开 NIC 节点中的 `clock-frequency` 所包含的驱动程序 `TICK`。该值会舍入到最接近的每微秒的循环数，且最小值为 1。如果频率缺失或为零，则会产生警告，并保留硬件的默认设置。

当 `ABI_CTRL` 位的第 3 位为 1 时（表示支持校验和卸载），校验和功能会生效。此时，驱动程序会在每次打开设备时设置第 2 位，以便网卡能够报告接收数据的校验和。`ethtool -K <interface> rx off tx off sg off` 位用于进行比对操作，`rx` 位和 `tx` 位则在下个数据包传输时生效，无需重新打开设备。

该驱动程序没有模块参数。对于环大小，使用 `ethtool -G`，对于 FIFO 字节数，使用 devlink 运行时参数。没有 FIFO 深度寄存器的硬件会保持其硬件限制，因此驱动程序省略了该 devlink 参数。

已接受的写入操作会立即达到 FIFO 限制，而 PAUSE 控制参数可以立即读取。繁忙的邮箱会推迟最新设置的传递，直到 MAC 完成处理。在打开设备时，驱动程序可能需要重新尝试启用 RX 功能，直到 MAC 完成相关设置。

默认的 RX 描述符环占用 64 KiB 的空间，包含 4096 个 16 字节的条目。可供发布的描述符数量为 4095 个。在 MTU 为 1500 且页面大小为 4 KiB 的情况下，已发布的缓冲区占用 8 MiB 的空间，此外还需要考虑描述符和页面池的维护工作。TX 描述符环在默认情况下占用 8 KiB 的空间，包含 512 个条目。由于 Debian 内核的 17 个片段限制，驱动程序会在空闲描述符数量低于 28 时停止传输操作，并在空闲描述符数量达到 56 时重新启动传输操作。即使是最低级的 64 个条目环也仅有 63 个可用插槽。

RX 缓冲区来自一个 DMA 映射的页面池。在 MTU 1500 时，两个缓冲区共享一个页面，较小的 MTU 则可以容纳更多的缓冲区。如果缓冲区过大无法共享，则需要使用一个或多个页面的完整分配空间。每个 skb 负责其分配的片段，包括由池返回的填充数据。当所有片段返回后，页面会被重新使用。更改 MTU 需要接口处于关闭状态。跨回程传输的 skb 会保留在原始池中。

当 `dma_dev_need_sync()` 要求时，驱动程序会在读取数据之前先同步接收到的数据。在最后一个数据片段返回后，缓存会同步设备的所有分配数据。具有一致性功能的 NIC 直接进行 DMA 映射，无需进行缓存维护，描述符排序在每种平台上都使用 DMA 屏障。

<a id="recovery-after-a-mac-restart"></a>

## MAC 重启后的恢复

失去 RX 或 TXREADY 会清除该方向的启用状态，并中断硬件载波传输。Linux 可能已经报告载波中断。第一个 NAPI 轮询会定期检查每个开放接口上的 `CTRL` 状态。延迟任务每 100 毫秒执行一次，而 LINK 事件会触发立即检查。只有 LINK 能够确定载体。

每次检查最多进行一次写入操作，以恢复那些 READY 位已设置为未命中的使能位。在 MAC 确认了重放过的 FIFO 和暂停设置之前，RX 仍然可以拒绝其使能操作。只有当至少有一个未命中的使能位生效时，驱动程序才会读取 `CTRL` 并计数一次恢复操作。当载波处于开启状态时，速率受限的日志会记录该写入操作所恢复的方向。任何仍然处于禁用状态的方向都有机会在下一次检查中得到机会，即使是在空闲的链路上也是如此。

每个环中的网络接口控制器都会从保留的 HEAD 处恢复。已发布的缓冲区及其 DMA 映射会保留其所有者。关闭、重新配置或移除接口会同步地停止检查操作，之后会复位各个环。

<a id="diagnosing-carrier-loss"></a>

### 诊断载波丢失

`ethtool -d <interface> raw on` 读取七个本机字节序为 32 位的字，这些字存储在寄存器转储版本 1 中。它们的顺序为 `LINK`、`PHY_CTRL`、`STATUS`、`PHY_STATUS`、`CTRL`、`IRQ_STATUS` 和 `IRQ_MASK`。这些读取是连续的。这些读取不会改变中断状态和计数器的值，并且会省略直接内存访问的地址。

将 `LINK` 位的第 8 位与 Linux 系统的相关位进行比较。如果硬件显示的是运营商信号，而 Linux 系统却显示不出来，那么请检查 LINK 中断位（第 3 位）及其掩码设置。由于硬件载波较低，请检查 `STATUS[5:4]` 中的 READY 位以及时钟、块锁定、误码率、故障情况以及 `LINK` 中的发送准备状态。块锁可以在故障情况下持续存在。收发器会重试未命中的锁定操作。`PHY_CTRL` 记录了请求的回环模式。在关闭接口之前，请读取计数器，因为复位会清除这些计数器。

## 驱动程序文件

| 文件 | 内容 |
|---|---|
| `frost_net10g.c` | 驱动程序（仅适用 GPL-2.0 或 BSD-2-Clause 许可协议，`MODULE_LICENSE("Dual BSD/GPL")`） |
| `Kconfig` | 对于该目录的树内构建，使用 `NET_VENDOR_FROST` 和 `FROST_NET10G`。`dkms.conf` 的 `BUILD_EXCLUSIVE_CONFIG` 会重复其依赖项。 |
| `Makefile` | kbuild 文件，无论是在内核树中的 `drivers/net/ethernet/frost/Makefile` 部分，还是用于外部模块的构建（`make -C <kernel build dir> M=$PWD` 部分），它始终会构建出一个模块。 |
| `dkms.conf` | DKMS 包 `frost-net10g`。其 `PACKAGE_VERSION` 是驱动程序的 `MODULE_VERSION`。 |

## 在 FROST 测试中的初始文件系统

`../debian_kernel.py module` 根据固定的 Debian 内核头文件构建驱动程序，而 `../debian_kernel.py initramfs` 则添加模块以及用于加载该模块的启动脚本。详情请参阅 [驱动模块](../README.md#driver-modules)。

## 作为 Debian 上的 DKMS 模块

Debian 的内核并不包含这个驱动程序。需要使用 DKMS 来安装它，这样每当内核更新时，模块也会随着内核头文件的安装而重新生成。

作为该板上的 root 用户，通过访问此仓库：

```bash
kernel_release=$(uname -r)
apt install dkms "linux-headers-$kernel_release"
dkms add linux/frost-net10g
ver=$(sed -n 's/^PACKAGE_VERSION="\(.*\)"$/\1/p' linux/frost-net10g/dkms.conf)
dkms build "frost-net10g/$ver" -k "$kernel_release"
dkms install "frost-net10g/$ver" -k "$kernel_release"
```

在另一台机器上运行 riscv64 根树时，[NFS 根目录指南](../../docs/debian_nfsroot.md) 的步骤 1 和 3 会通过 `chroot` 执行这些命令。

`ls /lib/modules` 列出了已安装的内核版本，`uname -r` 则标识正在运行的内核，如果没有 `-k`，则 DKMS 会为正在运行的内核构建相关组件。`dkms add` 将目录复制到 `/usr/src/frost-net10g-<version>`。DKMS 会安装 `/lib/modules/<version>/updates/dkms/frost_net10g.ko.xz` 并运行 `depmod`。要同时安装固定的 Debian 13 `trixie-backports` 内核和头文件，请启用 `trixie-backports`，并传递带有相应 `linux-image-*`、`linux-headers-*` 和 `linux-kbuild-*` 包的 `-t trixie-backports`，如同在 [NFS 根目录指南](../../docs/debian_nfsroot.md) 步骤 1 中所做的那样。

该模块的 `of:N*T*Cfrost,net10g` 别名允许 udev 在内核找到网卡的设备树节点时加载它。加载该模块会使内核被视为非树状结构，除非该模块使用内核信任的密钥进行签名，否则该模块会被视为未签名（`OE`）。其许可证不会增加任何标记。

<a id="an-nfs-root-needs-the-module-in-the-initramfs"></a>

### NFS 根目录需要 initramfs 中的模块

Debian 的内核将 NFS 客户端作为模块来构建，并且没有 `ip=` 自动配置机制。因此，它会从 initramfs 中挂载 NFS 根目录（使用 initramfs-tools，`boot=nfs`），而该 initramfs 必须包含这个驱动程序。initramfs-tools 的默认 `MODULES=most` 通过目录来选择网络驱动程序（`drivers/net`），这忽略了 DKMS 的 `updates/dkms`。因此，需要列出这个模块：

```bash
echo frost_net10g >> /etc/initramfs-tools/modules
update-initramfs -u -k "$(uname -r)"
```

内核更新会将模块复制到每个新的 initramfs 中。apt 在配置内核及其头文件之前会解包新的内核及其头文件，因此内核的钩子函数在 initramfs 之前就构建模块。请查看 `lsinitramfs /boot/initrd.img-<version> | grep frost_net10g` 以获取更多信息。如果内核的头文件在后续的安装过程中先于内核到达，DKMS 会等到该内核的初始化文件系统生成之后才会构建模块，此时需要再次运行 `update-initramfs -u -k <version>`。 `hw_regression.py` 的 Linux 预加载过程会解压 initramfs 的早期部分和第一个压缩文件，使用 `unmkinitramfs` 进行解压，接着使用 `modinfo -F version` 读取每一个解压后的 `frost_net10g` 副本，并要求每个副本都符合 `MODULE_VERSION` 的要求，之后，Linux 阶段会在启动后检查加载的模块的 `/sys/module/frost_net10g/version`，在进行网络测试之前，因此驱动程序的更改需要更新相应的版本。

### 升级软件包

加载后的模块版本可在 `/sys/module/frost_net10g/version` 处获取，`modinfo -F version frost_net10g` 则显示已安装的模块版本。

DKMS 将每个 `PACKAGE_VERSION` 作为独立的包进行管理。要升级到新版本，需要删除旧版本，按照上述步骤添加并安装新版本，然后重新构建 initramfs 镜像。DKMS 会自行处理这些操作：

```bash
dkms remove frost-net10g/<old version> --all
rm -r /usr/src/frost-net10g-<old version>
# 按照上述步骤，对 DKMS 进行添加、构建并安装新版本：
update-initramfs -u -k all
```

## 更换驱动程序

- 为所部署的每个 Debian 内核保留一个构建源。驱动程序根据 `struct devlink_param` 中的类型独立选择 `get` 和 `validate` 回调，因此也能处理回迁代码。使用 `dkms build` 针对每个目标内核的头文件进行测试。持续集成仅涵盖固定内核。
- 每当驱动程序发生变化时，将 `frost_net10g.c` 和 `PACKAGE_VERSION` 中的 `MODULE_VERSION` 与 `dkms.conf` 中的内容进行合并。`tests/test_frost_net10g_driver.py` 负责检查这些内容是否匹配，以及驱动程序、其 DKMS 包装格式和模块构建是否一致。
- 更新 [Linux 控制台设备](../../tests/fixtures/x3_linux_boot_console.log) 中的 `FROST_DRIVER_VERSION` 结果，以匹配驱动程序的要求。保留终端转义字符和 CRLF 行结束符。
- 遵循内核的编码风格：在修改文件后运行内核的 `scripts/checkpatch.pl --no-tree -f` 命令。仓库的 C 语言格式化和许可证头处理程序会跳过本目录。
- 如果 Debian 采用了较新的内核系列，在依赖该内核之前，需要先根据新的内核头文件重新编译模块（`dkms build`）。在同一内核系列中，内核的更新会重新编译相同的源代码。
