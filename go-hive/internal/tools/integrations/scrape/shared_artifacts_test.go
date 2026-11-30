package scrape

// Cross-tool invariant: web_scrape and image_generate resolve their artifact
// directory through the same rules. The image tool lives in the image
// subpackage, the scrape tool here; the test builds both registries with the
// same injected home directory and asserts they write under the same
// <HIVE_HOME>/tool-artifacts directory. It moved here with the scrape family
// because the scrape test kit supplies the fake upstream and the browser-free
// renderer.

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/tools/integrations/image"
)

// sharedTinyPNGBase64 is the smallest valid 1x1 PNG (8-bit grayscale), used as
// the generated image fixture.
const sharedTinyPNGBase64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="

// TestImageAndScrapeShareArtifactDir proves the two writers resolve through
// the same helper: the same environment produces the same directory, including
// "~" expansion.
// Parity-exempt: cross-tool invariant this change introduces; upstream tests
// cover each resolver separately.
func TestImageAndScrapeShareArtifactDir(t *testing.T) {
	home := t.TempDir()
	want := filepath.Join(home, "hive-root", "tool-artifacts")

	imageServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"data":[{"b64_json":"` + sharedTinyPNGBase64 + `"}]}`))
	}))
	defer imageServer.Close()
	imageRegistry := image.NewRegistry(
		image.WithHTTPClient(imageServer.Client()),
		image.WithBaseURL(imageServer.URL),
		image.WithGetenv(func(name string) string {
			return map[string]string{
				"HIVE_API_KEY": "stream-token",
				"HIVE_HOME":    "~/hive-root",
			}[name]
		}),
		image.WithClock(func() time.Time { return time.UnixMilli(1700000000000) }),
		image.WithResolver(func(context.Context, string) ([]string, error) {
			return []string{"93.184.216.34"}, nil
		}),
		image.WithUserHomeDir(func() (string, error) { return home, nil }),
	)
	imageResult, err := imageRegistry.Execute(context.Background(), "image_generate", map[string]any{"prompt": "x"})
	if err != nil {
		t.Fatalf("image_generate: %v", err)
	}
	imageObject, ok := imageResult.(map[string]any)
	if !ok {
		t.Fatalf("image_generate returned %T, want map", imageResult)
	}
	var imageSummary map[string]any
	if err := json.Unmarshal([]byte(imageObject["_text"].(string)), &imageSummary); err != nil {
		t.Fatalf("image_generate _text is not a JSON summary: %v", err)
	}
	images, _ := imageSummary["images"].([]any)
	if len(images) != 1 {
		t.Fatalf("images = %v", imageSummary["images"])
	}
	imagePath, _ := images[0].(map[string]any)["path"].(string)
	if got := filepath.Dir(imagePath); got != want {
		t.Fatalf("image dir = %q, want %q", got, want)
	}

	t.Setenv("HIVE_STORAGE_PATH", "")
	t.Setenv("HIVE_HOME", "~/hive-root")
	htmlServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_, _ = w.Write([]byte(`<html><body><main><p>Body</p></main></body></html>`))
	}))
	defer htmlServer.Close()
	scrapeRegistry := testRegistry(t, htmlServer.URL, WithHomeDir(func() (string, error) { return home, nil }))
	scrapeResult := execute(t, scrapeRegistry, "web_scrape", map[string]any{"url": "https://example.com/page"})
	if message, failed := scrapeResult["error"]; failed {
		t.Fatalf("web_scrape = %v", message)
	}
	savedTo, _ := scrapeResult["saved_to"].(string)
	if got := filepath.Dir(savedTo); got != want {
		t.Fatalf("scrape dir = %q, want %q", got, want)
	}
}
