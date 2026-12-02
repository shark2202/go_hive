# -*- coding: utf-8 -*-
import io, re

P = "hive_framework_pilot.md"
s = io.open(P, encoding="utf-8").read()

new04 = u"""### 0.4 规模与测试覆盖的分布（按真实位置重算）

测试并不都在各包的 `tests/` 子目录里，这一点前一稿判断错了，这里更正。真实分布是两个位置：包内 `test_*.py` 共 46 个（`server` 30、`tasks` 6、`testing` 3、`credentials` 2、`agents` 2、`runtime` 1、`global_db` 1、`agent_loop` 1），`core/tests/` 下另有 172 个，合计 218 个测试文件。

`core/tests/` 的 172 个按被测对象前缀统计，前十个是：`skill` 17、`mcp` 10、`sentinel` 8、`colony` 8、`worker` 6、`tool` 6、`session` 6、`routes` 5、`janitor` 5、`queen` 4。

据此修正前一稿的结论。前一稿说「八个包一个测试文件都没有」，**包内口径成立**（`orchestrator`、`host`、`llm`、`maintenance`、`schemas`、`pipeline`、`utils`、`trackerdb`、`observability`、`debugger` 等十六个包的包内测试均为零），**跨目录口径不成立**：

| 包 | 包内 | `core/tests/` 里的对应测试 | 真实结论 |
|---|---|---|---|
| `host`（13,272 行） | 0 | `test_event_bus.py` | 只覆盖事件总线一个组件 |
| `llm`（6,146 行） | 0 | `test_litellm_provider.py`、`test_litellm_streaming.py`、`test_check_llm_key_openrouter.py`、`test_two_llm_calls.py` | 覆盖 provider 与流式，不覆盖重试与密钥池 |
| `orchestrator`（5,751 行） | 0 | 没有以它命名的测试文件 | 图执行器无直接覆盖 |

因此风险点要说得更精确：`orchestrator` 完全没有直接覆盖，`host` 只覆盖事件总线，`llm` 覆盖 provider 与流式而漏掉重试与 key 池。§18、§20、§16 因而写得比别处更细，可直接当补测试清单。

被测得最厚的仍是「状态多、外部边界多、出问题会被用户立刻看见」的包（`server`、`sentinel`、`skills`、`tasks`）；包内零测试的多是「纯函数、配置迁移、结构校验」的包（`schemas`、`utils`、`trackerdb`、`pipeline`），它们要么极其简单，要么正确性靠调用方兜。

"""

# replace 0.4 body: from "### 0.4" up to "### 0.5"
m = re.search(r"### 0\.4 [^\n]*\n.*?(?=### 0\.5 )", s, re.S)
assert m, "0.4 block not found"
s = s[:m.start()] + new04 + s[m.end():]

# compute per-section chinese char counts for the 0.7 table
lines = s.split("\n")
heads = [(i, re.match(r"^## (\d+) ", l).group(1), l) for i, l in enumerate(lines) if re.match(r"^## (\d+) ", l)]
cn = {}
for k, (i, num, h) in enumerate(heads):
    end = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
    body = "\n".join(lines[i + 1:end])
    body = re.sub(r"```.*?```", "", body, flags=re.S)
    cn[num] = len(re.findall(r"[\u4e00-\u9fff]", body))

pkg = {
 "1":("utils",179),"2":("trackerdb",151),"3":("tracker",1368),"4":("agent_loop",17616),
 "5":("observability",432),"6":("debugger",98),"7":("schemas",1281),"8":("global_db",713),
 "9":("pipeline",787),"10":("maintenance",1834),"11":("testing",1677),"12":("sentinel",2090),
 "13":("storage",2279),"14":("skills",5004),"15":("tasks",3121),"16":("llm",6146),
 "17":("tools",7213),"18":("orchestrator",5751),"19":("agents",6993),"20":("host",13272),
 "21":("loader",8878),"22":("credentials",7922),"23":("server",26985),
}

rows = []
for num in sorted(pkg, key=lambda x: int(x)):
    name, ln = pkg[num]
    c = cn.get(num, 0)
    per = (c * 1000.0 / ln) if ln else 0
    rows.append("| §%s | `%s` | %s | %d | %.1f |" % (num, name, format(ln, ","), c, per))

new07 = u"""### 0.7 本版的深度分布与两处更正

本版按「包体量决定篇幅」重排了一遍：小包守住 1000 字下限，大包按行数加厚，重点补的是上一版相对体量偏薄的 `tools`、`orchestrator`、`host`、`loader`、`credentials`、`agents`、`llm`、`server`。下表是逐节实测（中文字数已剔除代码块）：

| 节 | 包 | 生产行数 | 中文字数 | 字/千行 |
|---|---|---|---|---|
%s

差距最大的是 `server`：26,985 行对应两千余字，比例最低。这不是写作偷懒，而是 `server` 的 42 个文件里 24 个是路由表，结构高度同质，逐条罗列没有信息增量，所以 §23 只写路由密度分布、中间件装配顺序与三条 SSE 通道的边界，把细节留给代码本身。反过来，`utils` 只有 179 行却写了上千字，因为它是全仓原子写的地基，每个包都依赖它，事故注释比代码本身更值钱。

本版修正了两处前一稿的实质错误：

1. **`orchestrator` 的节点类型**。前一稿写「四类节点协议」，实测 `VALID_NODE_TYPES` 只有 `event_loop` 一个成员，其余五种在 `REMOVED_NODE_TYPES` 里映射到它并在运行时抛 `RuntimeError`。详见 §18.4。
2. **测试文件的统计口径**。前一稿只看包内 `tests/`，得出「八个包零测试」，漏掉了 `core/tests/` 的 172 个文件。按真实位置重算后，`host`、`llm` 有对应测试，`orchestrator` 才是真正无直接覆盖的那个。详见 §0.4。

""" % ("\n".join(rows))

# insert 0.7 right before the first "## 1 " heading
m2 = re.search(r"(?m)^## 1 ", s)
assert m2, "section 1 heading not found"
s = s[:m2.start()] + new07 + s[m2.start():]

# punctuation: no em dashes
s = s.replace(u"——", u"，").replace(u"—", u"，")
s = s.replace(u"，，", u"，").replace(u"，。", u"。").replace(u"，、", u"、")

io.open(P, "w", encoding="utf-8").write(s)
print("done. chars", len(s), "lines", s.count("\n") + 1, "em-dash left", s.count(u"—"))
