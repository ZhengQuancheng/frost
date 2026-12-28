# 数据内存响应多路复用测试

这些 cocotb 工作台符合 [`data_mem_response_mux`](../../../../hw/rtl/cpu_and_mem/data_mem_response_mux.sv) 标准，该标准将 BRAM、MMIO 以及缓存的 DDR 加载数据合并为一份数据内存路由器的有效载荷。测试平台（[`data_mem_response_mux_tb.sv`](../../../../hw/sim/data_mem_response_mux_tb.sv)）同时运行两份真实的 `data_mem_request_router` 代码。其中一份代码的两个数据输入端都接收到了合并后的有效载荷。另一个则分别获得原始数据（当 MMIO 有效时使用 MMIO 数据，否则使用 BRAM 数据）和缓存数据。在两次启动复位之后，测试平台在每次循环中对 27 个连接的路由器输出进行比较，不考虑这些输出的有效信号，也不考虑停顿、设备读取、刷新和复位等操作。它使得一致性边带、未缓存的接口、缓存读取选择以及错误输出都保持未连接状态。独立的 32 位和 64 位实例还会处理三个数据输入和两个选择的所有 32 种组合，并对每个数据位进行遍历。

```sh
./scripts/frost.py cocotb data_mem_response_mux          # 便携式 RTL
./scripts/frost.py cocotb data_mem_response_mux_xilinx   # Xilinx LUT 基础单元（FROST_XILINX_PRIMS）
```

Xilinx 构建的仿真中，使用 `hw/sim/data_mem_response_mux_lut_models.sv` 中的仅测试模型来模拟 LUTs。`data_mem_response_mux` 和 [形式验证目标](../../../../formal/README.md) 通过 Yosys 自带的 Xilinx 单元模型验证，每个输入对应的 mux 确实等同于简单的选择操作。对于路由器本身的回归测试，需要运行 `data_mem_request_router`。
