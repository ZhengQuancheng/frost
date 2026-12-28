# 检查完整程序中的地址转换

从仓库根目录运行已经寄存的密钥。例如，以下命令会运行两个手动基准测试。这两个测试都未被默认的 pytest 应用矩阵包含。

```sh
./scripts/frost.py cocotb mmu_reach
FROST_COCOTB_MEM_CONFIG=ddr ./scripts/frost.py cocotb mmu_resident
```

使用 `FROST_COCOTB_MEM_CONFIG=bram` 或 `ddr` 来选择程序放置位置。观察器在每次启动时都会根据注册表中的应用程序名称进行定位。无需使用任何跟踪标志或进行第二次分析步骤。

| 关键 | 所需证据 |
| --- | --- |
| `mmu_reach` | 按顺序列出了全部 37 行时序信息，包括指定的工作、签名、周期范围、热比较与冷比较结果，以及切换成本。 |
| `mmu_resident` | 在指令退休时，每个计时追踪指数和扫描加载都会发生变化。每个扫描试验必须在计时之前，为 16 个不同的超级页面完成 16 次加载和行走操作。 |
| `ptw_bus_fault_test` | 同一次回填失败时，两个扇区的请求都在首次报错前获准进入。两个扇区均被释放，只有较早的加载触发陷阱。 |
| `ptw_coherence_test` | 每次加载操作都会发生缺失，然后遍历已发布的 PMD，最终到达一个“脏子节点”。第七种情况是在发布之前将旧框架排除在外。 |
| `ptw_recovery_test` | 在分支跳转后出现了一次晚到的错误，同时 SFENCE 丢弃了一次未完成的读取操作，之后又进行了一次成功的替换操作。另外还有两次额外的冷根扫描，其中一次与分支相关。 |
| `satp_drain_test` | 这两种指令退休方式都会遇到存储问题。每对存储设备在指令退休之前都会进行安装。所有的写入操作都会被冲刷，包括裸到裸的写入操作。 |
| `ad_fault_test` | 故障处的未改变的物理字和 PTEs，以及一个独特的重试值。 |
| `pma_fault_test` | 每个访问的精确陷入点、原因及地址。 |
| `misaligned_test` | 仅在定时器阶段发生机器定时器中断，且至少有 20 个 PC 在访问循环中恢复。 |
| `memerr_test` | 在加载位置有两个精确的故障，这两个故障都伴随着原始目标地址的错误，以及新的 DDR 读取错误，在致命的写回操作之前发生。 |

同样的检查也适用于 `ptw_coherence_test_equal_lines` 和 `ptw_coherence_test_link1`。对于明确的 DDR 地址窗口，可以使用带有相同前缀的 `pma_fault_test_2g`、`_4g`、`_8g`、`_16g`、`_32g`、`_64g` 或 `_128g`。内存错误检查也可以在 `memerr_test_seeded`、`fatal_stop_irq`、`fatal_stop_irq_with_engine`、`debug_fatal_stop` 和 `debug_fatal_stop_with_engine` 下进行。调试键使用测试平台作为最终停止点。

`reach.py` 中的时序带使用两种配置中已经寄存的仿真设置。在更改转换层次结构或内存时序时，需要根据两种配置重新校准。可选的 MMU 和一致性跟踪仍然可用于诊断。
