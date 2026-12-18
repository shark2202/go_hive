package crm

// Shared JSON accessors and small runtime helpers. They existed once in the
// root package's kit_shared.go as forwards to internal/tools/integrationkit;
// the moved provider code keeps its terse unqualified names through the same
// forwards here.

import (
	"context"
	"github.com/shark2202/go_hive/go-hive/internal/tools/integrationkit"
)

func isTimeout(_ context.Context, err error) bool { return integrationkit.IsTimeout(err) }

func asMap(value any) map[string]any { return integrationkit.AsMap(value) }

func asSlice(value any) []any { return integrationkit.AsSlice(value) }

func asString(value any) string { return integrationkit.AsString(value) }

func asBool(value any) bool { return integrationkit.AsBool(value) }

func boolOr(value any, fallback bool) bool { return integrationkit.BoolOr(value, fallback) }

func sliceOrEmpty(value any) []any { return integrationkit.SliceOrEmpty(value) }

func jsonNumber(value any) any { return integrationkit.JSONNumber(value) }

func decodeObject(raw []byte) (map[string]any, bool) { return integrationkit.DecodeObject(raw) }

func decodeAny(raw []byte) (any, bool) { return integrationkit.DecodeAny(raw) }

func optionalInt(input map[string]any, name string) (int, bool) {
	return integrationkit.OptionalInt(input, name)
}

func optionalString(input map[string]any, name string) (string, bool) {
	return integrationkit.OptionalString(input, name)
}

func stringID(value any) string { return integrationkit.StringID(value) }

func valueOr(object map[string]any, key string, fallback any) any {
	return integrationkit.ValueOr(object, key, fallback)
}

func clampInt(value, low, high int) int { return integrationkit.ClampInt(value, low, high) }

func truncateText(text string, limit int) string {
	return integrationkit.TruncateText(text, limit)
}

func splitCSV(raw string) []string { return integrationkit.SplitCSV(raw) }

func basicAuth(user, password string) string {
	return integrationkit.BasicAuth(user, password)
}

// moduleBaseURL resolves a module base URL, honouring WithBaseURL.
func moduleBaseURL(rt *Runtime, moduleID string) string {
	return rt.ModuleBaseURL(moduleID)
}

func runtimeHTTP(rt *Runtime) *httpClient { return rt.HTTPClientOrNew() }

func runtimeGetenv(rt *Runtime) func(string) string { return rt.GetenvFunc() }

func runtimeEnvTrimmed(rt *Runtime, name string) string { return rt.EnvTrimmed(name) }
