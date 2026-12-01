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
| | `"0"` / `"-1"` | `0.0` / `-1.0` |
| | `""` / `"abc"` | `ValueError`（import 期进程失败） |
| `HIVE_SPLIT_WORKER_EVENTS` | unset / `""` / `"0"` / `" true "` | `False` |
| | `"1"` / `"TRUE"` / `"yes"` | `True` |

## 2. Go 观测值与处置

| 变量 | Go 行为（本次基线后） | 处置 |
|---|---|---|
| `HIVE_MAX_ITER` | `pyenv.DigitsInt`：只接受非空 ASCII 数字串，不 trim、不接受符号/下划线；调用方再要求 `>0`。unset/empty/`"7"`/padded/signed/negative/garbage 均与 Python 同值；`"0"` 回 999999（Python 为 0），非 ASCII 数字回默认（Python 为 3） | `registered`：零值与非 ASCII 数字是 Go `LoopConfig` 的 `<=0 == unset` 约定与 `int64` 表示边界，已在 `p0_residuals` 与 support ledger 登记 |
| `HIVE_BRIDGE_PORT` | 四个 reader 统一 `pyenv.Int`（Python `int()` 的空白/符号/下划线规则），再按站点取 `HIVE_BRIDGE_PORT+1`（默认 14830）；非法/非正/越界回站点默认。unset 探测 14830（legacy 9230 兜底），Python worker 为 14829+1、app 为 9229+1；`"17829"`/padded/signed/underscored 探测 17830；`"0"`/`"-1"`/`"70000"`/`"abc"` 回默认 | `registered`：Python 自身 9229/14829 默认不一致且非法值抛错；Go 按实际 bridge 端口探测并保留 legacy 兜底，属于逐站点默认 + 可靠性差异 |
| `HIVE_DESKTOP_MODE` | 唯一生产 gate 是 `credentials/keys.go` 的 `== "1"`；Go 没有读取 `config.DESKTOP_MODE` 的消费方 | `registered`：Python `config.DESKTOP_MODE = bool(env)` 是死常量（`"0"` 也为 True），活跃 gate 两侧完全一致 |
| `HIVE_STORAGE_PATH` | image/scrape/CLI/attach_file 四个 Go reader 全部保留原值：不 trim、不 expand `~`；空白值 truthy；`HIVE_HOME` 仍按 Python 的 expanduser 处理 | **`aligned`**：本次把 image/scrape/CLI 的 trim/expand 删除，行为与 Python 表格逐行一致 |
| `HIVE_PAST_RECALL_TIMEOUT` | `pyenv.Float`：与 Python `float()` 相同的空白/符号/指数/下划线语法；`0`/`-1` 保留；unset 3s；empty/garbage 回 3s | `registered`：有效值解析与默认值已对齐；仅保留“empty/garbage 在 Python 是 import 期 ValueError，Go 回退 3s”的可靠性差异 |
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
  -run 'TestDigitsIntMirrorsPythonIsdigitGate' -count=1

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
```

### 3.3 契约生成与门禁

```bash
uv run --no-project python3 go_hive/scripts/freeze_env_config_contract.py
uv run --no-project python3 go_hive/scripts/check_env_config_contract.py --check
```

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
