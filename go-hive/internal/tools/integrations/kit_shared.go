package integrations

// Phase-2 compatibility seam for the integrationkit extraction. The wave
// lanes had copied the same small helpers into every provider file under
// batch-prefixed names; each helper now exists exactly once in
// internal/tools/integrationkit and the functions below forward to that single
// implementation. Provider files keep terse unqualified names, so the
// convergence is invisible at the call sites.

import (
	"context"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/tools/integrationkit"
)

func isTimeout(_ context.Context, err error) bool { return integrationkit.IsTimeout(err) }

func asMap(value any) map[string]any { return integrationkit.AsMap(value) }

func asSlice(value any) []any { return integrationkit.AsSlice(value) }

func asString(value any) string { return integrationkit.AsString(value) }

func asBool(value any) bool { return integrationkit.AsBool(value) }

func jsonObject(raw []byte) (map[string]any, bool) { return integrationkit.JSONObject(raw) }

func int64Value(value any) (int64, bool) { return integrationkit.Int64(value) }

func stringOr(object map[string]any, name, fallback string) string {
	return integrationkit.StringOr(object, name, fallback)
}

func clampInt(value, low, high int) int { return integrationkit.ClampInt(value, low, high) }

func truncateText(text string, limit int) string {
	return integrationkit.TruncateText(text, limit)
}

func pathEscape(value string) string { return integrationkit.PathEscape(value) }

func transportError(ctx context.Context, label string, err error) map[string]any {
	return integrationkit.TransportError(ctx, label, err)
}

func moduleBaseURL(rt *Runtime, moduleID string) string {
	return rt.ModuleBaseURL(moduleID)
}

func runtimeHTTP(rt *Runtime) *httpClient { return rt.HTTPClientOrNew() }

func runtimeNow(rt *Runtime) time.Time { return rt.NowOrWall() }

func runtimeEnv(rt *Runtime, name string) string { return rt.EnvOrOS(name) }
