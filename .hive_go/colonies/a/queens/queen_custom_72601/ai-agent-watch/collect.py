#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI Agent 资讯采集器：多源抓取 -> 关键词过滤 -> 链接去重 -> 输出新增条目。

用法: python3 collect.py [--all] [--max-age-hours N]
  默认只输出「本次新增」且发布时间在 N 小时内(默认 48)的条目。
  --all 忽略时间窗(仍去重)，用于首次建立基线。
账本: seen.json 与脚本同目录。输出: new_items.json 与同目录。
"""
import json, os, re, sys, time, hashlib, urllib.request, urllib.error
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
SEEN = os.path.join(HERE, "seen.json")
OUT = os.path.join(HERE, "new_items.json")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

# AI 相关关键词。命中标题即收。
KW_EN = ["ai agent", "ai agents", "agentic", "autonomous agent", "multi-agent", "llm",
         "large language model", "gpt", "chatgpt", "claude", "gemini", "openai", "anthropic",
         "deepseek", "qwen", "llama", "mistral", "copilot", "mcp", "model context protocol",
         "rag", "function calling", "tool use", "reasoning model", "diffusion", "transformer"]
KW_ZH = ["智能体", "大模型", "人工智能", "多模态", "推理模型", "开源模型", "对话机器人",
         "生成式", "算力", "微调", "提示词", "向量检索", "具身智能", "端侧模型"]
KW = KW_EN + KW_ZH

SOURCES = [
    # (name, lang, kind, url_or_query)
    ("Hacker News", "en", "hn", "AI agent"),
    ("Hacker News", "en", "hn", "LLM"),
    ("GitHub", "en", "github", ""),
    ("arXiv cs.AI", "en", "arxiv", "cat:cs.AI"),
    ("arXiv cs.MA", "en", "arxiv", "cat:cs.MA"),
    ("TechCrunch", "en", "rss", "https://techcrunch.com/category/artificial-intelligence/feed/"),
    ("Simon Willison", "en", "rss", "https://simonwillison.net/atom/everything/"),
    ("OpenAI Blog", "en", "rss", "https://openai.com/blog/rss.xml"),
    ("InfoQ 中文", "zh", "rss", "https://www.infoq.cn/feed"),
    ("IT之家", "zh", "rss", "https://www.ithome.com/rss/"),
    ("爱范儿", "zh", "rss", "https://www.ifanr.com/feed"),
    ("少数派", "zh", "rss", "https://sspai.com/feed"),
]

def get(url, timeout=15):
    """先走 urllib；被拒或握手失败时退回 curl（部分站点只接受 curl 的握手）。"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except Exception as first:
        import subprocess
        try:
            out = subprocess.run(
                ["curl", "-sL", "-m", str(timeout), "-A", UA, url],
                capture_output=True, timeout=timeout + 5)
            if out.returncode == 0 and out.stdout:
                return out.stdout
        except Exception:
            pass
        raise first

def norm_link(u):
    if not u: return ""
    u = re.split(r"[?#]", u.strip())[0].rstrip("/")
    return u

def key_of(link, title):
    if link: return hashlib.sha1(link.encode("utf-8")).hexdigest()[:16]
    return hashlib.sha1(title.encode("utf-8")).hexdigest()[:16]

def hit(text):
    if not text: return False
    t = text.lower()
    return any(k.lower() in t for k in KW)

def parse_feed(raw):
    """返回 [(title, link, published_dt_or_None, summary)]，兼容 RSS 与 Atom。"""
    out = []
    try:
        root = ET.fromstring(raw)
    except Exception:
        return out
    def txt(el, tags):
        for t in tags:
            e = el.find(t)
            if e is not None and (e.text or "").strip():
                return e.text.strip()
        return ""
    for item in root.iter():
        tag = item.tag.split("}")[-1]
        if tag not in ("item", "entry"): continue
        title = txt(item, ["title", "{http://www.w3.org/2005/Atom}title"])
        link = ""
        for ln in item:
            if ln.tag.split("}")[-1] == "link":
                link = (ln.get("href") or ln.text or "").strip()
                if link: break
        pub = txt(item, ["pubDate", "{http://www.w3.org/2005/Atom}updated",
                         "{http://www.w3.org/2005/Atom}published", "published", "updated",
                         "{http://purl.org/dc/elements/1.1/}date"])
        summ = txt(item, ["description", "{http://www.w3.org/2005/Atom}summary", "summary"])
        dt = None
        if pub:
            try:
                dt = parsedate_to_datetime(pub)
            except Exception:
                try:
                    dt = datetime.fromisoformat(pub.replace("Z", "+00:00"))
                except Exception:
                    dt = None
            if dt and dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        if title or link:
            out.append((title, link, dt, summ))
    return out

def fetch_rss(url):
    return parse_feed(get(url))

def fetch_hn(q):
    url = ("https://hn.algolia.com/api/v1/search_by_date?query=%s&tags=story&hitsPerPage=30"
           % urllib.parse.quote(q))
    data = json.loads(get(url))
    out = []
    for h in data.get("hits", []):
        title = h.get("title") or ""
        link = h.get("url") or "https://news.ycombinator.com/item?id=%s" % h.get("objectID", "")
        ts = h.get("created_at")
        dt = None
        if ts:
            try: dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            except Exception: pass
        out.append((title, link, dt, ""))
    return out

def fetch_arxiv(cat):
    url = ("https://export.arxiv.org/api/query?search_query=%s"
           "&sortBy=submittedDate&sortOrder=descending&max_results=25" % cat.replace(":", "%3A"))
    return parse_feed(get(url))

def fetch_github():
    since = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%d")
    url = ("https://api.github.com/search/repositories"
           "?q=agent+created:>{}&sort=stars&order=desc&per_page=20").format(since)
    data = json.loads(get(url))
    out = []
    for r in data.get("items", []):
        out.append((r.get("full_name", "") + " — " + (r.get("description") or ""),
                    r.get("html_url", ""), None, ""))
    return out

def main():
    args = sys.argv[1:]
    all_mode = "--all" in args
    max_age = 48
    if "--max-age-hours" in args:
        max_age = int(args[args.index("--max-age-hours") + 1])
    seen = {}
    if os.path.exists(SEEN):
        try:
            with open(SEEN, "r", encoding="utf-8") as f:
                seen = json.load(f)
        except Exception:
            seen = {}
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=max_age)
    new_items, errors, fetched = [], [], 0
    for name, lang, kind, arg in SOURCES:
        try:
            if kind == "rss":   items = fetch_rss(arg)
            elif kind == "hn":  items = fetch_hn(arg)
            elif kind == "arxiv": items = fetch_arxiv(arg)
            elif kind == "github": items = fetch_github()
            else: items = []
        except Exception as e:
            errors.append("%s(%s): %s" % (name, arg or kind, type(e).__name__))
            continue
        fetched += len(items)
        for title, link, dt, summ in items:
            link = norm_link(link)
            if not title: continue
            if not hit(title + " " + summ[:200]): continue
            k = key_of(link, title)
            if k in seen: continue
            if not all_mode and dt and dt < cutoff: continue
            new_items.append({
                "key": k, "title": title.strip(), "link": link,
                "source": name, "lang": lang,
                "published": dt.isoformat() if dt else None,
            })
            seen[k] = now.isoformat()
    # 账本瘦身：超过 45 天的记录清掉
    horizon = (now - timedelta(days=45)).isoformat()
    seen = {k: v for k, v in seen.items() if v >= horizon}
    with open(SEEN, "w", encoding="utf-8") as f:
        json.dump(seen, f, ensure_ascii=False)
    # 同一轮内按标题再兜一层重复
    uniq, keys = [], set()
    for it in new_items:
        tk = hashlib.sha1(it["title"].encode("utf-8")).hexdigest()[:16]
        if tk in keys: continue
        keys.add(tk); uniq.append(it)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"generated_at": now.isoformat(), "count": len(uniq),
                   "errors": errors, "items": uniq}, f, ensure_ascii=False, indent=1)
    line = "%s fetched=%d new=%d errors=%d ledger=%d%s" % (
        now.isoformat(timespec="seconds"), fetched, len(uniq), len(errors), len(seen),
        (" errs=" + ",".join(errors)) if errors else "")
    with open(os.path.join(HERE, "runs.log"), "a", encoding="utf-8") as lf:
        lf.write(line + "\n")
    print(line)
    if errors:
        print("ERR: " + "; ".join(errors))

if __name__ == "__main__":
    main()
