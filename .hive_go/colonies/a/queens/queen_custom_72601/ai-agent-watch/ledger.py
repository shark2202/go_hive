#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""去重账本 + 判定记录。只做记账，不抓任何网页。

输入: 一个 JSON 数组文件, 元素形如
  {"title": "...", "link": "...", "source": "...", "verdict": "keep"|"drop"}
verdict 可缺省(缺省即不记判定, 只记账)。

输出: 打印本次真正新增(账本里没有过)的条目, 以 JSON 数组形式; 同时把它们记进 ledger.json。
      若条目带 verdict, 同时把一条判定记录追加进 verdicts.jsonl (供日报使用)。
      verdicts.jsonl 每条: {"ts": UTC ISO, "day": 本地(CST)日期, "verdict", "title", "link", "source"}

用法:
  python3 ledger.py --in /tmp/cand.json          # 过滤、记账、记判定
  python3 ledger.py --in /tmp/cand.json --dry   # 只过滤, 不记账
  python3 ledger.py --stat                      # 看账本规模
  python3 ledger.py --reset                     # 清空账本(不动 verdicts.jsonl)

去重键: ①标题归一化后的 sha1 前 16 位; ②链接(去 query 与末尾斜杠);
③近重合标题(一方是另一方的前缀, 且较短者 >= 12 字)。
三种任一命中即视为同一条。
"""
import json, os, re, sys, hashlib, unicodedata
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.join(HERE, "ledger.json")
VERDICTS = os.path.join(HERE, "verdicts.jsonl")
KEEP_DAYS = 60
CST = timezone(timedelta(hours=8))


def norm_title(t):
    t = unicodedata.normalize("NFKC", t or "").lower()
    t = re.sub(r"[\s\u3000]+", "", t)
    t = re.sub(r"[^\w\u4e00-\u9fff]+", "", t)
    return t


def key_of(title):
    return hashlib.sha1(norm_title(title).encode("utf-8")).hexdigest()[:16]


def norm_link(u):
    u = (u or "").strip().split("?")[0]
    return u.rstrip("/")


def near_dup(nt, seen_titles):
    for t in seen_titles:
        short, long_ = (nt, t) if len(nt) <= len(t) else (t, nt)
        if len(short) >= 12 and long_.startswith(short):
            return True
    return False


def load():
    if not os.path.exists(LEDGER):
        return {}
    try:
        with open(LEDGER, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save(d):
    now = datetime.now(timezone.utc)
    horizon = (now - timedelta(days=KEEP_DAYS)).isoformat()
    d = {k: v for k, v in d.items() if v.get("first_seen", "") >= horizon}
    tmp = LEDGER + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=0)
    os.replace(tmp, LEDGER)


def append_verdicts(rows):
    if not rows:
        return
    with open(VERDICTS, "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():
    args = sys.argv[1:]
    if "--stat" in args:
        d = load()
        n_v = 0
        if os.path.exists(VERDICTS):
            with open(VERDICTS, "r", encoding="utf-8") as f:
                n_v = sum(1 for line in f if line.strip())
        print("ledger entries: %d, verdict lines: %d" % (len(d), n_v))
        return
    if "--reset" in args:
        save({})
        print("ledger reset")
        return
    path = None
    if "--in" in args:
        path = args[args.index("--in") + 1]
    elif args and not args[0].startswith("-"):
        path = args[0]
    if not path:
        print("usage: ledger.py --in candidates.json [--dry]", file=sys.stderr)
        sys.exit(2)

    with open(path, "r", encoding="utf-8") as f:
        cands = json.load(f)
    if not isinstance(cands, list):
        print("input must be a JSON array", file=sys.stderr)
        sys.exit(2)

    dry = "--dry" in args
    ledger = load()
    seen_links = {norm_link(v.get("link")) for v in ledger.values() if v.get("link")}
    seen_titles = [norm_title(v.get("title")) for v in ledger.values() if v.get("title")]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    day = datetime.now(CST).strftime("%Y-%m-%d")
    new, vrows = [], []
    for c in cands:
        title = (c.get("title") or "").strip()
        if not title:
            continue
        k = key_of(title)
        lk = norm_link(c.get("link"))
        if k in ledger:
            continue
        if lk and lk in seen_links:
            continue
        nt = norm_title(title)
        if near_dup(nt, seen_titles):
            continue
        entry = {"title": title,
                 "link": (c.get("link") or "").strip(),
                 "source": (c.get("source") or "").strip(),
                 "first_seen": now}
        verdict = (c.get("verdict") or "").strip().lower()
        if verdict in ("keep", "drop"):
            entry["verdict"] = verdict
            vrows.append({"ts": now, "day": day, "verdict": verdict,
                          "title": title, "link": entry["link"],
                          "source": entry["source"]})
        new.append(entry)
        if not dry:
            ledger[k] = entry
            if lk:
                seen_links.add(lk)
            seen_titles.append(nt)
    if not dry:
        save(ledger)
        append_verdicts(vrows)
    keeps = sum(1 for r in vrows if r["verdict"] == "keep")
    print(json.dumps({"count": len(new), "keeps": keeps, "items": new},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
