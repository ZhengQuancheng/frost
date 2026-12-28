# RVA23 权限测试

使用 `./scripts/frost.py cocotb rva23_priv_test` 运行标准 CSR 和陷入案例。可选的 FROST 配套工具会先在同一 DDR 镜像中运行，然后返回到标准程序。从仓库根目录开始，选择所有五个检查项。

```bash
FROST_PRIV_STATE=1 FROST_COCOTB_MEM_CONFIG=ddr \
FROST_VERILATOR_EXTRA_ARGS="-DFROST_DDR_CAPACITY_LOG2_BYTES=30 -GDDR_MODEL_BYTES=1073741824 -DFROST_WIDE_DDR_TEST" \
./scripts/frost.py cocotb rva23_priv_test
```

注册表提供了 X3 向量、错位情况以及缓存层设置的信息。上述参数配置选择了完整的 1 GiB DDR 内存容量，同时启用了稀疏备份功能。DDR 链接器会在 `0x18000` 地址处保留少量 RAM 资源，以供带有长度前缀的签名使用。在标准程序执行完成后，cocotb 会检查每一个由 [priv_state.py](../../../verif/cocotb_tests/priv_state.py) 表示的双字。其成功日志会报告以下体计数。

| 扩展 | 主体 | 观察结果 |
| --- | ---: | --- |
| Smstateen | 61 个 CSR 探测 | 授予或撤销对环境和 AIA 状态的 S 访问权限。检查被授权的非法指令、未更改的目标地址以及被拒绝的写入或请求。 |
| Ssstateen | 40 个 CSR 探测 | 隔离四个 SE 门，读取 M 掩码和仅为零的 S 寄存器，并检查 S 和 U 的拒绝情况。 |
| Smaia | 10 个样本 | 先检查 41 号岗位，然后是 5 号岗位。按照优先级顺序，检查 MEIP、掩码、阈值相等性，以及两个与 Cause-11 中断相关的断言。 |
| Ssaia | 10 个样本 | 委派 SEIP，然后处理 53 号后接 7 的指令。检查 S 间接寄存器，两个导致 9 中断的声明，以及一个被屏蔽的软件清除操作。 |
| Svbare | 2 种过渡方式 | 在 Sv39 中加载、存储并执行，然后将 satp 设置为零。立即在 S 中重用相同的地址，并检查两个物理帧。 |

中断期望使用在稳定点处的 IMSIC 块模型。这个单 hart 检查并不测量中断延迟。Sv39 映射将数据重定向到 `0x90000038`，将代码重定向到 `0x90200040`，距离为 `0x10000000`。代码的标签不同，第二次迭代观察到了更早的存储情况。

这些案例属于 opt-in FROST 证据。被固定的上游套件缺少状态启用和 AIA 探测功能。ACT 的 RV64 `vm_mprv_bare_mode.S` 和 `vm_satp_access_tests.S` 使用了不受支持的 PMP CSRs。这些机制都没有检查转换到物理状态的指令和数据传输。riscv-tests 的物理环境仅提供设置功能。普通的 CI 矩阵和合格程序的源代码保持不变。

使用 `./scripts/frost.py run pytest tests/test_arch_compliance.py -k privilege_state` 运行选择器和签名控件。

## 计数器与监督器陷入伴侣

分别运行计数器并陷入矩阵

```bash
FROST_RVA23_COUNTER_TRAPS=1 FROST_COCOTB_MEM_CONFIG=ddr \
DDR_MODEL_BYTES=1073741824 \
FROST_VERILATOR_EXTRA_ARGS="-DFROST_DDR_CAPACITY_LOG2_BYTES=30 -DFROST_WIDE_DDR_TEST" \
./scripts/frost.py cocotb rva23_priv_test
```

该程序会检查事件选择、溢出、计数器访问、监督员陷入与返回、故障地址以及计时器传递。[计数器与陷入检查器](../../../verif/cocotb_tests/counter_traps.py) 在程序打印 `<<SIGNATURE>>` 时比较 BRAM 记录。两个 DDR 组件使用相同的签名地址。每次运行时，需选择 `FROST_PRIV_STATE=1` 或 `FROST_RVA23_COUNTER_TRAPS=1` 中的一个。
