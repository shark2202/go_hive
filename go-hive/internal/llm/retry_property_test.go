package llm

import (
	"context"
	"errors"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由历史缺陷 55b647ab #11（LLM 重试在 ctx 取消后仍睡眠退避，最长
// 120s 不可中断）推导——任意应答脚本（429 / 5xx / 成功）、任意取消时机、任意重试预算：
// 取消之后不得再调用传输层，也不得再进入退避睡眠；调用次数不超过预算 +1；取消发生在
// 首次调用前时直接返回 context.Canceled。
func TestPropertyRetryLoopStopsAtCancellation(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		script := make([]completionAttempt, g.IntRange(1, 5))
		for i := range script {
			switch g.IntRange(0, 2) {
			case 0:
				script[i] = completionAttempt{err: &ProviderError{StatusCode: 429, Headers: map[string]string{"retry-after": "120"}}}
			case 1:
				script[i] = completionAttempt{err: &ProviderError{StatusCode: 503}}
			default:
				script[i] = completionAttempt{reply: CompletionResponse{Content: "ok"}}
			}
		}
		cancelAfter := g.IntRange(0, len(script))
		retries := g.IntRange(0, 3)
		var sleeps []time.Duration
		calls := 0
		ctx, cancel := context.WithCancel(context.Background())
		defer cancel()
		provider := &Provider{
			Model:     "gpt-4o-mini",
			SleepFunc: recordingSleep(&sleeps),
			Call: func(context.Context, map[string]any) (CompletionResponse, error) {
				calls++
				if calls == cancelAfter {
					cancel()
				}
				if calls > len(script) {
					return CompletionResponse{}, errors.New("unexpected extra completion call")
				}
				return script[calls-1].reply, script[calls-1].err
			},
		}
		if cancelAfter == 0 {
			cancel()
		}
		start := time.Now()
		_, err := provider.Complete(ctx, []map[string]any{{"role": "user", "content": "hi"}}, CompleteOptions{MaxRetries: &retries})
		if elapsed := time.Since(start); elapsed > 500*time.Millisecond {
			g.Fatalf("Complete took %s after cancellation; the retry loop slept", elapsed)
		}
		if calls > retries+1 {
			g.Fatalf("calls = %d exceed the budget of %d retries", calls, retries)
		}
		if len(sleeps) > max(calls-1, 0) {
			g.Fatalf("sleeps = %v without a preceding transport call (calls %d)", sleeps, calls)
		}
		if cancelled := cancelAfter <= calls; cancelled {
			if limit := max(cancelAfter-1, 0); len(sleeps) > limit {
				g.Fatalf("slept %v after the caller cancelled on call %d", sleeps, cancelAfter)
			}
		}
		if cancelAfter == 0 {
			if calls != 0 || len(sleeps) != 0 || !errors.Is(err, context.Canceled) {
				g.Fatalf("pre-cancelled context: calls %d, sleeps %v, err %v", calls, sleeps, err)
			}
			return
		}
		if err != nil && calls >= cancelAfter && !errors.Is(err, context.Canceled) && !errors.Is(err, script[calls-1].err) {
			g.Fatalf("err = %v after cancelling on call %d; want context.Canceled or the transport error %v", err, cancelAfter, script[calls-1].err)
		}
	})
}
