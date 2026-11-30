package integrations

// Assembly-level tests for the batch-3 media installer: the root facade must
// keep publishing image_generate and web_search (and only those), and the
// image preview must still reach the shared tool result through the install
// path. The image_generate behavior tests live in the image subpackage; the
// web_search tests live in the search subpackage.

import (
	"bytes"
	"context"
	"encoding/base64"
	"encoding/json"
	"image"
	"image/color"
	"image/png"
	"net/http"
	"net/http/httptest"
	"os"
	"reflect"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/tools"
)

// Parity-exempt: catalog/install invariants are Go-side contracts; upstream
// tests exercise the MCP tool functions, not a registry surface.
func TestMediaCatalogAndInstall(t *testing.T) {
	registry := newMediaRegistry()
	if got := registry.Names(); !reflect.DeepEqual(got, []string{"image_generate", "web_search"}) {
		t.Fatalf("media registry tools = %v, want image_generate then web_search", got)
	}
	if got := len(registry.Names()); got != 2 {
		t.Fatalf("tools = %d, want 2", got)
	}
	if got := registry.ActionCount(); got != 2 {
		t.Fatalf("actions = %d, want 2", got)
	}
	if got := registry.ImplementedActions(); got != registry.ActionCount() {
		t.Fatalf("implemented = %d, catalog = %d", got, registry.ActionCount())
	}
	shared := tools.NewToolRegistry()
	if installed := InstallBatch3Media(shared); installed != 2 {
		t.Fatalf("installed = %d, want 2", installed)
	}
	for _, name := range []string{"image_generate", "web_search"} {
		if !shared.HasTool(name) {
			t.Fatalf("shared registry missing %q", name)
		}
	}
	image, _ := shared.GetTool("image_generate")
	props, _ := image.Parameters["properties"].(map[string]any)
	if _, present := props["action"]; present {
		t.Fatalf("single-action tool exposed action selector: %v", props)
	}
	if _, present := props["prompt"]; !present {
		t.Fatalf("image_generate missing prompt: %v", props)
	}
	search, _ := shared.GetTool("web_search")
	searchProps, _ := search.Parameters["properties"].(map[string]any)
	if _, present := searchProps["provider"]; !present {
		t.Fatalf("web_search missing provider: %v", searchProps)
	}
	// The media registry must not leak batch-1 or batch-2 tools.
	if _, err := registry.Execute(context.Background(), "arxiv", nil); err == nil {
		t.Fatal("media registry exposed arxiv")
	}
}

// batch3PNGFixture encodes a solid 2x2 PNG, so two generated images have
// distinct bytes and a preview can be matched to exactly one of them.
func batch3PNGFixture(t *testing.T, r, g, b uint8) []byte {
	t.Helper()
	img := image.NewRGBA(image.Rect(0, 0, 2, 2))
	for y := 0; y < 2; y++ {
		for x := 0; x < 2; x++ {
			img.Set(x, y, color.RGBA{R: r, G: g, B: b, A: 0xff})
		}
	}
	var buf bytes.Buffer
	if err := png.Encode(&buf, img); err != nil {
		t.Fatalf("encode png fixture: %v", err)
	}
	return buf.Bytes()
}

// Parity: tools/tests/tools/test_image_gen_tool.py::test_generation_success_saves_and_previews
// (upstream returns [TextContent(summary), ImageContent(first image)]; the Go
// tool must hand the same pair to the shared registry through _text/_images).
func TestMediaImagePreviewReachesToolResult(t *testing.T) {
	first := base64.StdEncoding.EncodeToString(batch3PNGFixture(t, 0xff, 0, 0))
	second := base64.StdEncoding.EncodeToString(batch3PNGFixture(t, 0, 0, 0xff))
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"data": []any{
				map[string]any{"b64_json": first},
				map[string]any{"b64_json": second},
			},
		})
	}))
	defer server.Close()
	t.Setenv("HIVE_API_KEY", "stream-token")
	t.Setenv("HIVE_LLM_BASE_URL", server.URL)
	t.Setenv("HIVE_STORAGE_PATH", t.TempDir())

	shared := tools.NewToolRegistry()
	if installed := InstallBatch3Media(shared); installed != 2 {
		t.Fatalf("installed = %d, want 2", installed)
	}
	result, err := shared.GetExecutor().Execute(context.Background(), tools.ToolUse{
		ID:    "call-image",
		Name:  "image_generate",
		Input: map[string]any{"prompt": "two robots", "n": 2},
	})
	if err != nil {
		t.Fatalf("execute image_generate: %v", err)
	}

	var summary map[string]any
	if err := json.Unmarshal([]byte(result.Content), &summary); err != nil {
		t.Fatalf("Content is not the JSON summary: %v (%q)", err, result.Content)
	}
	images, _ := summary["images"].([]any)
	if summary["n"] != float64(2) || len(images) != 2 {
		t.Fatalf("summary = %v", summary)
	}
	if summary["note"] == nil {
		t.Fatalf("multi-image note missing: %v", summary)
	}

	if len(result.ImageContent) != 1 {
		t.Fatalf("preview blocks = %d, want exactly 1 (the first image)", len(result.ImageContent))
	}
	block := result.ImageContent[0]
	if block["type"] != "image_url" {
		t.Fatalf("preview block = %#v", block)
	}
	imageURL, _ := block["image_url"].(map[string]any)
	dataURL, _ := imageURL["url"].(string)
	const prefix = "data:image/png;base64,"
	if !strings.HasPrefix(dataURL, prefix) {
		t.Fatalf("preview url = %q", dataURL)
	}
	preview, err := base64.StdEncoding.DecodeString(strings.TrimPrefix(dataURL, prefix))
	if err != nil {
		t.Fatalf("decode preview: %v", err)
	}

	firstSaved, _ := images[0].(map[string]any)["path"].(string)
	secondSaved, _ := images[1].(map[string]any)["path"].(string)
	firstBytes, err := os.ReadFile(firstSaved)
	if err != nil {
		t.Fatalf("read first image: %v", err)
	}
	secondBytes, err := os.ReadFile(secondSaved)
	if err != nil {
		t.Fatalf("read second image: %v", err)
	}
	if !bytes.Equal(preview, firstBytes) {
		t.Fatal("preview bytes are not the first saved image")
	}
	if bytes.Equal(preview, secondBytes) {
		t.Fatal("preview bytes are the second image, want the first")
	}
}

// Negative control for the preview wiring: the same summary without the
// `_images` key yields no image block, so the positive test cannot pass by
// accident if the key is dropped.
// Parity-exempt: negative control for the Go _images wiring; the upstream MCP
// client always carries the ImageContent block, so it has no equivalent test.
func TestMediaImagePreviewWiringIsRequired(t *testing.T) {
	preview := attachFileImageBlock("image/png", batch3PNGFixture(t, 1, 2, 3))
	summary := map[string]any{
		"images": []map[string]any{{"path": "/tmp/image_gen_1_0.png"}},
		"model":  "gpt-image-2",
		"n":      1,
	}
	text := tools.PythonJSONDumps(summary)

	shared := tools.NewToolRegistry()
	shared.Register("summary_only", tools.Tool{Name: "summary_only"}, func(map[string]any) (any, error) {
		return summary, nil
	})
	shared.Register("summary_with_preview", tools.Tool{Name: "summary_with_preview"}, func(map[string]any) (any, error) {
		return map[string]any{"_text": text, "_images": []map[string]any{preview}}, nil
	})
	executor := shared.GetExecutor()

	without, err := executor.Execute(context.Background(), tools.ToolUse{ID: "a", Name: "summary_only"})
	if err != nil {
		t.Fatalf("summary_only: %v", err)
	}
	if len(without.ImageContent) != 0 {
		t.Fatalf("summary without _images produced %d image blocks", len(without.ImageContent))
	}
	var decoded map[string]any
	if err := json.Unmarshal([]byte(without.Content), &decoded); err != nil {
		t.Fatalf("summary-only Content is not JSON: %v", err)
	}

	with, err := executor.Execute(context.Background(), tools.ToolUse{ID: "b", Name: "summary_with_preview"})
	if err != nil {
		t.Fatalf("summary_with_preview: %v", err)
	}
	if len(with.ImageContent) != 1 {
		t.Fatalf("_images produced %d blocks, want 1", len(with.ImageContent))
	}
}
