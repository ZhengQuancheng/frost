// 附录 B。方向历史的长度 L 和折叠宽度 K 都至少为 2。
// history[0] 是最新方向。每拍同时接受零、一或两条顺序路径上的条件分支。
module full_fold #(parameter integer L = 8, K = 3) (
    input wire [L-1:0] history, output reg [K-1:0] value
);
    integer i;
    always @* begin
        value = 0;
        for (i = 0; i < L; i = i + 1)
            value[i % K] = value[i % K] ^ history[i];
    end
endmodule

// 将同一输出列的输入先按五个一组归并。高端缺的位补零。
module grouped_fold #(parameter integer L = 8, K = 3) (
    input wire [L-1:0] history, output wire [K-1:0] value
);
    localparam integer GROUPS = (L+5*K-1)/(5*K);
    wire [5*K*GROUPS-1:0] h = {{(5*K*GROUPS-L){1'b0}}, history};
    for (genvar j = 0; j < K; j = j+1) begin : column
        (* keep = "true" *) wire [GROUPS-1:0] partial;
        for (genvar p = 0; p < GROUPS; p = p+1) begin : group
            localparam integer I = j + 5*K*p;
            assign partial[p] = h[I] ^ h[I+K] ^ h[I+2*K] ^ h[I+3*K] ^ h[I+4*K];
        end
        assign value[j] = ^partial;
    end
endmodule

// 图 B.6 第三种接法。送进末级的少数输入不必各占一个中间节点。
// 每列至多 16 个输入时，按需要保留 0、1 或 2 个六输入异或。
// 超过 16 个时仍按定义求值，交给综合器另作安排。
module shallow_fold #(parameter integer L = 8, K = 3) (
    input wire [L-1:0] history, output wire [K-1:0] value
);
    for (genvar j = 0; j < K; j = j+1) begin : column
        localparam integer N = (L+K-1-j)/K;
        if (N == 0) begin : empty
            assign value[j] = 1'b0;
        end else begin : nonempty
            wire [N-1:0] a;
            for (genvar p = 0; p < N; p = p+1) begin : gather
                assign a[p] = history[j+p*K];
            end
            if (N <= 6 || N > 16) begin : plain
                assign value[j] = ^a;
            end else if (N <= 11) begin : first
                (* keep = "true" *) wire partial;
                assign partial = ^a[5:0];
                assign value[j] = partial ^ (^a[N-1:6]);
            end else begin : both
                (* keep = "true" *) wire [1:0] partial;
                assign partial[0] = ^a[5:0];
                assign partial[1] = ^a[11:6];
                if (N == 12) assign value[j] = ^partial;
                else assign value[j] = (^partial) ^ (^a[N-1:12]);
            end
        end
    end
endmodule

module advance_fold #(parameter integer L = 8, K = 3) (
    input wire [K-1:0] f, input wire first_out, second_out,
    input wire x, y, pair, output wire [K-1:0] next
);
    // 显式把参与移位和异或的数扩成 K 位，不依赖外层表达式传来的宽度。
    localparam [K-1:0] ZERO = {K{1'b0}};
    localparam [K-1:0] ONE = {{(K-1){1'b0}}, 1'b1};
    wire [K-1:0] r1 = {f[K-2:0], f[K-1]};
    wire [K-1:0] r2 = {r1[K-2:0], r1[K-1]};
    wire [K-1:0] v1 = r1 ^ ((first_out ? ONE : ZERO) << (L % K))
                          ^ (x ? ONE : ZERO);
    wire [K-1:0] v2 = r2 ^ ((first_out ? ONE : ZERO) << ((L+1) % K))
                          ^ ((second_out ? ONE : ZERO) << (L % K))
                          ^ {{(K-2){1'b0}}, x, y};
    assign next = pair ? v2 : v1;
endmodule

// STYLE 0 直接组合计算，1 同时保存历史和折叠值，2 恢复时从历史重算，3 五个一组，4 留下末级输入。
// restore 高于 push；若同拍有效，x、y、pair 来自恢复一侧。
// 本例由外部决定是否有第二条以及选取哪个检查点。
module branch_history #(parameter integer L = 8, K = 3, STYLE = 0) (
    input wire clk, reset, push, restore, pair, x, y,
    input wire [L-1:0] saved_h, input wire [K-1:0] saved_f,
    output reg [L-1:0] history, output wire [K-1:0] folded
);
    wire [L-1:0] h = restore ? saved_h : history;
    wire [L-1:0] h1 = {h[L-2:0], x};
    wire [L-1:0] h2 = {h1[L-2:0], y};
    always @(posedge clk) begin
        if (reset) history <= 0;
        else if (restore || push) history <= pair ? h2 : h1;
    end

    generate if (STYLE == 0) begin : direct
        full_fold #(L, K) current(history, folded);
    end else if (STYLE == 3) begin : grouped
        grouped_fold #(L, K) tree(history, folded);
    end else if (STYLE == 4) begin : shallow
        shallow_fold #(L, K) tree(history, folded);
    end else begin : incremental
        reg [K-1:0] state;
        wire [K-1:0] from_snapshot, next;
        if (STYLE == 1) begin : with_fold
            assign from_snapshot = saved_f;
        end else begin : recompute
            full_fold #(L, K) rebuild(saved_h, from_snapshot);
        end
        advance_fold #(L, K) update(
            restore ? from_snapshot : state, h[L-1], h[L-2], x, y, pair, next);
        always @(posedge clk) begin
            if (reset) state <= 0;
            else if (restore || push) state <= next;
        end
        assign folded = state;
    end endgenerate
endmodule

// 任意 H 上比较一次更新的两个函数，不假定能枚举 2^L 条执行序列。
// WRONG 只用于反例，将最老位由 H[L-1] 错接成 H[L-2]。
module fold_check #(parameter integer L = 8, K = 3, WRONG = 0) (
    input wire [L-1:0] h, input wire x, y, pair, output wire bad
);
    wire [L-1:0] h1 = {h[L-2:0], x};
    wire [L-1:0] h2 = {h1[L-2:0], y};
    wire [K-1:0] old_f, direct, updated, grouped, shallow;
    full_fold #(L, K) before_step(h, old_f);
    full_fold #(L, K) after_step(pair ? h2 : h1, direct);
    advance_fold #(L, K) updater(old_f, (WRONG != 0) ? h[L-2] : h[L-1],
                                 h[L-2], x, y, pair, updated);
    grouped_fold #(L, K) by_group(h, grouped);
    shallow_fold #(L, K) by_six(h, shallow);
    assign bad = (direct != updated) || (old_f != grouped) || (old_f != shallow);
endmodule
