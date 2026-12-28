// 《CPU架构设计》第 11 章。只采样触发、握手、响应和终止事件。
`timescale 1ns/1ps
module book_ma #(
    parameter int IdBits = 1
) (
    input logic clk, rst, start, store, walk, reply, request, write, response, error,
    input logic wb, fault, finish,
    input logic [63:0] va, addr, val, tval,
    input logic [4:0] rd,
    input logic [IdBits-1:0] id, rid,
    input logic [31:0] mask,
    input logic [255:0] data,
    input logic [riscv_pkg::Sv39VpnBits-1:0] vpn,
    input logic [ma_pkg::CauseBits-1:0] cause
);
  always @(posedge clk) if (!rst) begin
    if (start) $display("STEP %0t mastart va=%0h store=%0d", $time, va, store);
    if (walk) $display("STEP %0t mawalk vpn=%0h", $time, vpn);
    if (reply) $display("STEP %0t mapte", $time);
    if (request) begin
      $display("STEP %0t mareq id=%0d store=%0d addr=%0h mask=%0h", $time, id, write, addr, mask);
      if (write) $display("STEP %0t madata id=%0d data=%0h", $time, id, data);
    end
    if (response) $display("STEP %0t maack id=%0d error=%0d", $time, rid, error);
    if (wb) $display("STEP %0t mawb rd=%0d val=%0h", $time, rd, val);
    if (fault) $display("STEP %0t mafault cause=%0d tval=%0h", $time, cause, tval);
    if (finish) $display("STEP %0t madone", $time);
  end
endmodule

bind ma_engine book_ma #(.IdBits(LC_ID_BITS)) book_split_probe (
    .clk(i_clk), .rst(i_rst), .start(i_start), .store(i_store), .va(i_va),
    .walk(o_walk_req_valid && i_walk_req_ready), .vpn(o_walk_vpn), .reply(i_walk_resp_valid),
    .request(o_lc_req_valid && i_lc_req_ready), .write(o_lc_req_write), .id(o_lc_req_id),
    .addr(o_lc_req_addr), .mask(o_lc_req_mask), .data(o_lc_req_data),
    .response(i_lc_resp_valid), .rid(i_lc_resp_id), .error(i_lc_resp_error),
    .wb(o_wb_valid), .rd(o_wb_rd), .val(o_wb_data), .fault(o_fault),
    .cause(o_fault_cause), .tval(o_fault_tval), .finish(o_done)
);

// 同一条指令在下一拍到达提交部件。分别看专用输入、合计数和写口。
module book_ma_count(
    input logic clk, enabled, assisted, rob, write,
    input logic [1:0] count,
    input logic [4:0] rd,
    input logic [63:0] value
);
  always @(posedge clk) if (enabled) begin
    $display("STEP %0t macount own=%0d ordinary=%0d count=%0d", $time, assisted, rob, count);
    if (write) $display("STEP %0t marf rd=%0d val=%0h", $time, rd, value);
  end
endmodule

bind cpu_ooo book_ma_count book_assist_count (
    .clk(i_clk), .enabled(ma_done_q), .assisted(retired_without_commit_q),
    .rob(rob_commit_valid), .write(port0_int_we), .count(instruction_retired_count),
    .rd(port0_int_addr), .value(port0_int_data)
);
