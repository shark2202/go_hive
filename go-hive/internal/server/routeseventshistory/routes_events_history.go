// Package routeseventshistory serves the session events-history route:
// GET /api/sessions/{session_id}/events/history. It owns the JSONL tail
// paging, the public-frame projection, the total-line scan and the large-event
// truncation the dashboard reads, and depends only on routeutil and hivehome.
// The parent server package projects its queen-session directory lookup and the
// shared bounded history-read pool onto the narrow Deps seams, so this package
// never imports the server assembly package.
package routeseventshistory

// Parity: framework/server/routes_sessions.py::handle_session_events_history

import (
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"math/big"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"
	"unicode"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

const (
	eventsHistoryDefaultLimit              = 500
	eventsHistoryMaxLimit                  = 10000
	eventsHistoryReadTimeout               = 20 * time.Second
	eventsHistoryReverseTailThresholdBytes = 1 << 20
	eventsHistoryReverseTailChunkBytes     = 64 * 1024
	eventsHistoryMaxFieldBytes             = 64 * 1024
	eventsHistoryStrippedField             = "full_request"
)

// ReadExecutor is the bounded history-read pool the route leases one slot from.
// The parent server package projects the process-wide pool onto this seam.
type ReadExecutor interface {
	// Acquire blocks until a slot is free and returns an idempotent release.
	Acquire() func()
}

// Deps carries the seams the events-history route reads. Home is the resolved
// hive home; FindSessionDir projects the parent's queen-session directory
// lookup; ReadExecutor projects the shared bounded history-read pool;
// EventsReadPage overrides the page reader (nil uses ReadEventsPage) and
// EventsReadTimeout caps the disk read (<= 0 uses the default).
type Deps struct {
	Home              hivehome.Home
	FindSessionDir    func(home hivehome.Home, sessionID string) (string, error)
	EventsReadPage    func(path string, limit int, beforeOffset *int64, sessionID string) ([]map[string]any, int64, int, error)
	EventsReadTimeout time.Duration
	ReadExecutor      func() (ReadExecutor, error)
}

// noopReadExecutor is the pool used when a caller does not wire one. It never
// bounds concurrency; production always supplies the process-wide pool.
type noopReadExecutor struct{}

func (noopReadExecutor) Acquire() func() { return func() {} }

// RegisterRoutes mounts the events-history route through the extracted
// package.
func RegisterRoutes(mux *http.ServeMux, deps Deps) {
	mux.HandleFunc("GET /api/sessions/{session_id}/events/history", func(w http.ResponseWriter, r *http.Request) {
		handleSessionEventsHistory(w, r, deps)
	})
}

// Parity: framework/server/routes_sessions.py::_truncate_large_event
func TruncateLargeEvent(event map[string]any) map[string]any {
	data, ok := event["data"].(map[string]any)
	if !ok {
		return event
	}
	var trimmed map[string]any
	for key, value := range data {
		if key == eventsHistoryStrippedField {
			if trimmed == nil {
				trimmed = cloneEventMap(data)
			}
			trimmed[key] = map[string]any{"_truncated": true, "_reason": "diagnostic_field"}
			continue
		}
		switch value.(type) {
		case map[string]any, []any:
		default:
			continue
		}
		size, err := pythonJSONLen(value)
		if err != nil {
			continue
		}
		if size > eventsHistoryMaxFieldBytes {
			if trimmed == nil {
				trimmed = cloneEventMap(data)
			}
			trimmed[key] = map[string]any{"_truncated": true, "_original_bytes": size}
		}
	}
	if trimmed == nil {
		return event
	}
	out := cloneEventMap(event)
	out["data"] = trimmed
	return out
}

func cloneEventMap(source map[string]any) map[string]any {
	out := make(map[string]any, len(source))
	for key, value := range source {
		out[key] = value
	}
	return out
}

func pythonJSONLen(value any) (int, error) {
	var buf bytes.Buffer
	if err := writePythonJSON(&buf, value); err != nil {
		return 0, err
	}
	return buf.Len(), nil
}

func writePythonJSON(buf *bytes.Buffer, value any) error {
	switch v := value.(type) {
	case nil:
		buf.WriteString("null")
	case bool:
		if v {
			buf.WriteString("true")
		} else {
			buf.WriteString("false")
		}
	case string:
		writePythonJSONString(buf, v)
	case float64:
		writePythonFloat(buf, v)
	case float32:
		writePythonFloat(buf, float64(v))
	case int:
		buf.WriteString(strconv.Itoa(v))
	case int64:
		buf.WriteString(strconv.FormatInt(v, 10))
	case json.Number:
		return writePythonNumber(buf, v)
	case []any:
		buf.WriteByte('[')
		for index, item := range v {
			if index > 0 {
				buf.WriteString(", ")
			}
			if err := writePythonJSON(buf, item); err != nil {
				return err
			}
		}
		buf.WriteByte(']')
	case map[string]any:
		keys := make([]string, 0, len(v))
		for key := range v {
			keys = append(keys, key)
		}
		sort.Strings(keys)
		buf.WriteByte('{')
		for index, key := range keys {
			if index > 0 {
				buf.WriteString(", ")
			}
			writePythonJSONString(buf, key)
			buf.WriteString(": ")
			if err := writePythonJSON(buf, v[key]); err != nil {
				return err
			}
		}
		buf.WriteByte('}')
	default:
		writePythonJSONString(buf, fmt.Sprint(v))
	}
	return nil
}

func writePythonNumber(buf *bytes.Buffer, number json.Number) error {
	text := number.String()
	if !strings.ContainsAny(text, ".eE") {
		if integer, ok := new(big.Int).SetString(text, 10); ok {
			buf.WriteString(integer.String())
			return nil
		}
	}
	value, err := strconv.ParseFloat(text, 64)
	if err != nil && !math.IsInf(value, 0) {
		return err
	}
	writePythonFloat(buf, value)
	return nil
}

func writePythonFloat(buf *bytes.Buffer, value float64) {
	switch {
	case math.IsNaN(value):
		buf.WriteString("NaN")
		return
	case math.IsInf(value, 1):
		buf.WriteString("Infinity")
		return
	case math.IsInf(value, -1):
		buf.WriteString("-Infinity")
		return
	case value == 0:
		if math.Signbit(value) {
			buf.WriteString("-0.0")
		} else {
			buf.WriteString("0.0")
		}
		return
	}
	if math.Signbit(value) {
		buf.WriteByte('-')
		value = -value
	}
	mantissa, exponentText, _ := strings.Cut(strconv.FormatFloat(value, 'e', -1, 64), "e")
	exponent, _ := strconv.Atoi(exponentText)
	digits := strings.Replace(mantissa, ".", "", 1)
	if exponent < -4 || exponent >= 16 {
		buf.WriteString(scientificFloat(digits, exponent))
		return
	}
	buf.WriteString(fixedFloat(digits, exponent+1))
}

func fixedFloat(digits string, decimalPoint int) string {
	switch {
	case decimalPoint <= 0:
		return "0." + strings.Repeat("0", -decimalPoint) + digits
	case decimalPoint >= len(digits):
		return digits + strings.Repeat("0", decimalPoint-len(digits)) + ".0"
	default:
		return digits[:decimalPoint] + "." + digits[decimalPoint:]
	}
}

func scientificFloat(digits string, exponent int) string {
	mantissa := digits[:1]
	if len(digits) > 1 {
		mantissa += "." + digits[1:]
	}
	sign := "+"
	if exponent < 0 {
		sign = "-"
		exponent = -exponent
	}
	return mantissa + "e" + sign + fmt.Sprintf("%02d", exponent)
}

func writePythonJSONString(buf *bytes.Buffer, text string) {
	buf.WriteByte('"')
	for _, r := range text {
		switch r {
		case '"':
			buf.WriteString(`\"`)
		case '\\':
			buf.WriteString(`\\`)
		case '\n':
			buf.WriteString(`\n`)
		case '\r':
			buf.WriteString(`\r`)
		case '\t':
			buf.WriteString(`\t`)
		case '\b':
			buf.WriteString(`\b`)
		case '\f':
			buf.WriteString(`\f`)
		default:
			switch {
			case r < 0x20:
				fmt.Fprintf(buf, `\u%04x`, r)
			case r >= 0x20 && r <= 0x7e:
				buf.WriteRune(r)
			case r > 0xffff:
				value := r - 0x10000
				high := 0xd800 + (value >> 10)
				low := 0xdc00 + (value & 0x3ff)
				fmt.Fprintf(buf, `\u%04x\u%04x`, high, low)
			default:
				fmt.Fprintf(buf, `\u%04x`, r)
			}
		}
	}
	buf.WriteByte('"')
}

// publicChatStreamID is the queen stream the public session feed exposes. It
// mirrors server.chatStreamID: events.jsonl also carries mirrored worker and
// colony frames, so the projection must key on the stream, not just the type.
const publicChatStreamID = "queen"

// goOnlyChatTurnLifecycleTypes are the per-turn execution / node-loop frames
// the Go chat runtime publishes on the queen stream. Upstream's persistent
// queen loop emits no per-turn execution envelope (execution_started /
// execution_completed belong to ExecutionManager graph runs), announces
// node_loop_started once when the loop starts, and node_loop_completed only
// when the loop exits. These frames stay on the internal bus and in
// events.jsonl; the public session SSE/replay projection and this persisted-
// history projection hide them so a reader sees the same feed upstream does.
//
// Parity: framework/agent_loop/agent_loop.py::execute (_publish_loop_started
// once per persistent loop; execution envelopes come from execution_manager)
//
// execution_failed and execution_paused are deliberately absent. They are not
// pure turn envelopes: each carries user-facing text (the failure error or the
// pause reason), and the dashboard renders it as a system bubble. Upstream's
// persistent loop surfaces a broken turn as a visible-error
// client_output_delta plus a park (agent_loop.py::_run_turn_loop ->
// _await_user_input), and ExecutionManager — the only upstream emitter of
// these two types — runs graph entry-point streams, not the queen session.
// The Go chat runtime has no visible-error delta yet, so its execution_failed
// is the sole public carrier of the failure text; projecting it out would hide
// a genuine failure signal from live SSE and persisted history.
// contracts/event-taxonomy/extensions.json registers execution_failed for
// exactly that dashboard path. execution_paused has no Go chat producer today;
// if one appears it will likewise carry a reason the UI must show, so it stays
// out of this set rather than being hidden type-wide.
var goOnlyChatTurnLifecycleTypes = map[string]struct{}{
	"execution_started":   {},
	"execution_completed": {},
	"node_loop_started":   {},
	"node_loop_completed": {},
}

// IsGoOnlyChatTurnLifecycle reports whether a queen-stream event is one of the
// four Go-only per-turn lifecycle frames the public projection hides.
//
// Only the queen stream is projected. Worker lifecycle events are upstream-
// visible META and keep their worker stream, and a colony event mirrored onto
// the queen stream carries relayed_from. The session-start node_loop_started
// carries the session id as its execution id, so it is the persistent queen
// loop's own announcement and passes.
//
// The live SSE feed (server.chat_routes) and this persisted-history reader
// share this predicate so both public edges hide exactly the same frames.
func IsGoOnlyChatTurnLifecycle(streamID, eventType string, executionID *string, data map[string]any, sessionID string) bool {
	if streamID != publicChatStreamID {
		return false
	}
	if _, ok := goOnlyChatTurnLifecycleTypes[eventType]; !ok {
		return false
	}
	if data != nil {
		if _, relayed := data["relayed_from"]; relayed {
			return false
		}
	}
	return executionID == nil || sessionID == "" || *executionID != sessionID
}

// isGoOnlyChatTurnLifecycleRecord applies the projection to one decoded JSONL
// record. Persisted records carry the same fields eventbus.AgentEvent.ToDict
// writes: type, stream_id, execution_id and data.
func isGoOnlyChatTurnLifecycleRecord(record map[string]any, sessionID string) bool {
	eventType, _ := record["type"].(string)
	streamID, _ := record["stream_id"].(string)
	var executionID *string
	if value, ok := record["execution_id"].(string); ok {
		executionID = &value
	}
	data, _ := record["data"].(map[string]any)
	return IsGoOnlyChatTurnLifecycle(streamID, eventType, executionID, data, sessionID)
}

// isHiddenHistoryLine classifies one raw JSONL line without paying a full JSON
// decode for the common case. Only the four projected type names can match, so
// any other line is public; a false positive merely costs a decode and is
// resolved by the exact type check.
func isHiddenHistoryLine(line []byte, sessionID string) bool {
	if !bytes.Contains(line, []byte("execution_")) && !bytes.Contains(line, []byte("node_loop_")) {
		return false
	}
	record, ok := decodeEventLine(line)
	if !ok {
		return false
	}
	return isGoOnlyChatTurnLifecycleRecord(record, sessionID)
}

// countVisibleEventsTotal counts the records the public history projection can
// return. The Python reference counts newlines only because its log never
// carries the Go-only per-turn frames; the Go log does, so every line has to be
// classified. Blank or undecodable lines are not hidden frames and keep
// counting, preserving the existing total semantics.
//
// Parity: framework/server/routes_sessions.py::_count_events_total
func countVisibleEventsTotal(eventsPath string, sessionID string) (int, error) {
	file, err := os.Open(eventsPath)
	if err != nil {
		return 0, err
	}
	defer file.Close()

	total := 0
	reader := bufio.NewReaderSize(file, 1<<20)
	for {
		line, readErr := reader.ReadBytes('\n')
		if len(line) > 0 && !isHiddenHistoryLine(line, sessionID) {
			total++
		}
		if readErr == io.EOF {
			break
		}
		if readErr != nil {
			return 0, readErr
		}
	}
	return total, nil
}

// historyLine is one complete non-blank JSONL line in the read window.
type historyLine struct {
	start int64
	text  []byte
}

// readBackwardLines returns the complete non-blank lines of the region
// [0, upper), oldest first, after walking backward until at least minLines
// newlines were seen or the file start was reached. A partial line at the
// region's leading edge (when the read stopped mid-file) is excluded: it
// belongs to an older page.
func readBackwardLines(eventsPath string, upper int64, minLines int) ([]historyLine, bool, error) {
	file, err := os.Open(eventsPath)
	if err != nil {
		return nil, false, err
	}
	defer file.Close()

	var pieces [][]byte
	newlineCount := 0
	pos := upper
	for pos > 0 && newlineCount <= minLines {
		readSize := int64(eventsHistoryReverseTailChunkBytes)
		if pos < readSize {
			readSize = pos
		}
		pos -= readSize
		chunk := make([]byte, readSize)
		if _, err := file.ReadAt(chunk, pos); err != nil && err != io.EOF {
			return nil, false, err
		}
		newlineCount += bytes.Count(chunk, []byte{'\n'})
		pieces = append(pieces, chunk)
	}
	var blob []byte
	for index := len(pieces) - 1; index >= 0; index-- {
		blob = append(blob, pieces[index]...)
	}

	var lineStarts []int64
	if pos == 0 {
		lineStarts = append(lineStarts, 0)
	}
	for index, b := range blob {
		if b == '\n' {
			start := pos + int64(index) + 1
			if start < upper {
				lineStarts = append(lineStarts, start)
			}
		}
	}

	lines := make([]historyLine, 0, len(lineStarts))
	for index, start := range lineStarts {
		end := upper
		if index+1 < len(lineStarts) {
			end = lineStarts[index+1] - 1
		}
		text := blob[start-pos : end-pos]
		if len(bytes.Trim(text, " 	\n\r\v\f")) == 0 {
			continue
		}
		lines = append(lines, historyLine{start: start, text: text})
	}
	return lines, pos == 0, nil
}

// selectVisiblePage drops hidden frames from the window and keeps its newest
// limit remaining rows, oldest first. Hidden frames never occupy a page slot;
// every other non-blank line does, even when it cannot be decoded (matching the
// pre-projection page-slot semantics). hasOlderVisible reports that one more
// non-hidden row exists before the returned page, which is what makes
// has_more_older accurate even when the older region is nothing but hidden
// frames.
func selectVisiblePage(lines []historyLine, limit int, sessionID string) ([]map[string]any, int64, bool) {
	newestFirst := make([]historyLine, 0, limit+1)
	hasOlderVisible := false
	for index := len(lines) - 1; index >= 0; index-- {
		if isHiddenHistoryLine(lines[index].text, sessionID) {
			continue
		}
		newestFirst = append(newestFirst, lines[index])
		if len(newestFirst) > limit {
			hasOlderVisible = true
			break
		}
	}
	if len(newestFirst) > limit {
		// The extra row only proved older history exists.
		newestFirst = newestFirst[:limit]
	}
	if len(newestFirst) == 0 {
		return nil, 0, hasOlderVisible
	}
	startOffset := newestFirst[len(newestFirst)-1].start
	events := make([]map[string]any, 0, len(newestFirst))
	for index := len(newestFirst) - 1; index >= 0; index-- {
		event, ok := decodeEventLine(newestFirst[index].text)
		if !ok {
			continue
		}
		events = append(events, event)
	}
	return events, startOffset, hasOlderVisible
}

// ReadEventsPage returns up to limit public events immediately preceding
// beforeOffset (the whole tail when nil), oldest first. Frames hidden by the
// public projection never occupy a slot: the scan keeps walking backward until
// it has limit visible events plus one older visible event, or reaches the
// file start. startOffset is the byte offset of the first returned line, or 0
// when no older visible event remains, so callers can keep deriving
// has_more_older as startOffset > 0. total counts the visible events in the
// whole file on tail reads and is -1 on cursor reads.
//
// The visible-event index (total, startIndex and the rewritten seq) is the
// 1-based position in the visible set, not the physical line number; paging
// therefore stays contiguous even though events.jsonl also holds the hidden
// frames.
//
// Parity: framework/server/routes_sessions.py::_read_events_page
func ReadEventsPage(eventsPath string, limit int, beforeOffset *int64, sessionID string) ([]map[string]any, int64, int, error) {
	info, err := os.Stat(eventsPath)
	if err != nil {
		return nil, 0, 0, err
	}
	fileSize := info.Size()

	upper := fileSize
	if beforeOffset != nil {
		upper = *beforeOffset
		if upper < 0 {
			upper = 0
		}
		if upper > fileSize {
			upper = fileSize
		}
	}
	if upper == 0 {
		if beforeOffset != nil {
			return nil, 0, -1, nil
		}
		total, err := countVisibleEventsTotal(eventsPath, sessionID)
		if err != nil {
			return nil, 0, 0, err
		}
		return nil, 0, total, nil
	}

	minLines := limit
	var (
		events          []map[string]any
		startOffset     int64
		hasOlderVisible bool
	)
	for {
		lines, reachedStart, err := readBackwardLines(eventsPath, upper, minLines)
		if err != nil {
			return nil, 0, 0, err
		}
		events, startOffset, hasOlderVisible = selectVisiblePage(lines, limit, sessionID)
		if hasOlderVisible || reachedStart {
			break
		}
		// The window was all hidden frames (or the page boundary landed inside
		// one); read a wider slice of the same region.
		minLines *= 2
	}

	if !hasOlderVisible {
		// There is no older public event to page to. Do not advertise a
		// cursor just because hidden frames sit before the first visible
		// row; has_more_older is derived from startOffset > 0 and would
		// otherwise produce a phantom empty page.
		startOffset = 0
	}

	total := -1
	if beforeOffset == nil {
		total, err = countVisibleEventsTotal(eventsPath, sessionID)
		if err != nil {
			return nil, 0, 0, err
		}
	}
	return events, startOffset, total, nil
}

func decodeEventLine(text []byte) (map[string]any, bool) {
	decoder := json.NewDecoder(bytes.NewReader(text))
	decoder.UseNumber()
	var event map[string]any
	if err := decoder.Decode(&event); err != nil {
		return nil, false
	}
	if _, err := decoder.Token(); err != io.EOF {
		return nil, false
	}
	return event, true
}

func queryIntParam(r *http.Request, name string, fallback int) (int, bool) {
	value, ok := parsePythonInt(r.URL.Query().Get(name))
	if !ok {
		return fallback, false
	}
	return value, true
}

func parsePythonInt(raw string) (int, bool) {
	text := strings.TrimFunc(raw, unicode.IsSpace)
	negative := false
	if text != "" {
		switch text[0] {
		case '+':
			text = text[1:]
		case '-':
			negative = true
			text = text[1:]
		}
	}
	if text == "" {
		return 0, false
	}
	var digits strings.Builder
	for index := 0; index < len(text); index++ {
		c := text[index]
		if c == '_' {
			if index == 0 || index == len(text)-1 {
				return 0, false
			}
			if !isASCIIDigit(text[index-1]) || !isASCIIDigit(text[index+1]) {
				return 0, false
			}
			continue
		}
		if !isASCIIDigit(c) {
			return 0, false
		}
		digits.WriteByte(c)
	}
	value, err := strconv.Atoi(digits.String())
	if err != nil {
		return 0, false
	}
	if negative {
		value = -value
	}
	return value, true
}

func isASCIIDigit(c byte) bool {
	return c >= '0' && c <= '9'
}

func handleSessionEventsHistory(w http.ResponseWriter, r *http.Request, deps Deps) {
	sessionID := r.PathValue("session_id")

	limit, _ := queryIntParam(r, "limit", eventsHistoryDefaultLimit)
	if limit == 0 {
		limit = eventsHistoryDefaultLimit
	}
	if limit < 1 {
		limit = 1
	}
	if limit > eventsHistoryMaxLimit {
		limit = eventsHistoryMaxLimit
	}

	var beforeOffset *int64
	if value, ok := queryIntParam(r, "before_offset", 0); ok {
		offset := int64(value)
		beforeOffset = &offset
	}
	beforeIndex, hasBeforeIndex := queryIntParam(r, "before_index", 0)

	empty := func() {
		routeutil.WriteJSON(w, http.StatusOK, map[string]any{
			"events":         []map[string]any{},
			"session_id":     sessionID,
			"total":          0,
			"returned":       0,
			"truncated":      false,
			"limit":          limit,
			"start_index":    0,
			"start_offset":   0,
			"has_more_older": false,
		})
	}

	findSessionDir := deps.FindSessionDir
	if findSessionDir == nil {
		empty()
		return
	}
	queenDir, err := findSessionDir(deps.Home, sessionID)
	if err != nil {
		empty()
		return
	}
	eventsPath := filepath.Join(queenDir, "events.jsonl")
	if _, statErr := os.Stat(eventsPath); statErr != nil {
		empty()
		return
	}

	readPage := deps.EventsReadPage
	if readPage == nil {
		readPage = ReadEventsPage
	}
	timeout := deps.EventsReadTimeout
	if timeout <= 0 {
		timeout = eventsHistoryReadTimeout
	}

	readExecutor := deps.ReadExecutor
	if readExecutor == nil {
		readExecutor = func() (ReadExecutor, error) { return noopReadExecutor{}, nil }
	}

	type pageResult struct {
		events      []map[string]any
		startOffset int64
		total       int
		err         error
	}
	results := make(chan pageResult, 1)
	pool, poolErr := readExecutor()
	if poolErr != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": poolErr.Error()})
		return
	}
	go func() {
		release := pool.Acquire()
		defer release()
		events, startOffset, total, err := readPage(eventsPath, limit, beforeOffset, sessionID)
		results <- pageResult{events: events, startOffset: startOffset, total: total, err: err}
	}()

	var result pageResult
	select {
	case result = <-results:
	case <-time.After(timeout):
		routeutil.WriteJSON(w, http.StatusServiceUnavailable, map[string]any{
			"error":      "events_history_timeout",
			"session_id": sessionID,
		})
		return
	}
	if result.err != nil {
		empty()
		return
	}

	events := make([]map[string]any, 0, len(result.events))
	for _, event := range result.events {
		events = append(events, TruncateLargeEvent(event))
	}
	returned := len(events)

	startIndex := 1
	switch {
	case beforeOffset == nil:
		if returned > 0 {
			startIndex = result.total - returned + 1
			if startIndex < 1 {
				startIndex = 1
			}
		}
	case hasBeforeIndex:
		startIndex = beforeIndex - returned
		if startIndex < 1 {
			startIndex = 1
		}
	}

	for index, event := range events {
		event["seq"] = startIndex + index
	}

	truncated := false
	if result.total >= 0 {
		truncated = result.total > returned
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"events":         events,
		"session_id":     sessionID,
		"total":          result.total,
		"returned":       returned,
		"truncated":      truncated,
		"limit":          limit,
		"start_index":    startIndex,
		"start_offset":   result.startOffset,
		"has_more_older": result.startOffset > 0,
	})
}
