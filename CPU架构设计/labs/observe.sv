// 《CPU架构设计》观察点。只读 bind，仅用于仿真，所有时间均取自上升沿。
`timescale 1ns/1ps
module book_branch(input logic clk, en, actual, pred, miss,
                   input logic [63:0] pc, target,
                   input logic [riscv_pkg::ReorderBufferTagWidth-1:0] tag);
  always @(posedge clk)
    if (en && pc >= 'h1000 && pc < 'h2000)
      $display("BOOK %0t branch pc=%0h tag=%0d pred=%0d actual=%0d miss=%0d target=%0h",
               $time, pc, tag, pred, actual, miss, target);
endmodule

bind branch_resolution book_branch b_branch(
  i_clk, i_check_enable && branch_update.valid, branch_update.taken,
  rs_issue_int.predicted_taken, branch_update.mispredicted, rs_issue_int.pc,
  branch_update.target, branch_update.tag);

module book_trap(input logic clk, en, input logic [63:0] pc, cause, tval);
  always @(posedge clk)
    if (en) $display("BOOK %0t trap pc=%0h cause=%0d tval=%0h", $time, pc, cause, tval);
endmodule

bind csr_file book_trap b_trap(
  i_clk, !i_rst && i_trap_save_m, i_trap_pc, i_trap_cause, i_trap_value);

module book_csr(input logic clk, en, input logic [4:0] rd, input logic [63:0] val);
  always @(posedge clk)
    if (en && rd != 0) $display("BOOK %0t csr rd=x%0d val=%0h", $time, rd, val);
endmodule

bind commit_actions book_csr b_csr(
  i_clk, !i_rst && csr_wb_pending && o_port0_int_we, o_port0_int_addr, o_port0_int_data);

module book_translation(
  input logic clk, en, issue, walk, resp, result, purge, partial, kill1, kill2,
  input logic [riscv_pkg::ReorderBufferTagWidth-1:0] itag, rtag, ftag, tag1,
  input logic [63:0] va, addr,
  input logic [riscv_pkg::Sv39VpnBits-1:0] vpn, rvpn,
  input riscv_pkg::data_fault_kind_e wfault, fault);
  always @(posedge clk) begin
    if (en) begin
      if (issue) $display("BOOK %0t input tag=%0d va=%0h", $time, itag, va);
      if (walk) $display("BOOK %0t walk vpn=%0h", $time, vpn);
      if (resp) $display("BOOK %0t response vpn=%0h fault=%0d", $time, rvpn, wfault);
      if (result) $display("BOOK %0t output tag=%0d addr=%0h fault=%0d", $time, rtag, addr, fault);
      if (purge || partial) $display("BOOK %0t flush all=%0d tag=%0d", $time, purge, ftag);
      if (kill1) $display("BOOK %0t cancel stage=1 tag=%0d", $time, tag1);
      if (kill2) $display("BOOK %0t cancel stage=2 tag=%0d", $time, rtag);
    end
  end
endmodule

bind dmmu book_translation b_mmu(
  i_clk, i_rst_n && i_active, i_iss_valid && !iss_killed && !i_flush_all && !o_stall,
  o_walk_req_valid && i_walk_req_ready, i_walk_resp_valid,
  o_iss_out_valid, i_flush_all, i_flush_en, s1_valid_q && s1_killed,
  s2_valid_q && (s2_killed || i_flush_all),
  i_iss_rob_tag, o_iss_out_rob_tag, i_flush_tag, s1_q.tag, i_iss_base + i_iss_offset,
  o_iss_out_addr, o_walk_vpn, i_walk_resp.vpn, i_walk_resp.fault_kind, o_iss_out_fault);
