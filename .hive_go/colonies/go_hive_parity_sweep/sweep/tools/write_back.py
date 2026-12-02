import json,sqlite3
DB="/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/tracker/tracker.db"
ev=json.load(open("evidence_backfill2.json"))
db=sqlite3.connect(DB)
n=0
for uid,e in ev.items():
    db.execute("UPDATE analysis_units SET evidence=?, updated_at=datetime('now') WHERE unit_id=?",(e,uid)); n+=1
# 修正把 create_queen 错记成 EnsureDefaultQueens 的 notes
FIX=[
 ("go:internal_server/chat","create_queen→queen.EnsureDefaultQueens",
  "create_queen→server/routes_queens.go:253 createQueenProfile（入口 routes_queens.go:234，注解指 framework/agents/queen/queen_profiles.py::create_queen_profile）"),
 ("go:internal_server/session","create_queen→queen.EnsureDefaultQueens",
  "create_queen→server/routes_queens.go:253 createQueenProfile"),
]
for uid,bad,good in FIX:
    r=db.execute("SELECT notes FROM analysis_units WHERE unit_id=?",(uid,)).fetchone()
    if r and bad in (r[0] or ""):
        db.execute("UPDATE analysis_units SET notes=?, updated_at=datetime('now') WHERE unit_id=?",(r[0].replace(bad,good),uid))
        print("fixed notes:",uid)
db.commit()
print("evidence 写入:",n)
print("剩余空 evidence:",db.execute("SELECT COUNT(*) FROM analysis_units WHERE evidence IS NULL OR evidence=''").fetchone()[0])
for row in db.execute("SELECT side,verdict,COUNT(*),SUM(lines) FROM analysis_units GROUP BY side,verdict ORDER BY side,4 DESC"): print(row)
