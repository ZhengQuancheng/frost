# 形式验证独立任务

从 FROST 镜像中的 `formal/` 节点执行这些任务。为每个搜索任务分配一个独立的工作目录。此命令将启动全面的写缓冲区检查。

```sh
sby -f -d /tmp/claim standalone/store_wbuf_claim.sby claim_bmc
```

[任务列表](../README.md#standalone-harnesses) 表示在 CI 之外的搜索。[见证表](../diagnostics/README.md#standalone-safety-and-reachability) 将安全任务与使用相同输入的覆盖项进行配对。

对于 `store_wbuf_claim`，CI 使用 `claim_bmc_d8` 和 `claim_cover_d8` 检查步骤 0 到 7。两者都使用了包含 25 个断言和 13 个覆盖项的完整模型。在步骤 7 时，可以实现跨越间隙的信用补偿以及回填后的延迟弹出操作。独立的 `claim_bmc` 则会在步骤 23 之前验证相同的属性是否成立。那个问题仍然悬而未决。

对于 `vec_hold_reuse`，CI 对 `vhold_sq_bmc_d11` 与 `vhold_sq_cover_d11` 以及 `vhold_sq_cursor_bmc_d11` 与 `vhold_sq_cursor_cover_d11` 进行配对。每条存储路径都会通过步骤 10 检查所有三个断言，此时 `c_late_changed_release` 在重新使用后会到达不同的页面。CI 还会执行三个 16 帧的覆盖测试。在步骤 15 之前，两条存储路径和一条加载路径的安全性都是开放的。
