# 使用 NFS 根文件系统启动 Debian

本指南介绍如何在 Alveo X3 上启动 Debian 13（trixie，riscv64）。根文件系统位于 NFS 服务器上，开发板通过 FROST 网卡和 10GBASE-R 光纤链路访问该服务器。JTAG 加载器将 Debian 内核、initramfs、OpenSBI 和设备树打包。启动时，initramfs 加载 FROST 网卡驱动模块，并将 NFS 导出目录挂载为 `/`。启动接口详见 [Linux 参考文档](../linux/README.md)。

VCU118 可通过 RJ-45 或 QSFP1 接口使用相同的内核、驱动和 NFS 配置。加载器和网络接口的选择方法见 [VCU118 指南](../boards/vcu118/README.md#debian-over-nfs)。以下命令适用于 X3。

示例中服务器地址为 `192.0.2.1`，开发板地址为 `192.0.2.2`，NFS 导出目录为 `/srv/nfs/debian`。请按实际环境替换。加载器默认使用板卡的 CPU 时钟频率。若构建时采用分频时钟，可通过 `FROST_CPU_CLK_HZ` 指定实际频率。

## 环境要求

开发板对网络环境的要求如下。

| 项目 | 要求 |
|---|---|
| 链路 | 将 SFP+ 10GBASE-R 光模块插入 X3 上标有 2 的 DSFP28 插槽，用光纤连接到对端匹配的光模块。对端可为服务器网卡端口、交换机端口或两端均工作于 10G 的介质转换器。网卡使用该插槽的通道 1（GTY X0Y28），即 SFP+ 模块占用的通道。详见[网卡集成](../hw/rtl/peripherals/nic/README.md#integration)。 |
| IP 地址 | 使用 IPv4。initramfs 在挂载根文件系统前根据内核参数 `ip=` 配置地址。可以使用静态地址，也可以使用 DHCP。使用 DHCP 时，请为开发板的 MAC 地址设置保留地址，并将租期设为无限或足够长。initramfs 仅在启动时获取一次租约，此后不会续租。Debian 不会使用该租约提供的 DNS 服务器。 |
| MAC 地址 | 使用网络中唯一的本地管理地址（`FROST_LINUX_MAC`）。所有开发板的默认值都是 `02:11:22:33:44:55`。 |
| NFS 服务器 | 在 Linux 上使用 `nfs-kernel-server`，通过 TCP 提供 NFSv3 服务。initramfs 使用 `vers=3,tcp,hard` 挂载，所用的 klibc `nfsmount` 仅支持 NFSv2 和 NFSv3，因此服务器必须支持 NFSv4 以外的版本。为每块板单独导出一套 riscv64 根文件系统，允许该板的 IP 地址读写，并设置 `no_root_squash`。 |
| 防火墙 | 允许开发板通过 TCP 访问服务器的 rpcbind（111）、mountd 和 nfsd（2049）。mountd 默认使用动态端口，可在 `/etc/nfs.conf` 的 `[mountd]` 节中设置 `port=` 来固定端口。 |
| apt（可选） | 需要 DNS，以及通往 Debian 镜像站或 apt 代理的网络路由。开发板没有 RTC，还需要外部时间源。 |

运行加载器的主机需要安装 Vivado、Python、Make、`dtc` 和 [RISC-V 工具链](tooling.md#shared-risc-v-toolchain)，并且能够读取内核和 initramfs 文件。加载器会自行构建缺失的[固件或测试镜像组件](../linux/buildroot-external/README.md#build)。打开 UART 终端，设置为 115200 波特、8N1。

## 1. 构建根文件系统

在服务器（Debian 或 Ubuntu）上以 root 身份运行以下命令。`mmdebstrap` 和后续的 `chroot` 会通过 binfmt 注册的 QEMU 用户态模拟器执行 riscv64 程序。所有路径都使用 `${R:?}`，因此未设置 `R` 时命令会拒绝执行，避免误改服务器自身的文件。

```bash
apt install nfs-kernel-server mmdebstrap qemu-user qemu-user-binfmt
# 如果 QEMU 版本早于 9.1（Debian 12、Ubuntu 24.04），则需要安装 qemu-user-static。
# 替代 qemu-user 和 qemu-user-binfmt。一个非 Debian 的服务器
# 无论是 Ubuntu 还是其他系统，也需要 debian-archive-keyring。
R=/srv/nfs/debian
mmdebstrap --arch=riscv64 \
  --include=openssh-server,ca-certificates,dbus,libpam-systemd,systemd-timesyncd \
  trixie ${R:?} http://deb.debian.org/debian

# 启用 trixie-backports，并安装固定的 7.3 内核及其头文件，
# kbuild，以及 DKMS。
echo 'deb http://deb.debian.org/debian trixie-backports main' \
  > ${R:?}/etc/apt/sources.list.d/trixie-backports.list
chroot ${R:?} apt-get update
chroot ${R:?} apt-get install -y --no-install-recommends -t trixie-backports \
  linux-image-7.3.4+deb13-riscv64=7.3.4-1~bpo13+1 \
  linux-headers-7.3.4+deb13-riscv64=7.3.4-1~bpo13+1 \
  linux-headers-7.3.4+deb13-common=7.3.4-1~bpo13+1 \
  linux-kbuild-7.3.4+deb13=7.3.4-1~bpo13+1 \
  dkms
```

该树结构大约需要 1.2GB 的空间，包括内核头文件以及构建工具。明确的源代码选择 `trixie main` 和 `trixie-backports main`，添加您需要的更新和安全源。chroot 操作开始时，会复制服务器的解析器设置。

`trixie-backports` 7.3 内核（`CONFIG_RISCV_ISA_SUPM=y`）提供了用于 FROST 的 `Ssnpm` 指针掩码技术的 `Supm` 标记地址接口，`trixie-backports` 中的 `linux-base` 用于填充 `/boot/vmlinux-7.3.4+deb13-riscv64` 和 `update-initramfs`，同时 `/boot/initrd.img-7.3.4+deb13-riscv64` 被写入。手动启动适用于任何已安装的内核及其对应的初始化文件系统，硬件回归则需要固定的版本号（`python3 linux/debian_kernel.py release` 会显示它）。

## 2. 配置树状结构

在服务器上以根节点编辑该树结构。使用 `no_root_squash` 时，系统会将这些文件视为根节点的内容。

```bash
R=/srv/nfs/debian

# SSH：仅使用密钥进行 root 登录。
install -d -m 700 ${R:?}/root/.ssh
install -m 600 /path/to/key.pub ${R:?}/root/.ssh/authorized_keys
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' \
  > ${R:?}/etc/ssh/sshd_config.d/keys-only.conf

# 名称。mmdebstrap 复制了服务器的/etc/hostname 和/etc/resolv.conf 文件。
echo frost > ${R:?}/etc/hostname
printf '127.0.0.1\tlocalhost\n127.0.1.1\tfrost\n' > ${R:?}/etc/hosts

# 保留内核的接口名称，即 eth0，同时遵循 udev 的命名规则。
ln -sf /dev/null ${R:?}/etc/systemd/network/99-default.link

# 该解析器可以到达该开发板，该副本可能是一个本地存根（127.0.0.53）。
rm -f ${R:?}/etc/resolv.conf
echo 'nameserver <resolver-ip>' > ${R:?}/etc/resolv.conf

# 该开发板能够到达的时间点。它没有 RTC 功能，并且以 systemd 的方式启动操作系统。
# 设置时钟之前，暂时拒绝当前存储库的元数据。
mkdir -p ${R:?}/etc/systemd/timesyncd.conf.d
printf '[Time]\nNTP=<ntp-server>\n' > ${R:?}/etc/systemd/timesyncd.conf.d/ntp.conf

# 控制台 root 自动登录，由硬件回归需求。
mkdir -p ${R:?}/etc/systemd/system/serial-getty@ttyS0.service.d
cat > ${R:?}/etc/systemd/system/serial-getty@ttyS0.service.d/autologin.conf <<'EOF'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin root --noreset --noclear --keep-baud 115200,57600,38400,9600 - ${TERM}
EOF

# 给较慢的比特流足够的时间，让 udev 能够创建 ttyS0。
mkdir -p ${R:?}/etc/systemd/system.conf.d
cat > ${R:?}/etc/systemd/system.conf.d/device-timeout.conf <<'EOF'
[Manager]
DefaultDeviceTimeoutSec=300s
EOF
```

- initramfs 会在 Debian 启动之前配置 eth0，并通过它挂载根文件系统。因此，重新命名或重新配置 eth0 会导致系统无法访问其根文件系统。在 `/etc/network/interfaces` 和 `interfaces.d` 中不要包含 eth0，并且为其禁用 DHCP 客户端、systemd-networkd 以及 NetworkManager。
- 在步骤 3 之前创建 `99-default.link` 掩码：在那里构建的 initramfs 会复制该掩码。
- `/etc/fstab` 不需要根条目，initramfs 会挂载 `/`。
- root 账户没有可用的密码。可以通过 SSH 登录，或者通过上述自动登录功能在控制台登录。

## 3. 构建 DKMS 驱动程序和初始化文件系统镜像

为固定内核构建 [`frost_net10g`](../linux/frost-net10g/README.md) 和 [`frost_memerr`](../linux/frost-memerr/README.md) DKMS 模块，并将 `frost_net10g` 添加到 initramfs 中。在服务器上的仓库根目录下执行此操作。需要显式传递 `-k`，因为 chroot 中的 `uname -r` 会报告服务器的内核信息。

```bash
R=/srv/nfs/debian
K=7.3.4+deb13-riscv64
net_ver=$(sed -n 's/^PACKAGE_VERSION="\(.*\)"$/\1/p' linux/frost-net10g/dkms.conf)
cp -r linux/frost-net10g ${R:?}/tmp/
chroot ${R:?} dkms add /tmp/frost-net10g   # 将其复制到 /usr/src/frost-net10g-$net_ver 目录下
chroot ${R:?} dkms build "frost-net10g/$net_ver" -k "$K"
chroot ${R:?} dkms install "frost-net10g/$net_ver" -k "$K"
rm -r ${R:?}/tmp/frost-net10g

memerr_ver=$(sed -n 's/^PACKAGE_VERSION="\(.*\)"$/\1/p' linux/frost-memerr/dkms.conf)
cp -r linux/frost-memerr ${R:?}/tmp/
chroot ${R:?} dkms add /tmp/frost-memerr   # 将其复制到 /usr/src/frost-memerr-$memerr_ver 目录下
chroot ${R:?} dkms build "frost-memerr/$memerr_ver" -k "$K"
chroot ${R:?} dkms install "frost-memerr/$memerr_ver" -k "$K"
rm -r ${R:?}/tmp/frost-memerr

# initramfs-tools 的默认配置中，MODULES=most 选项会将一些 DKMS 模块排除在外。请列出这些被排除的模块。
grep -qxF frost_net10g ${R:?}/etc/initramfs-tools/modules || \
  echo frost_net10g >> ${R:?}/etc/initramfs-tools/modules
chroot ${R:?} update-initramfs -u -k "$K"
chroot ${R:?} lsinitramfs "/boot/initrd.img-$K" | grep frost_net10g
```

在 chroot 环境中列出已安装的内核时，如果存在多个内核，则使用 `ls /lib/modules`，将 `K` 设置为目标发行版。`lsinitramfs` 必须显示该版本模块目录下的 `frost_net10g.ko`（可能已压缩）。保留 `MODULES=most`，以便 initramfs 包含 NFS 客户端。

## 4. 导出它

在板的链接上给服务器一个地址（这里为 192.0.2.1/24），然后：

```bash
echo '/srv/nfs/debian 192.0.2.2(rw,sync,no_subtree_check,no_root_squash)' >> /etc/exports
exportfs -ra
rpcinfo -p | grep -w nfs     # 必须通过 TCP 列出版本 3
showmount -e localhost       # 列出出口项
```

如果版本 3 缺失，请在 `/etc/nfs.conf` 中的 `[nfsd]` 下设置 `vers3=y`，然后重新启动 `nfs-server`。

将导出文件存放在专用的文件系统中，或者将其大小受限的备份镜像保存在具有独立预留空间的存储设备上。随着板载设备的写入操作，稀疏的备份文件会不断增大。如果备份文件存放在服务器的根文件系统中，可能会占用该文件系统的可用空间。以下示例将树结构迁移到基于文件系统的存储系统中，同时暂停了相关操作。请将镜像存储在专用存储设备上，并使用 `/srv/nfs` 进行存储管理。

```bash
truncate -s 20G /srv/nfs/debian.img          # 稀疏文件，随着数据的写入而增长
mkfs.ext4 -q -F -L frost-root /srv/nfs/debian.img
# 当主板停止运转时，将树状结构移入其中，并安装到其位置上。
mkdir /mnt/img && mount -o loop /srv/nfs/debian.img /mnt/img
cp -a /srv/nfs/debian/. /mnt/img/ && umount /mnt/img
mv /srv/nfs/debian /srv/nfs/debian.old && mkdir /srv/nfs/debian
echo '/srv/nfs/debian.img /srv/nfs/debian ext4 loop,nofail,defaults 0 2' >> /etc/fstab
mount /srv/nfs/debian && exportfs -ra
```

`nofail` 未命中了某个镜像，该镜像可能会阻塞服务器自身的启动过程。之后需要重新启动该板卡：服务器会内部识别出一个已导出的文件系统，而交换分区则会改变这个识别结果。

## 5. 启动

构建并编程比特流，打开 UART 控制台，并加载树状结构的内核和初始化文件系统：

```bash
./fpga/build/build.py x3
./fpga/program_bitstream/program_bitstream.py x3
K=7.3.4+deb13-riscv64      # 步骤 3 的 K，树结构中的/boot 版本
FROST_LINUX_NFSROOT=192.0.2.1:/srv/nfs/debian \
FROST_LINUX_IP=192.0.2.2::192.0.2.1:255.255.255.0:frost:eth0:off \
FROST_LINUX_KERNEL=/srv/nfs/debian/boot/vmlinux-$K \
FROST_LINUX_INITRD=/srv/nfs/debian/boot/initrd.img-$K \
  ./fpga/load_software/load_software.py x3 linux_boot
```

- 对于分时钟构建，将 `FROST_CPU_CLK_HZ` 设置为配置的 CPU 时钟频率（以 Hz 为单位）。
- 给每个电路板分配一个独立的 `FROST_LINUX_MAC`。
- `FROST_LINUX_IP` 采用内核的 `ip=` 语法。对于带有生成的设备树的手动加载，将其设置为未设置则选择 DHCP。
- 内核和 initramfs 的路径必须是绝对路径，并且能够在加载主机上读取。Debian 的 `vmlinux-<version>` 是一个未压缩的 RISC-V `Image`，不需要进行任何转换，而压缩后的 `vmlinuz-<version>` 则无法使用。内核会自行解压 initramfs。
- 请查看包装器的摘要，其中 `Linux Image` 的相关内容，在 X3 阶段，还要查看 `memory 0x40000000 B` 的相关内容。加载过程需要几分钟时间。

加载完成后，多用户启动大约需要三分钟。控制台显示的是 NIC `IP-Config: eth0 complete`、NFS 挂载点以及 systemd 的启动过程。`Unknown kernel command line parameters` 代表 `boot=nfs`、`nfsroot` 和 `ip`，预计这些资源会被 initramfs 占用。使用静态 IP 地址时，initramfs 也可能报告缺少搜索或名称服务器的值，因此，应在根树中配置 DNS。

## 6. 验证

```bash
# 可选，适用于能够读取树状结构的客户端：固定主板上的主机键。
k=$(cut -d' ' -f1,2 /srv/nfs/debian/etc/ssh/ssh_host_ed25519_key.pub) &&
  echo "192.0.2.2 $k" >> ~/.ssh/known_hosts

ssh root@192.0.2.2
uname -r                       # 打包的内核：7.3.4+deb13-riscv64 版本
lsmod | grep frost_net10g      # 由 initramfs 加载的 NIC 驱动程序
findmnt /                      # 192.0.2.1:/srv/nfs/debian, NFS 版本=3... 硬件支持，不支持锁定，传输协议为 TCP
systemctl is-system-running    # 运行，使用systemctl --failed命令列出所有失败的单元
free -m                        # X3 的 1 GiB 内存中，约有~940 MiB 未被使用
```

## 7. apt 软件包管理器

一种为棋盘提供通往镜像路径的方法是在服务器上使用 NAT 功能，上述 `ip=` 已经将其称为棋盘的网关。这需要 `iptables`：

```bash
echo 'net.ipv4.ip_forward = 1' > /etc/sysctl.d/90-board-nat.conf
sysctl -p /etc/sysctl.d/90-board-nat.conf
cat > /etc/systemd/system/board-nat.service <<'EOF'
[Unit]
Description=NAT for the board's subnet

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/iptables -t nat -A POSTROUTING -s 192.0.2.0/24 ! -d 192.0.2.0/24 -j MASQUERADE
ExecStop=/usr/sbin/iptables -t nat -D POSTROUTING -s 192.0.2.0/24 ! -d 192.0.2.0/24 -j MASQUERADE

[Install]
WantedBy=multi-user.target
EOF
systemctl enable --now board-nat.service
```

当 `ip_forward` 被设置为时，服务器会为所有通过它进行路由的主机转发流量，除非其 `FORWARD` 策略为 `DROP`。在共享网络中，`DROP` 是更安全的选择，Docker 会将其设置为默认值。在 `DROP` 下，同时接受棋盘上的通信及其回复，并在 `[Service]` 部分为每个规则提供相应的删除操作：

```text
ExecStart=/usr/sbin/iptables -I FORWARD -s 192.0.2.0/24 -j ACCEPT
ExecStart=/usr/sbin/iptables -I FORWARD -d 192.0.2.0/24 -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
ExecStop=/usr/sbin/iptables -D FORWARD -s 192.0.2.0/24 -j ACCEPT
ExecStop=/usr/sbin/iptables -D FORWARD -d 192.0.2.0/24 -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
```

合适的代理可以替代 NAT：将 `Acquire::http::Proxy "http://<proxy>:<port>/";` 放入 `/srv/nfs/debian/etc/apt/apt.conf.d/90proxy` 中。

在时钟达到时钟源之前，先从时钟正确的主机处设置时钟，然后再进行更新。每个步骤都需要几分钟的时间：时钟进行工作，而其根文件系统则通过网络进行传输。

```bash
ssh root@192.0.2.2 date -s @$(date +%s)
ssh root@192.0.2.2 'apt update && apt install -y <package>'
```

内核更新仅在下一次加载时生效，请参阅 [操作](#operation)。

<a id="hardware-regression"></a>

## 硬件回归测试

`linux_boot` 阶段需要 `FROST_LINUX_NFSROOT` 和 `FROST_LINUX_IP`。将它们设置在环境中，或者放在被 Git 忽略的 `fpga/site.env` 中。

```
FROST_LINUX_NFSROOT=192.0.2.1:/srv/nfs/debian
FROST_LINUX_IP=192.0.2.2::192.0.2.1:255.255.255.0:frost:eth0:off
```

在 X3 上，ISA 探测程序期望 Linux 默认情况下会暴露 V。关闭 `linux_boot` 以运行默认的阶段列表。

```bash
./fpga/hw_regression.py --board x3 linux_boot
```

该阶段从检出的缓存（`linux/debian-kernel`）中提取固定的内核，并从导出文件中获取 `boot/initrd.img-<version>`。`FROST_LINUX_KERNEL` 和 `FROST_LINUX_INITRD` 会覆盖这两个文件。`site.env` 也会接受这些覆盖，最终环境决定文件的版本。打包工具直接使用提供的 DTB（`--linux-dtb` 或 `FROST_LINUX_DTB`）。在 `/chosen/bootargs` 中包含 NFS 启动参数和 IP 设置，并将 `/chosen/linux,initrd-start` 和 `/chosen/linux,initrd-end` 与打包的 initramfs 匹配。该树结构必须符合所选的板卡、启用的 hart 的向量 ISA、时钟以及 DDR 容量要求。

除了需要手动启动的根之外，舞台还需要：

| 需要 | 为什么 |
|---|---|
| 加载主机上的导出目录 | 该阶段会读取树的控制台配置，并将程序安装到其中。如果服务器是另一台机器，则需要在加载主机上以相同的路径挂载导出文件，或者直接在服务器上进行回归测试。 |
| 从步骤 2 开始，控制台自动登录 | 该阶段通过 UART 进行登录，而 root 没有可用的密码。 |
| `usr/local/bin` 可由运行回归分析的用户修改 | 在每次运行之前，阶段会从 `linux/buildroot-external/package/frost-stress` 中交叉编译 `frost_stress`、`frost_nettest`、`frost_isa_probe` 和 `frost_supm_probe`，并将它们安装到该阶段中。因此，它运行的程序都来自这个版本。该目录属于根目录，所以需要将那个目录 `install -d -m 755 -o <user> /srv/nfs/debian/usr/local/bin` 也包含进来。 |
| 在加载主机上的 riscv64 Linux 交叉编译器 | 使用 Debian 的 `gcc-riscv64-linux-gnu`，`FROST_LINUX_CROSS_COMPILE` 前缀，或者 Buildroot 构建过程中留在 `linux/build-mmu/host/bin` 中的工具链，来将这些程序构建为静态二进制文件。通过 `readelf` 对 `v` 和 `zve*` 的 ELF 属性进行预检查，并通过 `objdump` 检查向量指令编码以及向量 CSR 访问情况。指令扫描仅允许在名为 `isa_probe_` 开头的 `frost_isa_probe` 程序中使用这些编码。 |
| 固定在根节点上的内核版本 | 该阶段要求发布版本的启动横幅，并且需要先从打包的 `Image` 中读取发布信息。将该版本安装在根分区上，并将 `frost_net10g` 包含在 initramfs 中（步骤 3）。 |
| 缓存中的固定内核 | 除非 `FROST_LINUX_KERNEL` 指定了内核，否则缓存会填充 `linux/debian-kernel` 中的内核（或 `FROST_DEBIAN_KERNEL_CACHE` 中的内核），如果内核尚未存在，则预检查会失败。运行 `python3 linux/debian_kernel.py fetch` 以填充缓存。 |
| TCP 协议的 NFSv3 | 步骤 4. 预飞行阶段会向服务器发送一个 NFSv3 NULL 调用。 |
| 开发板自身子网中的服务器 | `frost_nettest` 关闭根节点的接口，并将其回环。与此同时，内核可能会发送针对服务器的 ARP 请求，测试会捕获这些请求，并在其计数器检查中予以考虑。当接口返回时，内核会恢复其连接的路由，但不会恢复通过网关的路由，因此位于网关后面的服务器可能会使根节点触发陷阱。预检查报告会指出适用的情况。 |
| 可执行的 `/dev/shm` | 在根链接中断的情况下，`frost_nettest` 从 `/dev/shm` 中的副本运行，因此 tmpfs 不得被挂载在 `noexec` 上。 |
| 驱动程序更改后生成的新的 initramfs | initramfs 携带了来自步骤 3 的 DKMS 构建文件。在编辑 `linux/frost-net10g` 之后，重复步骤 3。Preflight 工具会解压早期部分以及第一个压缩文件，使用 `unmkinitramfs` 进行操作。至少需要一个 `frost_net10g.ko`（包括 `.xz`、`.zst` 和 `.gz` 副本），并使用 `modinfo -F version` 来比较每个副本与 `linux/frost-net10g/frost_net10g.c` 中的 `MODULE_VERSION`。如果发生冲突，它会标记该文件以及两个版本。如果模块缺失或工具出现故障，系统会报告问题以及所需的版本。 Linux 阶段在启动后通过 `/sys/module/frost_net10g/version` 检查已加载驱动程序的版本。每次驱动程序发生变化时，在 `dkms.conf` 中触发 `MODULE_VERSION` 和 `PACKAGE_VERSION`。 |
| 加载主机上的 `unmkinitramfs` 和 `modinfo` | 需要在 `PATH`（`initramfs-tools-core` 和 `kmod`）上进行操作，以便预检查可以解压 initramfs（早期部分和第一个压缩文件），并检查 `frost_net10g` 的每个已解压版本。 |

在任何阶段对系统进行测试之前，需要先对测试用户空间和固件进行预构建或重用，并检查 `dtc`、导出功能、NFS 服务器、内核以及 initramfs 文件，还要确认 initramfs 中的驱动程序版本、自动登录功能，以及交叉构建过程是否正常。它报告的问题是 `ENV_FAIL`，而不是被测试设计的故障。如果没有 `--keep-going`，运行过程会显示问题为 `ERROR: linux_boot: ...`，并在第一阶段之前停止，没有总结信息。如果有 `--keep-going`，其他阶段会继续运行，而总结信息中会列出 `linux_boot`，状态为 `ENV_FAIL`。未命中、超时或失败的 `unmkinitramfs` 或 `modinfo` 工具会报告相同的环境故障，包括工具名称和步骤 3 的重建步骤。在启动进入 shell 提示符后，但在执行 `frost_nettest` 之前，Linux 阶段会读取 `/sys/module/frost_net10g/version`，如果加载的驱动程序版本不同、缺失或无法读取，则会在相同的步骤 3 重建指令下失败。

`--linux-timeout`（默认值为 1200 秒）涵盖了构建过程、JTAG 加载、启动以及测试环节。如果需要使用分时时钟模式，或者在进行首次构建时必须下载 Buildroot 工具链或内核，则需要增加此时间。

在回环载波超时的情况下，`frost_nettest` 会打印出 [链接寄存器](../linux/frost-net10g/README.md#diagnosing-carrier-loss) 以及接收计数器的值。允许再等待 30 秒，以便它能够报告一个延迟的载波情况，之后才会恢复接口并报告故障。这个观察间隔不会延长五秒的截止时间。

为了诊断间歇性的 `frost_nettest` 故障，将 `FROST_HW_NETTEST_REPEAT=<n>` 设置为 1 到 20，以在一次启动中运行该测试 n 次。每次重复都会恢复 MTU 和标志，启用 IPv6，并在下一次测试之前检查根节点。在最后一次报告 `FROST_NET_DIAG_PASS rep=<r>` 或 `FROST_NET_DIAG_FAIL rep=<r> <reason>` 之前发生的重复行为，如果未能结束捕获过程，则视为失败。每次重复行为会使链接保持关闭状态 65 秒，总共大约需要 80 次重复行为。因此，需要设置 `--linux-timeout` 来匹配这些重复行为。`FROST_HW_NETTEST_POKE_NFS=<s>` 会安排对 `/root` 下的新名称进行背景查询。它接受从 1 到 300 秒的延迟，这些延迟是从每次测试执行前的那一刻开始计算的。请选择一个在 65 秒的保持时间内内的延迟，以针对该中断。该阶段会打印出 `FROST_NET_DIAG: nfs poke scheduled at +<s> s`，并丢弃查找结果。

该阶段会检查 NFS 挂载和 systemd 的状态，并运行压力测试与计数器测试。systemd 必须报告 `running`，或者报告 `degraded`，其中只有部分 `session-N.scope` 单元失败，且这些单元的 `Result` 值为 `resources`。这些登录会话的延迟现象被视作可以接受的。任何失败的单元或结果都会导致该阶段失败。它加载了内存错误驱动程序，需要对其进行自我检测，并进行一次加速的 RAM 巡检，以确保没有内存错误发生。之后，它会将驱动程序重新加载到每日默认设置中。X3 检查要求 CPU 可感知的 ECC 轮询次数逐渐增加。 VCU118 通过 JTAG 在 `ddr_ecc` 阶段单独报告控制器的 ECC 状态。巡逻检查允许有 150 秒的等待时间。之后，它会运行 `frost_isa_probe` 来检查 ISA 发现以及寄存状态处理，并与 `--linux-isa-expect` 进行对比。默认情况下，在 X3 和 VCU118 上设置为 `present`，而在 `--vector` 情况下则不同。 Scalar VCU118 和 `--vlen 0` 选择一个 `absent` 探测期望值。X3 加载器使用其向量设备树配置文件。提供一个与配置的内核匹配的 DTB。显式的 `--linux-isa-expect` 设置探测的期望值。它还运行 `frost_supm_probe` 以通过 `prctl(PR_SET_TAGGED_ADDR_CTRL)` 检查 Supm 标记地址 ABI。该阶段从内核中名为 `ip=` 参数的接口上的 `/dev/shm` 执行 NIC 回环测试，并检查每次测试时报告的接口状态。在测试之前，会清除 dentry 和 inode 缓存。在链路断开之前，会打开 Sysfs 计数器和载体。该测试在读取计数器之前，使接口处于关闭状态长达 65 秒，这超过了 NFS 的默认目录属性缓存寿命。测试验证了在 MTU 1500 时的队列突发情况，包括接近 RX copybreak 阈值的帧长度，然后才检查巨型帧以及在 MTU 9000 时的拆除操作。该 shell 会保存 MTU 和标志，禁用 IPv6，并在测试过程中断开链接之前打开 MTU、标志以及 `disable_ipv6` 文件。之后，它会恢复保存的 MTU 和标志，并将 `0` 写入 `disable_ipv6`，而不考虑之前的 IPv6 设置。这些开放描述符避免了需要绝对访问 sysfs 或 proc 的查找操作，因为这些操作可能会重新验证 NFS 根目录的可达性。它会写入、同步并删除根目录中的文件，以确保根目录再次可访问。同时，它会将 `frost_stress`、`frost_nettest`、`frost_isa_probe`、`frost_supm_probe` 和 `frost_memerr.ko` 保留在 `/usr/local/bin` 中。重新加载 X3 镜像以进行全新启动：SYSRESET 不会恢复 DDR 中的可修改固件和内核镜像。

<a id="coremark-executables"></a>

### CoreMark® 可执行文件

[CoreMark®应用程序](../sw/apps/coremark/README.md#linux) 使用上游的 POSIX 移植层和 Linux 交叉编译器。静态程序 `frost_coremark_pgo`、`frost_coremark_tuned`、`frost_coremark_o3` 和 `frost_coremark_o3_rvc` 使用与 `/usr/local/bin` 中应力程序相同的标量 ELF 检查和原子安装方式。带有性能分析的构建需要与应用程序分支配置文件兼容的 GCC 版本。使用固定的 musl 编译器进行静态构建。构建时会检查上游的源文件清单。即使 C 库中没有使用的向量 routines，生成的 ELF 文件也会被拒绝。该记录中包含了 GCC 的目标三元组，这样就可以区分使用不同 C 库进行的构建。

默认的运行方式以及 `coremark` 组在预运行时会构建并安装这些程序。如果使用的 GCC 版本与参考版本不同，构建过程中可能会跳过这些程序，否则就会引发构建失败。因此，这些构建应使用 Buildroot 的 GCC 16.2 版本进行。在所有 Debian 检查通过之后，相同的 shell 会在 CPU 0 上运行每个选定的程序，并采用相应的性能和验证种子值。每次执行都会输出其 SHA-256 哈希值以及相关标志信息。运行程序会对比已安装的可执行文件与宾客机中的摘要信息，检查报告的标志，并要求退出状态为零，同时 CRC 值需匹配，且运行时间至少为十秒。

使用 `./fpga/hw_regression.py --board x3 --coremark-variant linux-o3` 仅用于 Debian 检查，而使用普通的 `-O3` 对则用于其他 Linux 选择器。其他 Linux 选择器为 `linux-pgo`、`linux-tuned` 和 `linux-o3-rvc`。最后一个选项会在 `linux-o3` 中添加 C 扩展。两者都使用 `-mcmodel=medany`。单独运行 `linux_boot` 或传递 `--skip-coremark` 可以跳过这些构建和测量。

<a id="operation"></a>

## 操作

- 每块板上一棵树。切勿将读写树导出到两块板上：initramfs 通过 `nolock` 进行挂载，因此文件锁是每块板内的。
- 根是一个 `hard` 挂载点。如果服务器或链接中断，需要继续处理与根块相关的进程，直到块恢复。该板在服务器重启后仍能正常工作。
- `no_root_squash` 表示开发板的 root 用户对树结构拥有完全的控制权，因此只需将其导出到开发板的地址空间中即可。
- 可以从一个地方同时管理树状结构的软件包：在软件包运行期间使用 apt 管理，或者在软件包停止运行后仅使用 chroot 管理。如果两个软件包管理器同时操作同一个 dpkg 数据库，会导致数据损坏。
- `reboot` 通过 OpenSBI 请求 SYSRESET。在 X3 上，当启动层打印出 `Reload BRAM and DDR` 时，重新加载两个映像文件。VCU118 的闪存启动会从闪存中重新加载其有效载荷。参见 [复位行为](../linux/README.md#memory-map)。在重新加载之前运行 `poweroff` 或 `sync`，以确保写入的数据能够到达服务器。

### 内核更新

apt 会在正在运行的内核旁边安装另一个内核。对于固定的 backports 内核，按照步骤 1 启用 `trixie-backports`，并使用 `-t trixie-backports` 来安装相同的内核镜像、头文件以及 kbuild 包。当某个内核的头文件在同一 apt 运行中到达时，DKMS 会先为 `frost_net10g` 和 `frost_memerr` 构建相关文件，然后再为 `update-initramfs` 构建其 initramfs，如果同时需要升级 `frost_net10g` 或 `frost_memerr`，则需要删除较早的 DKMS 版本，添加、构建并安装目标内核的源代码，然后运行 `update-initramfs -u -k <version>`。 [驱动程序指南](../linux/frost-net10g/README.md#an-nfs-root-needs-the-module-in-the-initramfs) 包含稍后到达的头部信息。然后：

1. 按照步骤 3，使用 `lsinitramfs` 检查新的 initramfs。
2. 加载新版本的 `vmlinux` 和 `initrd.img`（步骤 5）。系统会启动最后一次加载的内容。
3. 在加载之前，保持运行中的内核处于安装状态。树状结构中的 `/lib/modules/<version>` 表示在 initramfs 之后加载的每个模块。

`apt autoremove` 和 `apt full-upgrade`（同时还会移除未使用的内核）在板载运行时能够保留正在运行的内核。在服务器上的 chroot 环境中，`uname -r` 用于命名服务器本身的内核，因此 apt 无法判断该板载的是哪个内核。

## 故障排除

| 症状 | 检查 |
|---------|-------|
| eth0 从未出现，`SIOCGIFINDEX: No such device` | 运行 `lsinitramfs` 和 `dkms status`：已加载的初始化文件系统需要 `frost_net10g` 来加载内核。按照步骤 3 进行重建。 |
| DHCP `IP-Config: no response` | 请查看链接和 DHCP 预留信息，或者使用静态 IP 地址。 |
| 重复进行 NFS 挂载尝试，`No route to host` / `NFS over TCP not available` | 检查 10G 光链路、服务器地址、防火墙，以及通过 TCP 协议的 NFSv3 功能在 `rpcinfo -p` 上的运行情况。 |
| NFS `Permission denied` | 使用 `exportfs -v` 检查导出路径和客户端地址。 |
| 挂载尝试后没有找到 `/sbin/init` | 首先修复任何挂载错误，否则，请检查导出结果是否为完整的 riscv64 根目录。 |
| 挂载后服务权限错误 | 设置 `no_root_squash` 并重新导出。 |
| `nfs: server ... not responding` | 恢复服务器或链接，当返回信息后，硬挂载将重新启动。 |
| 在用户空间启动后，Root 停止响应 | 某些设备已被重新命名或重新配置为 eth0：请检查第 2 步中的掩码以及任何网络管理工具。 |
| ttyS0 设备超时，无法登录控制台 | 按照步骤 2 增加 `DefaultDeviceTimeoutSec`。SSH 仍然可以正常工作。 |
| `eth0: re-enabled RX after a MAC domain reset` | 信息链接恢复消息。 |
| apt 元数据尚未生效 | 设置时钟或固定 NTP 时间。 |
| apt 无法解析名称 | 检查 `/etc/resolv.conf` 及其解析器的路由。 |
| 模块在 `/lib/modules/<version>` 下缺失 | 保持运行中的内核已安装，安装其模块，或者加载已安装的内核。在 chroot 中的自动移除操作会看到服务器的内核。 |
| SSH 公钥拒绝 | 检查 `.ssh` 的关键键、根所有权以及模式为 700 的情况，同时检查 `authorized_keys` 的模式为 600 的情况。 |
| 登录时处于回归等待状态 / `Login incorrect` | 添加步骤 2 中创建的控制台自动登录插件。 |
| 回归报告显示系统 d degraded | 检查 `systemctl --failed` 和 `systemctl show -p Result <unit>`。只有 `session-N.scope` 出现故障且伴有 `Result=resources` 问题才被允许。 |
| `/dev/shm/frost_nettest: Permission denied` | 从 `/dev/shm` tmpfs 中移除 `noexec`。 |
| 回归 `ENV_FAIL` | 跟踪报告的导出、NFSv3、内核、initramfs、写入权限问题，或编译错误。 |
