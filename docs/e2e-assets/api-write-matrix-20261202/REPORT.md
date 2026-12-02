# Go hive vs Python hive — bounded API write/state matrix

- Generated: `2026-12-03T00:04:54+08:00`
- Repository: `/Users/mac/hive` (evidence produced in the now-removed worktree `/Users/mac/hive/.wt/lane-api-write-matrix`)
- Branch: `main` (lane `lane/api-write-matrix`, merged at `31f05a0cf`)
- Commit: `682f4377b` (lane evidence commit)
- Baseline (main at dispatch): `9995b12ce`
- Python hive: `hive 1.0.15`, port `50175`, HIVE_HOME `/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-7597/python-home`
- Go hive: `hive 1.0.27-go.1`, port `50176`, HIVE_HOME `/var/folders/fx/_9b3wvr91jq2f28pmwr7p7sc0000gn/T/hive-write-matrix-7597/go-home`
- Phases: 配置功能开关 0.01s → 记忆设置 0.0s → 用户档案 0.08s → 提示词 CRUD 0.03s → 记忆文件 CRUD 0.01s → 会话与触发器 6.48s

**Write probes: 46/46 PASS, 0 FAIL (0 registered gaps, 0 unregistered).**

> Comparison rules: status codes must match; recursive JSON key sets and types must match
> (values such as ids, timestamps, ports and mtimes are not compared); endpoint-specific
> semantic checks assert the values that encode the write and the post-write state.
> A registered gap is measured and explained, never counted as PASS.

## Summary

| # | Probe | Method | Route | Status (Py/Go) | Result | Diff count |
|---|-------|--------|-------|----------------|--------|------------|
| 1 | 配置功能开关-基线 | GET | `/api/config/features` | 200/200 | **PASS** | 0 |
| 2 | 配置功能开关-写入 | PUT | `/api/config/features` | 200/200 | **PASS** | 0 |
| 3 | 配置功能开关-读回 | GET | `/api/config/features` | 200/200 | **PASS** | 0 |
| 4 | 配置功能开关-恢复 | PUT | `/api/config/features` | 200/200 | **PASS** | 0 |
| 5 | 配置功能开关-恢复读回 | GET | `/api/config/features` | 200/200 | **PASS** | 0 |
| 6 | 记忆设置-基线 | GET | `/api/config/memory` | 200/200 | **PASS** | 0 |
| 7 | 记忆设置-写入 | PUT | `/api/config/memory` | 200/200 | **PASS** | 0 |
| 8 | 记忆设置-读回 | GET | `/api/config/memory` | 200/200 | **PASS** | 0 |
| 9 | 记忆设置-恢复 | PUT | `/api/config/memory` | 200/200 | **PASS** | 0 |
| 10 | 记忆设置-恢复读回 | GET | `/api/config/memory` | 200/200 | **PASS** | 0 |
| 11 | 用户档案-基线 | GET | `/api/config/profile` | 200/200 | **PASS** | 0 |
| 12 | 用户档案-写入 | PUT | `/api/config/profile` | 200/200 | **PASS** | 0 |
| 13 | 用户档案-读回 | GET | `/api/config/profile` | 200/200 | **PASS** | 0 |
| 14 | 用户档案-恢复 | PUT | `/api/config/profile` | 200/200 | **PASS** | 0 |
| 15 | 用户档案-恢复读回 | GET | `/api/config/profile` | 200/200 | **PASS** | 0 |
| 16 | 提示词-创建 | POST | `/api/prompts` | 201/201 | **PASS** | 0 |
| 17 | 提示词-创建后读回 | GET | `/api/prompts` | 200/200 | **PASS** | 0 |
| 18 | 提示词-更新 | PATCH | `/api/prompts/{}` | 200/200 | **PASS** | 0 |
| 19 | 提示词-更新后读回 | GET | `/api/prompts` | 200/200 | **PASS** | 0 |
| 20 | 提示词-删除 | DELETE | `/api/prompts/{}` | 200/200 | **PASS** | 0 |
| 21 | 提示词-删除后读回 | GET | `/api/prompts` | 200/200 | **PASS** | 0 |
| 22 | 提示词-删除后更新为 404 | PATCH | `/api/prompts/{}` | 404/404 | **PASS** | 0 |
| 23 | 记忆文件-创建 | POST | `/api/memories/file` | 200/200 | **PASS** | 0 |
| 24 | 记忆文件-创建后读回 | GET | `/api/memories/file` | 200/200 | **PASS** | 0 |
| 25 | 记忆文件-更新 | PUT | `/api/memories/file` | 200/200 | **PASS** | 0 |
| 26 | 记忆文件-更新后读回 | GET | `/api/memories/file` | 200/200 | **PASS** | 0 |
| 27 | 记忆文件-删除 | DELETE | `/api/memories/file` | 200/200 | **PASS** | 0 |
| 28 | 记忆文件-删除后读回 404 | GET | `/api/memories/file` | 404/404 | **PASS** | 0 |
| 29 | 会话-创建 | POST | `/api/sessions` | 201/201 | **PASS** | 0 |
| 30 | 会话-创建后详情 | GET | `/api/sessions/{}` | 200/200 | **PASS** | 0 |
| 31 | 会话-标题更新 | PATCH | `/api/sessions/{}/title` | 200/200 | **PASS** | 0 |
| 32 | 会话-标题读回 | GET | `/api/sessions/history` | 200/200 | **PASS** | 0 |
| 33 | 触发器-创建 | POST | `/api/sessions/{}/triggers` | 200/200 | **PASS** | 0 |
| 34 | 触发器-创建后列表 | GET | `/api/sessions/{}/triggers` | 200/200 | **PASS** | 0 |
| 35 | 触发器-更新 | PATCH | `/api/sessions/{}/triggers/{}` | 200/200 | **PASS** | 0 |
| 36 | 触发器-更新后列表 | GET | `/api/sessions/{}/triggers` | 200/200 | **PASS** | 0 |
| 37 | 触发器-停用 | POST | `/api/sessions/{}/triggers/{}/deactivate` | 200/200 | **PASS** | 0 |
| 38 | 触发器-停用后列表 | GET | `/api/sessions/{}/triggers` | 200/200 | **PASS** | 0 |
| 39 | 触发器-重复停用幂等 | POST | `/api/sessions/{}/triggers/{}/deactivate` | 200/200 | **PASS** | 0 |
| 40 | 触发器-启用 | POST | `/api/sessions/{}/triggers/{}/activate` | 200/200 | **PASS** | 0 |
| 41 | 触发器-启用后列表 | GET | `/api/sessions/{}/triggers` | 200/200 | **PASS** | 0 |
| 42 | 触发器-重复启用幂等 | POST | `/api/sessions/{}/triggers/{}/activate` | 200/200 | **PASS** | 0 |
| 43 | 会话-删除 | DELETE | `/api/sessions/{}` | 200/200 | **PASS** | 0 |
| 44 | 会话-删除后 live 列表不再包含 | GET | `/api/sessions` | 200/200 | **PASS** | 0 |
| 45 | 会话-删除后详情转 cold | GET | `/api/sessions/{}` | 200/200 | **PASS** | 0 |
| 46 | 会话-重复删除为 404 | DELETE | `/api/sessions/{}` | 404/404 | **PASS** | 0 |

## Coverage

- 13 distinct write path shapes; 16 unique mutating method+route probes
  (23 mutating HTTP calls including restore/idempotency repeats), plus follow-up reads.
- Config flags, memory settings, user profile: write, read back, restore baseline.
- Prompts: create, list, patch, list, delete, empty list, 404 after delete.
- Memory files: create, get, update, get, delete, 404 after delete.
- Sessions: create, detail, title update, history readback, delete, live-list removal, cold detail.
- Timer triggers: create, list, patch task + interval, deactivate, list, idempotent deactivate,
  activate, list, idempotent activate.
- Not exercised: auth/credential writes, cloud/CRM, MCP process installation, skill upload/reload,
  file uploads, and any route that can reach the real user home or the network.

## State evidence

### features_after_write

```json
{
  "go": {
    "colonies_applied": 0,
    "features": {
      "memory_timeline": true
    }
  },
  "python": {
    "colonies_applied": 0,
    "features": {
      "memory_timeline": true
    }
  }
}
```

### features_after_restore

```json
{
  "go": {
    "features": {
      "adaptive_tool_budget": true,
      "email_senders": false,
      "memory_timeline": false,
      "stall_check": false
    }
  },
  "python": {
    "features": {
      "adaptive_tool_budget": true,
      "email_senders": false,
      "memory_timeline": false,
      "stall_check": false
    }
  }
}
```

### memory_after_restore

```json
{
  "go": {
    "memory": {
      "recall_mode": "index",
      "recall_mode_env": null,
      "recall_modes": [
        "index",
        "wait",
        "background"
      ],
      "reflection_model": "worker",
      "reflection_models": [
        "worker",
        "main"
      ]
    }
  },
  "python": {
    "memory": {
      "recall_mode": "index",
      "recall_mode_env": null,
      "recall_modes": [
        "index",
        "wait",
        "background"
      ],
      "reflection_model": "worker",
      "reflection_models": [
        "worker",
        "main"
      ]
    }
  }
}
```

### profile_after_restore

```json
{
  "go": {
    "about": "",
    "density": "",
    "displayName": "",
    "prompt_library_sort": null,
    "theme": ""
  },
  "python": {
    "about": "",
    "density": "",
    "displayName": "",
    "prompt_library_sort": null,
    "theme": ""
  }
}
```

### prompt_created

```json
{
  "go": {
    "category": "custom",
    "content": "write matrix probe content",
    "custom": true,
    "id": "custom_1796227488006",
    "skills": [],
    "tags": [
      "probe"
    ],
    "title": "Write Matrix Prompt"
  },
  "python": {
    "category": "custom",
    "content": "write matrix probe content",
    "custom": true,
    "id": "custom_1796227488003",
    "skills": [],
    "tags": [
      "probe"
    ],
    "title": "Write Matrix Prompt"
  }
}
```

### prompts_after_delete

```json
{
  "go": {
    "prompts": []
  },
  "python": {
    "prompts": []
  }
}
```

### memory_created

```json
{
  "go": {
    "author": null,
    "confirmed": "2026-12-03",
    "content": "---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: 2026-12-03\nconfirmed: 2026-12-03\n---\n\nwrite matrix memory body\n",
    "created": true,
    "description": "write matrix probe",
    "filename": "write-matrix-probe.md",
    "learned": "2026-12-03",
    "mtime": 1796227488.0314336,
    "name": "Write Matrix Memory",
    "path": "global/write-matrix-probe.md",
    "scope": "global",
    "scope_name": "",
    "type": "profile"
  },
  "python": {
    "author": null,
    "confirmed": "2026-12-03",
    "content": "---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: 2026-12-03\nconfirmed: 2026-12-03\n---\n\nwrite matrix memory body\n",
    "created": true,
    "description": "write matrix probe",
    "filename": "write-matrix-probe.md",
    "learned": "2026-12-03",
    "mtime": 1796227488.0307899,
    "name": "Write Matrix Memory",
    "path": "global/write-matrix-probe.md",
    "scope": "global",
    "scope_name": "",
    "type": "profile"
  }
}
```

### memory_updated

```json
{
  "go": {
    "author": "owner",
    "confirmed": "2026-12-03",
    "content": "---\nauthor: owner\nlearned: 2026-12-03\nconfirmed: 2026-12-03\n---\n\nwrite matrix memory body updated\n",
    "description": null,
    "filename": "write-matrix-probe.md",
    "learned": "2026-12-03",
    "mtime": 1796227488.0368042,
    "name": null,
    "path": "global/write-matrix-probe.md",
    "scope": "global",
    "scope_name": "",
    "type": null
  },
  "python": {
    "author": "owner",
    "confirmed": "2026-12-03",
    "content": "---\nauthor: owner\nlearned: 2026-12-03\nconfirmed: 2026-12-03\n---\n\nwrite matrix memory body updated\n",
    "description": null,
    "filename": "write-matrix-probe.md",
    "learned": "2026-12-03",
    "mtime": 1796227488.0362527,
    "name": null,
    "path": "global/write-matrix-probe.md",
    "scope": "global",
    "scope_name": "",
    "type": null
  }
}
```

### memory_after_delete

```json
{
  "go": {
    "error": "Memory not found"
  },
  "python": {
    "error": "Memory not found"
  }
}
```

### session_created

```json
{
  "go": {
    "agent_path": "",
    "colony_id": null,
    "colony_spawned": false,
    "description": "",
    "goal": "",
    "has_worker": false,
    "loaded_at": 1796227488.9893901,
    "node_count": 0,
    "queen_id": "queen_growth",
    "queen_name": "Steve Jobs",
    "queen_phase": "independent",
    "queen_supports_images": true,
    "session_id": "session_20261203_000448_e3dfe9f6",
    "spawned_colony_id": null,
    "uptime_seconds": 0.1
  },
  "python": {
    "agent_path": "",
    "colony_id": null,
    "colony_spawned": false,
    "description": "",
    "goal": "",
    "has_worker": false,
    "loaded_at": 1796227488.04638,
    "node_count": 0,
    "queen_id": "queen_growth",
    "queen_name": "Steve Jobs",
    "queen_phase": "independent",
    "queen_supports_images": true,
    "session_id": "session_20261203_000448_544df29a",
    "spawned_colony_id": null,
    "uptime_seconds": 0.9
  }
}
```

### trigger_after_deactivate

```json
{
  "go": {
    "triggers": [
      {
        "enabled": false,
        "last_fired_at": null,
        "name": "Write Matrix Timer",
        "next_due_at": null,
        "task": "write matrix probe updated",
        "trigger_config": {
          "interval_minutes": 90
        },
        "trigger_id": "user-write-matrix-timer",
        "trigger_type": "timer"
      }
    ]
  },
  "python": {
    "triggers": [
      {
        "enabled": false,
        "last_fired_at": null,
        "name": "Write Matrix Timer",
        "next_due_at": null,
        "task": "write matrix probe updated",
        "trigger_config": {
          "interval_minutes": 90
        },
        "trigger_id": "user-write-matrix-timer",
        "trigger_type": "timer"
      }
    ]
  }
}
```

### trigger_after_activate

```json
{
  "go": {
    "triggers": [
      {
        "enabled": true,
        "last_fired_at": null,
        "name": "Write Matrix Timer",
        "next_due_at": null,
        "task": "write matrix probe updated",
        "trigger_config": {
          "interval_minutes": 90,
          "next_fire_at": 1796232889253,
          "next_fire_in": 5399.994214057922
        },
        "trigger_id": "user-write-matrix-timer",
        "trigger_type": "timer"
      }
    ]
  },
  "python": {
    "triggers": [
      {
        "enabled": true,
        "last_fired_at": null,
        "name": "Write Matrix Timer",
        "next_due_at": null,
        "task": "write matrix probe updated",
        "trigger_config": {
          "interval_minutes": 90,
          "next_fire_at": 1796232889253,
          "next_fire_in": 5399.9944157499995
        },
        "trigger_id": "user-write-matrix-timer",
        "trigger_type": "timer"
      }
    ]
  }
}
```

### session_after_delete

```json
{
  "go": {
    "agent_name": null,
    "agent_path": null,
    "cold": true,
    "colony_spawned": false,
    "created_at": 1796227489.007767,
    "has_messages": true,
    "live": false,
    "session_id": "session_20261203_000448_e3dfe9f6",
    "spawned_colony_id": null
  },
  "python": {
    "agent_name": null,
    "agent_path": null,
    "cold": true,
    "colony_spawned": false,
    "created_at": 1796227488.0507112,
    "has_messages": true,
    "live": false,
    "session_id": "session_20261203_000448_544df29a",
    "spawned_colony_id": null
  }
}
```

## Disk evidence

| Item | Python | Go |
|------|--------|----|
| configuration.json 子集 | {"memory_recall": {"mode": "index"}, "memory_timeline": false, "user_profile": {"about": "", "displayName": ""}} | {"memory_recall": {"mode": "index"}, "memory_timeline": false, "user_profile": {"about": "", "displayName": ""}} |
| custom_prompts.json | [] | [] |
| global/write-matrix-probe.md 残留 | false | false |
| 会话 meta.json | {"created_at": 1796227488.0507112, "phase": "independent", "queen_id": "queen_growth", "title": "Write Matrix Session", "title_source": "user"} | {"created_at": 1796227489.007767, "phase": "independent", "queen_id": "queen_growth", "title": "Write Matrix Session", "title_source": "user"} |
| triggers.json 文件 | [] | [] |

## Probe detail

### 1. GET `/api/config/features` — 配置功能开关-基线

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ feature 名称集合相同 — python=['adaptive_tool_budget', 'email_senders', 'memory_timeline', 'stall_check'] go=['adaptive_tool_budget', 'email_senders', 'memory_timeline', 'stall_check']
- ✓ feature 值都是布尔 — python=[True, False, False, False] go=[True, False, False, False]

### 2. PUT `/api/config/features` — 配置功能开关-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ memory_timeline 已打开 — python=True go=True
- ✓ colonies_applied 是数字 — python=0 go=0

### 3. GET `/api/config/features` — 配置功能开关-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ memory_timeline 读回为 true — python=True go=True

### 4. PUT `/api/config/features` — 配置功能开关-恢复

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 恢复后 memory_timeline 为 false — python=False go=False

### 5. GET `/api/config/features` — 配置功能开关-恢复读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ features 恢复到基线 — python={'adaptive_tool_budget': True, 'email_senders': False, 'memory_timeline': False, 'stall_check': False} go={'adaptive_tool_budget': True, 'email_senders': False, 'memory_timeline': False, 'stall_check': False}
- ✓ feature 名称集合相同 — python=['adaptive_tool_budget', 'email_senders', 'memory_timeline', 'stall_check'] go=['adaptive_tool_budget', 'email_senders', 'memory_timeline', 'stall_check']

### 6. GET `/api/config/memory` — 记忆设置-基线

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ recall_mode 相同 — python='index' go='index'
- ✓ recall_modes 相同 — python=['index', 'wait', 'background'] go=['index', 'wait', 'background']

### 7. PUT `/api/config/memory` — 记忆设置-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ recall_mode 写入为 background — python='background' go='background'
- ✓ recall_modes 不变 — python=['index', 'wait', 'background'] go=['index', 'wait', 'background']

### 8. GET `/api/config/memory` — 记忆设置-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ recall_mode 读回为 background — python='background' go='background'

### 9. PUT `/api/config/memory` — 记忆设置-恢复

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ recall_mode 恢复为 index — python='index' go='index'

### 10. GET `/api/config/memory` — 记忆设置-恢复读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ recall_mode 恢复到基线 — python='index' go='index'

### 11. GET `/api/config/profile` — 用户档案-基线

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ displayName 相同 — python='' go=''
- ✓ about 相同 — python='' go=''

### 12. PUT `/api/config/profile` — 用户档案-写入

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ displayName 写入相同 — python='Write Matrix User' go='Write Matrix User'
- ✓ about 写入相同 — python='write matrix probe' go='write matrix probe'
- ✓ theme 不变 — python='' go=''

### 13. GET `/api/config/profile` — 用户档案-读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ displayName 读回相同 — python='Write Matrix User' go='Write Matrix User'
- ✓ about 读回相同 — python='write matrix probe' go='write matrix probe'
- ✓ density 不变 — python='' go=''

### 14. PUT `/api/config/profile` — 用户档案-恢复

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ displayName 恢复相同 — python='' go=''
- ✓ about 恢复相同 — python='' go=''

### 15. GET `/api/config/profile` — 用户档案-恢复读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 档案恢复到基线 — python={'displayName': '', 'about': '', 'theme': '', 'density': '', 'prompt_library_sort': None} go={'about': '', 'density': '', 'displayName': '', 'prompt_library_sort': None, 'theme': ''}

### 16. POST `/api/prompts` — 提示词-创建

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ id 非空 — python='custom_1796227488003' go='custom_1796227488006'
- ✓ title 相同 — python='Write Matrix Prompt' go='Write Matrix Prompt'
- ✓ content 相同 — python='write matrix probe content' go='write matrix probe content'
- ✓ category 相同 — python='custom' go='custom'
- ✓ custom 为 true — python=True go=True
- ✓ tags 相同 — python=['probe'] go=['probe']
- ✓ skills 相同 — python=[] go=[]

### 17. GET `/api/prompts` — 提示词-创建后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ title 读回相同 — python='Write Matrix Prompt' go='Write Matrix Prompt'
- ✓ content 读回相同 — python='write matrix probe content' go='write matrix probe content'

### 18. PATCH `/api/prompts/{}` — 提示词-更新

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ id 回显 — python='custom_1796227488003' go='custom_1796227488006'
- ✓ title 更新相同 — python='Write Matrix Prompt v2' go='Write Matrix Prompt v2'
- ✓ tags 更新相同 — python=['probe', 'updated'] go=['probe', 'updated']

### 19. GET `/api/prompts` — 提示词-更新后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ title 读回为 v2 — python='Write Matrix Prompt v2' go='Write Matrix Prompt v2'
- ✓ tags 读回为 updated — python=['probe', 'updated'] go=['probe', 'updated']

### 20. DELETE `/api/prompts/{}` — 提示词-删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 回显 — python='custom_1796227488003' go='custom_1796227488006'

### 21. GET `/api/prompts` — 提示词-删除后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 提示词列表为空 — python=[] go=[]

### 22. PATCH `/api/prompts/{}` — 提示词-删除后更新为 404

- Status: Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='Prompt not found' go='Prompt not found'

### 23. POST `/api/memories/file` — 记忆文件-创建

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ created 为 true — python=True go=True
- ✓ name 相同 — python='Write Matrix Memory' go='Write Matrix Memory'
- ✓ description 相同 — python='write matrix probe' go='write matrix probe'
- ✓ type 相同 — python='profile' go='profile'
- ✓ scope 相同 — python='global' go='global'
- ✓ path 相同 — python='global/write-matrix-probe.md' go='global/write-matrix-probe.md'
- ✓ content 相同（日期归一） — python='---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: <date>\nconfirmed: <date>\n---\n\nwrite matrix memory body\n' go='---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: <date>\nconfirmed: <date>\n---\n\nwrite matrix memory body\n'

### 24. GET `/api/memories/file` — 记忆文件-创建后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ name 读回相同 — python='Write Matrix Memory' go='Write Matrix Memory'
- ✓ type 读回相同 — python='profile' go='profile'
- ✓ content 读回相同（日期归一） — python='---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: <date>\nconfirmed: <date>\n---\n\nwrite matrix memory body\n' go='---\nname: Write Matrix Memory\ndescription: write matrix probe\ntype: profile\nlearned: <date>\nconfirmed: <date>\n---\n\nwrite matrix memory body\n'

### 25. PUT `/api/memories/file` — 记忆文件-更新

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ author 为 owner — python='owner' go='owner'
- ✓ content 更新相同（日期归一） — python='---\nauthor: owner\nlearned: <date>\nconfirmed: <date>\n---\n\nwrite matrix memory body updated\n' go='---\nauthor: owner\nlearned: <date>\nconfirmed: <date>\n---\n\nwrite matrix memory body updated\n'

### 26. GET `/api/memories/file` — 记忆文件-更新后读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ content 读回包含更新正文 — python='---\nauthor: owner\nlearned: 2026-12-03\nconfirmed: 2026-12-03\n---\n\nwrite matrix memory body updated\n' go='---\nauthor: owner\nlearned: 2026-12-03\nconfirmed: 2026-12-03\n---\n\nwrite matrix memory body updated\n'

### 27. DELETE `/api/memories/file` — 记忆文件-删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ deleted 相同 — python='global/write-matrix-probe.md' go='global/write-matrix-probe.md'

### 28. GET `/api/memories/file` — 记忆文件-删除后读回 404

- Status: Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同 — python='Memory not found' go='Memory not found'

### 29. POST `/api/sessions` — 会话-创建

- Status: Python `201` / Go `201`
- ✓ 状态码为 201 — python=201 go=201
- ✓ session_id 非空 — python='session_20261203_000448_544df29a' go='session_20261203_000448_e3dfe9f6'
- ✓ queen_id 非空 — python='queen_growth' go='queen_growth'
- ✓ queen_phase 相同 — python='independent' go='independent'
- ✓ colony_id 同为 null — python=None go=None
- ✓ has_worker 同为 false — python=False go=False

### 30. GET `/api/sessions/{}` — 会话-创建后详情

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261203_000448_544df29a' go='session_20261203_000448_e3dfe9f6'
- ✓ queen_id 相同 — python='queen_growth' go='queen_growth'
- ✓ queen_phase 相同 — python='independent' go='independent'

### 31. PATCH `/api/sessions/{}/title` — 会话-标题更新

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261203_000448_544df29a' go='session_20261203_000448_e3dfe9f6'
- ✓ title 相同 — python='Write Matrix Session' go='Write Matrix Session'

### 32. GET `/api/sessions/history` — 会话-标题读回

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ history title 相同 — python='Write Matrix Session' go='Write Matrix Session'
- ✓ history live 为 true — python=True go=True

### 33. POST `/api/sessions/{}/triggers` — 触发器-创建

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ trigger_id 非空 — python='user-write-matrix-timer' go='user-write-matrix-timer'
- ✓ name 相同 — python='Write Matrix Timer' go='Write Matrix Timer'
- ✓ trigger_type 相同 — python='timer' go='timer'
- ✓ interval_minutes 为 60 — python=60 go=60

### 34. GET `/api/sessions/{}/triggers` — 触发器-创建后列表

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ 触发器数量为 1 — python=1 go=1
- ✓ enabled 为 true — python=True go=True
- ✓ task 相同 — python='write matrix probe' go='write matrix probe'

### 35. PATCH `/api/sessions/{}/triggers/{}` — 触发器-更新

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ trigger_id 回显 — python='user-write-matrix-timer' go='user-write-matrix-timer'
- ✓ task 更新相同 — python='write matrix probe updated' go='write matrix probe updated'
- ✓ interval_minutes 更新为 90 — python=90 go=90

### 36. GET `/api/sessions/{}/triggers` — 触发器-更新后列表

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ task 读回为 updated — python='write matrix probe updated' go='write matrix probe updated'
- ✓ interval 读回为 90 — python=90 go=90

### 37. POST `/api/sessions/{}/triggers/{}/deactivate` — 触发器-停用

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ status 为 deactivated — python='deactivated' go='deactivated'
- ✓ trigger_id 回显 — python='user-write-matrix-timer' go='user-write-matrix-timer'

### 38. GET `/api/sessions/{}/triggers` — 触发器-停用后列表

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ enabled 读回为 false — python=False go=False

### 39. POST `/api/sessions/{}/triggers/{}/deactivate` — 触发器-重复停用幂等

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ status 为 already_inactive — python='already_inactive' go='already_inactive'

### 40. POST `/api/sessions/{}/triggers/{}/activate` — 触发器-启用

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ status 为 activated — python='activated' go='activated'
- ✓ trigger_id 回显 — python='user-write-matrix-timer' go='user-write-matrix-timer'

### 41. GET `/api/sessions/{}/triggers` — 触发器-启用后列表

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ enabled 读回为 true — python=True go=True
- ✓ task 保持 updated — python='write matrix probe updated' go='write matrix probe updated'

### 42. POST `/api/sessions/{}/triggers/{}/activate` — 触发器-重复启用幂等

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ status 为 already_active — python='already_active' go='already_active'

### 43. DELETE `/api/sessions/{}` — 会话-删除

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261203_000448_544df29a' go='session_20261203_000448_e3dfe9f6'
- ✓ stopped 为 true — python=True go=True

### 44. GET `/api/sessions` — 会话-删除后 live 列表不再包含

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ live 列表不含已删会话 — python=False go=False

### 45. GET `/api/sessions/{}` — 会话-删除后详情转 cold

- Status: Python `200` / Go `200`
- ✓ 状态码为 200 — python=200 go=200
- ✓ session_id 回显 — python='session_20261203_000448_544df29a' go='session_20261203_000448_e3dfe9f6'
- ✓ live 为 false — python=False go=False
- ✓ cold 为 true — python=True go=True
- ✓ has_messages 为 true — python=True go=True

### 46. DELETE `/api/sessions/{}` — 会话-重复删除为 404

- Status: Python `404` / Go `404`
- ✓ 状态码为 404 — python=404 go=404
- ✓ error 相同（id 归一） — python="Session '<id>' not found" go="Session '<id>' not found"

## Reproduce

```bash
cd go_hive/go-hive
FRONTEND_DIR=/Users/mac/hive/core/frontend \
FRONTEND_DIST=/Users/mac/hive/core/frontend/dist \
SKIP_FRONTEND_BUILD=1 OUT=dist/hive-embed bash ../scripts/embed_ui.sh
cd ../..
uv run python go_hive/scripts/api_write_matrix.py --no-build
```

The script starts both servers on free local ports with throwaway
`HIVE_HOME` directories; `--keep` preserves the homes and logs for
inspection. Existing read checks live in `go_hive/scripts/api_parity.py`
and were not changed by this matrix.
