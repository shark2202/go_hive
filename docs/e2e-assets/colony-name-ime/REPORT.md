# 蜂群名输入框中文输入（IME）修复 — E2E 证据

日期：2026-11-24
范围：go_hive dashboard 的“创建蜂群 / Start Colony / 蜂群重命名”输入框
结论：旧构建的受控输入在 `onChange` 里逐键重写值，中文输入法提交时内容被吞掉；修复后输入框保留原文，提交时才规范化为 slug。

## 复现与修复对比

| 场景 | 构建 | 输入法过程 | 提交“研究”后的值 |
|---|---|---|---|
| 修复前 | 8787 已安装构建 `build.2026112414` | 组合期 `yanjiu` | **`""`（被吞）** |
| 修复后 | 仓库嵌入构建 `dist/hive-embed`（2026-11-24 17:10） | 组合期 `yanjiu` | **`研究`** |

修复后：`aria-invalid=true`，创建按钮禁用，提示
“蜂群名只能使用小写字母、数字和下划线；中文请写在目标或交接里。”

## 渲染面实测

生产构建（嵌入 dashboard，真实会话页），CDP 模拟输入法提交：

- 桌面 1440×900：弹窗 `x=464,y=170,w=512,h=560`；提示宽 462px、单行 14px；
  `document.scrollWidth=1440`，无横向溢出；字体 `Geist Variable`（`document.fonts.status=loaded`）。
- 移动 390×844：弹窗 `x=0,y=142,w=390,h=560,bottom=702`；输入框宽 340px、提示宽 340px 单行；
  `scrollWidth=390`、`scrollHeight=844`，无横向溢出。
- 侧边栏“创建蜂群”弹窗（开发服务 5177）：中文保留、错误提示、创建禁用；
  大写+空格的 `Research Team` 保留原文并预览 `将以“research_team”创建`。
- 侧边栏蜂群重命名：中文保留，Enter 被拦截，错误标记 `!` 的 title 为上句提示，未提交重命名。

截图：
- `before-8787-desktop-1440x900.png`
- `after-desktop-1440x900.png`
- `after-mobile-390x844.png`

## 自动化

- 新增 `ColonyNameField` 单测 9 条（含 IME 原文保留、中文拒绝、`_` 分隔符规则、纯分隔符不可用）。
- 前端全套：50 个测试文件，318 passed / 7 skipped。
- `tsc && vite build` 通过；`scripts/embed_ui.sh` 重新产出 `go-hive/dist/hive-embed`。

## 未覆盖

- colony pivot 弹窗（`colony-chat.tsx`）使用同一组件并已改，但没有待确认的 pivot 事件，未做浏览器渲染实测。
- 8787 仍运行旧安装二进制；需替换并重启后该端口才会生效。
