package tools

import (
	"context"
	"sync/atomic"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由历史缺陷 55b647ab #9（ExecuteTool 超时不取消执行器，工具继续
// 占住池位最长 600s）推导——任意超时与任意工具耗时组合：工具先完成则结果正常；超时先到
// 则结果标记错误、执行器的 ctx 被取消、池位在超时后立即可被下一次调用取得。
func TestPropertyExecuteToolTimeoutCancelsAndFreesThePool(t *testing.T) {
	t.Setenv(proptest.IterationsEnv, "40")
	previous := SharedToolPool()
	SetToolPool(NewToolPool(1, "hive-tool-property"))
	defer SetToolPool(previous)
	proptest.ForAll(t, func(g *proptest.Gen) {
		timeout := time.Duration(g.IntRange(5, 30)) * time.Millisecond
		toolTime := time.Duration(0)
		if g.Bool() {
			toolTime = timeout + time.Duration(g.IntRange(10, 40))*time.Millisecond
		} else if timeout >= 20*time.Millisecond && g.Bool() {
			toolTime = timeout - time.Duration(g.IntRange(10, 14))*time.Millisecond
		}
		var exited atomic.Bool
		slow := ExecutorFunc(func(ctx context.Context, toolUse ToolUse) (ToolResult, error) {
			select {
			case <-ctx.Done():
				exited.Store(true)
				return ToolResult{Content: "late"}, ctx.Err()
			case <-time.After(toolTime):
				return NewToolResult(toolUse.ID, "ok"), nil
			}
		})
		result, err := ExecuteTool(context.Background(), slow, testToolCall("slow", nil), timeout, nil)
		if err != nil {
			g.Fatalf("ExecuteTool returned err %v (timeout %s, tool %s)", err, timeout, toolTime)
		}
		if toolTime > timeout {
			if !result.IsError {
				g.Fatalf("timed-out tool (timeout %s, tool %s) was not flagged as an error: %+v", timeout, toolTime, result)
			}
			deadline := time.Now().Add(2 * time.Second)
			for !exited.Load() && time.Now().Before(deadline) {
				time.Sleep(time.Millisecond)
			}
			if !exited.Load() {
				g.Fatalf("executor still running %s after timeout %s", toolTime-timeout, timeout)
			}
		} else if result.IsError || result.Content != "ok" {
			g.Fatalf("tool finished in %s under timeout %s but result = %+v", toolTime, timeout, result)
		}
		quick := ExecutorFunc(func(ctx context.Context, toolUse ToolUse) (ToolResult, error) {
			return NewToolResult(toolUse.ID, "quick"), nil
		})
		second, err := ExecuteTool(context.Background(), quick, testToolCall("quick", nil), time.Second, nil)
		if err != nil || second.IsError || second.Content != "quick" {
			g.Fatalf("second call = %+v, %v; the timed-out call leaked its pool slot", second, err)
		}
	})
}
