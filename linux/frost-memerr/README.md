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

# `frost_memerr`: 内存错误单元的 Linux 驱动程序

`frost_memerr` 是 FROST 内存错误单元的 Linux 驱动程序，而 `frost,memory-error` 是设备树节点。该单元([`memory_error_unit.sv`](../../hw/rtl/cpu_and_mem/memory_error_unit.sv))会统计 DDR 控制器产生的已纠正和未纠正的 ECC 错误，这些错误由 X3 的读取器从控制器处获取，而 DDR 则返回的错误信息会传递给缓存层次结构。内核的 Debian 版本没有 EDAC 内核（`CONFIG_EDAC` 未被设置），因此驱动程序通过内核日志和 sysfs 进行报告。它的打包方式类似于 [NIC 驱动程序](../frost-net10g/README.md)：一个脱离树模块，DKMS 会为每个安装的内核重新构建该模块，而 `debian_kernel.py` 则用于构建 FROST 测试初始化文件系统。

| 文件 | 内容 |
|---|---|
| `frost_memerr.c` | 驱动程序（仅适用 GPL-2.0 或 BSD-2-Clause 许可协议，`MODULE_LICENSE("Dual BSD/GPL")`） |
| `Kconfig` | `FROST_MEMERR` 表示在树状结构中的构建版本。`dkms.conf` 的 `BUILD_EXCLUSIVE_CONFIG` 会重复其依赖项。 |
| `Makefile` | kbuild 文件，用于内核树以及外部模块的构建（`make -C <kernel build dir> M=$PWD`），该文件始终会构建模块。 |
| `dkms.conf` | DKMS 包 `frost-memerr`。其 `PACKAGE_VERSION` 是驱动程序的 `MODULE_VERSION`。 |

## 它的功能

X3 在消费者进行复位后会提交一份待处理的 ECC 报告，并立即再次进行轮询。因此，每次启动时最多只能报告一次存在问题的 UE。已经报告的 CE 计数不会计入新的总数中。即使轮询失败，系统仍然可以传递其在停止之前获得的字段数据。

在探测阶段，驱动程序会报告自复位以来的计数，并在启用所有中断源之前处理待处理错误。探测阶段和每个中断都会读取由 `STATUS` 指示的新 CE 和 UE 地址，通过写入 1 来清除采样位，然后重新读取这些地址，最后再次检查 `STATUS`。如果地址发生变化且其位被清除，驱动程序会报告这两个样本。在 W1C 之后进行的捕获会使其位保持开启状态，因此下一级中断会处理该情况，即使地址再次发生变化。每次调用最多只会清除一个位，即使在连续捕获的情况下也是如此。

驱动程序在清除操作之后采样计数，并在记录之前完成所有寄存器的读取。它将在 `KERN_CRIT` 处记录不可纠正的错误，将已纠正的错误记录为警告，并将 DDR 错误响应记录为错误。消息的发送受到速率限制。计数增加可能包括已经等待下一次中断处理的事件。该单元无法提供跨寄存器的原子快照。地址、最新的 AXI 方向、响应代码和 ID 是独立的观察结果，因此 ID 已经能够描述比日志中的计数更晚的一次事务。

每个被观察到的修正错误的地址都会将一个清洗操作排入工作项的队列中。驱动程序将其页面映射为 `vmap(..., PAGE_KERNEL)`，并对线路中的八个字分别执行 `amoadd.d` 操作，结果为零。FROST 甚至会写入未改变的 AMO 结果。在 Zicbom 系统中，驱动程序会针对覆盖该缓存行的每个缓存块发射 `cbo.clean`，并在移除映射之前发射 `mb()`。这样可以将修正信息写回 DDR，以实现新的 ECC 保护。在没有内核或 CPU 逐出支持，也没有报告块大小的情况下，AMOs 仍然可以运行，而写回操作则依赖于缓存逐出。连贯的 DMA 和 NIC 写操作需要等待每个 AMO 的原子窗口，因此 scrub 无法用较早的值覆盖同时进行的设备写操作。即使线性映射别名不可用，临时映射仍然可以写入。只有完全位于系统内存中的线路，并且其 `struct page` 位为在线状态，才会被访问。其他地址，包括系统内存之外的保留固件地址，则会被跳过。

一个合格的填充可以传递修正后的数据。而 SLVER 或 DECERR 读取操作则会使缓存中的缓存行失效，从而引发一个精确的加载访问故障（原因 5），适用于 CPU 加载操作，或者作为存储/AMO 访问故障的诱因。当 Linux 接收到同步错误时，AMO 上的 RISC-V 异常表项以及 `cbo.clean` 允许任一指令返回 `-EFAULT`。驱动程序会在遇到第一个错误时停止，解除页的映射，记录受速率限制的物理线地址，并在 `scrub_skipped` 中统计一次请求次数。工作者继续处理下一个排队中的任务。

只有那些能够完成所有八个 AMO 以及任何必需的缓存清理操作的缓存行，才会计入 `scrubbed_lines` 中。如果写回操作失败，hart 可能会停止工作，且无法从这种停止状态中恢复。驱动程序无法从这种停止状态中恢复。

该单元仅保留每种类型的最新地址。在读取之前，之前的捕获数据可以被覆盖，且相同地址会在 W1C 合并之前再次出现。X3 读取器在每个轮询间隔最多只能捕获一个修正错误的地址，有些报告甚至没有地址。保留每一个捕获结果需要硬件缓冲或背压机制。驱动程序最多可以排队 64 个被观测到的地址。当队列已满、遇到不安全的地址、临时映射失败或扫描过程中出现故障时，会触发 `scrub_skipped` 的递增。未被观测到的捕获结果不能被视为被跳过的扫描操作。

一个延迟的工作项通过线性映射，以每 64 字节缓存行读取一个 8 字节的 `copy_from_kernel_nofault` 字段来遍历系统 RAM。当发生 L2 未命中时，会读取整行数据，并让 DDR 控制器检查其 ECC 校验。当发生 L2 命中时，则不再检查 DDR 数据。未被映射的页面是可以被容忍的，没有在线 `struct page` 的页面则不会被读取。一次批量处理最多可以尝试读取 4096 行数据，如果未能成功读取所有页面，则会在达到时间限制后停止处理。由监控程序发现的错误会被使用相同的中断和清除路径进行修正。

只读模块参数 `patrol_seconds` 用于设置完整巡查的目标时间。其默认值为 `86400`（一天），`0` 则禁用巡查功能。工作会分散在巡查过程中进行，每次巡查的批次数量较少，且速度较慢。调度方式和批次限制可能会导致快速请求的巡查任务耗时更长。在加载模块时设置参数，例如 `modprobe frost_memerr patrol_seconds=3600`。重新加载模块以更改该参数。

该设备的 sysfs 目录 `/sys/bus/platform/drivers/frost_memerr/40021000.memory-controller/` 包含只读属性：

| 属性 | 内容 |
|---|---|
| `ecc_active` | 1. 如果某板的 ECC 读取器处于活动状态（在 X3 模式下进行轮询，并带有检查功能） |
| `ecc_polls` | 成功的 ECC 轮询。X3 读取器通常在两次轮询之间等待 262,144 个时钟周期。 |
| `ce_count`, `ue_count` | 已修正的错误，以及读者报告的可非修正的错误 |
| `axi_read_errors`, `axi_write_errors` | DDR 对缓存层次结构的读取和写入的响应 |
| `ce_addr`, `ue_addr` | 每种最新错误的 64 字节行的物理地址，以及捕获到的地址 |
| `scrubbed_lines` | 线扫描已完成，包括使用 debugfs 进行调试操作 |
| `scrub_skipped` | 已跳过或处理错误的擦除请求，包括自测试过程中故意发出的 MMIO 请求 |
| `patrol_lines` | 成功的巡逻读取，每行一个 |
| `patrol_passes` | 已完成的系统 RAM 遍历操作，包括那些读取被跳过或出现错误的行 |

这五个硬件计数器在设备复位时开始计数，并在 `4294967295` 时达到饱和状态，之后继续复位。当达到上限时，计数的增加只提供一个下限值。进一步的粘性错误指示仍然会产生速率限制的通知，但无法得到确切的误差值。即使 `ecc_active` 为 1，饱和的 `ecc_polls` 也会使读者的活性状态无法确定。无论是 W1C 还是重新加载驱动程序，都无法复位硬件计数器。这四个软件计数器在驱动程序探测时开始计数，在重新加载时也会复位。 X3 的控制器在每次轮询间隔中捕获一个已纠正的错误地址，并在其 UE 状态通过 JTAG 清除之前，还会捕获一个无法纠正的错误地址。CPU 进行的每次无法纠正的读取也会返回一个错误响应，这些错误响应会被 `axi_read_errors` 统计。

## debugfs

在 `/sys/kernel/debug` 处挂载了 debugfs 后，驱动程序在 `frost_memerr/` 中提供了两个文件。根进程可以将物理地址写入到 `scrub`。驱动程序会将该地址向下取整为 64 字节的字节数，并同步地进行清除操作。如果请求被跳过，对于不在有效 RAM 范围内的地址，返回 `ENXIO`，对于映射失败的情况，返回 `ENOMEM`，对于同步 AMO 或缓存清理故障，返回 `EFAULT`。进行清除操作需要具有 MMU 的 RV64 内核。其他版本的系统在执行原子操作时返回 `EOPNOTSUPP`。

```bash
echo 0x80200000 > /sys/kernel/debug/frost_memerr/scrub
cat /sys/kernel/debug/frost_memerr/selftest
```

读取 `selftest` 会分配一个页面，填充一个模式，通过物理地址路径清除所有行，并检查该模式是否仍然存在。此外，还需要拒绝单位自身的 MMIO 地址。它会精确地输出 `FROST_MEMERR_SELFTEST_PASS` 或 `FROST_MEMERR_SELFTEST_FAIL`。在固定内核的 4 KiB 页面上，成功运行会添加 64 行被清除的数据，并跳过一个请求。此测试在没有注入 ECC 错误的情况下进行软件路径的测试。

在 FROST 镜像中，运行 `pytest -m slow tests/test_frost_memerr_driver.py` 以在 QEMU 上启动固定的 Debian 内核，并加载一个测试模块。该模块会将有效的 RAM 请求映射到一个未支持的物理页面，从而引发实际的 AMO 故障，同时检查工作线程的下一个请求以及 debugfs 中的错误。最后，通过写入器成功执行了清除操作。该测试还在未映射的虚拟地址上发射 `cbo.clean`，以触发其异常表项。QEMU 可以无需进行总线传输即可检查该指令的地址转换情况。

仿真程序 `sw/apps/ecc_scrub_test` 从 BRAM 中运行，并测试写回机制。DDR 模型在对其测试线路进行写操作时返回 SLVERR 错误，`AXI_WR_ERRS` 会统计这些写操作次数，如果写回失败，则会导致 CPU 停止运行。进行一次干净的读取之后再进行逐出操作，则不会产生任何写操作。上午八点，Eight AMO 的测试平台会保留数据，并使缓存行保持脏状态。下面的 `cbo.clean` 操作会强制进行一次写入操作，且不会逐出缓存行，测试平台会在终止时检查这一操作。请使用 `./scripts/frost.py cocotb ecc_scrub_test` 来运行该操作。

## 在 FROST 测试中，initramfs 与硬件回归问题

`../debian_kernel.py module` 根据固定的 Debian 内核头文件构建驱动程序，而 `../debian_kernel.py initramfs` 则添加模块以及一个用于加载该模块并输出 `FROST_MEMERR_MODULE_PASS <release>` 的启动脚本。详情请参阅 [驱动模块](../README.md#driver-modules)。硬件回归的 `linux_boot` 阶段包括构建模块、将其安装到 NFS 根目录的 `/usr/local/bin` 中、在登录后通过 `patrol_seconds=10` 加载该模块，以及运行 debugfs 自测试。这一过程需要其通过线、预期的擦除计数器、逐步推进的巡逻读取操作，以及在 150 个一秒的等待时间内完成完整的巡逻。在 X3 上，ECC 读取器必须处于活动状态，且其未饱和的轮询次数必须不断增加。如果最终样本达到饱和状态，则无法通过活度检查，因为该状态是未知的。在 VCU118 上，无需进行与 CPU 兼容的 ECC 读取器操作。两个板上的所有四个硬件错误计数都必须为零。该阶段会按照默认的每日速率重新加载模块，之后继续操作。

## 作为 Debian 上的 DKMS 模块

作为该板上的 root 用户，通过访问此仓库：

```bash
kernel_release=$(uname -r)
apt install dkms "linux-headers-$kernel_release"
dkms add linux/frost-memerr
ver=$(sed -n 's/^PACKAGE_VERSION="\(.*\)"$/\1/p' linux/frost-memerr/dkms.conf)
dkms build "frost-memerr/$ver" -k "$kernel_release"
dkms install "frost-memerr/$ver" -k "$kernel_release"
```

udev 在启动时从设备树节点中加载该模块。与 NIC 驱动程序不同，它不需要挂载 NFS 根目录，因此不必包含在 initramfs 中。

## 更换驱动程序

- 每当驱动程序发生变化时，在 `frost_memerr.c` 和 `PACKAGE_VERSION` 中的 `dkms.conf` 处对探测 `MODULE_VERSION` 进行碰撞检测。`tests/test_frost_memerr_driver.py` 会检查这些探测是否匹配，将寄存器映射与单元进行比较，然后执行 `sw/lib/include/memory_error.h` 操作，并针对驱动程序的探测和 IRQ 路径重新执行捕获和计数器饱和检测。
- 遵循内核的编码风格：在修改文件后运行内核的 `scripts/checkpatch.pl --no-tree -f` 命令。仓库的 C 语言格式化和许可证头处理程序会跳过本目录。
