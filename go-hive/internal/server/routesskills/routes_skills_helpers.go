package routesskills

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"net/http"

	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

func skillsRouteError(w http.ResponseWriter, status int, message string) {
	routeutil.WriteJSON(w, status, skillsRouteErrorBody(message))
}

func skillsRouteErrorBody(message string) map[string]any {
	return map[string]any{"error": message}
}

func skillsRouteRequesterID(r *http.Request) string {
	if value := r.Header.Get("X-User"); value != "" {
		return value
	}
	return "ui"
}

func skillsRouteStringValue(value any) string {
	if text, ok := value.(string); ok {
		return text
	}
	return ""
}

func skillsRouteDecodeJSONBody(r *http.Request) (map[string]any, bool) {
	var data []byte
	if r.Body != nil {
		var err error
		data, err = io.ReadAll(io.LimitReader(r.Body, 4<<20))
		if err != nil {
			return nil, false
		}
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	var decoded any
	if err := decoder.Decode(&decoded); err != nil {
		return nil, false
	}
	if err := decoder.Decode(new(any)); !errors.Is(err, io.EOF) {
		return nil, false
	}
	payload, ok := decoded.(map[string]any)
	if !ok {
		return nil, false
	}
	return payload, true
}
