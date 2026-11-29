# integrations 包深度审计（2026-11-25）

> 范围：`go_hive/go-hive/internal/tools/integrations/`（含 16 个领域子包）。
> 审计对象：`image.go`、`web_search.go`、`scrape*.go`、`research_registry.go`、
> `marketing_productivity.go`、`p3_installs.go`、各子包 `kit/common/shared` 与测试。
> 方式：静态扫描 + 门禁实测；未改 integrations 业务代码。
> 代码基线：`4b90c9e08`（审计时工作树另有 `internal/colony/runtime.go` 的 Stop 竞态修复未提交）。

## 结论

不是“`image.go` 一个坏名字”的局部问题，而是**批量移植期的 lane/batch 命名和装配边界整体遗留**：

- 根包仍有 **67 个生产 .go / 17,466 行**，16 个领域子包合计 **291 个 .go / 89,490 行**；整个集成树 **358 个 .go / 106,956 行**。
- lane 前缀门禁实测 **222 个唯一标识符**（冻结上限 222）；生产代码扫描到 **32 个文件、859 次出现**，测试代码 **76 个文件、5,514 次出现**。`batch3ImageArtifactDir` 只是其中一个最直观的样本。
- 根包仍是 batch/lane 的“大杂烩”：`batch2`、`batch3`、`batch7Lane9`、`batch8`、`p3` 等名字直接进入生产 API（`InstallBatch3Media`、`InstallBatch7Lane9`、`Batch7Lane5Install`）。
- 存在两个真实的行为/语义问题，不只是命名：
  1. **`image_generate` 没有 Python 的 inline preview**：Go 返回 summary 后没有 `_images`/`ImageContent`，但 summary 的 `note` 仍声称“only the first image is previewed inline”。
  2. **artifact 目录和 SSRF 解析各有两套实现**：image 用 `Runtime.Getenv` 并展开 `HIVE_STORAGE_PATH` 的 `~`，scrape 直接 `os.Getenv` 且不展开；两边的 URL 公网校验也各自实现，长期会漂移。
- 结构文档已过期：`docs/integrations-package-structure.md` 仍写“99 文件 / 37,050 行”，实际根包 **107 / 39,501**；`doc.go` 仍写“remaining 50+ root provider files / excel is the pilot”，与 16 个子包的现状不符。

## 1. 量化快照

### 1.1 目录与规模

| 目录 | 文件 | 生产行 | 测试行 | 总行 |
|---|---:|---:|---:|---:|
| 根包 `integrations/` | 107 | 17,466 | 22,035 | 39,501 |
| `ai/` | 10 | 3,011 | 51 | 3,062 |
| `cloudflare/` | 22 | 2,138 | 49 | 2,187 |
| `collab/` | 26 | 4,138 | 3,018 | 7,156 |
| `commerce/` | 15 | 2,356 | 1,721 | 4,077 |
| `crm/` | 34 | 6,640 | 5,201 | 11,841 |
| `data/` | 36 | 6,512 | 4,044 | 10,556 |
| `devops/` | 9 | 2,366 | 49 | 2,415 |
| `enrichment/` | 10 | 2,831 | 68 | 2,899 |
| `excel/` | 11 | 1,880 | 1,217 | 3,097 |
| `gworkspace/` | 20 | 3,195 | 1,678 | 4,873 |
| `infra/` | 11 | 2,241 | 67 | 2,308 |
| `pdf/` | 17 | 2,907 | 378 | 3,285 |
| `schedchat/` | 10 | 2,425 | 76 | 2,501 |
| `social/` | 11 | 2,613 | 1,367 | 3,980 |
| `webintel/` | 9 | 1,894 | 1,324 | 3,218 |
| **合计** | **358** | **89,490** | **44,764** | **106,956** |

根包生产文件仍然偏多：`image.go` 693、`scrape.go` 710、`microsoft_graph.go` 664、`cloudinary.go` 527、`email.go` 499、`attach_file.go` 473、`research_registry.go` 444、`browser_tools.go` 438、`marketing_productivity.go` 337。子树 800 行上限全部通过，但“一个文件一个领域”的目标尚未达成。

### 1.2 lane 前缀门禁

`internal/quality/lane_prefix_test.go` 当前实测：

```text
lane 前缀标识符：222（冻结上限 222）
```

生产代码中的集中位置（唯一标识符 / 出现次数）：

| 文件 | 唯一 | 次数 | 典型名字 |
|---|---:|---:|---|
| `scrape.go` | 33 | 92 | `batch3CheckURLTarget`、`batch3ScrapeArtifactDir` |
| `image.go` | 31 | 119 | `batch3ImageArtifactDir`、`batch3MediaDeps` |
| `scrape_html.go` | 30 | 124 | `batch3ParseHTML`、`batch3Node` |
| `microsoft_graph.go` | 26 | 97 | `batch7Lane9GraphGet`、`batch7Lane9GraphToken` |
| `cloudinary.go` | 23 | 71 | `batch7Lane9CloudinaryCall` |
| `marketing_productivity.go` | 22 | 44 | `batch7Lane9ZoomBase`、`InstallBatch7Lane9` |
| `zoom.go` | 18 | 75 | `batch7Lane9ZoomCreateMeeting` |
| `email.go` | 17 | 50 | `batch7Lane9EmailSendGmail` |
| `web_search.go` | 16 | 48 | `batch3SearchBrave`、`batch3Text` |
| `http_fetch.go` | 12 | 26 | `batch2Get`、`batch2PostForm` |

这不是“测试专用 helper”问题：`InstallBatch3Media`、`InstallBatch7Lane9` 等是导出 API，`batch3ImageArtifactDir`、`batch3MediaDeps` 等是生产实现。

## 2. `image.go` / `batch3ImageArtifactDir` 具体问题

### 2.1 名字表达的是移植批次，不是职责

`image.go:1-4` 的注释说“Everything lives in batch3_*.go”，但实际文件是 `image.go`、`web_search.go`、`scrape*.go`；`batch3` 只是进度桶，不是领域。

`batch3ImageArtifactDir`（`image.go:564`）实际职责是“解析 image artifact 输出目录”，应叫 `imageArtifactDir` 或共享的 `ArtifactDir`。同类名字还有：

- `batch3MediaDeps` / `batch3MediaOption` / `withBatch3*`（image 与 web_search 共用，但“media”不是领域边界）；
- `batch3ImageProxyError`、`batch3ImageErrorDetail`、`batch3ImageExtension`、`batch3PostprocessImage`；
- `batch3LoadReference`、`batch3DownloadReference`、`batch3URLIsPublic`、`batch3IsPublicIP`。

### 2.2 artifact 解析与 scrape 分叉（真实语义差异）

| 行为 | Python image | Python scrape | Go image | Go scrape |
|---|---|---|---|---|
| `HIVE_STORAGE_PATH` | 不展开 `~` | 不展开 `~` | **展开 `~`** | 不展开 |
| `HIVE_HOME` | 展开 `~` | 展开 `~` | 展开 `~` | 不展开 |
| 读环境 | `os.environ` | `os.environ` | `Runtime.Getenv` | `os.Getenv` |
| 可测试注入 | 无（进程 env） | 无（进程 env） | `withBatch3Getenv` | 无 |

证据：

- `image.go:564-575`：`batch3ImageArtifactDir` 对 `HIVE_STORAGE_PATH` 调 `batch3ExpandHome`；
- `scrape.go:606-616`：`batch3ScrapeArtifactDir` 直接 `os.Getenv`，不展开；
- Python `image_gen_tool.py:85-97`、`web_scrape_tool.py:38-54`：两边都不展开 `HIVE_STORAGE_PATH`。

因此这是 **Go 内部 image vs scrape 不一致**，也是 **Go image vs Python image 的路径差异**。同一份“upstream resolution order”注释不能同时描述这三套行为。

### 2.3 SSRF 守卫重复

- image：`batch3URLIsPublic`（`image.go:664`）+ `batch3IsPublicIP`（`image.go:684`），通过 `net.DefaultResolver` 解析，检查所有地址；
- scrape：`batch3CheckURLTarget`（`scrape.go:329`）+ `batch3IsInternalIP`（`scrape.go:366`），通过可注入 `batch3Resolver` 解析；
- 两者都声称 mirror Python 的 `is_global` 检查，但一个是“public 正向判断”，一个是“internal 反向判断”，测试矩阵和 DNS 注入方式不同。任何一边修 SSRF 都会先漂移。

### 2.4 `image_generate` 缺少 inline preview（功能差异）

Python `image_gen_tool.py:410-428` 会把第一张图重新 base64 成 `ImageContent`，并返回 `TextContent + ImageContent`。Go `image.go:442-452` 只返回 summary：

```go
summary := map[string]any{
    "images": saved,
    ...
}
if len(saved) > 1 {
    summary["note"] = "Only the first image is previewed inline; ..."
}
return summary, nil
```

`internal/tools/registry.go:543-550` 已经支持把 `_images` 转成 `ToolResult.ImageContent`，但 image 工具没有返回 `_images`。所以：

- 文件确实保存了；
- 模型/用户拿不到 Python 路径上的第一张 inline preview；
- summary 的 `note` 是误导性的（说 previewed inline，但没有 preview block）；
- `image_test.go:131` 的测试名/注释引用 `test_generation_success_saves_and_previews`，当前测试只断言文件落盘和 summary，没有断言 `ImageContent`。

这是本次审计里最值得先修的行为问题之一，不只是命名。

### 2.5 同一个文件混合了过多职责

`image.go` 当前包含：常量、依赖注入、registry/installer、image schema、HTTP 请求、proxy 错误映射、base64 解码、PNG/JPEG 后处理、artifact 路径、home 展开、reference 下载、SSRF。建议至少拆成：

```text
image/
  catalog.go          # tool/action schema
  generate.go         # imageGenerate + proxy request
  postprocess.go      # PNG/JPEG re-encode
  artifacts.go        # imageArtifactDir + filename
  references.go       # load/download reference + limits
  ssrf.go             # public URL/IP guard
  register.go         # registry/install
  *_test.go
```

## 3. 根包的结构性问题

### 3.1 batch/lane 名字进入导出 API

`p3_installs.go` 的注释直接承认“historical InstallBatch*/newBatch*Registry names”：

- `InstallBatch5Lane3` / `newBatch5Lane3Registry`（gworkspace）
- `InstallBatch5Lane2` / `newBatch5Lane2Registry`（data）
- `InstallBatch6Lane4` / `newBatch6Lane4Registry`（data platform）
- `InstallBatch5Lane1` / `newBatch5Lane1Registry`（collab）
- `InstallBatch4` / `newBatch4Registry`（notion/linear）
- `InstallBatch6Lane1/2`、`InstallBatch5Lane4`、`InstallBatch6Lane3`
- 另有 `InstallBatch2`、`InstallBatch3Media`、`InstallBatch3Doc`、`InstallBatch3Excel`、`InstallBatch7Lane1/2/3/5/6/7/8/9`、`InstallBatch8Final`、`Batch7Lane5Install`。

这些名字把“第几批、第几 lane”泄漏到调用方，无法从名字判断发布的是哪个工具域；`Batch7Lane5Install` 还破坏了 `Install*` 前缀约定。

### 3.2 批次桶仍在根包

- `research_registry.go`：batch2，research/weather/market-data/network-scanning 混在一起；
- `image.go` / `web_search.go` / `scrape*.go`：batch3，media/web-scrape 混在一起；
- `marketing_productivity.go`：batch7 lane9，zoom/GA/GSC/cloudinary/Graph/email 共 45 actions；
- `extras_registry.go`：batch8 final，attach_file/subdomain/tech_stack 混在一起；
- `p3_installs.go`：p3 五族兼容 facade。

这使根包无法满足文档自己的目标“根包只保留 catalog_gen、装配和别名层”。

### 3.3 子包重复的 `kit.go` / `common.go` / `shared.go`

16 个子包都各自复制了 `asMap`、`asString`、`isTimeout`、`param`、`stringArg` 等薄转发。扫描结果：

- `asMap` 14 份、`asString` 14 份、`isTimeout` 14 份；
- `NewRegistry` 16 份（各子包都有一层）；
- `param` / `intArg` / `floatArg` / `boolArg` / `stringSliceArg` 各 13 份；
- 生产函数名共 2,509 个、唯一 1,975 个，约 **534 个重复名字**（多数是薄转发，不是重复算法，但维护面很大）。

这不是说所有 wrapper 都必须删除；问题是它们没有统一命名（`common.go` / `shared.go` / `kit.go` 三种），也没有生成或一致性检查，后续任何一个 helper 改动都可能出现 14 个副本不同步。

### 3.4 测试体量与 lane 命名

根包测试 **22,035 行**，大于生产 **17,466 行**；测试里还有 **5,514 次** lane 前缀：

- `ai_platform_test.go` 2,434 行；
- `scheduling_chat_test.go` 1,790 行；
- `enrichment_search_test.go` 1,775 行；
- `devops_hosting_test.go` 1,613 行；
- `infra_automation_test.go` 1,510 行；
- `cloudflare_test.go` 1,294 行。

这些测试通过 `batch4Execute`、`batch6Lane3WriteJSON`、`batch5Lane4Run` 等共享 helper 跨族复制；测试重构应与实现拆分同步，否则根包测试仍会保持 lane 命名。

### 3.5 文档/注释漂移

- `go_hive/docs/integrations-package-structure.md:253`：写“根包 99 文件 / 37,050 行”，实际 **107 / 39,501**。
- 同文件 `:199`：lane 预算写 222，门禁实测 222，这一项一致；但“phase 2 剩余 50+ 文件”的说法没有反映 16 个子包已完成。
- `doc.go:31-33`：仍把 excel 描述成唯一 pilot；实际已有 16 个领域子包。
- `image.go:1-4`：注释说代码在 `batch3_*.go`，实际不是。
- `image.go:450`：summary 声称 inline preview，实际没有 preview block。

## 4. 优先级与修复顺序

### P0：先修行为与安全边界

1. **image preview**：让 `imageGenerate` 返回 `_images`/`ImageContent`（或明确登记为 Go 工具面不支持 image block 的有意差异），并补真实断言；删除误导性 `note`，或让 note 与实际行为一致。
2. **统一 artifact resolver**：抽到 `integrationkit`（或 `integrations/artifactdir`），统一 `HIVE_STORAGE_PATH` / `HIVE_HOME` / `~` 展开和 `Runtime.Getenv` 注入；image 与 scrape 共用，补跨工具测试。
3. **统一 SSRF guard**：抽一个 `publicURL` 守卫，支持注入 resolver；image reference 与 scrape 共用；补 IPv4/IPv6、DNS 失败、redirect、loopback 的同一套测试。
4. **不要为了“一致”降级 Go 的路径/SSRF 加固**；如果与 Python 有差异，按项目规则登记为有意差异，并写测试固定行为。

### P1：行为不变的命名/拆包

5. **重命名 image 的 batch3 前缀**：`batch3ImageArtifactDir` → `imageArtifactDir`，`batch3MediaDeps` → `imageDeps` 或 `mediaDeps`，`batch3LoadReference` → `loadImageReference`；`web_search.go` 的 `batch3Search*` → `search*`。
6. **拆 `image.go`**：按 §2.5 拆成 `image/` 子包；registry/installer 留在根或 `image/register.go`，根只保留兼容入口。
7. **拆 `scrape.go` / `scrape_html.go`**：HTML tokenizer、SSRF、robots、artifact、extraction 分离；`scrape_browser.go` 独立 browser 生命周期。
8. **拆 `marketing_productivity.go`**：按 zoom / GA / GSC / cloudinary / Graph / email 拆到领域文件或子包；根只保留装配。
9. **把 batch 桶改为领域入口**：`InstallBatch3Media` → `InstallMedia`（根保留旧名薄转发），`InstallBatch7Lane9` → `InstallMarketingProductivity`，`InstallBatch2` → `InstallResearch`，`InstallBatch8Final` → `InstallExtras`；`Batch7Lane5Install` 先加 `InstallEnrichment` 再删旧名。
10. **`p3_installs.go` 改名**为 `domain_installs.go` 或按域拆分；注释里的历史名称只放 compatibility 文件。

### P2：去重与门禁

11. 子包 `kit.go` / `common.go` / `shared.go` 统一成一套薄别名；能用 `integrationkit.X` 的直接用，不能的集中到一个 `kit.go`；加一致性测试。
12. 测试 helper 抽到 `integrationkit/testkit` 或 `integrations/testkit`；把 `batch4Execute` / `batch6Lane3WriteJSON` 等换成领域名，测试文件同步拆分。
13. 每次改名/拆包同步下调 `lane_prefix_waiver.json` 的 limit（只减不增），并更新 `docs/integrations-package-structure.md` 的实际计数。
14. 给 `doc.go` 加“当前子包清单/入口清单”的生成或 `--check`，避免再次漂移。
15. 保留 catalog digest、`make refactor-freeze`、C8 工具面冻结、C12 模块清单；所有拆分先过这些门禁，不靠 full CI 首次发现问题。

## 5. 验收门槛

建议按 lane 拆分，不要一次性改 222 个名字：

- **Lane A（P0 行为）**：artifact resolver + SSRF 统一 + image preview；`go test ./internal/tools/integrations/...`、`go test ./internal/tools -run Image`、`make parity`、`make refactor-freeze`。
- **Lane B（image 命名/拆包）**：`batch3*Image*` 清零；`image.go` 拆到 ≤800 行；catalog digest 不变；`TestLanePrefixBudget` 下降。
- **Lane C（scrape/web_search）**：`batch3*` 清零；HTML/SSRF/artifact 独立；scrape 真实浏览器测试不回归。
- **Lane D（batch7Lane9）**：Graph/Cloudinary/Zoom/email 前缀清零；营销桶拆分；子包测试全绿。
- **Lane E（batch2/batch8/p3 + 测试）**：安装入口领域化；测试 helper 去重；文档计数同步。
- **最终**：生产代码 lane 前缀 **0**；根包生产文件 < 40（目标可再议）；全集成树 `go test ./internal/tools/integrations/...`、`make parity`、`make refactor-freeze`、C8/C12/C6、full `make ci` 全绿。

## 6. 本次实测

```text
CGO_ENABLED=0 go test ./internal/tools/integrations/... -count=1
  -> 16/16 包 ok（根包 2.496s）

CGO_ENABLED=0 go test ./internal/quality -run \
  'TestFileSizeBudget|TestFuncSizeBudget|TestLanePrefixBudget' -count=1
  -> PASS；lane 前缀 222（上限 222）；文件/函数规模 PASS
```

当前工作树另有一个 `internal/colony/runtime.go` 的 Stop 竞态修复（1499 行，质量门禁 PASS），不属于 integrations 审计范围，提交时单独说明。
