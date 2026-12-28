// 附录 B。每行给一组控制、检查点内容和拍末期望状态。
// 用 -P bench.L=... -P bench.K=... 选择宽度。由 foldlab.py 驱动。
`timescale 1ns/1ps
module bench #(parameter integer L = 8, K = 3);
    reg clk;
    reg [5:0] control;
    wire reset, push, restore, pair, x, y;
    assign {reset, push, restore, pair, x, y} = control;
    reg [L-1:0] saved_h, expect_h;
    reg [K-1:0] saved_f, expect_f;
    wire [L-1:0] seen_h [0:4];
    wire [K-1:0] seen_f [0:4];
    generate for (genvar g = 0; g < 5; g = g + 1) begin : models
        branch_history #(L, K, g) dut(
            clk, reset, push, restore, pair, x, y, saved_h, saved_f, seen_h[g], seen_f[g]);
    end endgenerate
    integer fd, n, status, i;
    initial begin
        clk = 0;
        n = 0;
        fd = $fopen("input.txt", "r");
        if (fd == 0) $fatal(1, "缺少输入文件");
        while (!$feof(fd)) begin
            status = $fscanf(fd, "%b %h %h %h %h\n",
                             control, saved_h, saved_f, expect_h, expect_f);
            if (status != 5) $fatal(1, "输入行不完整");
            #4 clk = 1;
            #1;
            for (i = 0; i < 5; i = i + 1)
                if (seen_h[i] !== expect_h || seen_f[i] !== expect_f)
                    $fatal(1, "t=%0d style=%0d h=%h/%h f=%h/%h", n, i,
                           seen_h[i], expect_h, seen_f[i], expect_f);
            #5 clk = 0;
            n = n + 1;
        end
        $fclose(fd);
        $display("PASS L=%0d K=%0d n=%0d", L, K, n);
        $finish;
    end
endmodule
