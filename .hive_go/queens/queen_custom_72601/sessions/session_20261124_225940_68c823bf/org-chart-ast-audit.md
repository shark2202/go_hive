# org-chart 链路结构化核对（AST 口径）

- 时间：2026-11-24 18:47 CST
- 仓库：`/Users/mac/hive/go_hive/go-hive`
- 方法：`ast_grep` 工具 + TypeScript Compiler API（`ts.createSourceFile`，含 parent 链回溯）+ Go `go/ast`
- 目的：用结构化查询重做上一轮的 grep 结论，并修正其中的错误

## 一、上一轮的错误（已修正）

### 1. Sidebar 两个入口按钮的渲染条件

上一轮我说「两个按钮外面都没有任何条件包裹，永远可见」。**错了一半。**

用 TypeScript AST 回溯 `navigate("/org-chart")` 的祖先节点链：

| 位置 | 祖先条件 | 实际含义 |
|---|---|---|
| `Sidebar.tsx:328` | `if (sidebarCollapsed)`（第 301 行） | 只在侧边栏折叠时渲染的图标按钮 |
| `Sidebar.tsx:425` | 无 | 展开态的文字按钮，恒渲染 |

正确说法：两个按钮是**同一入口的折叠态/展开态两种外观**，各自受布局分支控制，但都不受任何功能开关（权限、colony 是否存在、套餐）约束。结论「入口恒可达」仍然成立，但推导过程错了，`328` 那条不是无条件渲染。

另外 `pages/queen-profile.tsx:227` 有个三元分支 `location.key === "default"`，那是返回目标的选择，不影响 org-chart 可达性。

### 2. 服务端路由数量 900 → 227

上一轮 `grep -rhno "\"/api/..."` 得到 900，是脏数：`-h` 抹掉了文件名，后面接的 `grep -v "_test.go"` 完全没生效，900 里绝大部分是测试文件中的端点字符串。

三个口径对照：

| 口径 | 数量 |
|---|---|
| 上一轮算法（含测试文件，且未过滤） | 900 |
| 排除测试后的字符串字面量 | 6 |
| **真实路由注册数（`go/ast` 解析 `HandleFunc`/`Handle`）** | **227** |

227 由独立的 go/ast 程序复现，且与按方法分组统计（92 GET + 85 POST + 20 DELETE + 18 PUT + 11 PATCH + 1 SPA）完全吻合。

`ast_grep` 查 `mux.Handle($P, $H)` 零命中，说明**没有任何路由用 `Handle` 挂载**，全部走 `HandleFunc`，这一条是 grep 无法给出的否定结论。

## 二、端点集合双向差集

两侧都用 AST 抽取，不是文本匹配：

- 服务端：go/ast 遍历 `internal/server`（排除 `_test.go`），取 `HandleFunc` 第一个字符串字面量，按空格拆 method/path，**227 条**
- 前端：TypeScript AST 遍历 `frontend/src`（排除 `*.test.tsx`），取 `api.get/post/put/patch/delete`、`subscribeSse`、`apiUrl` 的首参（支持模板串），**181 个调用点 / 168 个去重端点**
  - api.get 68、api.post 58、api.put 18、api.delete 16、api.patch 9、apiUrl 10、subscribeSse 2

归一化：路径参数 `${x}` 与 `{x}` 统一为 `{}`，剥掉 query string，前端路径补 `/api` 前缀，`apiUrl`/`subscribeSse` 记为 GET。

### A. 前端调用了但没有字面匹配的服务端路由：14 条 → 真实缺口 0 条

全部是**静态无法解析的变量拼接**，逐条核实：

| 前端写法 | 实际解析结果 | 服务端 |
|---|---|---|
| `skills.ts` `${queenPath(id)}/body` | `/queen/{}/skills/{}/body` | ✅ `routes_skills.go:65` |
| `skills.ts` `${queenPath(id)}/reload` | `/queen/{}/skills/reload` | ✅ `routes_skills.go:69` |
| `skills.ts` `${queenPath(id)}/${name}/rename` | `/queen/{}/skills/{}/rename` | ✅ `routes_skills.go:67` |
| `colonies.ts:80` `?purge=true` 三元后缀 | `/colonies/{}` DELETE | ✅ `routes_colonies.go:63` |
| `sessions.ts:219` `/sessions/history/{}` | 命中二段通配 | ✅ `routes_sessions.go:80` |
| `mcp.ts:69` `${enabled ? "enable":"disable"}` | `/mcp/servers/{}/enable|disable` | ✅ `routes_mcp.go:80,83` |
| `colonyData.ts:94`、`globalData.ts:83,102`、`models.ts:87` | 模板尾部拼 `${qs}` | ✅ 均存在 |

其中 `queenPath` 定义在 `api/skills.ts:102`，值是 `/queen/${id}/skills`。

### B. 服务端有路由、前端无字面调用：73 条（**上界，非死代码清单**）

必须说明这个数偏大，原因是 `use-sse.ts` 里路径是变量：

```ts
// hooks/use-sse.ts:48
const path = `/sessions/${sessionId}/events${qs ? `?${qs}` : ""}`;
subscribeSse(path, {...})
```

抽取器看到的是 `subscribeSse(path)`，无法静态求值，于是 `GET /api/sessions/{}/events` 被误列入 B。同类还有 `use-sse.ts:285`。

B 里值得单独说的：

- **`POST /api/colonies/import` 六条导入路由全部零前端调用**（`routes_colonies.go:42,45,48,51,54,57`）。这独立复现了上一轮的结论：导入接口齐全，UI 无入口。
- `/api/crm/*` 共 16 条零字面调用，这些面向 worker/CRM 场景，不一定由 SPA 消费。
- `/api/browser/*` 面板接口、`/api/queen-mail/*` 同样可能是扩展或消息通道在用，不能判为死代码。

## 三、org-chart 本身的测试覆盖

- 后端：`GET /api/queen/profiles`（`routes_queens.go:1062`）有 pinning test，`routes_queens_test.go:148,161` 断言列表前后一致；响应 shape 被 `api_snapshot_test.go` 冻结。
- 前端：`pages/` 下只有 `org-chart.tsx`，**没有任何 `org-chart.test.tsx`**。唯一沾边的是 `components/PositionCatalog.test.tsx`，它挂 `/org-chart` 路由只是为了给 `useNavigate` 一个落点，测的是组件不是页面。

## 四、可复现

```bash
# 服务端 227 条路由（go/ast）
cd /tmp/routeast && go run . /Users/mac/hive/go_hive/go-hive/internal/server

# 前端调用点 + 按钮祖先条件（TypeScript Compiler API）
cd /Users/mac/hive/go_hive/go-hive/frontend && node ./ts_analyze.cjs

# 双向差集
python3 /tmp/routeast/diff2.py
```

工作区根被锁在会话目录，访问仓库需先在会话目录建软链接：`ln -sfn /Users/mac/hive/go_hive/go-hive repo`。

## 五、口径约定

- 结构性判断（路由注册、调用点、渲染条件、方法集）走 AST。
- 文本、配置、日志、文档字符串走 rg。
- 凡是「某接口没人用」这类否定判断，必须声明抽取器的可解析边界，不能等同于死代码。

## 六、LSP 的补充核查（2026-11-24 18:56 补）

`lsp` 工具本身存在且完整（`internal/lsp`，约 8380 行），但**默认不可用**：
根探测是 cwd-only（`discovery.go:64` 的 `DiscoverServers(cwd, ...)`），
会话工作目录无 `go.mod`，因此 7 个服务器全部 `unrooted`、0 available。

解法是在 `<cwd>/.hive/lsp.json` 给 gopls 设 `rootDir`（绝对路径），
`discovery.go:99` 对此直接置 `Rooted = true`。配置后实测：

| 能力 | 实测结果 |
|---|---|
| status | `gopls available root=go.mod` |
| diagnostics（单文件） | `no diagnostics`（`routes_queens.go` 干净） |
| symbols（文件） | `discovery.go` 21 个符号，带行列号与完整签名 |
| references | `DiscoverServers` 9 处（含 7 处测试） |
| hover | `Definition *ServerDef // size=8, offset=16` |
| implementation | `ContextualExecutor` 4 个实现（含 `RegistryExecutor`） |
| symbols（全仓） | 可用但会搜进 Go module cache，噪音大 |

注意：**LSP 不认软链接**。`repo/...` 会 `path_rejected: file not found`，
必须传 `/Users/mac/hive/go_hive/go-hive/...` 的真实绝对路径。这一点与 ast_grep 相反。

前端语义能力目前不可用：`typescript-language-server` 全局与 `frontend/node_modules` 均未安装，
仅有裸 `tsserver`。内置 catalog 7 个服务器，`CatalogTarget = 55`（`catalog.go:22`）。
