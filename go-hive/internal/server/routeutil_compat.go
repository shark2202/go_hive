package server

// Parity-exempt: Go-side extraction of the shared HTTP/JSON helpers; the
// server package keeps these thin aliases so its ~800 call sites do not churn
// while route subpackages import internal/server/routeutil directly.

import (
	"net/http"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

const internalServerError = routeutil.InternalServerError

// browserProbeTimeout stays identical to routeutil's bridge probe deadline so
// the queen lifecycle /profiles probe and the routesapp status probe time out
// the same way.
const browserProbeTimeout = routeutil.BridgeProbeTimeout

// errBodyTooLarge stays identical to routeutil's sentinel so WriteBodyFailure
// recognises oversized bodies produced by this package's readLimitedBody too.
var errBodyTooLarge = routeutil.ErrBodyTooLarge

func writeJSON(w http.ResponseWriter, status int, body any) {
	routeutil.WriteJSON(w, status, body)
}

func writeJSONBodyFailure(w http.ResponseWriter, err error, status int, message string) {
	routeutil.WriteBodyFailure(w, err, status, message)
}

func decodeJSONValue(r *http.Request) (any, error) {
	return routeutil.DecodeJSONValue(r)
}

func decodeJSONBytes(data []byte) (any, error) {
	return routeutil.DecodeJSONBytes(data)
}

// readJSONObject is the historical name for routeutil.ReadJSONObject; the
// session-create route and the server tests kept it after the colony tool
// library routes moved out.
func readJSONObject(path string) (map[string]any, error) {
	return routeutil.ReadJSONObject(path)
}

// writeJSONObjectAtomic is the historical name for
// routeutil.WriteJSONObjectAtomic, still used by the tools sidecar migration.
func writeJSONObjectAtomic(path string, data map[string]any, prefix string) error {
	return routeutil.WriteJSONObjectAtomic(path, data, prefix)
}

// appVersionFromEnv is the historical name for routeutil.AppVersionFromEnv,
// still read by the tools sidecar migration.
func appVersionFromEnv() string {
	return routeutil.AppVersionFromEnv()
}

func pyTruthy(value any) bool {
	return routeutil.PyTruthy(value)
}

func pythonIntValue(value any) (int, bool) {
	return routeutil.PyIntValue(value)
}

// pythonIntLoose is the lenient int() the execution and colony-import routes
// read out of decoded JSON; routeutil owns the implementation.
func pythonIntLoose(value any) (int64, bool) {
	return routeutil.PyIntLoose(value)
}

func pyStr(value any) string {
	return routeutil.PyStr(value)
}

func toFloat(value any) (float64, bool) {
	return routeutil.PyFloat(value)
}

func writeNamedSSEEvent(w http.ResponseWriter, flusher http.Flusher, eventType string, payload map[string]any) {
	routeutil.WriteNamedSSEEvent(w, flusher, eventType, payload)
}

func bridgeHTTPRequest(addr, request string, timeout time.Duration) ([]byte, error) {
	return routeutil.BridgeHTTPRequest(addr, request, timeout)
}

func bridgeResponseBody(raw []byte) ([]byte, bool) {
	return routeutil.BridgeResponseBody(raw)
}
