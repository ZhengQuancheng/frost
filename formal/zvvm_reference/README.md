# Zvvm 比较源

这些文件使 `2d4197c1b81312e72a9bd8867a98c3bc6438de17` 下的向量配置和 CSR 模块在 `hw/rtl/cpu_and_mem/cpu/` 下冻结：

- `baseline_vec_cfg_unit.sv` (`hw/rtl/cpu_and_mem/cpu/vector/vec_cfg_unit.sv`)
- `baseline_vec_vtype_tracker.sv` (`hw/rtl/cpu_and_mem/cpu/vector/vec_vtype_tracker.sv`)
- `baseline_int_muldiv_shim.sv` (`hw/rtl/cpu_and_mem/cpu/tomasulo/fu_shims/int_muldiv_shim.sv`)
- `baseline_csr_file.sv` (`hw/rtl/cpu_and_mem/cpu/csr/csr_file.sv`)

内存和解码快照使用 `376203ecee1f71383fb5a7e0c83d7af9db9c5183`。

- `baseline_instr_decoder.sv` (`hw/rtl/cpu_and_mem/cpu/id_stage/instr_decoder.sv`)
- `baseline_vec_head_mmu.sv`（`hw/rtl/cpu_and_mem/cpu/vector/vec_head_mmu.sv`，其中 `vec_page_reuse` 被省略，因此单个单位的读取操作共享生成的 `vec_page_reuse`）

每个快照都保留其原始结构，仅更改模块名称（以及 `baseline_vec_vtype_tracker` 和 `baseline_int_muldiv_shim` 中的内部 `baseline_vec_cfg_unit` 实例名称）。

在编辑生产逻辑时，请确保这些快照保持不变。在 VLEN 128 和 256 时，`zvvm_off_equiv` 会将这些快照与所有四个开关都设置为零的当前模块进行比较。在 VLEN 512 时，它会检查那些被省略的开关。
