# 组合式断言审计

形式验证会检查那些依赖于组合信号的仿真，这些仿真会在接收时钟的边沿对这些信号进行采样。仅形式验证的身份可以直接比较组合结果。在 [预留站](../hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv) 中，寻找 `p_primary_readiness_exact`、`p_port1_readiness_exact`、`p_ready_choice_exact` 和 `p_lower_choice_exact`。仿真和验证形式对同一恒等式使用不同的采样区域。

## 审计记录

原始清单指的是修订版本 `db0428f7d`。其行号标识了该修订版本中的断言位置。扫描涵盖了 `hw/rtl` 范围内的 `always_comb`、`always @*` 和 `always @(*)` 中的直接断言，包括仅用于证明的分支。每一行都列出了该过程及其中的所有断言行。它包括那些操作数来自独立评估的调用者逻辑的输入约定，以及针对本地组合输出的检查。其中还包含了本地定义的保护宏以及 `FROST_SIM_ASSERTIONS` 替代方案。

在 311 个过程中，有 65 个过程包含仿真分支。这 61 个具有组合依赖关系的进程现在会在上升沿时刻进行采样操作，同时仍然使用相同的表达式和条件判断。这四个过程用于比较常量或已经寄存的副本，并保留它们的即时校验值。其余的 246 个进程只是形式验证用的组合分支，包括那些在仿真中已经对时钟边沿进行采样的辅助进程。它们的形式验证视图保持不变。

仿真参考计算是专属于某个断言过程的，这些计算通过其断言进行采样。共享的参考数据仍然属于组合逻辑范畴，因此每个时钟驱动的读取器都会采样到相同的稳定值。在 `sq_early_addr_pipeline` 中，修复优先级断言和独立的持有引用寄存器都读取了修复参考基址，只有优先级断言会移动到时钟边沿。跨进程的审计涵盖了 32 个已更改的 RTL 文件中的所有 61 个转换后的进程。十四个原本包含阻塞赋值，其中包括本地循环计数器。只有两个修复参考基被另一个时钟驱动的过程读取，在转换后的时钟驱动检查中，不再存在这样的共享阻塞赋值。在 `FORMAL` 下，原始的复合式参考和断言保持不变，同时保留原始的定义保护机制。原本仅适用于仿真的三个包装检查被排除在形式验证之外。唤醒辅助功能则保持其独立的形式验证环境约定。仅仿真用的时钟端口在形式验证和综合过程中都不被考虑，功能数据路径或授权启动表达式不会发生变化。复位和未知值条件则保持原样。

Verilator 5.054 在复制的 grant-selector 案例中，对 `assert final` 的断言在相同的组合评估区域内进行了评估，它同样在与原始立即断言相同的输入转换点失败了。在这种模拟器中，边缘采样避免了依赖于延迟的立即调度。在边缘区域，即使存在采样违规，使用顺序逻辑仍然会接受错误的决策。

## 合并主进程后的审计

在合并 `f98c76d43` 之后，再次进行了审计，扫描了所有 284 个被跟踪的 RTL 文件，包括条件定义分支和所有受时钟控制的进程。正常的仿真配置，无论是否包含覆盖率以及 `FROST_SIM_ASSERTIONS`，都只保留上述四个安全的组合断言进程。没有使用时钟的进程，不会通过阻塞赋值来写入一个模块范围的引用，而另一个使用时钟的进程会读取该引用。

在 `COHERENT_RS_CONTROL_LOCAL_PROOF` 下的 `reservation_station` 中添加了就绪标识。仅覆盖率并不能定义该宏，因此这些特定的检查在普通仿真中并未出现。它们的参考向量仍然保持组合性。仿真现在会在每个上升沿检查相同的身份，包括当本地证明宏被明确启用时。在 `FORMAL` 和 `SYNTHESIS` 条件下，原有的组合性检查仍然保持相同的状态。现有的第二端口选择检查及其复位保护机制保持不变。

这些位置指的是 `f98c76d43`：

| 过程 | 断言行 | 仿真检查 |
| --- | --- | --- |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:1837` | `1838`, `1839` | `p_primary_readiness_exact`, `p_port1_readiness_exact` |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:2628` | `2630`, `2631` | `p_ready_choice_exact`, `p_lower_choice_exact`，当该宏被启用时，现有的局部证明选择器恒等式也会在边缘上进行采样 |

其余仅进行局部证明的分支被排除在普通仿真之外，它们的保护机制和形式验证仍然保留。在全部 284 个 RTL 文件中，对形式验证和综合生成的令牌身份进行比对，其他宏则保持符号形式。预留的站点和包装测试平台，包括 INT、MEM 和 MUL 站点柜体以及背靠背的唤醒套件，在启用覆盖率的情况下运行。

## 原始审计地点

| 流程（变更前） | 断言行（变更前） | 处置方式 |
| --- | --- | --- |
| `hw/rtl/cpu_and_mem/cpu/control/trap_unit.sv:896` | `[898, 900, 902, 904, 908, 911, 914, 917]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/control/trap_unit.sv:937` | `[940, 944]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/branch_recovery/branch_resolution.sv:262` | `[274]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/branch_recovery/branch_resolution.sv:285` | `[297, 300]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/branch_recovery/branch_resolution.sv:308` | `[321, 323, 325]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/cpu_ooo.sv:1734` | `[1745, 1764]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/cpu_ooo.sv:4257` | `[4262]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/frontend_control/decoded_bundle_queue.sv:154` | `[160]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/frontend_control/decoded_bundle_queue.sv:243` | `[246, 249, 250, 252, 253, 256]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/frontend_control/decoded_bundle_queue.sv:303` | `[307]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/frontend_control/frontend_validity_tracker.sv:141` | `[146, 148]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/memory_if/cached_tier_adapter.sv:453` | `[490, 493]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/memory_if/coherent_atomic_select.sv:34` | `[36, 37]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/memory_if/data_mem_request_router.sv:602` | `[612]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/memory_if/data_mem_request_router.sv:735` | `[738, 743, 748, 752, 756, 760, 763, 764, 767, 769, 770, 771, 772, 774, 776, 780, 784, 786, 791, 795, 799, 803]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/memory_if/data_mem_request_router.sv:946` | `[949]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/cpu_ooo/recovery/ex_comb_synthesizer.sv:242` | `[244, 254, 255, 257]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv:1147` | `[1150, 1156]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv:1164` | `[1224, 1229]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv:4005` | `[4007, 4008, 4009, 4018, 4019, 4026, 4027, 4029, 4030, 4031, 4032, 4033, 4034, 4035, 4036, 4037, 4038, 4039, 4040, 4041, 4042, 4043, 4044, 4045, 4046, 4049, 4050, 4051, 4052, 4053, 4054, 4055, 4056, 4057, 4058, 4059, 4060, 4061, 4062, 4063, 4064, 4065, 4066, 4067, 4068, 4069, 4070, 4071, 4072, 4073, 4074, 4075, 4076, 4077, 4078, 4079, 4080, 4081, 4082]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/ex_stage/alu/alu.sv:510` | `[514, 520, 526, 532, 538, 544, 550, 556, 562, 568, 574, 580, 586, 592, 598, 604, 610, 616, 622]` | 静态参数标识 |
| `hw/rtl/cpu_and_mem/cpu/ex_stage/alu/alu.sv:625` | `[630, 633, 635, 643, 646, 648]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/id_stage/id_stage.sv:425` | `[438]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/id_stage/id_stage.sv:994` | `[1008]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/branch_prediction/backing_btb.sv:987` | `[989, 992, 995]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/branch_prediction/backing_btb.sv:1005` | `[1007, 1010, 1016, 1020, 1026, 1033, 1036, 1040, 1045, 1046, 1049, 1054]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/branch_prediction/ittage_predictor.sv:449` | `[452]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/branch_prediction/return_address_stack.sv:275` | `[281, 282, 283]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/branch_prediction/return_address_stack.sv:290` | `[292, 294, 295]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/branch_prediction/return_address_stack.sv:316` | `[318, 320, 322]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/fetch_parcel_queue.sv:597` | `[599, 601, 603, 605, 619, 622, 628, 631, 635, 638]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/fetch_parcel_queue.sv:646` | `[649, 651, 653]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/fetch_parcel_queue.sv:659` | `[664, 670]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/if_stage.sv:2661` | `[2664, 2667, 2670, 2673, 2676, 2678, 2680, 2683, 2685, 2690, 2701, 2711, 2716, 2718]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/if_stage.sv:2724` | `[2726]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/if_stage.sv:2759` | `[2761, 2763, 2764, 2765]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/if_stage/if_stage.sv:2833` | `[2843, 2845, 2850, 2851, 2857, 2860, 2867, 2871]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/mmu/dmmu.sv:887` | `[889, 891]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/mmu/dmmu.sv:1301` | `[1305, 1307, 1308, 1309, 1313, 1327, 1328, 1331]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/mmu/dmmu.sv:1336` | `[1343]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/mmu/immu.sv:486` | `[493]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/mmu/immu.sv:574` | `[580, 587, 589]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/mmu/immu.sv:799` | `[840, 841, 842, 843, 844]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/mmu/immu.sv:1005` | `[1019, 1020, 1021, 1023, 1027, 1029, 1031]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/mmu/walk_request_select.sv:110` | `[113, 114, 115, 116, 119, 122]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/pd_stage/pd_stage.sv:2029` | `[2032, 2035, 2039, 2047, 2048, 2049, 2050, 2052, 2054, 2057, 2060]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/pd_stage/pd_stage.sv:2155` | `[2162, 2169, 2176, 2183, 2194, 2199, 2203, 2220, 2227, 2231, 2236, 2241, 2247, 2250, 2252, 2255, 2262, 2269, 2270, 2272, 2297, 2299, 2303, 2307, 2313, 2317, 2321, 2329, 2332, 2338, 2341]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/cdb_arbiter/cdb_arbiter.sv:482` | `[483, 484, 485, 486, 487, 488, 489, 490, 491, 495, 504, 507, 510, 512, 514, 526, 535, 538, 541, 543, 545]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/cdb_arbiter/cdb_arbiter.sv:556` | `[557, 558, 559, 560, 562, 563, 566, 569, 574, 580]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/dispatch/dispatch.sv:982` | `[983]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/dispatch/dispatch.sv:1024` | `[1027, 1028, 1030]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/dispatch/dispatch.sv:1045` | `[1053, 1057, 1059, 1061, 1063, 1066, 1077, 1084, 1086, 1090, 1092]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/dispatch/dispatch.sv:1971` | `[1977, 1988]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/dispatch/dispatch.sv:2002` | `[2030, 2036]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/dispatch/dispatch.sv:2164` | `[2166, 2168]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_cdb_adapter/fu_cdb_adapter.sv:129` | `[137]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_cdb_adapter/fu_cdb_adapter.sv:285` | `[287]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_cdb_adapter/fu_cdb_adapter.sv:292` | `[294]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_cdb_adapter/fu_cdb_adapter.sv:300` | `[302, 304, 309]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_cdb_adapter/fu_cdb_adapter.sv:315` | `[317, 320]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_cdb_adapter/fu_cdb_adapter.sv:333` | `[334]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_cdb_adapter/fu_cdb_adapter.sv:396` | `[398]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_cdb_adapter/fu_cdb_adapter.sv:403` | `[405]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_cdb_adapter/fu_cdb_adapter.sv:541` | `[543]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_shims/fp_shim.sv:304` | `[306, 307]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_shims/fp_shim.sv:345` | `[347]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_shims/fp_shim.sv:356` | `[358]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_shims/fp_shim.sv:364` | `[366, 367, 368]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_shims/fp_shim.sv:631` | `[633, 635, 636, 637, 638]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_shims/fp_shim.sv:652` | `[655, 656]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_shims/fp_shim.sv:687` | `[690, 694]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_shims/fp_shim.sv:714` | `[715]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_shims/fp_shim.sv:749` | `[751, 752, 753, 754, 755, 756, 757]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/fu_shims/int_alu_shim.sv:163` | `[168, 178, 183]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/coherent_l0_flags.sv:110` | `[115]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/coherent_lq_address_store.sv:63` | `[68, 69, 71, 72]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/coherent_lq_candidate_select.sv:52` | `[58]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/coherent_lq_issue_selector.sv:343` | `[348, 350, 352, 354]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:1152` | `[1153, 1154]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:1360` | `[1361]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:1372` | `[1373]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:1781` | `[1786, 1787, 1788, 1789, 1791]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2009` | `[2017, 2020, 2023, 2024]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2144` | `[2149, 2151, 2154]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2202` | `[2203]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2381` | `[2386]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2406` | `[2411]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2416` | `[2417]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2551` | `[2556, 2560]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2583` | `[2588, 2589]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2630` | `[2635, 2640]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2665` | `[2670]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2682` | `[2683, 2688, 2693, 2697]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2712` | `[2713, 2716]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:2977` | `[2978, 2979, 2980, 2985, 2989]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:3035` | `[3041, 3044, 3045, 3047]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:3131` | `[3133, 3134, 3140]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:3170` | `[3170]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:3328` | `[3329, 3335, 3336]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:3367` | `[3372, 3375]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:3414` | `[3419]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:3443` | `[3444, 3445]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:3450` | `[3452]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:3610` | `[3612]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:3790` | `[3793]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:3819` | `[3824]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:3986` | `[3987, 3988]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:4092` | `[4097]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:4988` | `[4998, 4999]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:5050` | `[5055]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:5830` | `[5832, 5833, 5834]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:5843` | `[5845]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:5852` | `[5854, 5858, 5860, 5861, 5862, 5863, 5864, 5865, 5866, 5867, 5869, 5871, 5874, 5875, 5878, 5879]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:5887` | `[5890, 5894]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:5902` | `[5904]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:5975` | `[5978, 5983, 5987, 5988, 5992, 5993, 5994, 5997, 5998, 5999, 6002, 6003, 6004, 6007, 6008, 6009, 6012, 6013, 6014]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6024` | `[6026, 6028, 6030, 6038, 6043, 6051, 6056, 6064, 6069, 6077, 6082, 6089, 6093, 6096, 6099]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6105` | `[6107]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6114` | `[6116, 6117, 6119, 6120]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6126` | `[6128]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6151` | `[6153]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6161` | `[6163, 6164, 6166, 6167, 6168, 6169]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6176` | `[6179]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6290` | `[6292, 6293, 6294, 6295, 6296, 6297]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6311` | `[6313]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6318` | `[6320]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6325` | `[6327]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6332` | `[6334]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6339` | `[6341]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6347` | `[6349]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6357` | `[6359, 6362]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6368` | `[6370]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6376` | `[6378]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6383` | `[6385]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6390` | `[6392]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6397` | `[6399]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6414` | `[6416, 6419]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6424` | `[6426]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6432` | `[6434, 6435]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6441` | `[6450, 6451, 6452, 6453]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6460` | `[6463]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:6470` | `[6472, 6473, 6476, 6477, 6483, 6484, 6485, 6486]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/load_queue.sv:7102` | `[7105, 7106, 7107, 7108, 7109]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/lq_l0_cache.sv:372` | `[374]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/lq_l0_cache.sv:498` | `[500]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/lq_l0_cache.sv:505` | `[507, 508]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/load_queue/lq_l0_cache.sv:602` | `[605]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reorder_buffer/reorder_buffer.sv:2162` | `[2163, 2164]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reorder_buffer/reorder_buffer.sv:2241` | `[2242]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reorder_buffer/reorder_buffer.sv:2310` | `[2311]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reorder_buffer/reorder_buffer.sv:3159` | `[3160, 3161, 3162, 3163, 3164, 3165, 3166, 3168, 3169, 3170]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reorder_buffer/reorder_buffer.sv:4026` | `[4027, 4031]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reorder_buffer/reorder_buffer.sv:4037` | `[4037]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reorder_buffer/reorder_buffer.sv:4250` | `[4253, 4255, 4258]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reorder_buffer/rob_link_value_ram.sv:172` | `[174]` | 注册地址副本 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reorder_buffer/rob_serializer.sv:285` | `[286, 287, 288]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/coherent_rs_capacity.sv:69` | `[77, 78, 79]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/coherent_rs_issue2_selector.sv:87` | `[88, 89, 90]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:1021` | `[1023]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:1190` | `[1191, 1192]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:1398` | `[1399, 1400]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:1433` | `[1449, 1450, 1451, 1452]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:1737` | `[1738]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:1817` | `[1818]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:1886` | `[1905, 1913, 1922]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:2072` | `[2075, 2079, 2082]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:2293` | `[2294]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:2299` | `[2300, 2301, 2303]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:2334` | `[2334]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:2490` | `[2491, 2492, 2493, 2494]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:2799` | `[2801]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:2836` | `[2837, 2838, 2840, 2842]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:3209` | `[3212, 3235]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:3334` | `[3337]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:3357` | `[3360, 3361]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:3462` | `[3471]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:4599` | `[4602, 4605, 4607]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:4617` | `[4619, 4622, 4623, 4625, 4629, 4634, 4635]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:4641` | `[4643]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:4647` | `[4649]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:4662` | `[4664]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:4670` | `[4673]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:4677` | `[4679, 4680]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:4684` | `[4686]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:4928` | `[4929, 4932, 4935, 4938, 4941, 4944]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:4995` | `[4997, 4998, 5000]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:5025` | `[5027, 5028, 5030]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:5056` | `[5058, 5059, 5061]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:5076` | `[5087, 5088, 5089, 5090, 5092, 5095, 5097, 5099, 5102, 5104, 5106, 5110, 5112, 5114]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:5126` | `[5129]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:5134` | `[5135, 5139, 5140]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/reservation_station.sv:5263` | `[5266, 5287, 5294, 5300, 5302]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/reservation_station/rs_issue2_selector.sv:137` | `[161, 162, 163]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:765` | `[766]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:795` | `[796, 798, 799, 800]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:1051` | `[1082, 1084, 1087]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:1197` | `[1203, 1205]` | 注册地址及分类副本 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:1815` | `[1816, 1817]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:2666` | `[2667, 2668, 2669, 2670, 2671, 2672, 2673, 2674, 2675, 2676]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:2702` | `[2704]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:2718` | `[2722, 2723, 2726, 2727, 2728, 2729, 2731, 2733, 2734, 2735, 2736]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:2759` | `[2761, 2764]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:2832` | `[2834, 2835]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:2852` | `[2854, 2855, 2856, 2857, 2858, 2859, 2860, 2861, 2863, 2864]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:2870` | `[2872]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:2880` | `[2883, 2886, 2887, 2888]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:2917` | `[2920, 2925, 2928, 2929, 2933, 2934, 2935, 2937, 2941, 2944, 2950]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:2959` | `[2961, 2964, 2965, 2966, 2967, 2968, 2972]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:2984` | `[2986]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:3012` | `[3014, 3017, 3018, 3020]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:3041` | `[3043]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/store_queue/store_queue.sv:3094` | `[3096, 3098, 3101, 3105]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/atomics/sc_pending_unit.sv:189` | `[194]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/atomics/sc_pending_unit.sv:498` | `[499, 500]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/atomics/sc_pending_unit.sv:603` | `[608]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/coherence/lq_coherence_port.sv:312` | `[313, 315]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/store_addr/sq_early_addr_pipeline.sv:517` | `[519, 521]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/store_addr/sq_early_addr_pipeline.sv:598` | `[603]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/store_addr/sq_early_addr_pipeline.sv:621` | `[622, 624, 625, 628, 631]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/store_addr/sq_early_addr_pipeline.sv:666` | `[667, 668, 669, 670]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/store_addr/sq_early_addr_pipeline.sv:684` | `[730, 736]` | 仿真断言：上升沿，共享引用：组合逻辑，形式验证：保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:852` | `[857]` | 仿真：上升沿，形式验证：与之前相同，被排除在外 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:1328` | `[1331, 1337, 1344, 1346, 1348, 1350, 1351, 1352, 1353, 1354, 1355, 1356, 1360, 1362, 1366, 1368]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:1952` | `[1964, 1968, 1971, 1973, 1975, 1981]` | 仿真：上升沿，形式验证：与之前相同，被排除在外 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:2498` | `[2501]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:2593` | `[2594]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:2985` | `[2991, 2992]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:2997` | `[3000, 3003]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:3009` | `[3012, 3017]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:3399` | `[3402, 3404, 3407]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:3716` | `[3723]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:3930` | `[3933, 3935]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:4725` | `[4733, 4734, 4735]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:4861` | `[4863]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:4911` | `[4919, 4924, 4927]` | 仿真：上升沿，形式验证：与之前相同，被排除在外 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:5776` | `[5781]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:5789` | `[5795, 5796, 5798, 5800, 5803, 5805, 5809, 5810, 5813, 5816, 5817, 5819, 5821, 5824, 5826, 5830, 5832, 5835]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/tomasulo_wrapper.sv:5993` | `[5996]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/wakeup/mem_wakeup_merge.sv:75` | `[80]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/wakeup/mem_wakeup_merge.sv:84` | `[86]` | 形式验证：上升沿，形式验证中，各个分支保持不变 |
| `hw/rtl/cpu_and_mem/cpu/tomasulo/tomasulo_wrapper/wakeup/mem_wakeup_merge.sv:93` | `[94, 95, 96, 99, 100, 102, 103, 104, 109, 113]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/vector/vec_dispatch_legality.sv:93` | `[96, 98]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/vector/vec_head_mmu.sv:2624` | `[2655]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/cpu/vector/vec_hold_rows.sv:184` | `[203]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_and_mem/data_mem_response_mux.sv:63` | `[67]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/debug/coherent_debug_request_count.sv:59` | `[60]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_and_mem/debug/debug_dirty_next.sv:45` | `[50]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_top/cpu_axi_master.sv:373` | `[376, 378]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_top/cpu_memory_fabric.sv:212` | `[214]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_top/cpu_memory_fabric.sv:266` | `[270, 273, 274, 275, 277, 279]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/cpu_top/cpu_uncached_adapter.sv:232` | `[237]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/cpu_top/cpu_uncached_adapter.sv:255` | `[257, 259]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/lib/axi/axi_coherent_bridge.sv:1237` | `[1240, 1241, 1243, 1244, 1245, 1247, 1251, 1252, 1254, 1256, 1258, 1259, 1264, 1266, 1268, 1273, 1275, 1283]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/axi/axi_coherent_bridge.sv:1366` | `[1370, 1375, 1378, 1379, 1380, 1384, 1386, 1388, 1399, 1412, 1420, 1423, 1426, 1429, 1435, 1441, 1447, 1450, 1455, 1460, 1469, 1472, 1478, 1483, 1486, 1496, 1499, 1506, 1522, 1526, 1532, 1542, 1552, 1557, 1560, 1566]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/axi/axi_coherent_bridge.sv:1638` | `[1643, 1648, 1655, 1660, 1664, 1666, 1669, 1672, 1676, 1680, 1683, 1691, 1693, 1700, 1703, 1707]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/axi/axi_mux.sv:433` | `[436, 441, 445, 447, 452, 453]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/axi/axi_mux.sv:465` | `[467, 471, 473, 477, 481, 483, 486, 490, 492, 498, 499, 502, 503, 504, 506, 508, 509]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_array.sv:542` | `[544]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_array.sv:958` | `[963, 965, 968, 969, 974, 975]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_c_payload.sv:30` | `[34]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_d_arbiter.sv:187` | `[191]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_grant_select.sv:82` | `[93, 95, 96, 97, 98]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/lib/cache/coherence_home.sv:1259` | `[1261, 1267, 1269, 1270, 1274, 1275]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/lib/cache/coherence_home.sv:1438` | `[1442]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_home.sv:1514` | `[1516]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/lib/cache/coherence_home.sv:1694` | `[1700]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_home.sv:1787` | `[1806, 1807, 1808]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_home_array.sv:296` | `[296]` | 注册令牌副本 |
| `hw/rtl/lib/cache/coherence_home_completions.sv:551` | `[553]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/lib/cache/coherence_home_completions.sv:1133` | `[1141]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/lib/cache/coherence_home_completions.sv:1697` | `[1697]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_home_endpoint.sv:225` | `[230]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_l1d.sv:1502` | `[1507, 1509]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_l1d.sv:2204` | `[2206, 2207]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/lib/cache/coherence_l1d.sv:2901` | `[2901]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_l1d.sv:3452` | `[3454]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_l1d.sv:3549` | `[3550, 3551, 3552]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_l1d.sv:4217` | `[4291]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/lib/cache/coherence_link.sv:279` | `[280, 281, 282]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_link.sv:317` | `[320, 321, 323, 327, 329, 331, 332]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_miss_credit.sv:69` | `[75]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_read_flags.sv:84` | `[110]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/lib/cache/coherence_read_owners.sv:54` | `[55]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_read_select.sv:386` | `[391, 392, 393, 394, 398]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_request_endpoint.sv:246` | `[247]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/coherence_seat_select.sv:126` | `[135, 136]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/lib/cache/coherence_work_select.sv:100` | `[122, 123, 124]` | 仿真：上升沿，形式验证：组合逻辑 |
| `hw/rtl/lib/cache/frost_cache.sv:480` | `[481, 484]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/frost_cache.sv:1212` | `[1214, 1216, 1218, 1221, 1224, 1226]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/frost_cache.sv:1717` | `[1748, 1749]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/line_port_arbiter.sv:202` | `[210]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/line_port_axi_bridge.sv:447` | `[452]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/cache/line_size_adapter.sv:218` | `[220, 222, 226, 228, 229, 231, 234]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/fifo/async_fifo.sv:276` | `[279]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/fifo/async_fifo.sv:282` | `[286, 289, 290, 291, 293, 294, 296]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/lib/fifo/async_fifo.sv:337` | `[340]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/aplic/aplic.sv:841` | `[843, 844, 846, 847]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/aplic/aplic.sv:852` | `[856, 859, 860, 861, 862, 863]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/aplic/aplic.sv:870` | `[872, 874, 876]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/aplic/aplic.sv:884` | `[890, 891, 896, 899, 904, 905, 912, 916, 926, 929, 932, 939, 946, 950, 953, 956, 961, 967, 968, 975, 976, 978, 983, 991, 993]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/aplic/aplic.sv:1010` | `[1016]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/aplic/aplic.sv:1137` | `[1139, 1140, 1141, 1143, 1145, 1147, 1148, 1150, 1151, 1152, 1153, 1154, 1155, 1156, 1157, 1159, 1160, 1161, 1162, 1163, 1166, 1167, 1169, 1174, 1176]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/aplic/aplic.sv:1186` | `[1197, 1200]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/aplic/aplic.sv:1210` | `[1237]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/imsic/imsic_decode.sv:123` | `[126, 127, 128, 131]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/imsic/imsic_file.sv:337` | `[339, 340]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/imsic/imsic_file.sv:346` | `[348, 350, 351, 352]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/imsic/imsic_file.sv:369` | `[371, 373, 375, 378]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/imsic/imsic_file.sv:384` | `[386]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/imsic/imsic_file.sv:391` | `[392, 393]` | 形式验证/仅验证的组合分支，保持不变 |
| `hw/rtl/peripherals/imsic/imsic_file.sv:397` | `[401, 403, 407, 408, 409, 410, 414, 416, 420, 421, 424]` | 形式验证/仅验证的组合分支，保持不变 |
