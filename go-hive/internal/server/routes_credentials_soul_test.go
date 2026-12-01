package server

// Soul route fixtures kept in the parent package after the route tests moved
// to internal/server/routescredentials: the composition, probe and reflection
// tests that stayed here still build their soul homes through these helpers.

import (
	"net/http"
	"path/filepath"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	soulstore "github.com/shark2202/go_hive/go-hive/internal/soul"
)

const soulTestQueen = "queen_x"

func soulTestHome(t *testing.T) hivehome.Home {
	t.Helper()
	home := hivehome.Home{Root: t.TempDir()}
	writeServerTestFile(t, home.ConfigurationFile(), `{
  "soul": {"queens": {"queen_x": {"enabled": true, "sections": [
    {"key": "now", "title": "Now", "limit": 40},
    {"key": "people", "title": "Me and them", "limit": 60, "evidence": 2}
  ]}}}
}`)
	for _, queenID := range []string{soulTestQueen, "queen_plain"} {
		writeServerTestFile(t, filepath.Join(home.QueensDir(), queenID, "profile.yaml"), "name: Fox\n")
	}
	return home
}

func soulTestConfig(t *testing.T, home hivehome.Home) *soulstore.SoulConfig {
	t.Helper()
	cfg := soulstore.GetSoulConfig(HiveConfig(home), soulTestQueen)
	if cfg == nil {
		t.Fatal("soul config is missing")
	}
	return cfg
}

func soulTestMux(deps SoulRouteDeps) *http.ServeMux {
	mux := http.NewServeMux()
	RegisterSoulRoutes(mux, deps)
	return mux
}

func soulTestInt(t *testing.T, value any) int {
	t.Helper()
	number, ok := value.(float64)
	if !ok {
		t.Fatalf("value is %T, want number", value)
	}
	return int(number)
}

func soulTestSection(t *testing.T, view map[string]any, index int) map[string]any {
	t.Helper()
	sections, ok := view["sections"].([]any)
	if !ok || len(sections) <= index {
		t.Fatalf("sections = %#v", view["sections"])
	}
	return credentialRouteJSONMap(t, sections[index])
}
