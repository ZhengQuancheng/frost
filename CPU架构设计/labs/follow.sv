// 《CPU架构设计》第 11 章。追加的仿真观察点，全是只读输入。
// 分配给一条指令的 ROB 号可能复用，不能按 tag 跨越恢复或下一次分配。
`timescale 1ns/1ps
module book_rob(
  input logic clk, enable, alloc0, alloc1,
  input riscv_pkg::reorder_buffer_alloc_req_t a0, a1,
  input riscv_pkg::reorder_buffer_alloc_resp_t b0, b1,
  input riscv_pkg::reorder_buffer_commit_t retiring0, retiring1,
  input riscv_pkg::reorder_buffer_cdb_write_t c0, c1,
  input logic early, partial, full,
  input logic [4:0] early_tag, boundary, head,
  input logic [5:0] cnt, input logic [31:0] live, done
);
  task automatic allocation(input int lane, input riscv_pkg::reorder_buffer_alloc_req_t a,
                             input riscv_pkg::reorder_buffer_alloc_resp_t b);
    if (a.pc >= 'h1000 && a.pc < 'h2000)
      $display("STEP %0t new port=%0d tag=%0d pc=%0h pred=%0d count=%0d head=%0d",
               $time, lane, b.alloc_tag, a.pc, a.predicted_taken, cnt, head);
  endtask

  task automatic completion(input int lane, input riscv_pkg::reorder_buffer_cdb_write_t c);
    if (c.valid)
      $display("STEP %0t cdb port=%0d tag=%0d ex=%0d cause=%0d val=%0h",
               $time, lane, c.tag, c.exception, c.exc_cause, c.value);
  endtask

  task automatic retirement(input int lane, input riscv_pkg::reorder_buffer_commit_t r);
    if (r.valid && r.pc >= 'h1000 && r.pc < 'h2000)
      $display("STEP %0t rob port=%0d tag=%0d pc=%0h ex=%0b pred=%0b taken=%0b miss=%0b early=%0b",
               $time, lane, r.tag, r.pc, r.exception, r.predicted_taken, r.branch_taken,
               r.misprediction, r.early_recovered);
  endtask

  always @(posedge clk) if (enable) begin
    if (alloc0) allocation(0, a0, b0);
    if (alloc1) allocation(1, a1, b1);
    completion(0, c0);
    completion(1, c1);
    retirement(0, retiring0);
    retirement(1, retiring1);
    if (early || partial || full)
      $display("STEP %0t recover early=%0d etag=%0d partial=%0d tag=%0d full=%0d head=%0d n=%0d live=%h done=%h",
          $time, early, early_tag, partial, boundary, full, head, cnt, live, done);
  end
endmodule

bind reorder_buffer book_rob b_rob(
  i_clk, i_rst_n, alloc_en, alloc_en_2, i_alloc_req, i_alloc_req_2,
  o_alloc_resp, o_alloc_resp_2, o_commit, o_commit_2, i_cdb_write, i_cdb_write_2,
  i_early_recovery_en, i_flush_en, i_flush_all, i_early_recovery_tag,
  i_flush_tag, o_head_tag, o_count, o_entry_valid, o_entry_done);

module book_hist(
  input logic clk, en, pd, bank, valid, jalr,
  input logic [5:0] wr, disp, ret, sel, restore,
  input logic [127:0] dirs,
  input logic alloc, pick, early, input logic [4:0] tag,
  input riscv_pkg::tage_lookup_t lk
);
  always @(posedge clk) if (en) begin
    if (pd) $display("STEP %0t save row=%0d bank=%0d valid=%0d jalr=%0d hist=%0h hit=%h",
                      $time, wr, bank, valid, jalr, dirs, lk.hit);
    if (alloc) $display("STEP %0t link row=%0d tag=%0d", $time, disp, tag);
    if (pick) $display("STEP %0t select row=%0d ret=%0d", $time, sel, ret);
    if (early) $display("STEP %0t rewind row=%0d wr=%0d disp=%0d ret=%0d",
                        $time, restore, wr, disp, ret);
  end
endmodule

bind tage_history book_hist b_hist(
  i_clk, !i_rst, pd_entry_pending, pd_entry.bank, pd_entry.lookup_valid, pd_entry.is_jalr,
  ftq_write_ptr, ftq_dispatch_ptr, ftq_commit_ptr, train_sel_idx, early_ftq_idx,
  pd_entry.dir_hist, alloc_branch, train_sel_valid, i_early_active,
  alloc_branch_tag, pd_entry.lookup);

module book_predict(
  input logic clk, en, bank, outcome, miss, alt,
  input riscv_pkg::tage_lookup_t lk,
  input logic [3:0] provider, owned, allocate, decay, update_alt, write_mask,
  input logic [3:0][15:0] before_data, next_data,
  input logic [3:0] wrote
);
  always @(posedge clk) begin
    if (en) begin
      $display("STEP %0t train bank=%0d hit=%h own=%h prov=%h alt=%0d actual=%0d miss=%0d alloc=%h down=%h altupd=%h we=%h",
        $time, bank, lk.hit, owned, provider, alt, outcome, miss, allocate, decay, update_alt, write_mask);
      for (int j=0; j<4; j++) if (write_mask[j])
        $display("STEP %0t edit table=%0d row=%0d key=%h old=%h next=%h",
          $time, j, lk.index[j], lk.tag[j], before_data[j], next_data[j]);
    end
    if (|wrote) $display("STEP %0t write mask=%h", $time, wrote);
  end
endmodule

bind tage_predictor book_predict b_predict(
  i_clk, i_train_valid, i_train_bank, i_train_taken, i_train_mispredicted, i_train_alt_taken,
  i_train_lookup, read_provider, read_owned, read_alloc, read_useful_down, read_alt_upd,
  read_write_any, read_entry, read_write_entry, write_any);

module book_front(
  input logic clk, en, f0, hit, steer, update, early, taken, jump, pd,
  input logic [63:0] pc, dest, update_pc, update_dest, pd_dest,
  input logic [1:0] pos
);
  always @(posedge clk) if (en) begin
    if (f0 && pc >= 'h1000 && pc < 'h2000)
      $display("STEP %0t f0 pc=%0h predict=%0d steer=%0d pos=%0d dest=%0h",
        $time, pc, hit, steer, pos, dest);
    if (update && update_pc >= 'h1000 && update_pc < 'h2000)
      $display("STEP %0t btb pc=%0h dest=%0h early=%0d taken=%0d jump=%0d",
        $time, update_pc, update_dest, early, taken, jump);
    if (pd && pd_dest >= 'h1000 && pd_dest < 'h2000)
      $display("STEP %0t pd dest=%0h", $time, pd_dest);
  end
endmodule

bind if_stage book_front b_front(
  i_clk, !i_pipeline_ctrl.reset, f0_launch, f0_btb_valid, f0_btb_steer_now,
  btb_update_q, btb_early_update_active_q, btb_update_taken_q, btb_update_jump_q,
  i_pd_redirect && !i_pipeline_ctrl.stall && !frontend_flush,
  pc, f0_btb_eff_target, btb_update_pc_q, btb_update_target_q, i_pd_redirect_target,
  btb_taken_pos);

module book_compare(
  input logic clk, en, input riscv_pkg::rs_issue_t work
);
  always @(posedge clk) if (en && work.pc >= 'h1000 && work.pc < 'h2000)
    $display("STEP %0t compare pc=%0h tag=%0d a=%0h b=%0h chk=%0d id=%0d",
      $time, work.pc, work.rob_tag, work.src1_value, work.src2_value,
      work.has_checkpoint, work.checkpoint_id);
endmodule

bind branch_resolution book_compare b_cmp(
  i_clk, i_check_enable && branch_update.valid && !rs_issue_int.is_jalr, rs_issue_int);

module book_memory(
  input logic clk, en, sq, ack, lq, resp,
  input logic [63:0] addr, data, rd_addr, rd_data,
  input logic [7:0] mask,
  input logic [riscv_pkg::CachedLoadSlotBits-1:0] rid, rid_back
);
  always @(posedge clk) if (en) begin
    if (sq && (addr == 64'h80038000 || addr == 64'h80012028))
      $display("STEP %0t store addr=%0h data=%0h mask=%h ack=%0b",
        $time, addr, data, mask, ack);
    if (lq && rd_addr >= 64'h80024000 && rd_addr <= 64'h80038000)
      $display("STEP %0t load addr=%0h id=%0d", $time, rd_addr, rid);
    if (resp)
      $display("STEP %0t read id=%0d val=%0h", $time, rid_back, rd_data);
  end
endmodule

bind data_mem_request_router book_memory b_mem(
  i_clk, !i_rst, i_sq_mem_write_en, o_sq_mem_write_done, i_lq_mem_read_en,
  o_lq_mem_read_valid && o_lq_mem_read_is_cached,
  i_sq_mem_write_addr, i_sq_mem_write_data, i_lq_mem_read_addr, o_lq_mem_read_data,
  i_sq_mem_write_byte_en, i_lq_mem_read_id, o_lq_mem_read_id);

// 本版本的 coh_d_t 低端为 256 位写数、3 个标志、32 位掩码、3 位大小、5 位偏移。
// 用 req 展开的地址与 Cache 读口和平台 AXI 侧交叉验证。
module book_cache #(parameter int W=32) (
  input logic clk, en, d, g, rd, resp, done, walk,
  input logic [W+311:0] req,
  input logic [W-1:0] grant_addr, address, walk_addr,
  input logic [2:0] rd_id, resp_id, walk_id,
  input logic [7:0] store_mask
);
  always @(posedge clk) if (en) begin
    if (d) $display("STEP %0t demand addr=%0h op=%0d", $time, req[299+:W], req[W+311-:4]);
    if (g) $display("STEP %0t grant addr=%0h", $time, grant_addr);
    if (rd) $display("STEP %0t cachein addr=%0h id=%0d", $time, address, rd_id);
    if (resp) $display("STEP %0t cacheout id=%0d", $time, resp_id);
    if (|store_mask) $display("STEP %0t cachewr addr=%0h mask=%h", $time, address, store_mask);
    if (done) $display("STEP %0t cachedone ok=1", $time);
    if (walk) $display("STEP %0t pte addr=%0h id=%0d", $time, walk_addr, walk_id);
  end
endmodule

bind coherent_hart_cache book_cache #(.W(ADDR_WIDTH)) b_cache(
  i_clk, !i_rst, o_d_valid && i_d_ready, i_g_valid && o_g_ready,
  i_read_valid, o_read_valid && i_read_ready, o_write_done,
  i_walk_req_valid && o_walk_req_ready, o_d, grant.addr, i_address, i_walk_req_addr,
  i_read_id, o_read_id, i_walk_req_id, i_write_mask);

module book_home(
  input logic clk, en, ar, r,
  input logic [riscv_pkg::PhysAddrBits-1:0] addr,
  input logic [5:0] ar_id, r_id, input logic [7:0] len
);
  always @(posedge clk) if (en) begin
    if (ar) $display("STEP %0t ar addr=%0h id=%0d len=%0d", $time, addr, ar_id, len);
    if (r) $display("STEP %0t r id=%0d", $time, r_id);
  end
endmodule

bind platform_top book_home b_home(
  i_clk, !i_rst, axi_arvalid && axi_arready, axi_rvalid && axi_rready,
  axi_araddr, axi_arid, axi_rid, axi_arlen);
