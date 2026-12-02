---
name: hive-timegov-sampler
description: go_hive/TIME_EVENTS.csv is written every 5 minutes by a long-running timegov_record.sh sampler — so it is permanently dirty in git status, and one diff shows days of backlog
type: environment
author: reflection
learned: 2026-11-27
confirmed: 2026-11-27
---

`go_hive/TIME_EVENTS.csv` 在 `git status` 里长期是脏的，这不是谁忘了 commit。

- 写它的是 `go_hive/scripts/timegov_record.sh`：一个 `while true` 常驻采样器，约每 300 秒追加一行，内容是五个事实字段（时间、HEAD 短哈希、路由数、测试数、脏工作树数），脚本自己注明"只采样事实，不解释、不修改任何代码"。
- 它由 `PPID 1` 常驻，已连续运行数天。想确认就 `ps` 找它，比猜可靠。
- 一次 `git diff` 冒出几百行不算异常：git 里存的版本可能停在两天前，而采样器一直在往后写，diff 把两天积压一次性摊开。
- 文件 mtime 落在你干活的时间窗内，**不代表是你写的**。先查是不是这个采样器在按节拍追加，再下结论（见 `queen-workspace-hygiene`）。
- 一个有意思的实现细节：脚本用 15 秒粒度的短睡眠累加而非 `sleep 300`，因为系统休眠会冻结长睡眠，唤醒后要等满一个周期才补采。
