# go-hive — 离线、无 cgo 的构建与质量门禁
#
# 所有目标默认在离线、CGO_ENABLED=0 的环境下运行：
#   CGO_ENABLED=0  纯 Go（modernc.org/sqlite），不链接 C 运行时
#   GOPROXY=off    不访问网络
#   GOSUMDB=off    不校验 sumdb（依赖已在本地 module cache）
#   GOFLAGS=-mod=mod
#
# 目标：
#   make test       运行全部测试
#   make test-v     详细输出
#   make vet        go vet
#   make fmt-check  gofmt 检查（不修改文件）
#   make staticcheck-check  staticcheck 基线门禁（只拒绝新增问题）
#   make lint       fmt-check + gofumpt-check + vet + staticcheck-check
#                   + deadcode-check + gosec-check + deps-check
#   make build      编译全部包；若 cmd/ 下存在 main 包则产出二进制
#   make embed-ui   构建前端并把 dist 嵌入单二进制（-tags embed_ui）
#   make cross      CGO_ENABLED=0 交叉编译 6 个平台到 dist/
#   make parity          每个 Test 必须带 // Parity: 或 // Parity-exempt:
#   make parity-targets  // Parity: 引用的 Python 测试必须真实存在
#   make ci              完整 monorepo 门禁（需要同级 Python 参考树 core/ 与
#                        ../scripts/ 的 compat/consistency 脚本）：
#                        fmt-check gofumpt-check vet staticcheck-check deadcode-check
#                        gosec-check deps-check test cross parity parity-targets
#                        wiring-check compat-check consistency-matrix-check
#                        coverage-registry-check consistency-evidence-test arch-check
#   make ci-mirror       纯 Go mirror 门禁（本仓库不含 Python 参考树时的 CI 入口）：
#                        ci 去掉 compat-check / consistency-* / coverage-registry-check
#
# 入口约定：./cmd/{hive,hive-cred,hive-browser,hive-longmemeval} 是四个 CLI 入口；
# build 产出 dist/hive，cross 产出六平台归档 dist/hive-<os>-<arch>[.exe]。
# 没有 cmd 源码的裁剪副本仍可只用 build/cross 做编译验证。

GO        ?= go
GOFMT     ?= gofmt
GOFUMPT   ?= gofumpt
STATICCHECK ?= staticcheck
STATICCHECK_GATE ?= ../scripts/staticcheck_gate.py
DEADCODE  ?= $(abspath $(DIST))/tools/deadcode
DEADCODE_GATE ?= ../scripts/deadcode_gate.py
GOSEC     ?= gosec
GOSEC_GATE ?= ../scripts/gosec_gate.py
DEP_INVENTORY ?= ../scripts/dep_inventory.py
TOOLS_MODULE ?= tools
DIST      ?= dist
PARITY    ?= ../scripts/check_parity.sh
PARITY_TARGETS ?= ../scripts/check_parity_targets.sh
CONSISTENCY_MATRIX ?= ../scripts/gen_consistency_matrix.py
CONSISTENCY_EVIDENCE ?= ../scripts/verify_consistency_evidence.py
CONSISTENCY_EVIDENCE_TEST ?= ../scripts/test_verify_consistency_evidence.py
COVERAGE_REGISTRY ?= ../scripts/gen_coverage_registry.py
# Python 参考树根目录（含 tests/）。默认指向本仓库内的 core/；
# 独立检出（只有 go_hive）时找不到，parity-targets 自动 SKIP。
PY_ROOT   ?= ../../core
OFFLINE    = CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod
PLATFORMS  = darwin/amd64 darwin/arm64 linux/amd64 linux/arm64 windows/amd64 windows/arm64
# -count=1 关闭 go test 缓存：缓存会复用旧的 PASS。2026-11-21 曾因此把
# internal/playbook 的挂起伪装成 cached ok（实际 -count=1 会 hang），CI 的
# test 门禁必须每次真跑。
TEST_FLAGS ?= -count=1

.PHONY: all test test-v vet fmt-check gofumpt-check staticcheck-check staticcheck-update tools deadcode-check deadcode-update gosec-check gosec-update gosec-report deps-check deps-update lint build embed-ui cross race proptest parity parity-targets consistency-matrix consistency-matrix-check coverage-registry-check consistency-evidence-selftest consistency-evidence-test specs-check tool-contract-check tool-contract-report tool-surface-check browser-tool-check tool-output-check cli-surface-check compat-check compat-cli-selftest module-inventory-check module-inventory-selftest upgrade-compat-check vulncheck install-verify arch-check refactor-freeze storage-sweep comment-ratchet comment-baseline ci ci-mirror wiring-check clean help

all: ci

help:
	@echo "go-hive targets:"
	@echo "  make test        go test ./...（离线、CGO_ENABLED=0）"
	@echo "  make test-v      同上，-v"
	@echo "  make vet         go vet ./..."
	@echo "  make fmt-check   gofmt -l 检查，非空即失败"
	@echo "  make staticcheck-check  staticcheck 基线门禁（只拒绝新增问题）"
	@echo "  make staticcheck-update 重建 staticcheck 基线（需明确接受当前债务）"
	@echo "  make gofumpt-check  gofumpt -l 检查（工具缺失时明确 SKIP）"
	@echo "  make tools       构建 tools/ 模块里的固定版本开发工具（deadcode）"
	@echo "  make deadcode-check  deadcode 基线门禁（只拒绝新增）"
	@echo "  make deadcode-update 重建 deadcode 基线"
	@echo "  make gosec-check      gosec 安全基线门禁（只拒绝新增；不含不确定的污点规则）"
	@echo "  make gosec-report     全量 gosec 规则报告（含 G703/G706，不阻断）"
	@echo "  make gosec-update     重建 gosec 基线"
	@echo "  make deps-check       依赖清单/许可证台账与模块图一致性"
	@echo "  make deps-update      重生成 DEPENDENCY_INVENTORY.md 与 notices 区块"
	@echo "  make lint        fmt-check + gofumpt-check + vet + staticcheck-check + deadcode-check + gosec-check + deps-check"
	@echo "  make build       go build ./...，有 cmd 入口时产出 dist/hive"
	@echo "  make embed-ui    构建前端（必要时 npm）并嵌入单二进制 dist/hive-embed"
	@echo "  make cross       交叉编译 6 平台到 dist/"
	@echo "  make parity      校验每个 Test 的 // Parity: 注解"
	@echo "  make parity-targets 校验注解引用的 Python 测试真实存在"
	@echo "  make consistency-matrix       重建静态/契约/行为三轴矩阵与证据报告"
	@echo "  make consistency-matrix-check 校验矩阵可复现、证据哈希/锚点/引用仍可解析"
	@echo "  make coverage-registry-check  校验每个 phase 工具都有已复核 disposition（未登记即失败）"
	@echo "  make consistency-evidence-selftest 验证证据器能识别缺失/哈希漂移/锚点歧义"
	@echo "  make consistency-evidence-test     运行证据器单元测试"
	@echo "  make tool-contract-check  校验 contracts/tool-definitions.json 自洽"
	@echo "  make tool-contract-report 对拍冻结契约与当前工具面（只报告，不阻断）"
	@echo "  make tool-output-check    工具输出 golden 产物自洽检查（docs/e2e-assets/tool-output）"
	@echo "  make cli-surface-check    CLI 对外面契约重采 + 对拍（递归 --help + 退出码探针）"
	@echo "  make compat-check         冻结契约自洽门禁（env/config/storage/DB schema/API 路由/工具面/CLI 外观）"
	@echo "  make compat-cli-selftest  C11 自检：合成漂移（删 flag / 改 usage 行）必须判定 FAIL"
	@echo "  make module-inventory-check     模块清单门禁（C12）：core/framework 未登记 .py 即失败（需 monorepo 布局的 ../../scripts/check_module_inventory.py）"
	@echo "  make module-inventory-selftest  模块清单自检：注入未登记文件/删登记项/孤岛冒充 ported 必须判定 FAIL（同上，需 monorepo 布局）"
	@echo "  make upgrade-compat-check 升级兼容门禁（PREV_SLOT=<上一交付二进制目录> [NEW_SLOT=...]）"
	@echo "  make storage-sweep    存储契约可选 sweep（STORAGE_SUITE=compat|sc04-06|all；夹具+期望树+权限+sidecar 循环；不进 ci）"
	@echo "  make vulncheck          依赖漏洞门禁（govulncheck；离线降级明确 UNVERIFIED，退出码 3）"
	@echo "  make install-verify     安装/升级端到端复验（SLOT_DIR=<slot 目录> [OLD_DIR=...]）"
	@echo "  make refactor-freeze  结构重构的行为冻结验收（compare wave15-base；不进 ci）"
	@echo "  make ci          完整 monorepo 门禁（17 道，见文件头；需要 Python 参考树）"
	@echo "  make ci-mirror   纯 Go mirror 门禁（本仓库 CI 入口）：ci 去掉 compat-check / consistency-* / coverage-registry-check"
	@echo "  make race        go test -race ./...（较慢，不进 ci）"
	@echo "  make proptest    属性测试深挖：每条性质 2000 个生成输入（docs/bug-property-matrix.md）"
	@echo "  make wiring-check 概念接线门禁（ci 的前置）"
	@echo "  make comment-ratchet  注释棘轮：任何文件的注释行/组不得高于 internal/quality/comment_baseline.json"
	@echo "  make comment-baseline 重算注释基线（只允许降低；拒绝写回变大的计数）"

test:
	$(OFFLINE) $(GO) test $(TEST_FLAGS) ./...

test-v:
	$(OFFLINE) $(GO) test $(TEST_FLAGS) -v ./...

vet:
	$(OFFLINE) $(GO) vet ./...

fmt-check:
	@unformatted="$$( $(GOFMT) -l . )"; \
	if [ -n "$$unformatted" ]; then \
		echo "gofmt 需要处理以下文件："; \
		echo "$$unformatted"; \
		exit 1; \
	fi; \
	echo "gofmt: OK"

# staticcheck 是 Go 的长期静态分析器。存量债务冻结在
# internal/quality/staticcheck_baseline.json：只拒绝新增问题，行号移动
# 不算新增；只有明确接受当前债务时才运行 staticcheck-update。
staticcheck-check:
	@python3 $(STATICCHECK_GATE) --module .

staticcheck-update:
	@python3 $(STATICCHECK_GATE) --module . --update

# gofumpt 是 gofmt 的超集（更严、输出确定）。它不在离线 module cache 中时
# 明确 SKIP 而不是假装通过；安装：go install mvdan.cc/gofumpt@v0.9.2
gofumpt-check:
	@if ! command -v $(GOFUMPT) >/dev/null 2>&1; then \
		echo "gofumpt-check: SKIP — gofumpt not installed (go install mvdan.cc/gofumpt@v0.9.2)"; \
		exit 0; \
	fi; \
	unformatted="$$( $(GOFUMPT) -l . )"; \
	if [ -n "$$unformatted" ]; then \
		echo "gofumpt 需要处理以下文件："; \
		echo "$$unformatted"; \
		exit 1; \
	fi; \
	echo "gofumpt: OK"

# tools/ 是独立 module：开发工具不进入主模块依赖图，也不链接进发行二进制。
tools:
	@mkdir -p "$(dir $(DEADCODE))"
	cd $(TOOLS_MODULE) && $(OFFLINE) $(GO) build -o "$(DEADCODE)" golang.org/x/tools/cmd/deadcode
	@echo "tools: built $(DEADCODE)"

# deadcode 报告无入口可达的函数/方法。存量冻结在
# internal/quality/deadcode_baseline.json：只拒绝新增，退役后必须降基线。
deadcode-check:
	@if [ ! -x "$(DEADCODE)" ]; then $(MAKE) --no-print-directory tools; fi
	@python3 $(DEADCODE_GATE) --module . --binary "$(DEADCODE)"

deadcode-update:
	@if [ ! -x "$(DEADCODE)" ]; then $(MAKE) --no-print-directory tools; fi
	@python3 $(DEADCODE_GATE) --module . --binary "$(DEADCODE)" --update

# gosec 覆盖污点路径、命令执行、弱加密等规则；存量冻结在
# internal/quality/gosec_baseline.json，生成文件由分析器自身排除。
gosec-check:
	@python3 $(GOSEC_GATE) --module . --binary "$(GOSEC)"

gosec-update:
	@python3 $(GOSEC_GATE) --module . --binary "$(GOSEC)" --update

# 全量规则（含不确定的污点分析 G703/G706）只做报告，不参与门禁。
gosec-report:
	@mkdir -p "$(DIST)"
	$(GOSEC) -fmt=json -quiet -exclude-generated -out "$(abspath $(DIST))/gosec-report.json" ./... || true
	@echo "gosec-report: $(abspath $(DIST))/gosec-report.json（含 G703/G706，仅供人工审阅）"

# 依赖清单与许可证台账：从模块图生成，禁止手工维护数字。
deps-check:
	@python3 $(DEP_INVENTORY) --module . --check

deps-update:
	@python3 $(DEP_INVENTORY) --module . --write

lint: fmt-check gofumpt-check vet staticcheck-check deadcode-check gosec-check deps-check

build:
	@mkdir -p $(DIST)
	$(OFFLINE) $(GO) build ./...
	@if find ./cmd -name '*.go' 2>/dev/null | grep -q .; then \
		echo "building ./cmd/..."; \
		$(OFFLINE) $(GO) build -o $(DIST)/hive ./cmd/hive; \
	else \
		echo "build: ./cmd 下暂无 main 包，仅完成全部包的编译验证"; \
	fi

# 单二进制带 dashboard：先把 frontend/dist 复制到 embed 包内（go:embed 不能
# 引用包目录之外的路径），再以 -tags embed_ui 编译。dist 是 gitignore 的
# 构建产物，脚本会在缺失时先运行 npm ci/build；预构建的 dist 可用
# FRONTEND_DIST 指定，跳过 npm 可用 SKIP_FRONTEND_BUILD=1。
embed-ui:
	@bash ../scripts/embed_ui.sh

cross:
	@mkdir -p $(DIST)
	@set -e; \
	for platform in $(PLATFORMS); do \
		os="$${platform%/*}"; \
		arch="$${platform#*/}"; \
		ext=""; \
		if [ "$$os" = "windows" ]; then ext=".exe"; fi; \
		echo "== $$os/$$arch =="; \
		CGO_ENABLED=0 GOOS="$$os" GOARCH="$$arch" GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod \
			$(GO) build ./...; \
		if [ -n "$$(find ./cmd -name '*.go' 2>/dev/null)" ]; then \
			CGO_ENABLED=0 GOOS="$$os" GOARCH="$$arch" GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod \
				$(GO) build -o "$(DIST)/hive-$$os-$$arch$$ext" ./cmd/hive; \
			echo "  -> $(DIST)/hive-$$os-$$arch$$ext"; \
		fi; \
	done; \
	echo "cross: 全部平台编译通过（无 main 包时不产出二进制）"

parity:
	@bash $(PARITY) .

parity-targets:
	@bash $(PARITY_TARGETS) . "$(PY_ROOT)"

# 一致性矩阵：三轴（静态结构 / 冻结契约 / 行为登记）+ 证据追踪。
# consistency-matrix 写入 JSON/HTML/证据报告；check 只做可复现与证据可解析校验。
consistency-matrix:
	@if command -v uv >/dev/null 2>&1; then \
		uv run --no-project python3 $(CONSISTENCY_MATRIX); \
		uv run --no-project python3 $(CONSISTENCY_EVIDENCE) --write; \
	else \
		python3 $(CONSISTENCY_MATRIX); \
		python3 $(CONSISTENCY_EVIDENCE) --write; \
	fi

consistency-matrix-check:
	@if command -v uv >/dev/null 2>&1; then \
		uv run --no-project python3 $(CONSISTENCY_MATRIX) --check; \
		uv run --no-project python3 $(CONSISTENCY_EVIDENCE) --check; \
	else \
		python3 $(CONSISTENCY_MATRIX) --check; \
		python3 $(CONSISTENCY_EVIDENCE) --check; \
	fi

# Phase-gate registry: the coverage generator fails when a Python phase-list
# tool has no reviewed disposition (ported / go_extension / not_applicable),
# when an anchor or proving test stops resolving, or when a disposition goes
# stale. Wired into ci so a new ungated phase tool turns the build red.
coverage-registry-check:
	@if command -v uv >/dev/null 2>&1; then \
		uv run --no-project python3 $(COVERAGE_REGISTRY) --check; \
	else \
		python3 $(COVERAGE_REGISTRY) --check; \
	fi

consistency-evidence-selftest:
	@if command -v uv >/dev/null 2>&1; then \
		uv run --no-project python3 $(CONSISTENCY_EVIDENCE) --self-test; \
	else \
		python3 $(CONSISTENCY_EVIDENCE) --self-test; \
	fi

consistency-evidence-test:
	@if command -v uv >/dev/null 2>&1; then \
		uv run --no-project python3 $(CONSISTENCY_EVIDENCE_TEST); \
	else \
		python3 $(CONSISTENCY_EVIDENCE_TEST); \
	fi

# 工具契约冻结（不等于 parity 门禁）：manifest 是抓取到的 Python 基准面，
# 本仓库工具面是待对齐方。check 只校验产物自洽（排序/唯一/覆盖率/文档数字），
# report 全量打印差异但退出码不受差异影响 —— 差异是当前事实，不是回归。
TOOL_CONTRACT ?= ../contracts/tool-definitions.json
tool-contract-check:
	@python3 ../scripts/freeze_tool_contract.py check

tool-contract-report:
	@test -f "$(TOOL_CONTRACT)" || (echo "tool-contract-report: $(TOOL_CONTRACT) missing（先运行 scripts/freeze_tool_contract.py build）"; exit 1)
	$(OFFLINE) $(GO) test ./internal/cli -run TestToolContractFreeze -v

# 扁平默认工具面（tool_surface_flat.json）与冻结契约的漂移检查：重新抽取
# contracts/tool-definitions.json 的默认三层并与内嵌产物逐字比对。
tool-surface-check:
	@if command -v uv >/dev/null 2>&1; then \
		cd .. && uv run --no-project python scripts/gen_tool_surface_flat.py --check; \
	else \
		echo "tool-surface-check: SKIP — uv 不可用"; \
	fi

# 浏览器工具定义（browser_tool_defs.json）与上游 gcu FastMCP 注册的漂移检查：
# 重新从 tools/src/gcu/browser/tools/*.py 抽取 22 个 active 工具的
# name/description/inputSchema，与内嵌产物逐字比对（含 per-tool sha256）。
browser-tool-check:
	@if command -v uv >/dev/null 2>&1; then \
		cd .. && uv run python scripts/gen_browser_tool_defs.py --check; \
	else \
		echo "browser-tool-check: SKIP — uv 不可用"; \
	fi

# 工具输出 golden（docs/e2e-assets/tool-output/）的自洽检查：从已提交的
# raw 抓取重新规范化，results.json / diff.json / summary.txt 任一漂移即失败。
# 重新抓取两侧运行时见 go_hive/scripts/capture_tool_output.py（需要两侧可执行）。
tool-output-check:
	@if command -v uv >/dev/null 2>&1; then \
		cd .. && uv run --no-project python scripts/tool_output_golden.py report --check; \
	else \
		echo "tool-output-check: SKIP — uv 不可用"; \
	fi

# CLI 对外面契约（contracts/cli-surface.json）：递归采集两侧 `--help`
# （子命令树 / flags / 取值 / help 文案 / 默认值）并跑一组无副作用退出码
# 探针，再与冻结契约对拍。Python 参考侧需要能导入 framework/gcu 的解释器；
# 找不到时脚本只核对 Go 侧并打印 SKIP 原因。全量重采约 2–3 分钟，不进 ci。
cli-surface-check:
	@if command -v uv >/dev/null 2>&1; then \
		cd .. && uv run --no-project python scripts/cli_surface_contract.py --check; \
	else \
		echo "cli-surface-check: SKIP — uv 不可用"; \
	fi

# 接线守护：关键运行时调用点（内存注入、事件日志、会话工具安装）缺失即失败。
# 纯 stdlib，无外网也能跑。
WIRING_CHECK ?= ../scripts/wiring_check.py
wiring-check:
	@python3 $(WIRING_CHECK) --root .

# 校验 internal/credentials/specs_gen.go 与上游 Python 注册表一致。
# 需要 uv 和同级 tools/ 树；缺失时跳过（与 parity-targets 的 PY_ROOT 约定一致）。
specs-check:
	@if command -v uv >/dev/null 2>&1 && [ -d ../../tools/src/aden_tools/credentials ]; then \
		cd .. && uv run --no-project python scripts/gen_credential_specs.py --check; \
	else \
		echo "specs-check: SKIP — uv 或 ../../tools/src/aden_tools/credentials 不可用"; \
	fi

race:
	$(OFFLINE) $(GO) test -race ./...

# 属性测试深挖（docs/bug-property-matrix.md）：每条性质跑 HIVE_PROPTEST_ITERS 个生成输入。
# 日常 go test 已含每条 100 次；发布前或怀疑某一类输入时再跑这个目标。
proptest:
	HIVE_PROPTEST_ITERS=2000 $(OFFLINE) $(GO) test $(TEST_FLAGS) -run 'Property|ForAll|Generators|IntRangeRejects|Errorf|PanicInside' ./...

# 冻结契约的自洽门禁：只读已提交的 contracts/ 与源码（stdlib、离线），
# 覆盖 env/config 清单、配置键锚点、存储字段、tracker DB schema 版本、
# API 路由/响应形状、工具定义与工具面，以及 CLI 外观（C11：契约基线旧构建
# vs 当前树新构建 vs Python，核对 usage 行 + 命令路径/flag 集合；旧构建用
# git archive + 本地 go build 复现，全程离线）。冻结产物的逐字节重生成
# （freeze_* --check）仍由冻结车道负责——行号会随代码移动漂移，不适合作为
# 每次提交的硬门禁；本目标检查的是语义面（清单/计数/锚点/版本/形状/外观）。
# python3 不可用时明确 BLOCKED 并退出 1：没验过就不能算绿。
compat-check:
	@if command -v python3 >/dev/null 2>&1; then \
		python3 ../scripts/check_compat_contracts.py; \
	else \
		echo "compat-check: BLOCKED — python3 unavailable; contracts NOT verified"; \
		exit 1; \
	fi

# C11 的自检：拿冻结契约的副本合成漂移（删一个 flag、改一个 usage 行），
# 门禁必须判定 FAIL；基线副本不得误报。纯 stdlib、离线，不做任何构建。
compat-cli-selftest:
	@python3 ../scripts/check_compat_contracts.py --self-test

# 模块清单门禁（C12，已并入 compat-check）：core/framework 下每个 .py 必须在
# contracts/module-inventory.json 有登记；ported 声明会在每次检查时复验
# 「Go 包从 main 可达 + 符号被其它非测试 Go 文件引用」，同名死函数不算移植。
# 清单由 ../../scripts/gen_module_inventory.py 重建，人工边界写在 CURATED 表里。
# 注意：这两个脚本只存在于完整 monorepo（go_hive/scripts/）中；纯 Go mirror
# 布局下本目标与 C12 不可运行，mirror 请用 ci-mirror。
module-inventory-check:
	@python3 ../../scripts/check_module_inventory.py --check

# C12 自检：在真实树里注入未登记 .py、复制清单删条目/改非法状态/断 Go 锚点/
# 把孤岛 Go 文件（internal/orchestrator/validator.go，无生产调用方）冒充 ported/
# 把 python 锚点指到文档行，六类漂移必须全部判定 FAIL；探针在 finally 里清理。
module-inventory-selftest:
	@python3 ../../scripts/check_module_inventory.py --self-test

# 升级兼容门禁：PREV_SLOT 放上一交付的二进制目录（解压的发布包或
# dist/slots/<slot>），NEW_SLOT 放候选二进制目录（省略则现场构建）。
# 在 v1/v2/v3 夹具 home 上验证迁移、读 API、旧二进制回读 0 写入、幂等。
# 需要真实二进制与本机端口，所以不进 ci；slot cadence 会自动调用它。
PREV_SLOT ?=
NEW_SLOT ?=
upgrade-compat-check:
	@test -n "$(PREV_SLOT)" || (echo "upgrade-compat-check: set PREV_SLOT=<dir with the previous hive binary>"; exit 2)
	@bash ../scripts/upgrade_compat_check.sh --old-dir "$(PREV_SLOT)" \
		$(if $(NEW_SLOT),--new-dir "$(NEW_SLOT)",) --work "$${WORK:-$$(mktemp -d "$${TMPDIR:-/tmp}/upgrade-compat.XXXXXX")}"

# 存储契约可选 sweep：storage_compat_run.sh（旧 home 夹具 + 期望树 + 迁移双跑
# + 真实 serve 启动）、storage_sc04_06_run.sh（SC-04 权限位、SC-06
# meta/tasks/colony sidecar 写-读-再写循环、SC-08 单侧文件名审计）与
# storage_sc06_api_run.sh（真实 Python/Go serve 同一临时 home 的 API 级
# sidecar 双跑）串成入口。需要 Python 项目环境与真实 serve 启动，因此不进
# ci；STORAGE_SUITE 可选 compat|sc04-06|sc06-api|all（默认 all）。
# 产物：docs/storage-compat/、docs/e2e-assets/storage-sc04-06/、
# go_hive/docs/e2e-assets/storage-sc06-api/。
STORAGE_SUITE ?= all
storage-sweep:
	@bash ../scripts/storage_sweep.sh --suite "$(STORAGE_SUITE)" \
		--work "$${WORK:-$$(mktemp -d "$${TMPDIR:-/tmp}/storage-sweep.XXXXXX")}"

# 依赖漏洞门禁（G3）：优先 govulncheck（source/symbol 级）；工具缺失时可用
# `go install` 装到独立缓存（不改 go.mod）。无法扫描时降级为 stdlib-only 的
# 依赖清单审查并退出 3 = UNVERIFIED，绝不输出绿色通过。CI 里同样调用本目标。
VULNCHECK ?= ../scripts/vulncheck.sh
vulncheck:
	@bash $(VULNCHECK)

# 安装/升级端到端：在临时 HOME 里走 install.sh（SHA256 门禁）装最新 slot 归档，
# 冷启动 health 200，再用上一 slot 的 1.0.26 home 做原地升级与数据无损比对。
# 需要真实归档与端口，所以不进 ci；SLOT_DIR/OLD_DIR 省略时自动选 dist/slots。
SLOT_DIR ?=
OLD_DIR ?=
install-verify:
	@bash ../scripts/install_verify.sh \
		$(if $(SLOT_DIR),--archive-dir "$(SLOT_DIR)",) \
		$(if $(OLD_DIR),--old-dir "$(OLD_DIR)",)

# 架构文档同步门禁：architecture/model.yaml + go list 重渲染全部生成物并逐字节比较。
# 纯 stdlib + 本地 go，离线可跑；产物有一处漂移即 exit 1。
arch-check:
	@if command -v python3 >/dev/null 2>&1; then \
		cd .. && python3 scripts/gen_arch.py --check; \
	else \
		echo "arch-check: BLOCKED — python3 unavailable; architecture docs NOT verified"; \
		exit 1; \
	fi

# 结构重构（package 拆分 / 文件移动 / 重命名）的行为冻结验收：对比
# docs/refactor-freeze/wave15-base.json 记录的契约文件 sha256（10 个），
# 漂移且未在 allowlist.json 说明即失败。合法 parity 变更会移动契约，所以
# 本目标不进 ci；重构 lane 必须手动跑并在报告里贴输出。
refactor-freeze:
	@bash ../scripts/refactor_freeze.sh compare wave15-base

# 注释棘轮：注释只减不增。基线按文件记录注释行/组数，任何文件超出即失败。
# 功能性注释（//go:build、//go:embed、//nolint、// Parity:、包文档）不能任意删除：
# 它们分别被编译器、scripts/check_parity.sh 与 internal/quality/package_doc_test.go 依赖。
comment-ratchet:
	$(OFFLINE) $(GO) test ./internal/quality -run TestCommentRatchet -count=1

# 重算基线。只允许降低：任何文件计数变大都会被测试拒绝写回。
comment-baseline:
	UPDATE_COMMENT_BASELINE=1 $(OFFLINE) $(GO) test ./internal/quality -run TestCommentRatchet -count=1 -v

ci: fmt-check gofumpt-check vet staticcheck-check deadcode-check gosec-check deps-check test cross parity parity-targets wiring-check compat-check consistency-matrix-check coverage-registry-check consistency-evidence-test arch-check

# ci-mirror is for the public go_hive mirror, which intentionally has no Python
# core/ reference tree. It runs every gate that is meaningful for the Go port
# without claiming Python cross-compatibility evidence that cannot exist there.
ci-mirror: fmt-check gofumpt-check vet staticcheck-check deadcode-check gosec-check deps-check test cross parity parity-targets wiring-check comment-ratchet arch-check

clean:
	rm -rf $(DIST) internal/server/uiembed/dist
