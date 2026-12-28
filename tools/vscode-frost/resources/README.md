# FROST 内核寄存器描述

`frost-core.xml` 是 FROST 的 RV64 内核的一个可选 GDB 目标描述。它描述了整数寄存器 `pc`、浮点寄存器以及浮点控制寄存器，并省略了如 `vcsr` 这样的可选控制寄存器，因为这些寄存器可能会导致 GDB 的批量寄存器读取失败。该扩展在 `frost.registerDescription` 等于 `core` 时使用它。

| 寄存器 | OpenOCD 远程寄存号 | 线宽 |
| --- | --- | --- |
| `x0`–`x31`，使用 ABI 名称，以及 `pc` | 0–32 | 64 位 |
| `f0`–`f31`，使用 ABI 名称 | 33–64 | 64 位 |
| `fflags`, `frm`, `fcsr` | 66, 67, 68 | 64 位 |

每个寄存器都包含一个明确的 `regnum` 编号，该编号与 OpenOCD 的编号一致，包括 65 这个空缺位。在编辑此文件时，不要重新编号寄存器。请保留 CPU 和 FPU 功能所需的每个寄存器：如果描述中缺少某个成员，GDB 会拒绝该描述。浮点寄存器负责保存 OpenOCD 中的 `FPU_FD` 联合体，该联合体同时包含单精度和双精度数据，而浮点控制寄存器则负责保存 `save-restore="no"` 联合体及其 64 位的数据传输宽度信息。FROST 系统将 `fflags` 设置为第 4 位到第 0 位，将 `frm` 设置为第 2 位到第 0 位，而将 `fcsr` 作为 `{frm, fflags}` 使用，其位置为第 7 位到第 0 位。其他位的值都是零（参见 [CSR 文件](../../../hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv) 部分）。

## 加载描述

在新的 GDB 会话中设置该文件，让 **before** 连接到 OpenOCD：

```text
set tdesc filename /absolute/path/to/resources/frost-core.xml
target extended-remote 127.0.0.1:3333
```

该扩展在 `cppdbg` 设置命令中传递其已安装副本的路径。该设置仅替换该 GDB 会话中目标自身的描述，OpenOCD 和处理器保持不变。`unset tdesc filename` 则返回目标的描述。在更改后，需要重新启动调试会话，因为适配器会缓存寄存器元数据。

GDB 将 `set tdesc filename` 之后的所有内容都视为文件名，包括空格。不要将其加上引号：GDB 将引号视为名称的一部分，只有在打开失败时才会发出警告。使用 `-interpreter-exec console` 时，会将整个命令作为一个 MI 字符串来引用，其中不包含任何内部内容。

## 限制

该描述支持在切换到 BRAM 或 DDR 时读取和刷新寄存器。FROST 的调试模块通过抽象命令读取 GPRs，OpenOCD 则通过其程序缓冲 fallback 机制读取浮点寄存器和 CSRs。单独的寄存器监视功能以及 `info registers pc sp ra a0` 同样有效。

该文件没有通用的 CSR、性能分析计数器或向量寄存器。具有不同远程寄存器编号的服务器，或者具有不同 XLEN 或 FLEN 的内核，需要自己的描述。OpenOCD 的 [企业社会责任曝光逻辑](https://github.com/openocd-org/openocd/blob/b6ee13720/src/target/riscv/riscv.c#L4231) 显示了服务器本身所报告的数值。
