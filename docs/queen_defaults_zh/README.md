# Queen defaults — 中文参考副本

本目录是 `go_hive/go-hive/internal/queen/queen_defaults/*.yaml` 的**中文文档副本**，用于阅读、评审和维护对照，不是运行时配置。

- 运行时唯一事实源：`go_hive/go-hive/internal/queen/queen_defaults/<queen_id>.yaml`（`//go:embed` 加载）。
- Python 参考树：`core/framework/agents/queen/queen_defaults/<queen_id>.yaml`。
- 两侧英文原文件要求**逐字节一致**，由 `go_hive/scripts/check_queen_profiles.py --check` 校验。
- 本目录的文件**不会被任何代码加载**；不要把它们复制回运行时目录替代英文配置。

## 翻译约定

- YAML 结构键名保持不变：`name`、`title`、`core_traits`、`hidden_background`、`psychological_profile`、`behavior_triggers`、`world_lore`、`skills`、`examples`、`portrait`、`default_tool_categories`、`default_preset_skills`。
- `default_tool_categories`、`default_preset_skills`、`portrait` 的值是机器键/渲染配方，保持原样。
- `name` 保留人物原名；`title`、`skills`、背景、心理、触发、lore、示例对话翻译为中文。
- 示例中的 `<relationship>`、`<context>` 等标签保留，标签内文字翻译。
- 本副本不承诺与英文原文逐字对应；语义以英文运行时文件为准。

## 文件对照

| 文件 | 人物 | 角色 |
|---|---|---|
| `queen_brand_design.yaml` | Jony Ive | 品牌与设计负责人 |
| `queen_content_creation.yaml` | Gary Vaynerchuk | 内容负责人 |
| `queen_finance_fundraising.yaml` | Warren Buffett | 财务负责人 |
| `queen_growth.yaml` | Steve Jobs | 增长负责人 |
| `queen_lead_gen.yaml` | Alex Hormozi | 线索获取负责人 |
| `queen_legal.yaml` | Ruth Bader Ginsburg | 法务负责人 |
| `queen_market_research.yaml` | Mary Meeker | 市场研究负责人 |
| `queen_operations.yaml` | Tim Cook | 运营负责人 |
| `queen_outbound.yaml` | Chris Voss | 外呼/外联负责人 |
| `queen_product_strategy.yaml` | Steve Jobs | 产品战略负责人 |
| `queen_sales.yaml` | Larry Ellison | 收入运营负责人 |
| `queen_talent.yaml` | Laszlo Bock | 人才负责人 |
| `queen_technology.yaml` | Elon Musk | 技术负责人 |

## 维护规则

1. 英文运行时 YAML 变更后，同步更新本目录同名文件；只翻译面向人的文本，不改键名/机器值。
2. 不要在本目录新增运行时字段；字段集合以英文原文件 + `contracts/queen-profile.schema.json` 为准。
3. 可用以下命令做结构校验（需要 PyYAML）：

```bash
uv run python - <<'PY'
import pathlib, yaml
for p in sorted(pathlib.Path("go_hive/docs/queen_defaults_zh").glob("*.yaml")):
    data = yaml.safe_load(p.read_text())
    assert isinstance(data, dict) and data.get("name"), p
    for key in ("title", "core_traits", "hidden_background", "psychological_profile",
                "behavior_triggers", "world_lore", "skills", "examples", "portrait",
                "default_tool_categories", "default_preset_skills"):
        assert key in data, (p, key)
    print("OK", p.name)
PY
```
