
### 20.4 事件总线的三个硬约束

`host/event_bus.py` 有 1,498 行，`EventBus` 定义在 764 行。投递路径上有三个不可协商的约束。

- `_HANDLER_TIMEOUT_SECONDS: float = 15.0`（event_bus.py:908）。每个 handler 单独计时，超时即取消。
- `asyncio.Semaphore(max_concurrent_handlers)`（event_bus.py:434）。总并发有上限，超出的 handler 在信号量上排队。
- `_execute_handlers`（event_bus.py:915）内每个 handler 走 `asyncio.wait_for(handler(event), timeout=self._HANDLER_TIMEOUT_SECONDS)`（event_bus.py:922），超时分支（event_bus.py:929）只记日志，不重投。

三条合起来定性：事件总线是**有界并发、单次投递、失败不补偿**的。一个 handler 若在事件处理里做同步阻塞调用（同步文件 I/O、`requests`、阻塞锁），十五秒后它会被取消，事件就此丢失，而 publish 侧早已返回成功。这是 `host` 最容易被忽略的失败模式，也是 `host` 只有 `test_event_bus.py` 一个测试文件时最该补的用例。

`wait_for_event(timeout)`（event_bus.py:2049）提供另一条路径：按条件等待事件到达，内部是 `asyncio.wait_for(event_received.wait(), timeout=timeout)`（event_bus.py:2087）。超时返回 `None` 而不是抛异常，因此每个调用点都必须自己处理 `None`，漏判会表现为「等到空事件继续往下走」。

### 20.5 stream 与持久化的耦合点

`host/stream_runtime.py` 是 `storage` 与 `server` 之间唯一的写入口，三行代码定性了整条链路：

- 135 行是缓存命中判断，先读内存。
- 168 行 `asyncio.create_task(self._save_run(...))` 是 fire-and-forget，持久化不阻塞推送，任务句柄不留引用。
- 172 行写 `_runs[execution_id]`，175 行 `await self._storage.save_run(run)`。

由此得出一个必须遵守的前提：「内存已更新、磁盘尚未落」是正常且已存在的窗口。任何假设「收到 stream 事件时磁盘上已有对应 run」的逻辑都是错的。反过来，fire-and-forget 的任务若在进程退出时未完成会静默丢失，这正是 §13 `ConcurrentStorage` 需要批量写队列与 `clear_cache()` 的原因。

### 20.6 max_iterations 的硬边界位置

轮次上限不是一处判断，而是贯穿调度链的一组复用点：`colony_runtime.py` 的 63、69、80、105、114、115、119 行负责配置读取与默认值，1447 行与 1862 行在调度时判断，1965 与 1966 行在 worker 侧计数，2077 行做收尾判定。默认三次，queen 在 spawn 时可按白名单与区间覆盖。

因此「worker 跑不完」有两种完全不同的原因，必须分开看：配额给小了，这是可调参数；或者 worker 跑到第三轮仍没有可交付物，这是任务切分问题，调参数无用。

这条界线也决定了并行方案何时成立：只有「任务可独立切分，且单个任务三轮内能完成」时，加 worker 才提速；否则只是把不收敛的任务复制多份。
