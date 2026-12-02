# env 解析差分证据（P0 env 六项）

- 车道：`lane/env-parse`（worktree `/Users/mac/hive/.wt/lane-env-parse`）
- 基线：`3c5f6cd57`
- 参考：Python `core/**`、`tools/**`；目标：`go_hive/go-hive/internal/**`
- 契约生成器：`go_hive/scripts/freeze_env_config_contract.py`
- 用例来源：`go_hive/contracts/env-vars.json` 的 `p0_residuals`、`go_hive/docs/p0-differential-cases-20261129.json` 的 `group=env`

## 0. 第六个 default+parse 变量的确认

旧快照（`7e8b1670d^` 的 `contracts/env-vars.json`）的状态计数是
`parse_differs 5 + default_and_parse_differ 1 + aligned 68`。该快照中：

- `parse_differs`：`HIVE_BRIDGE_PORT`、`HIVE_DESKTOP_MODE`、`HIVE_MAX_ITER`、`HIVE_SPLIT_WORKER_EVENTS`、`HIVE_STORAGE_PATH`
- `default_and_parse_differ`：**`HIVE_PAST_RECALL_TIMEOUT`**

`7e8b1670d` 把 `HIVE_SPLIT_WORKER_EVENTS` 对齐、把 `HIVE_PAST_RECALL_TIMEOUT`
归入 `parse_differs`，所以当前基线只剩 5 个 `parse_differs`，且
`HIVE_PAST_RECALL_TIMEOUT` 已在这 5 个名单里。为避免漏项，本文按
`p0-differential-cases` 的六个 env 用例全部给出证据：
`HIVE_MAX_ITER`、`HIVE_BRIDGE_PORT`、`HIVE_DESKTOP_MODE`、
`HIVE_STORAGE_PATH`、`HIVE_PAST_RECALL_TIMEOUT`、`HIVE_SPLIT_WORKER_EVENTS`。

## 1. Python 观测值

以下输出由仓库内 Python 3.11 直接执行参考表达式得到（命令见 §3）：

| 变量 | 输入 | Python 观测 |
|---|---|---|
| `HIVE_MAX_ITER` | unset / `""` | `999999` |
| | `"7"` | `7` |
| | `" 7 "` / `"+7"` / `"-1"` / `"abc"` | `999999`（`isdigit()` 为假） |
| | `"0"` | `0` |
| | `"٣"`（非 ASCII 数字） | `3`（`isdigit()` 为真，`int()` 接受） |
| `HIVE_BRIDGE_PORT` | unset | `14829`（worker 路径）；app.py 三处为 `9229` |
| | `""` / `"abc"` | `ValueError` |
| | `"17829"` / `" 17829 "` / `"+17829"` / `"1_7829"` | `17829` |
| | `"١٢٨٢٩"`（阿拉伯-印度数字） | `12829` |
| | `"0"` / `"-1"` / `"70000"` | `0` / `-1` / `70000` |
| `HIVE_DESKTOP_MODE` | unset / `""` | `config bool() == False`；`== "1"` gate False |
| | `"0"` / `"1"` / `"true"` | `config bool() == True`；gate 仅 `"1"` 为 True |
| `HIVE_STORAGE_PATH` | unset / `""` | 无候选（`None`） |
| | `"/srv/store"` | `"/srv/store/data"` |
| | `"  /srv/store  "` | `"  /srv/store  /data"`（不 trim） |
| | `"   "` | `"   /data"`（空白为 truthy） |
| | `"~/sessions"` | `"~/sessions/data"`（不 expanduser） |
| `HIVE_PAST_RECALL_TIMEOUT` | unset | `3.0` |
| | `"2.5"` / `" 2.5 "` / `"2.5e0"` | `2.5` |
| | `"1_0"` | `10.0` |
| | `"1e-3"` | `0.001` |
| | `"١٢.5"`（阿拉伯-印度数字） | `12.5` |
| | `"0"` / `"-1"` | `0.0` / `-1.0` |
| | `""` / `"abc"` | `ValueError`（import 期进程失败） |
| `HIVE_SPLIT_WORKER_EVENTS` | unset / `""` / `"0"` / `" true "` | `False` |
| | `"1"` / `"TRUE"` / `"yes"` | `True` |

### 1.1 解析器保真度（本车道修复）

Python `int()`/`float()` 不只接受 ASCII 数字：CPython 先按
`PyUnicode_TransformDecimalAndSpaceToASCII` 把 Unicode 十进制数字（Nd）转成 ASCII，
再解析；`str.isdigit()` 更宽（`"²"` 也为真），但随后的 `int()` 会抛
`ValueError`。旧 Go helper 只认 ASCII，导致 `"١٢٨٢٩"`、`"٣"`、`"١٢.5"` 这类
Python 能解析的值在 Go 侧回默认值。本车道把 Nd 转写与 CPython 的空白集合
（`strings.TrimSpace` 恰好等于 `int()`/`float()` 接受的全集，U+001C..U+001F 两侧都拒绝）
补进 `internal/pyenv`，并新增：

- `go_hive/scripts/gen_env_parse_vectors.py` → `go_hive/contracts/env-parse-vectors.json`：
  用 CPython 的 `int()`/`float()`/`str.isdigit()` 对同一批原始字符串取值，逐行记录
  `ok` / `unset` / `isdigit_false` / `ValueError`；
- `internal/pyenv` 的 `TestHelpersMatchPythonReferenceVectors` 逐行断言
  `pyenv.Int` / `pyenv.Float` / `pyenv.DigitsInt` 与该 fixture 一致。

非十进制“数字”字符（上标 `²`、圈号 `①`）仍是登记边界：Python 的
`isdigit()` 为真但 `int()`/`float()` 抛错（进程启动失败），Go 报“未解析”并回退，
属于可靠性差异而不是可对齐值。

## 2. Go 观测值与处置

| 变量 | Go 行为（本次基线后） | 处置 |
|---|---|---|
| `HIVE_MAX_ITER` | `pyenv.DigitsInt`：只接受非空十进制数字串（ASCII 或任何 Unicode Nd 数字），不 trim、不接受符号/下划线；调用方再要求 `>0`。unset/empty/`"7"`/padded/signed/negative/garbage 均与 Python 的解析值同值；`"0"` 回 999999，上标/圈号“数字”回默认。**实际运行（`limits-surface.md` §2.3 D2 实测）**：Python 的 `_default_max_iter` 被 `_queen_loop_config` 携带的 `max_iterations: 999_999` 遮蔽，`HIVE_MAX_ITER` 在 Python **不生效**；Go 保留生效语义是登记的有意扩展 | `registered` / `go_only_effect`：Go-only effect（不是 parse parity 声明）；死读取由 `env_residual_verify.py` 机器校验 |
| `HIVE_BRIDGE_PORT` | 四个 reader 统一 `pyenv.Int`（Python `int()` 的空白/符号/下划线/Nd 数字规则），再按站点取 `HIVE_BRIDGE_PORT+1`（默认 14830）；非法/非正/越界回站点默认。unset 探测 14830（legacy 9230 兜底），Python worker 为 14829+1、app 为 9229+1；`"17829"`/padded/signed/underscored/`"١٢٨٢٩"` 探测 17830/12830；`"0"`/`"-1"`/`"70000"`/`"abc"` 回默认 | `registered` / `per_site_defaults`：Python 自身 9229/14829 默认不一致且非法值抛错；Go 按实际 bridge 端口探测并保留 legacy 兜底，属于逐站点默认 + 可靠性差异；逐站点默认集合由 `env_residual_verify.py` 复算 |
| `HIVE_DESKTOP_MODE` | 唯一生产 gate 是 `credentials/keys.go` 的 `== "1"`；Go 没有读取 `config.DESKTOP_MODE` 的消费方 | `registered` / `dead_python_constant`：Python `config.DESKTOP_MODE = bool(env)` 是死常量（`"0"` 也为 True），活跃 gate 两侧完全一致；生产引用计数与两个表达式求值由 `env_residual_verify.py` 机器校验 |
| `HIVE_STORAGE_PATH` | image/scrape/CLI/attach_file 四个 Go reader 全部保留原值：不 trim、不 expand `~`；空白值 truthy；`HIVE_HOME` 仍按 Python 的 expanduser 处理 | **`aligned`**：本次把 image/scrape/CLI 的 trim/expand 删除，行为与 Python 表格逐行一致 |
| `HIVE_PAST_RECALL_TIMEOUT` | 两个 Go reader（agentloop 提醒 + memory recall）统一走 `pyenv.Float`：与 Python `float()` 相同的空白/符号/指数/下划线/Nd 数字/带符号 nan/infinity 语法；`pyenv.DurationFromSeconds` 复刻 `asyncio.wait_for` 的超时语义（nan/-Inf 立即、+Inf 等效永久），`0`/负数保留；unset 3s；empty/garbage 回 3s | `registered` / `reliability_fallback`：有效值解析与默认值已对齐；仅保留“empty/garbage 在 Python 是 import 期 ValueError，Go 回退 3s”的可靠性差异，以及非十进制“数字”字符的同类边界；参考表达式由 `env_residual_verify.py` 求值 |
| `HIVE_SPLIT_WORKER_EVENTS` | `strings.ToLower(os.Getenv(...))`，只接受 `1/true/yes`，不 trim | **`aligned`**：`" true "` 两侧都为 False |

## 3. 复现与测试

### 3.1 Python 参考矩阵

```bash
uv run --no-project python3 - <<'PY'
import os
from pathlib import Path

def max_iter():
    raw = os.environ.get("HIVE_MAX_ITER")
    return int(raw) if (raw and raw.isdigit()) else 999_999

def bridge():
    return int(os.environ.get("HIVE_BRIDGE_PORT", "14829"))

def storage():
    value = os.environ.get("HIVE_STORAGE_PATH")
    return str(Path(value) / "data") if value else None

def recall():
    return float(os.environ.get("HIVE_PAST_RECALL_TIMEOUT", "3"))

for name, fn, values in [
    ("MAX_ITER", max_iter, [None, "", "7", " 7 ", "+7", "0", "-1", "abc", "٣"]),
    ("BRIDGE_PORT", bridge, [None, "", "17829", " 17829 ", "+17829", "1_7829", "0", "-1", "70000", "abc"]),
    ("STORAGE_PATH", storage, [None, "", "/srv/store", "  /srv/store  ", "   ", "~/sessions"]),
    ("PAST_RECALL_TIMEOUT", recall, [None, "", "2.5", " 2.5 ", "2.5e0", "1_0", "0", "-1", "1e-3", "abc"]),
]:
    env = "HIVE_" + name
    for value in values:
        old = os.environ.get(env)
        if value is None:
            os.environ.pop(env, None)
        else:
            os.environ[env] = value
        try:
            print(env, repr(value), repr(fn()))
        except Exception as exc:
            print(env, repr(value), type(exc).__name__)
        if old is None:
            os.environ.pop(env, None)
        else:
            os.environ[env] = old
PY
```

### 3.2 Go 表驱动测试

```bash
cd go_hive/go-hive
go test ./internal/pyenv \
  -run 'TestDigitsIntMirrorsPythonIsdigitGate|TestHelpersMatchPythonReferenceVectors|TestFloatMirrorsPythonFloat|TestFloatSpecialValuesMirrorPythonFloat|TestIntMirrorsPythonInt|TestDurationFromSecondsMatchesWaitFor' -count=1

go test ./internal/envcontract -count=1

go test ./internal/colony \
  -run 'TestOverseerLoopConfigHonorsHiveMaxIterCap|TestConnectedBrowserProfileLabelsHonoursBridgePort|TestSplitWorkerEventsAllowList' -count=1

go test ./internal/server ./internal/server/routesapp ./internal/server/routesbrowser \
  -run 'TestQueenBrowserBridgeStatusAddrsHonoursBridgePort|TestBrowserStatusProbeTargetsBridgePort|TestDefaultBrowserPanelBaseHonoursEnvironment' -count=1

go test ./internal/credentials \
  -run 'TestShellDesktopModeStillReadableAtShellLayer' -count=1

go test ./internal/tools/integrations/image ./internal/tools/integrations/scrape ./internal/cli/browsercli \
  -run 'TestArtifactDirPreservesStoragePathVerbatim|TestArtifactDirBlankStoragePathIsNotAFallback|TestResolveArtifactDir|TestBrowserCLIArtifactDirPreservesStoragePath' -count=1

go test ./internal/agentloop \
  -run 'TestPastConversationsRecallTimeoutDefaultAndOverride' -count=1

go test ./internal/memory \
  -run 'TestPastRecallTimeoutFromEnv|TestEnvFloatMirrorsPythonFloatGrammar' -count=1
```

`TestHelpersMatchPythonReferenceVectors` 的输入不是手抄表，而是
`go_hive/contracts/env-parse-vectors.json`：由
`go_hive/scripts/gen_env_parse_vectors.py` 直接调用 CPython 的 `int()`/`float()`/
`str.isdigit()` 生成，覆盖 Nd 数字、CPython 空白集合、符号/下划线/指数/非有限值，
以及 `0x…`、零宽空格、上标/圈号等拒绝面。

### 3.3 契约生成与门禁

```bash
uv run --no-project python3 go_hive/scripts/gen_env_parse_vectors.py          # 从 CPython 重新生成向量
uv run --no-project python3 go_hive/scripts/freeze_env_config_contract.py
uv run --no-project python3 go_hive/scripts/check_env_config_contract.py --check
uv run --no-project python3 go_hive/scripts/gen_configuration_html.py --check
uv run --no-project python3 -m unittest go_hive.scripts.tests.test_env_residual_verification
```

`check_env_config_contract.py --check` 现在同时执行
`go_hive/scripts/env_residual_verify.py` 的四类机器校验，并比对向量文件是否新鲜。

## 4. 契约结果

| 指标 | 变更前（基线 artifact） | 变更后 |
|---|---|---|
| Python 读取名 | 90 | 90 |
| Go 读取名 | 127 | 127 |
| common | 84 | 84 |
| python_only | 6 | 6 |
| aligned | 69 | **70** |
| parse_differs | 5 | **4** |
| default_and_parse_differ | 0（旧快照为 1） | 0 |

`parse_differs` 剩 4 项均为已登记差异：`HIVE_MAX_ITER`、`HIVE_BRIDGE_PORT`、
`HIVE_DESKTOP_MODE`、`HIVE_PAST_RECALL_TIMEOUT`。`HIVE_STORAGE_PATH` 与
`HIVE_SPLIT_WORKER_EVENTS` 已 aligned。

### 4.1 2026-12-02 复核（lane/env-residual）

本次复核没有把任何一项从 `parse_differs` 改写成 `aligned`：四项的剩余差异都是**有意的
Go-only 行为或参考侧可靠性缺陷**，不是可以安全“改报告”收口的解析问题。实际代码改动是：

- `HIVE_PAST_RECALL_TIMEOUT`：memory 包的 `PastRecallTimeout` 此前用本地
  `strconv.ParseFloat` 包装；两个 Go reader 现在统一走 `pyenv.Float` +
  `pyenv.DurationFromSeconds`。`pyenv.Float` 同时补上 Python `float()` 的
  两个语法边界（拒绝 `0x…` 十六进制、接受 `+nan`/`-nan`），有效值与非有限值的
  `wait_for` 行为与 Python 实测一致。
- `HIVE_MAX_ITER`：确认 Python 的 `_default_max_iter` 被
  `_queen_loop_config["max_iterations"]=999_999` 遮蔽（`limits-surface.md` §2.3
  实测），Go 的 cap 是**有意扩展**；登记理由与双侧锚点已按这个事实修正。
- `HIVE_BRIDGE_PORT`、`HIVE_DESKTOP_MODE`：复核无新的可对齐点；理由/锚点保持，
  仅补充 ASCII 数字助手与 Python `int()` 非 ASCII 数字的边界说明。

计数保持：`aligned 70` / `parse_differs 4`。四项继续由
`contracts/env-vars.json:p0_residuals` 与 `contracts/config-support-ledger.json`
机器校验（锚点、理由、测试名单）。

### 4.2 2026-12-02 收口（lane/env-parse-residual）

本车道把“剩余差异”从散文登记升级为**机器可复算的登记类型**，并补掉最后一个真实的
解析器缺口。计数保持 `aligned 70` / `parse_differs 4`（`python_only 6`、`go_only 43`
不变）：四项没有一项可以诚实地改成 `aligned`，因为差异分别是 Go-only 生效语义、参考侧
逐站点默认不一致、死常量、参考侧 import 期崩溃，而不是 Go 解析不到 Python 的值。

实际改动：

- **解析器保真（生产代码）**：`internal/pyenv` 的 `Int`/`Float`/`DigitsInt` 现在按
  CPython 的 `PyUnicode_TransformDecimalAndSpaceToASCII` 转写 Unicode 十进制数字（Nd），
  例如 `"١٢٨٢٩"` → 12829、`"١٣"` → 13、`"١٢.5"` → 12.5；空白集合与 `int()`/`float()`
  完全一致（`strings.TrimSpace`，U+001C..U+001F 两侧都拒绝）。这样四项登记里不再有
  “非 ASCII 数字解析不到”的可对齐缺口，只剩下面四类有意差异。
- **CPython 向量 fixture**：新增 `go_hive/scripts/gen_env_parse_vectors.py` 与
  `go_hive/contracts/env-parse-vectors.json`（77 行：int 24 / float 33 / digits 20，
  含 `ok`/`unset`/`isdigit_false`/`ValueError` 标注），`go test ./internal/pyenv`
  的 `TestHelpersMatchPythonReferenceVectors` 逐行对照。
- **登记类型 + 校验器**：`contracts/env-vars.json:p0_residuals` 新增 `kind`：
  `go_only_effect`（MAX_ITER）、`per_site_defaults`（BRIDGE_PORT）、
  `dead_python_constant`（DESKTOP_MODE）、`reliability_fallback`（PAST_RECALL_TIMEOUT）。
  `go_hive/scripts/env_residual_verify.py` 从当前源码重新推导每条前提：
  - MAX_ITER：两个 queen loop profile 都定义 `max_iterations=999_999`，orchestrator
    只从二者拷贝 `_queen_loop_config`，且 `.get(..., _default_max_iter)` 的 fallback
    不可达（AST 检查）；
  - BRIDGE_PORT：逐文件重新提取 Python 默认值（`9229×3`、`14829×4`，含 `str(BRIDGE_PORT)`）
    与四个 Go 默认值/常量（全部 14829），要求默认集合恰为 `{9229, 14829}`、Go 仍探测
    `port+1` 且保留 legacy 9230；
  - DESKTOP_MODE：生产树中 `DESKTOP_MODE` 引用数必须恰为定义处 1 次；Python 的
    `bool()` 与活跃 `== "1"` gate 在 unset/`"0"`/`"1"`/`"true"` 上逐个求值；
  - PAST_RECALL_TIMEOUT：模块级 `float(os.environ.get(..., "3"))` 表达式原文比对，
    并对有效值/`nan`/`±inf`/空串/垃圾值逐个求值（空串/垃圾值必须抛 `ValueError`）。
- **门禁**：`check_env_config_contract.py --check` 运行上述四类校验、要求 manifest
  `kind` 与数据一致、并要求 `env-parse-vectors.json` 与 CPython 新生成结果逐字节一致；
  `go test ./internal/envcontract` 的 `TestResidualKindsAreRegistered` 在 Go 侧校验
  `kind`/理由/双侧锚点/测试名单的登记形状。
- **反向样本**：`go_hive/scripts/tests/test_env_residual_verification.py` 在临时副本上
  制造 9 种前提失效（新增 DESKTOP_MODE 消费方、改 live gate、profile 去掉
  `max_iterations`、拷贝后 pop 掉 profile 值、统一 app.py 默认值、新增 Python bridge
  读取点、改 Go 默认常量、改写/包裹 recall 表达式），逐一断言校验器报错；
  正向断言真实仓库 6 条登记全部成立。

四项的最终口径：

| 变量 | kind | 为什么不是 aligned | 决定性证据 |
|---|---|---|---|
| `HIVE_MAX_ITER` | `go_only_effect` | Python 的读取被 profile 的 `max_iterations=999_999` 遮蔽，环境变量不改变 Python 行为；Go 有意让 cap 生效 | AST 证明 fallback 不可达；`limits-surface.md` §2.3 D2 实测 |
| `HIVE_BRIDGE_PORT` | `per_site_defaults` | 参考实现自身 9229（app 三处）/14829（worker、queen-lifecycle、GCU）不一致且非法值抛错；Go 固定探测出厂 bridge（14830）并保留 9230 兜底 | 逐站点默认值集合复算；`TestBrowserStatusProbeTargetsBridgePort` 等 |
| `HIVE_DESKTOP_MODE` | `dead_python_constant` | 活跃 gate 两侧完全一致，但 Python 还保留一个无消费方的 `bool()` 常量（`"0"` 为 True） | 生产引用计数 = 1；两个表达式求值 |
| `HIVE_PAST_RECALL_TIMEOUT` | `reliability_fallback` | 有效值/默认值两侧一致；非法值 Python import 期 `ValueError` 退出，Go 回退 3s | 参考表达式逐值求值；`TestPastRecallTimeoutFromEnv` |
