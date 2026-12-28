<!-- Copyright 2026 Two Sigma Open Source, LLC -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# 可选的 FROST 焦点布局

**FROST: Apply Focus Layout** 模式会隐藏活动栏、状态栏、小地图和聊天按钮，并启用 Zen 模式，以保持行号显示，避免全屏显示和居中布局，仅显示错误通知。此外，还会使次要侧边栏开始隐藏，可以使用 VS Code 的布局控制功能关闭已打开的侧边栏。仅应用更改用户设置，绝不启用扩展功能，并保存其先前的值，这些值在窗口重新加载时仍然有效。工作区设置仍然会覆盖这些更改。

**FROST: Restore Layout** 会将保存的值恢复原状，同时移除那些已生效的设置，但会保留你在“应用”操作后所更改的所有设置。申请者拒绝再次参赛，直到您恢复原来的决定为止。没有任何命令能够进入或离开禅模式状态。需要使用 **FROST: Toggle Zen Mode** 键，或者按两次 Escape 键来退出禅模式。**FROST: Show Output** 仍然显示着 FROST 在禅模式中登录的日志信息。

## 单独的配置文件

为了保持这种布局以及最小的扩展部分与您通常的设置区分开来：

1. 在 **File > Preferences > Profiles** 中，从 **New Profile** 菜单中选择 **Import Profile**，然后选择 [FROST 代码分析工具](FROST.code-profile)。
2. 在审查其内容后，将其创建为一个名为 **FROST Debug** 的新配置文件，该配置文件拥有自己的设置和用户界面状态。
3. 在该配置文件中，运行 **Extensions: Install from VSIX...** 并选择 FROST VSIX。

该模板仅添加了 C/C++代码，某些配置文件无法安装本地 VSIX 扩展。不过，所有内置扩展以及适用于所有配置文件的扩展仍然会出现。请切换配置文件以恢复您常用的布局。详见 [VS Code 配置文件](https://code.visualstudio.com/docs/configure/profiles)。

将配置文件的设置分开：如果它共享默认配置文件的设置，那么也需要应用这些更改。否则，扩展程序将无法检测到共享行为。应用和恢复功能会拒绝标记为 **将设置应用于所有配置文件** 的设置，并且恢复功能会拒绝使用其他配置文件保存的备份数据。导入的配置文件默认已经设置了焦点设置，而“恢复”功能仅会撤销“应用”功能所更改的内容。
