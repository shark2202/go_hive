package sentinel

import (
	"fmt"
	"net/url"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-09（Telegram bot token 经 *url.Error 泄漏到
// 日志/错误）推导——任意文本与任意 token：非空 token 的每一处出现都必须被替换成
// [REDACTED]，其余字符原样保留；空 token 不改动文本。
func TestPropertyRedactSecretRemovesEveryOccurrence(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		secret := g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789:_-", 12)
		text := fmt.Sprintf("Get %q: %s | %s", "https://api.telegram.org/bot"+secret+"/sendMessage", g.String(), secret)
		if secret == "" {
			if got := redactSecret(text, secret); got != text {
				g.Fatalf("empty secret changed the text: %q -> %q", text, got)
			}
			return
		}
		got := redactSecret(text, secret)
		if strings.Contains(got, secret) {
			g.Fatalf("secret %q survived redaction: %q", secret, got)
		}
		occurrences := strings.Count(text, secret)
		if want := len(text) + occurrences*(len("[REDACTED]")-len(secret)); len(got) != want {
			g.Fatalf("redacted length = %d, want %d (%d occurrences)", len(got), want, occurrences)
		}
		if strings.Count(got, "[REDACTED]") != occurrences {
			g.Fatalf("redacted text has %d markers, want %d", strings.Count(got, "[REDACTED]"), occurrences)
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-09 推导的对照面——net/http 的 *url.Error
// 把带 token 的 URL 放进 Error()；经过 redactSecret 后错误文本里不得再出现 token。
func TestPropertyURLerrorNeverLeaksTokenAfterRedaction(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		token := g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789:_-", 16)
		if token == "" {
			return
		}
		target := &url.URL{Scheme: "https", Host: "api.telegram.org", Path: "/bot" + token + "/sendMessage"}
		err := &url.Error{Op: "Post", URL: target.String(), Err: fmt.Errorf("dial tcp: %s", g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789.: ", 12))}
		message := redactSecret(err.Error(), token)
		if strings.Contains(message, token) || strings.Contains(message, url.PathEscape(token)) {
			g.Fatalf("token %q leaked through url.Error: %q", token, message)
		}
	})
}
