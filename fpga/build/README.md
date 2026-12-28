# 构建向量镜像

在综合阶段选择使用 `--vector-fp-lanes` 表示的浮点通道数量。VLEN 决定了每个向量寄存器的位数。通道数量决定了在诸如浮点乘加这样的操作中，可以一起执行的独立元素的数量。

| 目标 | 位数的 VLEN | 默认 FP 通道 | 选择 |
| --- | --- | --- | --- |
| X3 | 256 | 4 | 2, 4 |
| 配备 `--vector` 的 VCU118 | 128 | 2 | 2 |
| 配备 `--vector` 的 VCU118 | 256（默认），512 | 2 | 2, 4 |

例如，在安装了 Vivado 的主机上的仓库根目录下，可以使用以下命令之一。

```sh
./fpga/build/build.py x3 --vector-fp-lanes 2
./fpga/build/build.py vcu118 --vector
./fpga/build/build.py vcu118 --vector --vlen 512 --vector-fp-lanes 4
```

Scalar 存储系统拒绝该选项。综合记录将 `vector_fp_lanes` 存储在 X3 的 `netlist_config.json` 中，将 `vcu118_netlist_config.json` 存储在 VCU118 中。镜像补全记录以及 VCU118 的镜像附件也包含这个字段。零表示向量单元不存在。程序员会拒绝完成记录中无效的计数以及与 VCU118 侧架有任何不符的情况。没有通道计数的较早镜像仍然可以使用。

在恢复或分叉 X3 时，重复非默认通道数。VCU118 在恢复时继承已记录的通道数。如果通道数冲突，或者从没有该字段的规范中获得的网表需要重新进行综合，则需要进行更新。加载器和设备树对通道数使用相同的向量 ISA 设置。

有关其他硬件选项和软件包装规则，请参阅 [FP 执行与区域](../../docs/vector_fp_lanes.md) 以及 [FPGA 指南](../README.md)。
