package routesqueens

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"gopkg.in/yaml.v3"
)

func queenTestHome(t *testing.T) hivehome.Home {
	t.Helper()
	home := hivehome.Home{Root: t.TempDir()}
	if err := os.MkdirAll(home.QueensDir(), 0o755); err != nil {
		t.Fatalf("mkdir queens: %v", err)
	}
	return home
}

func queenTestWriteProfile(t *testing.T, home hivehome.Home, queenID string, profile map[string]any) string {
	t.Helper()
	dir := home.QueenDir(queenID)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatalf("mkdir queen: %v", err)
	}
	data, err := yaml.Marshal(profile)
	if err != nil {
		t.Fatalf("marshal profile: %v", err)
	}
	path := filepath.Join(dir, "profile.yaml")
	if err := os.WriteFile(path, data, 0o644); err != nil {
		t.Fatalf("write profile: %v", err)
	}
	return path
}

func doSessionJSON(t *testing.T, mux *http.ServeMux, method, target, body string) (*httptest.ResponseRecorder, map[string]any) {
	t.Helper()
	request := httptest.NewRequest(method, target, strings.NewReader(body))
	recorder := httptest.NewRecorder()
	mux.ServeHTTP(recorder, request)
	var decoded map[string]any
	_ = json.Unmarshal(recorder.Body.Bytes(), &decoded)
	return recorder, decoded
}

func writeQueenTestConfig(home hivehome.Home, config map[string]any) error {
	data, err := json.MarshalIndent(config, "", "  ")
	if err != nil {
		return err
	}
	data = append(data, '\n')
	if err := os.MkdirAll(filepath.Dir(home.ConfigurationFile()), 0o755); err != nil {
		return err
	}
	return os.WriteFile(home.ConfigurationFile(), data, 0o644)
}

func queenTestMux(home hivehome.Home, mutate func(*Deps)) *http.ServeMux {
	deps := Deps{Home: home, WriteConfig: writeQueenTestConfig}
	if mutate != nil {
		mutate(&deps)
	}
	mux := http.NewServeMux()
	RegisterRoutes(mux, deps)
	return mux
}

func writeFeatureConfig(t *testing.T, home hivehome.Home, config map[string]any) {
	t.Helper()
	data, err := json.Marshal(config)
	if err != nil {
		t.Fatalf("marshal config: %v", err)
	}
	if err := os.MkdirAll(filepath.Dir(home.ConfigurationFile()), 0o755); err != nil {
		t.Fatalf("mkdir config dir: %v", err)
	}
	if err := os.WriteFile(home.ConfigurationFile(), data, 0o644); err != nil {
		t.Fatalf("write config: %v", err)
	}
}

func readFeatureConfig(t *testing.T, home hivehome.Home) map[string]any {
	t.Helper()
	data, err := os.ReadFile(home.ConfigurationFile())
	if err != nil {
		t.Fatalf("read config: %v", err)
	}
	var config map[string]any
	if err := json.Unmarshal(data, &config); err != nil {
		t.Fatalf("parse config: %v", err)
	}
	return config
}

func queenTestStringList(t *testing.T, value any) []string {
	t.Helper()
	if value == nil {
		return nil
	}
	items, ok := value.([]any)
	if !ok {
		t.Fatalf("not a list: %#v", value)
	}
	out := make([]string, 0, len(items))
	for _, item := range items {
		out = append(out, item.(string))
	}
	return out
}

func queenIDs(t *testing.T, body map[string]any) map[string]bool {
	t.Helper()
	entries, ok := body["queens"].([]any)
	if !ok {
		t.Fatalf("queens = %#v", body["queens"])
	}
	out := map[string]bool{}
	for _, entry := range entries {
		object := entry.(map[string]any)
		out[object["id"].(string)] = true
	}
	return out
}

var queenPersonaFixture = map[string]any{
	"name":        "Fox",
	"title":       "The painter",
	"core_traits": "<voice>\nShort lines.\n</voice>\n",
	"skills":      "drawing, teasing",
	"hidden_background": map[string]any{
		"past_wound":  "lost a sketchbook",
		"deep_motive": "to be remembered",
	},
}

// Parity: framework/server/tests/test_create_queen.py::test_create_queen_returns_the_new_queen_and_syncs_it
func TestQueenCreateReturnsTheNewQueenAndSyncsIt(t *testing.T) {
	home := queenTestHome(t)
	pushed := []string{}
	mux := queenTestMux(home, func(deps *Deps) {
		deps.SchedulePush = func(kind, key string) { pushed = append(pushed, kind+"|"+key) }
	})
	recorder, body := doSessionJSON(t, mux, http.MethodPost, "/api/queen/create", `{"name":"Ada Lovelace","queen_id":"ada"}`)
	if recorder.Code != http.StatusCreated {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	entry, _ := body["queen"].(map[string]any)
	if entry["id"] != "ada" {
		t.Fatalf("queen = %#v", body["queen"])
	}
	if !reflect.DeepEqual(pushed, []string{"queen_profile|ada"}) {
		t.Fatalf("pushed = %#v", pushed)
	}
	if _, err := os.Stat(filepath.Join(home.QueenDir("ada"), "profile.yaml")); err != nil {
		t.Fatalf("profile.yaml missing: %v", err)
	}
}

// Parity: framework/server/tests/test_queen_catalog.py::test_a_removed_queen_leaves_the_catalog_and_comes_back_as_she_was
func TestARemovedQueenLeavesTheCatalogAndComesBackAsSheWas(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteProfile(t, home, "queen_mira", map[string]any{"name": "Mira", "title": "Cartographer"})
	mux := queenTestMux(home, nil)

	if recorder, _ := doSessionJSON(t, mux, http.MethodPost, "/api/queen/queen_legal/remove", ""); recorder.Code != http.StatusOK {
		t.Fatalf("remove legal status = %d", recorder.Code)
	}
	if recorder, _ := doSessionJSON(t, mux, http.MethodPost, "/api/queen/queen_mira/remove", ""); recorder.Code != http.StatusOK {
		t.Fatalf("remove mira status = %d", recorder.Code)
	}
	_, listed := doSessionJSON(t, mux, http.MethodGet, "/api/queen/profiles", "")
	listedIDs := queenIDs(t, listed)
	if listedIDs["queen_legal"] || listedIDs["queen_mira"] {
		t.Fatalf("removed queens still listed: %#v", listedIDs)
	}
	_, offered := doSessionJSON(t, mux, http.MethodGet, "/api/queen/removed", "")
	offeredIDs := queenIDs(t, offered)
	if len(offeredIDs) != 2 || !offeredIDs["queen_legal"] || !offeredIDs["queen_mira"] {
		t.Fatalf("offered = %#v", offeredIDs)
	}
	if recorder, _ := doSessionJSON(t, mux, http.MethodPost, "/api/queen/queen_mira/restore", ""); recorder.Code != http.StatusOK {
		t.Fatalf("restore status = %d", recorder.Code)
	}
	_, after := doSessionJSON(t, mux, http.MethodGet, "/api/queen/profiles", "")
	afterIDs := queenIDs(t, after)
	if !afterIDs["queen_mira"] || afterIDs["queen_legal"] {
		t.Fatalf("after = %#v", afterIDs)
	}
	if _, err := os.Stat(filepath.Join(home.QueenDir("queen_mira"), "profile.yaml")); err != nil {
		t.Fatalf("removing touched her files: %v", err)
	}
}

// Parity: framework/server/tests/test_queen_catalog.py::test_a_queen_hive_doesnt_know_cant_be_removed
func TestAQueenHiveDoesntKnowCantBeRemoved(t *testing.T) {
	home := queenTestHome(t)
	mux := queenTestMux(home, nil)
	recorder, _ := doSessionJSON(t, mux, http.MethodPost, "/api/queen/queen_nobody/remove", "")
	if recorder.Code != http.StatusNotFound {
		t.Fatalf("status = %d", recorder.Code)
	}
	if _, err := os.Stat(filepath.Join(home.QueensDir(), "catalog.json")); err == nil {
		t.Fatal("catalog.json must not be created for an unknown queen")
	}
}

// Parity: framework/server/tests/test_queen_persona.py::test_reading_her_persona_gives_the_fields_as_written
func TestReadingHerPersonaGivesTheFieldsAsWritten(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteProfile(t, home, "queen_x", queenPersonaFixture)
	mux := queenTestMux(home, nil)
	recorder, body := doSessionJSON(t, mux, http.MethodGet, "/api/queen/queen_x/persona", "")
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d", recorder.Code)
	}
	if !reflect.DeepEqual(body["persona"], queenPersonaFixture) {
		t.Fatalf("persona = %#v, want %#v", body["persona"], queenPersonaFixture)
	}
	missing, _ := doSessionJSON(t, mux, http.MethodGet, "/api/queen/queen_nobody/persona", "")
	if missing.Code != http.StatusNotFound {
		t.Fatalf("missing status = %d", missing.Code)
	}
}

// Parity: framework/server/tests/test_queen_persona.py::test_replacing_fields_keeps_the_file_readable_and_a_snapshot
func TestReplacingFieldsKeepsTheFileReadableAndASnapshot(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteProfile(t, home, "queen_x", queenPersonaFixture)
	mux := queenTestMux(home, nil)
	traits := "<voice>  \nShort lines.\nNo exclamation marks.  \n</voice>\n"

	recorder, body := doSessionJSON(t, mux, http.MethodPut, "/api/queen/queen_x/persona",
		`{"persona":{"core_traits":`+mustJSONString(t, traits)+`,"hidden_background":null}}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	persona := body["persona"].(map[string]any)
	if persona["core_traits"] != "<voice>\nShort lines.\nNo exclamation marks.\n</voice>\n" {
		t.Fatalf("core_traits = %#v", persona["core_traits"])
	}
	if _, ok := persona["hidden_background"]; ok {
		t.Fatalf("hidden_background survived: %#v", persona)
	}
	text, err := os.ReadFile(filepath.Join(home.QueenDir("queen_x"), "profile.yaml"))
	if err != nil {
		t.Fatalf("read profile: %v", err)
	}
	if !strings.Contains(string(text), "core_traits: |\n  <voice>\n  Short lines.\n") {
		t.Fatalf("profile.yaml lost its literal block:\n%s", text)
	}
	matches, err := filepath.Glob(filepath.Join(home.QueenDir("queen_x"), "_profile_snapshots", "profile.yaml.*.pre-dashboard-edit"))
	if err != nil || len(matches) != 1 {
		t.Fatalf("snapshots = %#v (%v)", matches, err)
	}
	snapshot, err := os.ReadFile(matches[0])
	if err != nil {
		t.Fatalf("read snapshot: %v", err)
	}
	var restored map[string]any
	if err := yaml.Unmarshal(snapshot, &restored); err != nil {
		t.Fatalf("snapshot is not YAML: %v", err)
	}
	if !reflect.DeepEqual(restored, queenPersonaFixture) {
		t.Fatalf("snapshot = %#v", restored)
	}
}

// Parity: framework/server/tests/test_queen_persona.py::test_a_bad_field_is_refused_and_nothing_is_written
func TestABadPersonaFieldIsRefusedAndNothingIsWritten(t *testing.T) {
	cases := []struct {
		persona string
		error   string
	}{
		{`{"name":"  "}`, "'name' can't be empty"},
		{`{"core_traits":3}`, "'core_traits' must be text"},
		{`{"world_lore":{"habitat":1}}`, "'world_lore' must map names to text"},
		{`{"behavior_triggers":"often"}`, "'behavior_triggers' must be a list of {trigger, reaction} texts"},
		{`{"behavior_triggers":[{"trigger":"praise"}]}`, "'behavior_triggers' must be a list of {trigger, reaction} texts"},
		{`{"voice":"x"}`, "Unknown persona field 'voice'"},
	}
	for _, testCase := range cases {
		home := queenTestHome(t)
		path := queenTestWriteProfile(t, home, "queen_x", queenPersonaFixture)
		before, err := os.ReadFile(path)
		if err != nil {
			t.Fatalf("read profile: %v", err)
		}
		mux := queenTestMux(home, nil)
		recorder, body := doSessionJSON(t, mux, http.MethodPut, "/api/queen/queen_x/persona", `{"persona":`+testCase.persona+`}`)
		if recorder.Code != http.StatusBadRequest || body["error"] != testCase.error {
			t.Fatalf("%s: status = %d, error = %#v", testCase.persona, recorder.Code, body["error"])
		}
		after, err := os.ReadFile(path)
		if err != nil {
			t.Fatalf("read profile: %v", err)
		}
		if !bytes.Equal(before, after) {
			t.Fatalf("%s: profile changed", testCase.persona)
		}
	}
}

// Parity: framework/server/tests/test_queen_persona.py::test_the_overview_counts_her_memories_and_sessions
func TestTheOverviewCountsHerMemoriesAndSessions(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteProfile(t, home, "queen_x", queenPersonaFixture)
	memoryDir := filepath.Join(t.TempDir(), "memory")
	if err := os.MkdirAll(memoryDir, 0o755); err != nil {
		t.Fatalf("mkdir memory: %v", err)
	}
	for name, kind := range map[string]string{"a.md": "preference", "b.md": "preference", "c.md": "feedback"} {
		content := "---\nname: " + name + "\ndescription: d\ntype: " + kind + "\n---\nbody"
		if err := os.WriteFile(filepath.Join(memoryDir, name), []byte(content), 0o644); err != nil {
			t.Fatalf("write memory: %v", err)
		}
	}
	for _, session := range []string{"session_20260710_014648_aaaa1111", "session_20261020_013004_bbbb2222"} {
		dir := filepath.Join(home.QueenDir("queen_x"), "sessions", session)
		if err := os.MkdirAll(dir, 0o755); err != nil {
			t.Fatalf("mkdir session: %v", err)
		}
		if err := os.WriteFile(filepath.Join(dir, "events.jsonl"), []byte("{\"type\":\"x\"}\n"), 0o644); err != nil {
			t.Fatalf("write events: %v", err)
		}
	}
	mux := queenTestMux(home, func(deps *Deps) {
		deps.MemoryDir = func(string) string { return memoryDir }
	})
	recorder, body := doSessionJSON(t, mux, http.MethodGet, "/api/queen/queen_x/overview", "")
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	memories := body["memory"].(map[string]any)
	if memories["count"] != float64(3) || memories["limit"] != float64(200) {
		t.Fatalf("memory = %#v", memories)
	}
	byType := memories["by_type"].(map[string]any)
	if byType["preference"] != float64(2) || byType["feedback"] != float64(1) {
		t.Fatalf("by_type = %#v", byType)
	}
	sessions := body["sessions"].(map[string]any)
	if sessions["count"] != float64(2) || sessions["first"] != "2026-07-10" {
		t.Fatalf("sessions = %#v", sessions)
	}
	if text, _ := sessions["last_active"].(string); text == "" || strings.Contains(text, ":") == false {
		t.Fatalf("last_active = %#v", sessions["last_active"])
	}
}

// Parity: framework/server/tests/test_queen_models.py::test_the_dashboard_sets_and_clears_her_model_and_her_sessions_follow
func TestTheDashboardSetsAndClearsHerModelAndHerSessionsFollow(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteProfile(t, home, "queen_growth", map[string]any{"name": "Growth", "title": "Head of Growth"})
	queenTestWriteProfile(t, home, "queen_sales", map[string]any{"name": "Sales", "title": "Head of Sales"})
	writeFeatureConfig(t, home, map[string]any{"llm": map[string]any{"provider": "anthropic", "model": "claude-x", "api_key": "sk-main"}})

	sessions := []SessionRef{
		{ID: "g1", QueenName: "queen_growth"},
		{ID: "s1", QueenName: "queen_sales"},
	}
	checked := 0
	applied := []string{}
	mux := queenTestMux(home, func(deps *Deps) {
		deps.ListSessions = func() []SessionRef { return sessions }
		deps.DefaultModel = func() string { return "anthropic/claude-x" }
		deps.ValidateProviderKey = func(provider, apiKey, apiBase, model string) (bool, string) {
			checked++
			return true, ""
		}
		deps.ApplyQueenModel = func(session SessionRef, queenID string, defaultModel string) bool {
			applied = append(applied, session.ID+"|"+queenID+"|"+defaultModel)
			return true
		}
	})

	_, before := doSessionJSON(t, mux, http.MethodGet, "/api/queen/queen_growth/llm", "")
	if before["section"] != nil || before["default_model"] != "anthropic/claude-x" {
		t.Fatalf("before = %#v", before)
	}
	own := map[string]any{"provider": "openai", "model": "archivist-1", "api_base": "https://models.invalid/v1", "api_key": "sk-own"}
	recorder, setBody := doSessionJSON(t, mux, http.MethodPut, "/api/queen/queen_growth/llm", `{"section":`+mustJSONString(t, own)+`}`)
	if recorder.Code != http.StatusOK || setBody["sessions_switched"] != float64(1) {
		t.Fatalf("set status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	if checked != 1 {
		t.Fatalf("validate called %d times", checked)
	}
	if !reflect.DeepEqual(applied, []string{"g1|queen_growth|anthropic/claude-x"}) {
		t.Fatalf("applied = %#v", applied)
	}
	_, after := doSessionJSON(t, mux, http.MethodGet, "/api/queen/queen_growth/llm", "")
	if !reflect.DeepEqual(after["section"], own) {
		t.Fatalf("after = %#v", after)
	}
	_, cleared := doSessionJSON(t, mux, http.MethodPut, "/api/queen/queen_growth/llm", `{"section":null}`)
	if cleared["section"] != nil {
		t.Fatalf("cleared = %#v", cleared)
	}
	config := readFeatureConfig(t, home)
	if _, ok := config["queen_llm"]; ok {
		t.Fatalf("queen_llm survived: %#v", config)
	}
}

// Parity: framework/server/tests/test_queen_models.py::test_a_bad_model_is_refused_and_nothing_is_written
func TestABadQueenModelIsRefusedAndNothingIsWritten(t *testing.T) {
	cases := []struct {
		queen  string
		body   string
		status int
		error  string
	}{
		{"queen_growth", `{"section":{"provider":"openai"}}`, http.StatusBadRequest, "'provider' and 'model' are required"},
		{"queen_growth", `{"section":"openai/x"}`, http.StatusBadRequest, "must be a JSON object or null"},
		{"queen_nobody", `{"section":{"provider":"openai","model":"m"}}`, http.StatusNotFound, "not found"},
		{"queen_growth", `{"section":{"provider":"openai","model":"m","api_base":"https://models.invalid/v1","api_key":"sk"}}`, http.StatusBadRequest, "Key check failed"},
	}
	for _, testCase := range cases {
		home := queenTestHome(t)
		queenTestWriteProfile(t, home, "queen_growth", map[string]any{"name": "Growth", "title": "Head of Growth"})
		writeFeatureConfig(t, home, map[string]any{"llm": map[string]any{"provider": "anthropic", "model": "claude-x"}})
		mux := queenTestMux(home, func(deps *Deps) {
			deps.ValidateProviderKey = func(provider, apiKey, apiBase, model string) (bool, string) {
				return false, "401"
			}
		})
		recorder, body := doSessionJSON(t, mux, http.MethodPut, "/api/queen/"+testCase.queen+"/llm", testCase.body)
		if recorder.Code != testCase.status || !strings.Contains(Str(body["error"]), testCase.error) {
			t.Fatalf("%s: status = %d, error = %#v", testCase.body, recorder.Code, body["error"])
		}
		config := readFeatureConfig(t, home)
		if _, ok := config["queen_llm"]; ok {
			t.Fatalf("%s: queen_llm was written", testCase.body)
		}
	}
}

// Parity-exempt: PATCH /api/queen/{id}/profile has no Python route test; pins the reverse field transform and the sync push.
func TestQueenProfilePatchMergesAndSyncs(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteProfile(t, home, "queen_x", map[string]any{
		"name": "Fox", "title": "The painter",
		"world_lore": map[string]any{"habitat": "old studio", "lexicon": "color"},
	})
	pushed := []string{}
	refreshed := ""
	mux := queenTestMux(home, func(deps *Deps) {
		deps.SchedulePush = func(kind, key string) { pushed = append(pushed, kind+"|"+key) }
		deps.RefreshQueenIdentity = func(queenID string, profile map[string]any) { refreshed = queenID }
	})
	recorder, body := doSessionJSON(t, mux, http.MethodPatch, "/api/queen/queen_x/profile",
		`{"summary":"new traits","signature_achievement":"a finished mural"}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	if body["summary"] != "new traits" || body["signature_achievement"] != "a finished mural. color" {
		t.Fatalf("body = %#v", body)
	}
	if !reflect.DeepEqual(pushed, []string{"queen_profile|queen_x"}) || refreshed != "queen_x" {
		t.Fatalf("pushed = %#v, refreshed = %q", pushed, refreshed)
	}
	profile, err := os.ReadFile(filepath.Join(home.QueenDir("queen_x"), "profile.yaml"))
	if err != nil {
		t.Fatalf("read profile: %v", err)
	}
	var stored map[string]any
	if err := yaml.Unmarshal(profile, &stored); err != nil {
		t.Fatalf("parse profile: %v", err)
	}
	if stored["core_traits"] != "new traits" {
		t.Fatalf("profile = %#v", stored)
	}
	world := stored["world_lore"].(map[string]any)
	if world["habitat"] != "a finished mural" || world["lexicon"] != "color" {
		t.Fatalf("world_lore = %#v", world)
	}
}

// Parity-exempt: POST /api/queen/initialize-preferences has no Python route test; pins the untouched-default overwrite rule.
func TestQueenInitializePreferencesAppliesOverridesOnce(t *testing.T) {
	home := queenTestHome(t)
	mux := queenTestMux(home, nil)
	body := `{"queens":{"queen_legal":{"n":"Legal Eagle","bio":"Contracts first","p":{"kind":"emoji","value":"scale"}},"queen_nobody":{"n":"X"}}}`
	recorder, response := doSessionJSON(t, mux, http.MethodPost, "/api/queen/initialize-preferences", body)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	if !reflect.DeepEqual(queenTestStringList(t, response["initialized"]), []string{"queen_legal"}) {
		t.Fatalf("initialized = %#v", response["initialized"])
	}
	if !reflect.DeepEqual(queenTestStringList(t, response["skipped"]), []string{"queen_nobody"}) {
		t.Fatalf("skipped = %#v", response["skipped"])
	}
	profile, err := LoadProfile(home.QueensDir(), "queen_legal")
	if err != nil {
		t.Fatalf("load profile: %v", err)
	}
	if profile["name"] != "Legal Eagle" || profile["core_traits"] != "Contracts first" {
		t.Fatalf("profile = %#v", profile)
	}
	if _, ok := profile["portrait"]; !ok {
		t.Fatalf("portrait missing: %#v", profile)
	}

	again := `{"queens":{"queen_legal":{"n":"Someone Else"}}}`
	_, second := doSessionJSON(t, mux, http.MethodPost, "/api/queen/initialize-preferences", again)
	if !reflect.DeepEqual(queenTestStringList(t, second["skipped"]), []string{"queen_legal"}) {
		t.Fatalf("second = %#v", second)
	}
	profile, _ = LoadProfile(home.QueensDir(), "queen_legal")
	if profile["name"] != "Legal Eagle" {
		t.Fatalf("user edit overwritten: %#v", profile)
	}
}

// Parity-exempt: create-queen validation branches have no Python test beyond the happy path; pins 400/409 and the slug rules.
func TestQueenCreateRejectsTakenIDsAndBadInput(t *testing.T) {
	home := queenTestHome(t)
	mux := queenTestMux(home, nil)
	cases := []struct {
		body   string
		status int
		error  string
	}{
		{`{"name":""}`, http.StatusBadRequest, "name is required"},
		{`{"name":"X","queen_id":"Bad ID"}`, http.StatusBadRequest, "queen_id must match"},
		{`{"name":"X","queen_id":"queen_legal"}`, http.StatusConflict, "queen id already exists"},
		{`[]`, http.StatusBadRequest, "Body must be an object"},
		{`not-json`, http.StatusBadRequest, "Invalid JSON body"},
	}
	for _, testCase := range cases {
		recorder, body := doSessionJSON(t, mux, http.MethodPost, "/api/queen/create", testCase.body)
		if recorder.Code != testCase.status || !strings.Contains(Str(body["error"]), testCase.error) {
			t.Fatalf("%s: status = %d, error = %#v", testCase.body, recorder.Code, body["error"])
		}
	}
	_, body := doSessionJSON(t, mux, http.MethodPost, "/api/queen/create", `{"name":"Ada Lovelace"}`)
	entry := body["queen"].(map[string]any)
	if entry["id"] != "queen_ada_lovelace" {
		t.Fatalf("slug = %#v", entry["id"])
	}
}

// mustJSONString marshals value for embedding in a JSON string literal.
// Distinct from routes_colonies_test.go's mustJSON, which returns []byte.
func mustJSONString(t *testing.T, value any) string {
	t.Helper()
	data, err := json.Marshal(value)
	if err != nil {
		t.Fatalf("marshal: %v", err)
	}
	return string(data)
}
