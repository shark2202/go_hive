package data

// Shared JSON accessors and small runtime helpers. They existed once in the
// root package's kit_shared.go as forwards to internal/tools/integrationkit;
// the moved provider code keeps its terse unqualified names through the same
// forwards here. moduleBaseURL is deliberately absent: the database files
// carry their own credential-aware resolver under that name.

import (
	"context"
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

func failureResult(result map[string]any) (map[string]any, bool) {
	return integrationkit.Failure(result)
}

func bearerJSONHeaders(token string) map[string]string {
	return integrationkit.BearerJSONHeaders(token)
}

// moduleBaseURL resolves a module base URL, honouring WithBaseURL.
func moduleBaseURL(rt *Runtime, moduleID string) string {
	return rt.ModuleBaseURL(moduleID)
}

func transportError(ctx context.Context, label string, err error) map[string]any {
	return integrationkit.TransportError(ctx, label, err)
}

func runtimeHTTP(rt *Runtime) *httpClient { return rt.HTTPClientOrNew() }

func runtimeEnv(rt *Runtime, name string) string { return rt.EnvOrOS(name) }
