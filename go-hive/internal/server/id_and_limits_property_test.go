package server

import (
	"bytes"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"reflect"
	"regexp"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
	"github.com/shark2202/go_hive/go-hive/internal/server/routescoloniesimport"
)

func propInside(root, target string) bool {
	rel, err := filepath.Rel(root, target)
	if err != nil {
		return false
	}
	return rel != "." && rel != ".." && !strings.HasPrefix(rel, ".."+string(filepath.Separator))
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-07 / W5-SEC-13（会话目录解析缺少统一校验，
// history 删除/打开 fallback 绕过）推导——任何被 validSessionDirID 接受的 ID 都是
// sessions 根目录下的直接子节点；分隔符、NUL、点段、空值、超长一律拒绝。
func TestPropertyValidSessionDirIDConfinesAcceptedIDs(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		id := g.OneOf(g.Path(), g.String(), g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_-.", 40))
		root := filepath.Join(g.OneOf("/", "/tmp", "/Users/x/.hive_go/queens/default"), "sessions")
		hostile := id == "" || len(id) > 255 || id == "." || id == ".." || strings.ContainsAny(id, "/\\\x00")
		accepted := validSessionDirID(id)
		if accepted == hostile {
			g.Fatalf("validSessionDirID(%q) = %v, hostile = %v", id, accepted, hostile)
		}
		if accepted && !propInside(root, filepath.Join(root, id)) {
			g.Fatalf("accepted id %q escapes %q", id, root)
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-14 / 2f73da94（colony_id 校验与 400 分支）
// 推导——colony 名字校验必须与 slug 规范 [a-z0-9_]+ 完全一致：段校验、路由校验和
// 包内包装三者对任意输入给出相同的接受/拒绝判定，长度上限 64。
func TestPropertyColonyNameValidatorsAgreeWithSlugSpec(t *testing.T) {
	slug := regexp.MustCompile(`^[a-z0-9_]+$`)
	proptest.ForAll(t, func(g *proptest.Gen) {
		name := g.OneOf(g.Path(), g.String(), g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_ABC-.", 70))
		spec := slug.MatchString(name)
		if routescoloniesimport.ValidColonyNameSegment(name) != spec {
			g.Fatalf("ValidColonyNameSegment(%q) disagrees with the slug spec (spec=%v)", name, spec)
		}
		routeErr := validateColonyName(name)
		if (routeErr == "") != (spec && len(name) <= 64) {
			g.Fatalf("validateColonyName(%q) = %q; spec accepts %v (len %d)", name, routeErr, spec, len(name))
		}
		if routeErr == "" && !validColonyNameSegment(name) {
			g.Fatalf("route accepted %q but the segment check rejects it", name)
		}
		if spec && len(name) > 64 && !strings.Contains(routeErr, "64") {
			g.Fatalf("overlong slug %q should report the length limit, got %q", name, routeErr)
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-10 / 80368aa9（请求体无上限）推导——
// 读取器对任意 limit 与任意体积的 body 必须在边界上精确：不超过 limit 原样返回，
// 超过一字节即报 errBodyTooLarge 且不返回半截数据。
func TestPropertyLimitedBodyReaderIsExactAtTheBoundary(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		limit := g.IntRange(0, 64)
		size := g.IntRange(0, 70)
		body := make([]byte, size)
		for i := range body {
			body[i] = byte(g.IntRange(0, 255))
		}
		request := httptest.NewRequest(http.MethodPost, "/", bytes.NewReader(body))
		got, err := readLimitedBody(request, int64(limit))
		if int64(size) <= int64(limit) {
			if err != nil || !bytes.Equal(got, body) {
				g.Fatalf("size %d <= limit %d: got %d bytes, err %v", size, limit, len(got), err)
			}
			return
		}
		if err != errBodyTooLarge || got != nil {
			g.Fatalf("size %d > limit %d: got %d bytes, err %v; want errBodyTooLarge", size, limit, len(got), err)
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 80368aa9（任务路由请求体无上限）推导——任务体
// 读取器对任意体积的 body：超过上限必须报 errBodyTooLarge，不超过上限绝不因体积报错。
func TestPropertyTaskBodyReaderRejectsOnlyOversizedBodies(t *testing.T) {
	t.Setenv(proptest.IterationsEnv, "8")
	proptest.ForAll(t, func(g *proptest.Gen) {
		size := int(maxJSONBodyBytes) + g.IntRange(-2, 2)
		body := bytes.Repeat([]byte(" "), size)
		if g.Bool() && size > 0 {
			copy(body, []byte(`{"task_ids":[1,2,3]}`))
		}
		request := httptest.NewRequest(http.MethodPost, "/api/sessions/s/tasks/unarchive", bytes.NewReader(body))
		_, err := readTaskJSONBody(httptest.NewRecorder(), request)
		if int64(size) > maxJSONBodyBytes {
			if err != errBodyTooLarge {
				g.Fatalf("body of %d bytes (> %d) produced err %v, want errBodyTooLarge", size, maxJSONBodyBytes, err)
			}
			return
		}
		if err != nil {
			g.Fatalf("body of %d bytes (<= %d) produced err %v", size, maxJSONBodyBytes, err)
		}
	})
}

var propSensitiveKeys = []string{"token", "access_token", "refresh_token", "id_token", "code", "key", "api_key", "apikey", "secret", "client_secret", "password", "signature", "sig", "auth", "jwt"}
var propPlainKeys = []string{"session_id", "limit", "q", "cursor", "page", "since", "format", "verbose", "kind"}

func propQueryKey(g *proptest.Gen) (key, value string, sensitive bool) {
	value = g.String()
	switch g.IntRange(0, 2) {
	case 0:
		key = g.OneOf(propSensitiveKeys...)
		if g.Bool() {
			key = strings.ToUpper(key[:1]) + key[1:]
		}
		return key, value, true
	case 1:
		suffix := g.OneOf("_token", "_secret", "_key", "-token", "-secret", "-key", "_toke", "_tokens", "token_", "_Token")
		flagged := false
		for _, sensitive := range []string{"_token", "_secret", "_key", "-token", "-secret", "-key"} {
			if strings.HasSuffix(strings.ToLower(suffix), sensitive) {
				flagged = true
			}
		}
		return g.OneOf(propPlainKeys...) + suffix, value, flagged
	default:
		return g.OneOf(propPlainKeys...), value, false
	}
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-09（access log 泄漏 token/code）推导——
// 任意查询串中，敏感键（含 *_token / *_secret / *_key / *-token 后缀）的值在日志里
// 必须被替换为 REDACTED 且原文不可见，非敏感键值必须原样保留，路径不变。
func TestPropertyAccessLogRedactsSensitiveQueryValues(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		values := url.Values{}
		sensitive := map[string]bool{}
		for i, n := 0, g.IntRange(1, 6); i < n; i++ {
			key, value, flagged := propQueryKey(g)
			values[key] = append(values[key], value)
			sensitive[key] = flagged
			if sensitiveQueryKey(key) != flagged {
				g.Fatalf("sensitiveQueryKey(%q) = %v, test oracle says %v", key, sensitiveQueryKey(key), flagged)
			}
		}
		raw := &url.URL{Path: "/api/oauth/callback", RawQuery: values.Encode()}
		logged := redactedRequestURI(raw)
		if !strings.HasPrefix(logged, "/api/oauth/callback?") {
			g.Fatalf("logged URI lost its path: %q", logged)
		}
		parsed, err := url.ParseQuery(strings.TrimPrefix(logged, "/api/oauth/callback?"))
		if err != nil {
			g.Fatalf("logged URI does not parse: %q (%v)", logged, err)
		}
		for key, want := range values {
			for i, value := range want {
				got := parsed[key][i]
				if sensitive[key] {
					if got != "REDACTED" {
						g.Fatalf("sensitive value for %q leaked as %q: logged %q", key, got, logged)
					}
				} else if got != value {
					g.Fatalf("plain value for %q changed: %q -> %q", key, value, got)
				}
			}
		}
		if len(parsed) != len(values) {
			g.Fatalf("logged query has %d keys, want %d: %q", len(parsed), len(values), logged)
		}
	})
}

func propStatsValue(g *proptest.Gen) any {
	switch g.IntRange(0, 2) {
	case 0:
		return g.IntRange(0, 99)
	case 1:
		return g.StringOf("abcdefghijklmnopqrstuvwxyz_", 8)
	default:
		return g.Bool()
	}
}

func propStatsMap(g *proptest.Gen, depth int) map[string]any {
	out := map[string]any{}
	for i, n := 0, g.IntRange(0, 4); i < n; i++ {
		key := g.OneOf("event_bus", "adaptive_tool_budget", "executions", "running", "tokens", "extra", "nested")
		if depth > 0 && g.Bool() {
			out[key] = propStatsMap(g, depth-1)
		} else {
			out[key] = propStatsValue(g)
		}
	}
	return out
}

// Parity-exempt: 属性测试，由历史缺陷 8703f98f（/stats 整体替换丢键、非 colony 会话回空对象）
// 推导——任意 colony 统计叠加到会话基线上：colony 键逐字段胜出，基线独有的键保留，
// 嵌套对象按键合并而非整体替换，结果不得出现两侧都没有的键。
func TestPropertySessionStatsOverlayNeverDropsKeys(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		colony := propStatsMap(g, 2)
		session := &Session{}
		baseline := sessionStatsBaseline(session)
		got := buildSessionStats(session, colony)
		for key, want := range baseline {
			if _, overridden := colony[key]; !overridden && !reflect.DeepEqual(got[key], want) {
				g.Fatalf("baseline key %q dropped: got %#v, want %#v", key, got[key], want)
			}
		}
		for key, overlay := range colony {
			baseValue, hasBase := baseline[key]
			baseMap, baseIsMap := baseValue.(map[string]any)
			overlayMap, overlayIsMap := overlay.(map[string]any)
			if hasBase && baseIsMap && overlayIsMap {
				merged, ok := got[key].(map[string]any)
				if !ok {
					g.Fatalf("nested key %q was replaced by %#v", key, got[key])
				}
				for nestedKey, nestedValue := range overlayMap {
					if !reflect.DeepEqual(merged[nestedKey], nestedValue) {
						g.Fatalf("nested %s.%s = %#v, want colony value %#v", key, nestedKey, merged[nestedKey], nestedValue)
					}
				}
				for nestedKey, nestedValue := range baseMap {
					if _, overridden := overlayMap[nestedKey]; !overridden && !reflect.DeepEqual(merged[nestedKey], nestedValue) {
						g.Fatalf("nested baseline %s.%s dropped: %#v", key, nestedKey, merged[nestedKey])
					}
				}
				continue
			}
			if !reflect.DeepEqual(got[key], overlay) {
				g.Fatalf("key %q = %#v, want colony value %#v", key, got[key], overlay)
			}
		}
		for key := range got {
			if _, inBase := baseline[key]; !inBase {
				if _, inColony := colony[key]; !inColony {
					g.Fatalf("result invented key %q", key)
				}
			}
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 f91e99a3（/api 路径含 .. 被 ServeMux 清理后 307
// 跳出 API 面）推导——任意 /api/ 路径只要含点段（明文或 %2e 编码）必须在进入路由前
// 得到 JSON 400，绝不 307；不含点段的路径不得被该中间件拒绝。
func TestPropertyDotSegmentAPIPathsAreRejectedBeforeRouting(t *testing.T) {
	app := newAppForTest(t, AppDeps{})
	proptest.ForAll(t, func(g *proptest.Gen) {
		segment := func() string { return g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_-", 8) }
		parts := []string{}
		count := g.IntRange(0, 3)
		slot := g.IntRange(0, count)
		dotted := g.Bool()
		for i := 0; i <= count; i++ {
			if dotted && i == slot {
				parts = append(parts, g.OneOf("..", "%2e%2e", "%2E%2E", ".%2e", "%2e.", "a/.."))
				continue
			}
			parts = append(parts, segment())
		}
		target := "/api/" + strings.Join(parts, "/")
		if strings.HasSuffix(target, "/") {
			target += "x"
		}
		recorder := httptest.NewRecorder()
		app.ServeHTTP(recorder, httptest.NewRequest(http.MethodGet, target, nil))
		body, _ := io.ReadAll(recorder.Body)
		if dotted {
			if recorder.Code != http.StatusBadRequest || !strings.Contains(string(body), "invalid path") {
				g.Fatalf("dot-segment path %q answered %d %q, want 400 invalid path", target, recorder.Code, body)
			}
			if recorder.Header().Get("Location") != "" {
				g.Fatalf("dot-segment path %q produced a redirect to %q", target, recorder.Header().Get("Location"))
			}
			return
		}
		if recorder.Code == http.StatusBadRequest && strings.Contains(string(body), "invalid path") {
			g.Fatalf("path %q without a dot segment was rejected as invalid", target)
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 ae8141e3 / 877f04da（/api/* 未命中路由与 SPA 回退）
// 推导——按上游契约（test_unknown_api_route_falls_back_to_frontend）：带前端时任意安全的
// 未注册 /api/ 路径回退 index.html（200、Cache-Control: no-store）；而任何带点段（明文或
// 任意大小写 %2e 编码）的 /api/ 路径绝不能拿到 index.html，也不得被 30x 重定向。
func TestPropertySPAFallbackNeverAnswersTraversalShapedAPIPaths(t *testing.T) {
	dist := t.TempDir()
	const index = "<!doctype html><title>Hive</title>"
	if err := os.WriteFile(filepath.Join(dist, "index.html"), []byte(index), 0o644); err != nil {
		t.Fatalf("write index: %v", err)
	}
	app := newAppForTest(t, AppDeps{FrontendDist: dist})
	proptest.ForAll(t, func(g *proptest.Gen) {
		parts := []string{}
		dotted := g.Bool()
		slot := g.IntRange(0, 2)
		for i := 0; i < 3; i++ {
			if dotted && i == slot {
				parts = append(parts, g.OneOf("..", "%2e%2e", "%2E%2E", "%2E%2e", ".%2E", "%2e."))
				continue
			}
			segment := g.OneOf(g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_-", 8), "proptest-unrouted")
			if segment == "" {
				segment = "x"
			}
			parts = append(parts, segment)
		}
		target := "/api/" + strings.Join(parts, "/")
		if strings.HasSuffix(target, "/") {
			target += "x"
		}
		recorder := httptest.NewRecorder()
		app.ServeHTTP(recorder, httptest.NewRequest(http.MethodGet, target, nil))
		if dotted {
			if strings.Contains(recorder.Body.String(), index) {
				g.Fatalf("traversal-shaped path %q was answered with the index page (%d)", target, recorder.Code)
			}
			if recorder.Code >= 300 && recorder.Code < 400 {
				g.Fatalf("traversal-shaped path %q was redirected (%d) to %q", target, recorder.Code, recorder.Header().Get("Location"))
			}
			return
		}
		if recorder.Code != http.StatusOK || recorder.Body.String() != index {
			g.Fatalf("GET %s = %d %q, want 200 with the index page", target, recorder.Code, recorder.Body.String())
		}
		if recorder.Header().Get("Cache-Control") != "no-store" {
			g.Fatalf("GET %s Cache-Control = %q, want no-store", target, recorder.Header().Get("Cache-Control"))
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 f91e99a3 / ae8141e3 推导的对照面——任意不带点段的
// 已注册 GET 路由前缀不得被点段中间件误伤（状态码不是 400 invalid path）。
func TestPropertyRegisteredAPIRoutesAreNotCaughtByDotSegmentGuard(t *testing.T) {
	app := newAppForTest(t, AppDeps{})
	proptest.ForAll(t, func(g *proptest.Gen) {
		target := "/api/" + g.OneOf("health", "sessions", "colonies", "tasks", "queen-mail/letters", "config/llm")
		recorder := httptest.NewRecorder()
		app.ServeHTTP(recorder, httptest.NewRequest(http.MethodGet, target, nil))
		if recorder.Code == http.StatusBadRequest && strings.Contains(recorder.Body.String(), "invalid path") {
			g.Fatalf("registered route %s was rejected by the dot-segment guard", target)
		}
	})
}
