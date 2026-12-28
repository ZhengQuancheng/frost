// 观测每个实现的内部状态与规定的下一状态。只参与验证，不参加映射统计。
module history_step #(parameter integer L=8, K=3) (
    input wire clk, reset, push, restore, pair, x, y,
    input wire [L-1:0] saved_h,
    input wire [K-1:0] saved_f,
    output wire snapshot_ok, consistent
);
    // 独立的参照状态。令 h[0] 代表最新的一位。
    reg [L-1:0] reference;
    wire [L-1:0] base = restore ? saved_h : reference;
    always @(posedge clk) begin
        if (reset) reference <= 0;
        else if (restore || push) begin
            if (pair) reference <= (base << 2) | {x, y};
            else reference <= (base << 1) | x;
        end
    end

    wire [K-1:0] recomputed, reference_f;
    full_fold #(L, K) check_saved(saved_h, recomputed);
    full_fold #(L, K) check_f(reference, reference_f);
    assign snapshot_ok = !restore || (recomputed == saved_f);

    wire [4:0] same;
    for (genvar s=0; s<5; s=s+1) begin : check
        wire [L-1:0] h;
        wire [K-1:0] f;
        branch_history #(L, K, s) dut(
            clk, reset, push, restore, pair, x, y, saved_h, saved_f, h, f);
        assign same[s] = (reference == h) && (reference_f == f);
    end
    assign consistent = &same;
endmodule
