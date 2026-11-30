# integrations 包结构与迁移计划

本文件是 `internal/tools/integrations` 的结构契约：目录职责、依赖规则、
领域 → 文件 → 工具名归属表、迁移状态与第二阶段计划。`doc.go` 是简版；
两者与代码一起评审。

基线：`main` 98120156（178 个 .go / 99,198 行 / 12 条 size waiver 全冻结）。
P3 收口后（含 deadcode/staticcheck/gosec 收尾，代码 HEAD fd0eb56ef）实测：**根包 97 个 .go /
26,087 行（65 生产 + 32 测试）；19 个包（根 + 18 个领域子包）；全子树 391 个 .go /
109,978 行**；P3 目标（根 <100 文件 / <40k 行）已达成。结构搬运的行为与工具目录
（name / description / schema）逐字节不变，由 catalog digest 测试锁定：

- 根包 core digest：`0b3e3852dca6eb9544887810b4992e2798d15598c2d7b84552ab5d686423c1dc`
- excel 子包 digest：`ed2bd007fac1995f837a7e11a4d1224315755ea79e3c40c6f1a9f7aa98aa6ff9`
- search 子包 digest：531 bytes / `00493540eb20fa49f3b878d111b0800f60146088fee0716f3b47a33a988f6fa5`

安装面实测：26 个 installer 入口共发布 **112 个互不重名的工具**
（102 个 catalog 定义 + 10 个 spreadsheet 别名；`New()` 的 core 面为 10 tools / 165 actions）。

## 目录结构

```
internal/tools/
├── integrationkit/          # 共享内核（只依赖 stdlib + internal/tools）
│   ├── runtime.go           # Runtime / ActionFunc / ModuleConfig / Option
│   ├── registry.go          # Registry / NewRegistry / AddTool|AddSpecs|AddImpl / Execute / Install
│   ├── catalog.go           # Tool / Action / RestSpec / Pagination / WithDefaults / Guard
│   ├── schema.go            # StringArg / IntArg / FloatArg / BoolArg / StringSliceArg
│   ├── params.go            # Param / ParamDefault / ParamItems / ParamEnumDefault / MapArg
│   ├── httpx.go             # GetBytes/GetJSON/PostForm / Errorf / HTML 清理 / Number / Round
│   ├── files.go             # MapRows / FileExists / FileSize / HasSuffixFold
│   ├── paths.go             # ResolveSafePath / DefaultRoots
│   └── oauth.go             # OAuth2 refresh
└── integrations/            # 装配根 + 领域实现
    ├── catalog_gen.go       # 生成文件（gen_catalog.py；DO NOT EDIT）
    ├── integration.go       # New() 装配
    ├── kit_aliases.go       # 历史名→kit 的类型别名与薄转发
    ├── doc.go               # 包结构说明
    ├── <domain>.go          # 既有领域实现（第二阶段继续下沉）
    ├── excel/               # ✅ 试点领域子包
    │   ├── doc.go / kit.go / register.go
    │   ├── catalog.go / actions.go
    │   ├── xlsx_package.go / xlsx_styles.go / xlsx_sheet.go / xlsx_write.go
    │   └── excel_test.go / digest_test.go
    ├── image/               # ✅ 图像生成领域子包（w210/integrations-image）
    │   ├── doc.go / kit.go / catalog.go / deps.go / register.go
    │   ├── generate.go / postprocess.go / artifacts.go / references.go / ssrf.go
    │   └── image_test.go / digest_test.go
    ├── search/              # ✅ web-search 领域子包（lane/integrations-p3-close）
    │   ├── doc.go / kit.go / deps.go / register.go / catalog.go
    │   ├── web_search.go
    │   └── web_search_test.go / digest_test.go
    ├── devops/              # ✅ DevOps/hosting 领域子包（int-p2-devops）
    │   ├── doc.go / kit.go / register.go / common.go
    │   ├── gitlab.go / s3.go / vercel.go / dockerhub.go
    │   └── digest_test.go
    ├── social/              # ✅ 社交媒体领域子包（int-p2-social）
    │   ├── doc.go / kit.go / register.go / common.go
    │   ├── youtube.go / reddit.go / twitter.go / twilio.go / pushover.go
    │   └── social_media_test.go / digest_test.go
    ├── enrichment/          # ✅ Enrichment/search 领域子包（int-p2-enrichment）
    │   ├── doc.go / kit.go / register.go / common.go
    │   ├── apify.go / apollo.go / lusha.go / serpapi.go / exa.go
    │   └── digest_test.go
    └── schedchat/           # ✅ 调度/聊天领域子包（int-p2-schedchat）
        ├── doc.go / kit.go / register.go / common.go
        ├── brevo.go / calcom.go / calendly.go / discord.go / mattermost.go
        └── digest_test.go
    └── infra/               # ✅ 基础设施自动化领域子包（int-p2-infra）
        ├── doc.go / kit.go / register.go / common.go
        ├── terraform.go / pagerduty.go / prometheus.go / kafka.go / n8n.go / tines.go
        └── digest_test.go
    └── webintel/               # ✅ Web-intelligence 领域子包（int-p2-webintel）
        ├── doc.go / kit.go / register.go / common.go
        ├── similarweb.go / news.go / google_maps.go
        └── web_intelligence_test.go / digest_test.go
    ├── gworkspace/             # ✅ Google Workspace 领域子包（int-split-p3）
    │   ├── doc.go / kit.go / common.go / shared.go / register 内建
    │   ├── google_workspace*.go / calendar.go / gmail.go / google_docs.go / google_sheets.go
    │   └── *_test.go / testkit_test.go / digest_test.go
    ├── data/                   # ✅ 数据库/数据平台领域子包（int-split-p3）
    │   ├── doc.go / kit.go / common.go / shared.go / register.go
    │   ├── databases.go / postgres.go / pgwire*.go / redis.go / mongodb.go / supabase.go
    │   ├── data_platform.go / snowflake.go / bigquery.go / databricks.go / redshift.go
    │   ├── azure_sql.go / powerbi.go / sap.go
    │   └── *_test.go / testkit_test.go / digest_test.go
    ├── collab/                 # ✅ 协作/知识库领域子包（int-split-p3）
    │   ├── doc.go / kit.go / common.go / shared.go / register.go
    │   ├── atlassian_asana.go / jira.go / confluence.go / asana.go
    │   ├── notion*.go / linear*.go
    │   └── *_test.go / digest_test.go
    ├── crm/                    # ✅ CRM/客户支持领域子包（int-split-p3）
    │   ├── doc.go / kit.go / common.go / shared.go / register.go
    │   ├── crm_common.go / salesforce.go / pipedrive.go / zoho_crm.go / attio.go
    │   ├── support_ats.go / intercom.go / zendesk.go / freshdesk*.go / greenhouse.go
    │   ├── hubspot_obsidian.go / hubspot.go / obsidian.go
    │   └── *_test.go / digest_test.go
    └── commerce/               # ✅ 电商/财务领域子包（int-split-p3）
        ├── doc.go / kit.go / common.go / shared.go
        ├── finance_commerce.go / shopify.go / quickbooks.go / plaid.go / razorpay.go
        └── *_test.go / digest_test.go
    └── scrape/                 # ✅ web-scrape 领域子包（w213/integrations-scrape）
        ├── doc.go / kit.go / deps.go / register.go
        ├── catalog.go / scrape.go / html.go / browser.go / shared.go
        └── *_test.go / digest_test.go
```

## 依赖规则

1. 领域子包的生产代码只 import `internal/tools/integrationkit`（+ stdlib）。禁止 import
   `integrations` 根包或 `internal/tools`——否则子包无法独立测试，且根→子包→根成环；
   测试文件可以 import `internal/tools`，用于对共享注册表做断言。
2. 根包负责装配：`New()` 构造 kernel registry，`InstallBatch*` 入口把子包/领域实现
   注册进 `tools.ToolRegistry`。历史入口名保持不变，CLI（`internal/cli`）不需要改。
3. 新增领域优先建成子包；根包只保留 catalog 生成物、装配代码与薄别名层。
4. 领域实现全部下沉后，根包只保留 catalog 生成物、装配入口、跨族 helper 与别名层；
   当前已无 `batch*`/`lane*` 生产文件名，剩余根级领域文件（research 族、
   marketing/productivity 族、browser 定义层、local/composite）留待 P4。

## 内核下沉清单（第一阶段）

| 能力 | integrationkit | 根包兼容层 |
| --- | --- | --- |
| 注册表 / 分发 | `Registry`、`NewRegistry`、`AddTool`、`AddSpecs`、`AddImpl`、`Execute`、`Install` | `type Registry = integrationkit.Registry`；`NewRegistry` 薄转发 |
| 参数读取 | `StringArg` / `IntArg` / `FloatArg` / `BoolArg` / `StringSliceArg` / `MapArg` | `stringArg` 等薄转发（kit_aliases.go） |
| JSON schema | `Param` / `ParamDefault` / `ParamItems` / `ParamEnumDefault` / `ParamArrayOfObjects` | `param` 等薄转发（kit_aliases.go） |
| HTTP / 错误映射 | `GetBytes(WithHeaders)` / `GetJSON(Object)` / `PostForm` / `Errorf` / `Snippet` / `DecodeJSONObject` | `batch2Get*` 等薄转发（http_fetch.go） |
| 文件 helper | `MapRows` / `FileExists` / `FileSize` / `HasSuffixFold` / `DefaultRoots` | `mapRows` 等薄转发（csv_file.go） |
| HTML 清理 | `StripHTMLTags` / `UnescapeHTML` / `CleanHTMLText` / `EntityPattern` | `stripHTMLTags` 等薄转发 |
| 错误常量 | `ErrUnknownTool` / `ErrUnknownAction` | `var ErrUnknownTool = integrationkit.ErrUnknownTool` |

## 归属表（领域 → 文件 → 工具名）

`catalog_gen.go` 为生成文件，其余为手写文件；领域实现已全部下沉到子包，根级剩余
领域文件见文末 P4 清单。工具名来自源码里的 Tool 定义；安装入口另见各 `Install*` 函数。

| 文件 | 工具名 |
| --- | --- |
| `ai/（子包）` | `huggingface`, `langfuse`, `pinecone`, `vision`, `wandb` |
| `catalog_gen.go（生成）` | `airtable`, `csv`, `get_account_info`, `get_current_time`, `github`, `risk_score`, `slack`, `stripe`, `telegram`, `trello` |
| `cloudflare/（子包）` | `cloudflare` |
| `cloudinary.go` | `cloudinary` |
| `collab/（子包）` | `asana`, `confluence`, `jira`, `linear`, `notion` |
| `commerce/（子包）` | `plaid`, `quickbooks`, `razorpay`, `shopify` |
| `crm/（子包）` | `attio`, `freshdesk`, `greenhouse`, `hubspot`, `intercom`, `obsidian`, `pipedrive`, `salesforce`, `zendesk`, `zoho_crm` |
| `data/（子包）` | `azure_sql`, `bigquery`, `databricks`, `mongodb`, `postgres`, `powerbi`, `redis`, `redshift`, `sap`, `snowflake`, `supabase` |
| `devops/（子包）` | `aws_s3`, `docker_hub`, `gitlab`, `vercel` |
| `email.go` | `email`, `gmail_reply_email`, `send_email` |
| `enrichment/（子包）` | `apify`, `apollo`, `exa_search`, `lusha`, `serpapi` |
| `excel/（子包）` | `excel` |
| `extras_registry.go` | `attach_file`, `subdomain_enumerate`, `tech_stack_detect` |
| `google_analytics.go` | `google_analytics`, `google_search_console` |
| `gworkspace/（子包）` | `calendar`, `gmail`, `google_docs`, `google_sheets` |
| `image/（子包）` | `image_generate` |
| `infra/（子包）` | `kafka`, `n8n`, `pagerduty`, `prometheus`, `terraform`, `tines` |
| `local_composite.go` | `catalog_gen.go` 中 csv/github/slack/stripe/airtable/telegram/trello 的本地与组合实现（不新增工具名） |
| `marketing_productivity.go` | 该族注册表：`cloudinary`, `email`, `google_analytics`, `google_search_console`, `microsoft_graph`, `zoom` 的模块配置与共享 helper |
| `microsoft_graph.go` | `microsoft_graph` |
| `research_registry.go` | `arxiv`, `dns_security_scan`, `download_paper`, `duckduckgo`, `duckduckgo_images`, `duckduckgo_news`, `duckduckgo_search`, `http_headers_scan`, `openmeteo`, `port_scan`, `search_papers`, `search_wikipedia`, `ssl_tls_scan`, `weather_get_current`, `weather_get_forecast`, `yahoo_finance`, `yahoo_finance_financials`, `yahoo_finance_history`, `yahoo_finance_info`, `yahoo_finance_quote`, `yahoo_finance_search`, `youtube_get_transcript`, `youtube_list_transcripts`, `youtube_transcript` |
| `schedchat/（子包）` | `brevo`, `calcom`, `calendly`, `discord`, `mattermost` |
| `scrape/（子包）` | `web_scrape` |
| `search/（子包）` | `web_search` |
| `social/（子包）` | `pushover`, `reddit`, `twilio`, `twitter`, `youtube` |
| `webintel/（子包）` | `google_maps`, `news`, `similarweb` |
| `zoom.go` | `zoom` |

说明：

- `browser_tools.go` 从 golden `browser_tool_defs.json` 发布 22 个 `browser_*` 定义，
  `browser_setup.go` 发布 `browser_setup`；它们走 lazy 层，不是 `New()` 的 core 面。
- `spreadsheet_aliases.go` 不定义新工具：运行时把 csv/excel 的 10 个 action 发布成
  上游 per-tool 名字（csv_read… / excel_read…）；`similarweb_aliases.go` 同理发布
  `similarweb_*` 别名。
- `shapes_*.go` / `specs_*.go` / `response_shapes.go` 提供声明式 specs 与响应整形，
  工具名仍由 `catalog_gen.go` 定义。

## 迁移状态

| 领域 | 状态 | 备注 |
| --- | --- | --- |
| excel | ✅ 已迁入 `excel/`（本分支） | 6 actions；catalog digest 与迁移前一致；文件 ≤800 行 |
| image | ✅ 已迁入 `image/`（w210/integrations-image） | 1 tool / 1 action；`{names, actions, entries}` digest 与迁移前逐字节一致（sha 04c8c45d…，640 bytes）；文件 ≤800 行；根包 `media_install.go` 薄入口，`newMediaRegistry` 继续同时装配 image 与 web_search；测试随实现迁入子包 |
| search | ✅ 已迁入 `search/`（lane/integrations-p3-close） | 1 tool / 1 action；`{names, actions, entries}` digest 与迁移前逐字节一致（sha 00493540…，531 bytes）；文件 ≤800 行；根包 `media_install.go` 薄入口，`search.Register` 与 `image.Register` 组合进同一 Runtime；测试随实现迁入子包 |
| gworkspace | ✅ 已迁入 `gworkspace/`（int-split-p3） | 4 tools / 39 actions；`{names, actions, entries}` digest 与迁移前逐字节一致（sha 5bb8117a…）；根包 `p3_installs.go` 薄入口 |
| data | ✅ 已迁入 `data/`（int-split-p3） | 11 tools / 65 actions；三个 lane digest 与迁移前逐字节一致（bcb63e53… / 6814f1fc… / 4a890430…）；根包 `p3_installs.go` 薄入口 |
| collab | ✅ 已迁入 `collab/`（int-split-p3） | 5 tools / 60 actions；三个 lane digest 与迁移前逐字节一致（e2334c4d… / 38f807aa… / 74f76688…）；根包 `p3_installs.go` 薄入口 |
| crm | ✅ 已迁入 `crm/`（int-split-p3） | 10 tools / 109 actions；四个 lane digest 与迁移前逐字节一致（9e97e7ae… / 8d90a93d… / 64a178d0… / fff012ee…）；根包 `p3_installs.go` 薄入口 |
| commerce | ✅ 已迁入 `commerce/`（int-split-p3） | 4 tools / 29 actions；`{names, actions, entries}` digest 与迁移前逐字节一致（sha f448b5a7…）；根包 `p3_installs.go` 薄入口 |
| cloudflare | ✅ 已迁入 `cloudflare/`（int-p2-cloudflare） | 1 tool / 54 actions；`{names, actions, entries}` digest 与迁移前逐字节一致（c7d8d14c…）；文件 ≤800 行；根包 `cloudflare_install.go` 薄入口；测试随实现迁入子包 |
| devops | ✅ 已迁入 `devops/`（int-p2-devops） | 4 tools / 31 actions；catalog digest 与迁移前逐字节一致；文件 ≤800 行；根包 `devops_install.go` 薄入口 |
| social | ✅ 已迁入 `social/`（int-p2-social） | 5 tools / 36 actions；`{names, actions, entries}` digest 与迁移前逐字节一致；文件 ≤800 行；根包 `social_install.go` 薄入口；测试随实现迁入子包 |
| ai | ✅ 已迁入 `ai/`（int-p2-ai） | 5 tools / 39 actions；catalog digest 与迁移前逐字节一致（sha 9d261735…）；文件 ≤800 行；根包 `ai_install.go` 薄入口 |
| enrichment | ✅ 已迁入 `enrichment/`（int-p2-enrichment） | 5 tools / 36 actions；catalog digest 与迁移前逐字节一致；文件 ≤800 行；根包 `enrichment_install.go` 薄入口 |
| infra | ✅ 已迁入 `infra/`（int-p2-infra） | 6 tools / 32 actions；`{names, actions, entries}` digest 与迁移前逐字节一致（sha aae7d29d…）；文件 ≤800 行；根包 `infra_install.go` 薄入口 |
| webintel | ✅ 已迁入 `webintel/`（int-p2-webintel） | 3 tools / 42 actions；`{names, actions, entries}` digest 与迁移前逐字节一致（sha 59b37c4c…）；文件 ≤800 行；根包 `webintel_install.go` 薄入口；测试随实现迁入子包 |
| schedchat | ✅ 已迁入 `schedchat/`（int-p2-schedchat） | 5 tools / 40 actions；`{names, actions, entries}` digest 与迁移前逐字节一致（sha b4f85f8c…）；文件 ≤800 行；根包 `schedchat_install.go` 薄入口 |
| scrape | ✅ 已迁入 `scrape/`（w213/integrations-scrape） | 1 tool / 1 action；`{names, actions, entries}` digest 与迁移前逐字节一致（sha 8d80e3b1…，1936 bytes）；文件 ≤800 行；根包 `pdf_install.go` 薄入口，`newBatch3Registry` 继续同时装配 pdf_read 与 web_scrape；测试随实现迁入子包 |
| 根级剩余领域（P4） | ⏳ 未迁 | research 族（arxiv/dns/duckduckgo/http_headers/openmeteo/port/tls/wikipedia/yahoo/youtube）、marketing/productivity 族（email/GA/GSC/cloudinary/microsoft_graph/zoom）、browser 定义层、local/composite、extras 与别名层；根包 65 个生产文件（含 `catalog_gen.go` 与 12 个 `*_install.go` 装配入口） |
| integrationkit | ✅ 内核已就位 | 新增 registry/params/httpx/files；行为零变化 |

## 门禁与验证

| 门禁 | 位置 | 当前基线 |
| --- | --- | --- |
| lane 前缀预算 | `internal/quality/lane_prefix_test.go` + `lane_prefix_waiver.json` | 1908（brief 标称）→ 1906（冻结实测）→ 1902（excel 迁出后）→ 1818（devops 迁出后）→ 1357→1265（helpers+ai/social）→ 1172（三 lane）→ 1089→1014（infra/cloudflare）→ 957（webintel）→ **876**（八领域全部迁出后实测）→ 867（pdf 迁出）→ **222**（P3 五族迁出后，limit 222）→ **139**（P3 收口 lane：web_search 迁出 + 六个根测试迁入子包后实测）；只减不增，limit 已下调至 139 |
| 行为冻结 | `make refactor-freeze`（compare wave15-base） | 契约文件 sha256 不变；不进 ci，重构 lane 必跑 |
| 证据审计锚点 | `go_hive/scripts/check_integrations_evidence.py`（qc C9） | `integrations-evidence-audit.json` 的 GA/GSC/GW/freshdesk 四处 auth 证据逐条校验：file 存在、line 在范围内、行内含预期 token（`googleJWT` / `GOOGLE_SEARCH_CONSOLE_TOKEN` / `Bearer` / `basicAuth`）；JSON 证据串必须与锚点登记表一致，拆分/改名再漂移即 FAIL；P2 拆包后已刷新（GA 96→94、72→70；GSC 623→127；GW 192→223；freshdesk 285 复核不变） |

本地验证：
```
cd go_hive/go-hive
CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go build ./...
CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go test -count=1 ./internal/tools/... ./internal/quality
uv run python ../scripts/check_integrations_evidence.py   # 证据锚点（--fix 只提示候选行）
make refactor-freeze
make cross && make arch-check
```

注意：`make test` 已改为带 `-count=1`（禁止缓存 PASS 顶替真实运行）。2026-11-21 的
全量实测露出 `internal/playbook` 的既有挂起（Python bridge，5 分钟超时 panic）——该问题
归 `playbook-bridge-hang` lane，与本次结构重构无关（`playbook`/`colony` 不 import
integrations 任何包）；`internal/colony` 的 playbook 迁移用例单跑 0.08s PASS，满载时
受挂起拖累偶发。其余全部门禁（fmt/vet/cross/parity/parity-targets/wiring/compat/arch）
在本地全绿。

## 第二阶段计划（已完成，留档）

1. 八个 P2 领域文件全部迁入领域子包：devops_hosting（devops/）、ai_platform（ai/）、
   social_media（social/）、enrichment_search（enrichment/）、cloudflare（cloudflare/）、
   infra_automation（infra/）、web_intelligence（webintel/）、scheduling_chat（schedchat/）；
   pdf/excel/scrape 也已各自迁入 `pdf/`、`excel/`、`scrape/`；每个子包只依赖
   integrationkit（测试文件按既有约定可 import `internal/tools`）。
2. lane 前缀 helper 已批量改语义名并收敛到 kit；每迁一个领域即下调 limit。
3. `integrationSizeWaivers` 已清空，子包文件全部 ≤800 行；`catalog_gen.go` 的生成物
   waiver 保持不变。
4. 根包当前只剩 `catalog_gen.go`、装配入口、跨族 helper 与别名层；剩余领域见 P4。
5. `gen_catalog.py` 产物路径保持不变（生成物仍在根包）。
6. 每阶段都跑 `make refactor-freeze` + catalog digest；行为面零变化是硬前提。


## 第三阶段（P3）：五族拆出（本分支 `int-split-p3`）

基线 `00d51e22`。目标：按集成族再拆 3–5 个子包，把根包压到 **<100 文件 / <40k 行**，
行为零变化（工具定义/描述/schema/输出不动）。

### 族清单（实测）

| 子包 | 迁出 lane | 文件（prod+test） | 迁出行数 | 工具 / action | 旧构造器 → 新入口 |
| --- | --- | --- | --- | --- | --- |
| `gworkspace/` | batch-5 lane-3 | 9 + 5 = 14 | 4,286 | 4 / 39 | `newBatch5Lane3Registry` → `NewRegistry` |
| `data/` | batch-5 lane-2 + batch-6 lane-4 | 16 + 13 = 29 | 10,004 | 11 / 65 | `newBatch5Lane2Registry` → `NewDatabasesRegistry`；`newBatch6Lane4Registry` → `NewPlatformRegistry` |
| `collab/` | batch-5 lane-1 + batch-4 | 14 + 6 = 20 | 6,772 | 5 / 60 | `newBatch5Lane1Registry` → `NewAtlassianRegistry`；`newBatch4Registry` → `NewNotionRegistry` |
| `crm/` | batch-6 lane-1 + lane-2 + batch-5 lane-4 | 16 + 12 = 28 | 11,327 | 10 / 109 | `newBatch6Lane1Registry` → `NewCRMRegistry`；`newBatch6Lane2Registry` → `NewSupportRegistry`；`newBatch5Lane4Registry` → `NewHubSpotObsidianRegistry` |
| `commerce/` | batch-6 lane-3 | 5 + 5 = 10 | 3,774 | 4 / 29 | `newBatch6Lane3Registry` → `NewRegistry` |
| 合计 | 9 lane | **101** | **36,163** | 34 / 302 | 9 个构造器 |

根包：**199 文件 / 72,652 行 → 97 文件 / 26,087 行**（P3 五族落地时为 99 文件 /
37,050 行；P3 收口 lane 又迁出 web_search 与六个根测试，见下节。实测
`ls *.go | wc -l`、`cat *.go | wc -l`，两处均满足 <100 / <40k）。根包新增的装配/兼容面：
`p3_installs.go`（五族安装 facade 合一，18 个函数）、`test_helpers_test.go`
（跨族测试共用的 batch4*/batch5Lane4*/batch6* recorder 与 JSON helper、`notionVersion`、
`batch5Lane3TestRegistry`）；`account_routing.go` 并入 `oauth.go`，`gmail_shared.go`
（`gmailAuthError`）并入 `email.go`，用于压文件数。

### 导出面处理

1. **每 lane 一个构造器**：子包导出 `New<Lane>Registry(opts ...Option) *Registry`，
   以原构造器逐字节搬迁（tool 顺序、modules 映射、Option 语义不变）；多 lane 子包另导
   `NewRegistry` = 各 lane 并集（仅测试/诊断用）。
2. **根包保留历史名字**：`InstallBatch*` 与 `newBatch*Registry` 在 `p3_installs.go`
   继续存在并转发到子包，CLI（`internal/cli/session_tools.go`）与跨族测试无需改动。
3. **标识符改名**：五个子包内 `batch5Lane3*`/`batch5Lane2*`/`batch6Lane4*`/`batch5Lane1*`/
   `batch4*`/`batch6Lane1*`/`batch6Lane2*`/`batch5Lane4*`/`batch6Lane3*` 共 655 个
   prod 标识符改为领域名（如 `batch6Lane4SAPImpls` → `sapImpls`）；lane 前缀预算
   **867 → 222**（逐族实测 758/538/478/299/222，`lane_prefix_waiver.json` limit=222）。
4. **共享 helper 本地化**：`moduleToken`/`resolveAccountToken`/OAuth2 刷新声明/`notionOptional*`
   等跨族 helper 按需复制进各子包 `common.go`（只 import integrationkit；子包不 import
   根包/`internal/tools`，测试文件按既有约定可 import `internal/tools` 做注册表断言）。
5. **测试随实现迁出**：41 个 `*_test.go` 随族迁入；跨族的 account-alias / OAuth-refresh
   测试留在根包，其依赖的 recorder/JSON helper 在根包 `test_helpers_test.go` 等价保留。

### 回归证据

- **工具面 digest 逐字节不变**：迁移前在根包旧构造器上实测基线，迁移后由各子包
  `digest_test.go` 锁定（11 条 lane digest + 5 条族并集 digest）：
  gworkspace `5bb8117a…`；data `bcb63e53…`/`6814f1fc…`/`4a890430…`；
  collab `e2334c4d…`/`38f807aa…`/`74f76688…`；
  crm `9e97e7ae…`/`8d90a93d…`/`64a178d0…`/`fff012ee…`；commerce `f448b5a7…`。
- **门禁**：`gofmt` clean；`go vet ./...` clean；`go test -count=1 ./...`（见 lane 报告）；
  `merge_postcheck.sh` 四关 PASS（gofmt / wiring 21 文件 68 项 / C12 / arch）；
  `make parity` 5821/5821 注解；`make parity-targets` 6391 refs 0 missing；
  `make compat-check` 12 pass / 0 fail（含 C8 工具定义冻结、C11 CLI 外观 0 漂移、C12 273/273）；
  `tool-surface-check` 与 `tool-output-check` OK；`make refactor-freeze` OK（10 契约 sha 不变）；
  证据审计 `check_integrations_evidence.py` 8/8 anchors PASS（gws/freshdesk 锚点已刷新为
  `gworkspace/google_workspace.go:215`、`crm/freshdesk.go:285`）。
- **架构产物**：`architecture/model.yaml` 登记 5 包，`gen_arch.py` 重生成后 87 包 / 233 边，
  `arch-check` 一致。
- **规模门禁**：integrations 子树文件 ≤800 行、函数 ≤200 行全过（无需新增 waiver；
  `integrationSizeWaivers` 仍为空，`catalog_gen.go` 的生成物 waiver 不动）。

### 编译耗时（参考）

方法：`CGO_ENABLED=0 go build -a ./internal/tools/integrations/...`（强制重建含 stdlib），
3 次取中位；另测 `go test -c -o /dev/null ./internal/tools/integrations/`。前后同机同热缓存。
实测（3 次中位，同机、热缓存、`-a` 强制重建）：拆前 6.22s → 拆后 **5.88s**（−0.34s，−5.5%）；
`go test -c -o /dev/null ./internal/tools/integrations/`（根包测试编译）：拆前 0.50s → 拆后 **0.48s**。
单包构建收益有限是因为 `-a ./internal/tools/integrations/...` 仍编译全部 integrations
相关子包（当前 19 个）；拆分的收益主要是**根包单包重建/测试编译面**（66 prod + 39 test →
60 prod + 39 test，且体量从 72,652 行降到 37,050 行）与并行/审阅边界，而不是全树冷构建。

## 第四阶段收口（P3 close，`lane/integrations-p3-close`）

基线 `38d6e791a`（docs-only slot 14；代码全 CI wave-110 @15a97f68e）。本 lane 只做
结构收尾，工具 name/description/schema、action 顺序与安装入口签名不变。

### 本轮改动（两批提交）

1. **web-search 族下沉 `search/`**：`web_search.go`（catalog + Brave/Google CSE 双
   provider + 429 重试）与 `web_search_test.go` 迁入
   `internal/tools/integrations/search/`（`doc.go` / `kit.go` / `deps.go` / `register.go` /
   `catalog.go` / `web_search.go` / `web_search_test.go` / `digest_test.go`）。根包
   `image_install.go` 改名并重写为 `media_install.go`：保留历史 `InstallBatch3Media`，
   `newMediaRegistry` 用一个 Runtime（`image_gen_tool` / `brave_search` / `google_cse`）
   组合 `image.Register` + `search.Register`；`batch3_media.go` 的共享 deps/option
   并入该文件（`mediaDeps` / `withMedia*`）。`batch3_media_test.go` 收敛为根
   `media_install_test.go`（安装面 + image preview wiring）；跨工具 artifact 目录测试
   迁入 `scrape/shared_artifacts_test.go`，image 为此新增 `WithUserHomeDir` 注入点。
2. **六个根域测试随实现迁入子包**：ai_platform_test → `ai/`、scheduling_chat_test →
   `schedchat/`、enrichment_search_test → `enrichment/`、devops_hosting_test → `devops/`、
   infra_automation_test → `infra/`、cloudflare_test → `cloudflare/`。断言不变，仅改
   package 子句、自引用 import、构造器（`newBatch*Registry`/`InstallBatch*` →
   `NewRegistry`/`NewRegistry().Install`）与 option 前缀。五个子包补齐 `With*` option
   转发；schedchat/infra 增加 `testkit_test.go`（batch4* recorder/JSON helper）；
   跨族 account-alias 套件留在根包，并在 `test_helpers_test.go` 保留
   `batch7Lane8TestRegistry`。

### 收口实测

| 指标 | 起点 38d6e791a | P3 close 后 |
| --- | --- | --- |
| 根包 .go（all） | 107 | **97**（65 prod + 32 test） |
| 根包行数 | 37,407 | **26,087**（15,134 prod + 10,953 test） |
| 整子树 .go / 行数 | 384 / 109,456 | **391 / 109,978** |
| 包数 | 18 | **19**（根 + 18 领域子包） |
| lane 前缀标识符 | 207 | **139** |
| search digest | — | 531 bytes / `00493540…` |

### 剩余 P4 / 可选项

- 根级 research 族：`research_registry.go` + arxiv/dns/dns_wire/duckduckgo/http_headers/
  openmeteo/port/tls/wikipedia/yahoo/youtube（24 tools）。
- 根级 marketing/productivity 族：`marketing_productivity.go` + zoom/GA(2)/cloudinary/
  microsoft_graph/email（45 actions）。
- browser 定义层：`browser_tools.go`（22 个 `browser_*`，golden JSON 驱动）与
  `browser_setup.go`。
- local/composite：`local_composite.go` / `local_stripe.go` / `local_account.go` /
  `local_risk.go` / `local_time_csv.go` / `csv_file.go`（catalog_gen 工具的本地实现）。
- extras 与别名层：`extras_registry.go`、`attach_file.go`、`subdomain.go`、`tech_stack.go`、
  `tool_aliases.go`、`spreadsheet_aliases.go`、`similarweb_aliases.go`、shapes/specs。
- 根包 32 个 `*_test.go` 可继续随领域下沉（`pdf_test.go` 仍覆盖 pdf_install 的
  pdf+scrape 组合面），以及 `internal/quality/lane_prefix_waiver.json` 的 limit 已从
  207 下调到 139。

### 验证（本 lane 实跑）

```
CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go test ./internal/tools/integrations/... -count=1
  -> 19/19 ok
make parity            -> OK, 7047/7047 tests annotated
make parity-targets    -> OK, 7979 refs, 0 missing
make wiring-check      -> OK, 23 files / 66 items
make refactor-freeze   -> OK, frozen surface unchanged (allowlisted)
make arch-check        -> OK, 107 packages / 316 edges
make module-inventory-check -> PASS, 273/273 registered
make consistency-matrix-check -> OK, C12 273 (ported 242 / partial 21 / out_of_scope 10)
```
