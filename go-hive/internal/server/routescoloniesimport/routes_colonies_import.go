// Package routescoloniesimport serves the colony import routes: the one-shot
// multipart upload, the chunked upload lifecycle (init, chunk, status,
// finalize, cancel) and the tar extraction they share. It depends on routeutil
// and the Deps seams, never on the parent server package.
package routescoloniesimport

// Parity: framework/server/routes_colonies.py::register_routes
// Parity: framework/server/routes_colonies.py::handle_import_colony
// Parity: framework/server/routes_colonies.py::handle_init_upload
// Parity: framework/server/routes_colonies.py::handle_chunk_upload
// Parity: framework/server/routes_colonies.py::handle_upload_status
// Parity: framework/server/routes_colonies.py::handle_finalize_upload
// Parity: framework/server/routes_colonies.py::handle_cancel_upload
// Parity: framework/server/routes_colonies.py::_safe_extract_tar
// Parity: framework/server/routes_colonies.py::_plan_multi_root
//
// HTTP routes for colony import. The chunked protocol stages the archive under
// a private upload directory keyed by upload_id, tracks received bytes in a
// sidecar meta file, and only extracts after the client finalizes with a
// matching sha256. The one-shot route streams the multipart part to a temp
// file with the same cap and extracts it directly. Paths, payload shapes,
// status codes and error strings mirror the aiohttp originals so the
// dashboard's import flow behaves the same over the Go runtime.

import (
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

const (
	maxColonyUploadBytes       int64 = 2 * 1024 * 1024 * 1024
	maxColonyChunkBytes        int64 = 128 * 1024 * 1024
	maxConcurrentColonyUploads       = 32
	colonyUploadTTL                  = 24 * time.Hour
)

// Deps carries the seams the import routes need. Home drives the on-disk
// layout; StagingDir, the caps, the TTL and the clock/random seams default to
// the production values so the composition root only wires what it overrides.
type Deps struct {
	Home       hivehome.Home
	StagingDir string
	MaxUpload  int64
	MaxUploads int
	UploadTTL  time.Duration
	Clock      func() time.Time
	RandID     func() (string, error)
}

// RegisterRoutes mounts the six colony import routes: the one-shot upload and
// the chunked upload lifecycle.
//
// Parity: framework/server/routes_colonies.py::register_routes
func RegisterRoutes(mux *http.ServeMux, deps Deps) {
	mux.HandleFunc("POST /api/colonies/import", func(w http.ResponseWriter, r *http.Request) {
		handleImportColony(w, r, deps)
	})
	mux.HandleFunc("POST /api/colonies/import/init", func(w http.ResponseWriter, r *http.Request) {
		handleInitUpload(w, r, deps)
	})
	mux.HandleFunc("PUT /api/colonies/import/chunk/{upload_id}", func(w http.ResponseWriter, r *http.Request) {
		handleChunkUpload(w, r, deps)
	})
	mux.HandleFunc("GET /api/colonies/import/status/{upload_id}", func(w http.ResponseWriter, r *http.Request) {
		handleUploadStatus(w, r, deps)
	})
	mux.HandleFunc("POST /api/colonies/import/finalize/{upload_id}", func(w http.ResponseWriter, r *http.Request) {
		handleFinalizeUpload(w, r, deps)
	})
	mux.HandleFunc("DELETE /api/colonies/import/{upload_id}", func(w http.ResponseWriter, r *http.Request) {
		handleCancelUpload(w, r, deps)
	})
}

type uploadMeta struct {
	Filename        string
	TotalBytes      int64
	SHA256          string
	ReplaceExisting bool
	NameOverride    *string
	CreatedAt       float64
	ReceivedBytes   int64
}

func (m uploadMeta) toMap() map[string]any {
	var nameOverride any
	if m.NameOverride != nil {
		nameOverride = *m.NameOverride
	}
	return map[string]any{
		"filename":         m.Filename,
		"total_bytes":      m.TotalBytes,
		"sha256":           m.SHA256,
		"replace_existing": m.ReplaceExisting,
		"name_override":    nameOverride,
		"created_at":       m.CreatedAt,
		"received_bytes":   m.ReceivedBytes,
	}
}

func uploadMetaFromMap(data map[string]any) uploadMeta {
	meta := uploadMeta{
		Filename:        routeutil.PyStr(data["filename"]),
		SHA256:          routeutil.PyStr(data["sha256"]),
		ReplaceExisting: routeutil.PyTruthy(data["replace_existing"]),
		CreatedAt:       pythonFloat(data["created_at"]),
	}
	meta.TotalBytes, _ = routeutil.PyIntLoose(data["total_bytes"])
	meta.ReceivedBytes, _ = routeutil.PyIntLoose(data["received_bytes"])
	if override, present := data["name_override"]; present && override != nil {
		text := routeutil.PyStr(override)
		meta.NameOverride = &text
	}
	return meta
}

// pythonFloat mirrors the lenient float() the meta reader applies to a stored
// created_at: numbers and bools convert, anything else is zero.
func pythonFloat(value any) float64 {
	switch typed := value.(type) {
	case json.Number:
		parsed, _ := typed.Float64()
		return parsed
	case float64:
		return typed
	case int:
		return float64(typed)
	case bool:
		if typed {
			return 1
		}
	}
	return 0
}

func (d Deps) maxUploadBytes() int64 {
	if d.MaxUpload > 0 {
		return d.MaxUpload
	}
	return maxColonyUploadBytes
}

func (d Deps) maxConcurrentUploads() int {
	if d.MaxUploads > 0 {
		return d.MaxUploads
	}
	return maxConcurrentColonyUploads
}

func (d Deps) uploadTTL() time.Duration {
	if d.UploadTTL > 0 {
		return d.UploadTTL
	}
	return colonyUploadTTL
}

func (d Deps) now() time.Time {
	if d.Clock != nil {
		return d.Clock()
	}
	return time.Now()
}

func (d Deps) stagingDir() string {
	if d.StagingDir != "" {
		return d.StagingDir
	}
	if runtime.GOOS != "windows" {
		if info, err := os.Stat("/var/tmp"); err == nil && info.IsDir() {
			return filepath.Join("/var/tmp", "hive-colony-uploads")
		}
	}
	return filepath.Join(d.Home.Root, "tmp", "colony_uploads")
}

func (d Deps) uploadPaths(uploadID string) (string, string) {
	dir := d.stagingDir()
	return filepath.Join(dir, uploadID+".data"), filepath.Join(dir, uploadID+".meta.json")
}

func validUploadID(uploadID string) bool {
	if len(uploadID) != 16 {
		return false
	}
	for _, ch := range uploadID {
		if (ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f') {
			continue
		}
		return false
	}
	return true
}

func (d Deps) loadUploadMeta(uploadID string) (uploadMeta, bool) {
	_, metaPath := d.uploadPaths(uploadID)
	data, err := os.ReadFile(metaPath)
	if err != nil {
		return uploadMeta{}, false
	}
	decoded, err := routeutil.DecodeJSONBytes(data)
	if err != nil {
		return uploadMeta{}, false
	}
	object, ok := decoded.(map[string]any)
	if !ok {
		return uploadMeta{}, false
	}
	return uploadMetaFromMap(object), true
}

func (d Deps) writeUploadMeta(uploadID string, meta uploadMeta) error {
	_, metaPath := d.uploadPaths(uploadID)
	data, err := json.Marshal(meta.toMap())
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(metaPath), 0o755); err != nil {
		return err
	}
	tmp, err := os.CreateTemp(filepath.Dir(metaPath), ".upload-meta-*.tmp")
	if err != nil {
		return err
	}
	tmpName := tmp.Name()
	defer os.Remove(tmpName)
	if _, err := tmp.Write(data); err != nil {
		tmp.Close()
		return err
	}
	if err := tmp.Sync(); err != nil {
		tmp.Close()
		return err
	}
	if err := tmp.Close(); err != nil {
		return err
	}
	return os.Rename(tmpName, metaPath)
}

func (d Deps) liveUploadCount() int {
	entries, err := os.ReadDir(d.stagingDir())
	if err != nil {
		return 0
	}
	count := 0
	for _, entry := range entries {
		if !entry.IsDir() && strings.HasSuffix(entry.Name(), ".meta.json") {
			count++
		}
	}
	return count
}

func (d Deps) gcStaleUploads() {
	entries, err := os.ReadDir(d.stagingDir())
	if err != nil {
		return
	}
	now := d.now()
	for _, entry := range entries {
		if entry.IsDir() || !strings.HasSuffix(entry.Name(), ".meta.json") {
			continue
		}
		metaPath := filepath.Join(d.stagingDir(), entry.Name())
		meta, ok := d.loadUploadMeta(strings.TrimSuffix(entry.Name(), ".meta.json"))
		if ok && now.Sub(time.Unix(0, int64(meta.CreatedAt*1e9))) < d.uploadTTL() {
			continue
		}
		uploadID := strings.TrimSuffix(entry.Name(), ".meta.json")
		dataPath, _ := d.uploadPaths(uploadID)
		_ = os.Remove(dataPath)
		_ = os.Remove(metaPath)
	}
	entries, err = os.ReadDir(d.stagingDir())
	if err != nil {
		return
	}
	for _, entry := range entries {
		if entry.IsDir() || !strings.HasSuffix(entry.Name(), ".data") {
			continue
		}
		uploadID := strings.TrimSuffix(entry.Name(), ".data")
		_, metaPath := d.uploadPaths(uploadID)
		if _, statErr := os.Stat(metaPath); statErr == nil {
			continue
		}
		_ = os.Remove(filepath.Join(d.stagingDir(), entry.Name()))
	}
}

func (d Deps) newUploadID() (string, error) {
	if d.RandID != nil {
		return d.RandID()
	}
	var raw [8]byte
	if _, err := rand.Read(raw[:]); err != nil {
		return "", err
	}
	return hex.EncodeToString(raw[:]), nil
}

func handleInitUpload(w http.ResponseWriter, r *http.Request, deps Deps) {
	decoded, err := routeutil.DecodeJSONValue(r)
	body, ok := decoded.(map[string]any)
	if err != nil || !ok {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "invalid JSON body"})
		return
	}

	totalBytes, valid := routeutil.PyIntLoose(body["total_bytes"])
	if !valid {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "total_bytes must be an integer"})
		return
	}
	if totalBytes <= 0 {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "total_bytes must be positive"})
		return
	}
	if totalBytes > deps.maxUploadBytes() {
		routeutil.WriteJSON(w, http.StatusRequestEntityTooLarge, map[string]any{
			"error": fmt.Sprintf("total_bytes exceeds %d", deps.maxUploadBytes()),
		})
		return
	}

	sha := strings.ToLower(strings.TrimSpace(routeutil.PyStr(body["sha256"])))
	if !isHexDigest(sha) {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "sha256 must be a 64-char hex digest"})
		return
	}

	filename := strings.TrimSpace(routeutil.PyStr(body["filename"]))
	if filename == "" {
		filename = "upload.tar"
	}
	replaceExisting := routeutil.PyTruthy(body["replace_existing"])
	var nameOverride *string
	if text := strings.TrimSpace(routeutil.PyStr(body["name"])); text != "" {
		nameOverride = &text
	}

	if err := os.MkdirAll(deps.stagingDir(), 0o700); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": "could not create staging directory: " + err.Error()})
		return
	}
	// A staged colony archive can contain session data; keep the directory and
	// the data file private even if the directory pre-existed.
	if err := os.Chmod(deps.stagingDir(), 0o700); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": "could not secure staging directory: " + err.Error()})
		return
	}
	deps.gcStaleUploads()
	if deps.liveUploadCount() >= deps.maxConcurrentUploads() {
		routeutil.WriteJSON(w, http.StatusTooManyRequests, map[string]any{
			"error": "too many concurrent uploads",
			"hint":  fmt.Sprintf("limit is %d; retry after finishing or cancelling one", deps.maxConcurrentUploads()),
		})
		return
	}

	uploadID, err := deps.newUploadID()
	if err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": "could not create upload id"})
		return
	}
	meta := uploadMeta{
		Filename:        filename,
		TotalBytes:      totalBytes,
		SHA256:          sha,
		ReplaceExisting: replaceExisting,
		NameOverride:    nameOverride,
		CreatedAt:       float64(deps.now().UnixNano()) / 1e9,
		ReceivedBytes:   0,
	}
	if err := deps.writeUploadMeta(uploadID, meta); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": "could not write upload metadata: " + err.Error()})
		return
	}
	dataPath, metaPath := deps.uploadPaths(uploadID)
	file, err := os.OpenFile(dataPath, os.O_CREATE|os.O_WRONLY, 0o600)
	if err != nil {
		_ = os.Remove(metaPath)
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{
			"error": "could not create staging file: " + err.Error(),
		})
		return
	}
	_ = file.Chmod(0o600)
	_ = file.Close()
	routeutil.WriteJSON(w, http.StatusCreated, map[string]any{"upload_id": uploadID, "received": 0})
}

func isHexDigest(value string) bool {
	if len(value) != 64 {
		return false
	}
	for _, ch := range value {
		if (ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f') {
			continue
		}
		return false
	}
	return true
}

func handleChunkUpload(w http.ResponseWriter, r *http.Request, deps Deps) {
	uploadID := r.PathValue("upload_id")
	if !validUploadID(uploadID) {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "invalid upload_id"})
		return
	}

	offsetRaw := r.URL.Query().Get("offset")
	if offsetRaw == "" {
		offsetRaw = "-1"
	}
	declaredOffset, offsetErr := strconv.ParseInt(strings.TrimSpace(offsetRaw), 10, 64)
	if offsetErr != nil {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "offset must be an integer"})
		return
	}
	if declaredOffset < 0 {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "offset must be >= 0"})
		return
	}

	meta, ok := deps.loadUploadMeta(uploadID)
	if !ok {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "unknown upload_id"})
		return
	}
	if declaredOffset != meta.ReceivedBytes {
		routeutil.WriteJSON(w, http.StatusConflict, map[string]any{
			"error":    "offset mismatch",
			"declared": declaredOffset,
			"received": meta.ReceivedBytes,
		})
		return
	}

	contentLength := r.ContentLength
	if contentLength < 0 {
		routeutil.WriteJSON(w, http.StatusLengthRequired, map[string]any{"error": "Content-Length required"})
		return
	}
	if contentLength > maxColonyChunkBytes {
		routeutil.WriteJSON(w, http.StatusRequestEntityTooLarge, map[string]any{"error": "chunk too large"})
		return
	}
	if meta.ReceivedBytes+contentLength > meta.TotalBytes {
		routeutil.WriteJSON(w, http.StatusRequestEntityTooLarge, map[string]any{
			"error":      "chunk would exceed total_bytes",
			"received":   meta.ReceivedBytes,
			"chunk_size": contentLength,
			"total":      meta.TotalBytes,
		})
		return
	}

	body, readErr := io.ReadAll(io.LimitReader(r.Body, contentLength+1))
	if readErr != nil {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "could not read body"})
		return
	}
	if int64(len(body)) != contentLength {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{
			"error":    "body length mismatch",
			"expected": contentLength,
			"actual":   len(body),
		})
		return
	}

	dataPath, _ := deps.uploadPaths(uploadID)
	info, statErr := os.Stat(dataPath)
	if errors.Is(statErr, os.ErrNotExist) {
		routeutil.WriteJSON(w, http.StatusGone, map[string]any{"error": "staging file vanished; re-init required"})
		return
	}
	if statErr != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": statErr.Error()})
		return
	}
	if info.Size() < meta.ReceivedBytes {
		routeutil.WriteJSON(w, http.StatusGone, map[string]any{
			"error":         "staging file shorter than meta says; re-init required",
			"file_size":     info.Size(),
			"meta_received": meta.ReceivedBytes,
		})
		return
	}

	file, openErr := os.OpenFile(dataPath, os.O_RDWR, 0o600)
	if openErr != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": openErr.Error()})
		return
	}
	_ = file.Chmod(0o600)
	if info.Size() > meta.ReceivedBytes {
		if err := file.Truncate(meta.ReceivedBytes); err != nil {
			file.Close()
			routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
			return
		}
	}
	if _, err := file.Seek(meta.ReceivedBytes, io.SeekStart); err != nil {
		file.Close()
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}
	if _, err := file.Write(body); err != nil {
		file.Close()
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}
	if err := file.Sync(); err != nil {
		file.Close()
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}
	if err := file.Close(); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}

	meta.ReceivedBytes += int64(len(body))
	if err := deps.writeUploadMeta(uploadID, meta); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"received": meta.ReceivedBytes})
}

func handleUploadStatus(w http.ResponseWriter, r *http.Request, deps Deps) {
	uploadID := r.PathValue("upload_id")
	if !validUploadID(uploadID) {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "invalid upload_id"})
		return
	}
	meta, ok := deps.loadUploadMeta(uploadID)
	if !ok {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "unknown upload_id"})
		return
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"upload_id":   uploadID,
		"received":    meta.ReceivedBytes,
		"total_bytes": meta.TotalBytes,
		"filename":    meta.Filename,
	})
}

func handleFinalizeUpload(w http.ResponseWriter, r *http.Request, deps Deps) {
	uploadID := r.PathValue("upload_id")
	if !validUploadID(uploadID) {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "invalid upload_id"})
		return
	}
	meta, ok := deps.loadUploadMeta(uploadID)
	if !ok {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "unknown upload_id"})
		return
	}
	dataPath, metaPath := deps.uploadPaths(uploadID)
	if meta.ReceivedBytes != meta.TotalBytes {
		routeutil.WriteJSON(w, http.StatusConflict, map[string]any{
			"error":    "upload incomplete",
			"received": meta.ReceivedBytes,
			"total":    meta.TotalBytes,
		})
		return
	}

	digest, err := sha256OfFile(dataPath)
	if err != nil {
		_ = os.Remove(metaPath)
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{
			"error": "staging file unreadable: " + err.Error(),
		})
		return
	}
	if digest != meta.SHA256 {
		_ = os.Remove(dataPath)
		_ = os.Remove(metaPath)
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{
			"error":    "sha256 mismatch",
			"expected": meta.SHA256,
			"actual":   digest,
		})
		return
	}

	defer func() {
		_ = os.Remove(dataPath)
		_ = os.Remove(metaPath)
	}()
	deps.extractUploadedArchive(w, dataPath, meta.Filename, meta.ReplaceExisting, meta.NameOverride)
}

func handleCancelUpload(w http.ResponseWriter, r *http.Request, deps Deps) {
	uploadID := r.PathValue("upload_id")
	if !validUploadID(uploadID) {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "invalid upload_id"})
		return
	}
	dataPath, metaPath := deps.uploadPaths(uploadID)
	_ = os.Remove(dataPath)
	_ = os.Remove(metaPath)
	w.WriteHeader(http.StatusNoContent)
}

func sha256OfFile(path string) (string, error) {
	file, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer file.Close()
	hasher := sha256.New()
	if _, err := io.Copy(hasher, file); err != nil {
		return "", err
	}
	return hex.EncodeToString(hasher.Sum(nil)), nil
}

type multipartUpload struct {
	Path     string
	Filename string
	Form     map[string]string
	TooLarge bool
}

func readMultipartUpload(w http.ResponseWriter, r *http.Request, capBytes int64) (*multipartUpload, bool) {
	if !strings.HasPrefix(r.Header.Get("Content-Type"), "multipart/") {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "expected multipart/form-data"})
		return nil, false
	}
	reader, err := r.MultipartReader()
	if err != nil {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "expected multipart/form-data"})
		return nil, false
	}

	upload := &multipartUpload{Form: map[string]string{}}
	for {
		part, err := reader.NextPart()
		if errors.Is(err, io.EOF) {
			break
		}
		if err != nil {
			routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "expected multipart/form-data"})
			return nil, false
		}
		if part.FormName() == "file" {
			filename := part.FileName()
			tmp, createErr := os.CreateTemp("", "colony-upload-*.tar")
			if createErr != nil {
				part.Close()
				routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": createErr.Error()})
				return nil, false
			}
			tmpName := tmp.Name()
			written, copyErr := io.Copy(tmp, io.LimitReader(part, capBytes+1))
			part.Close()
			if copyErr != nil {
				tmp.Close()
				_ = os.Remove(tmpName)
				routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": copyErr.Error()})
				return nil, false
			}
			if written > capBytes {
				tmp.Close()
				_ = os.Remove(tmpName)
				routeutil.WriteJSON(w, http.StatusRequestEntityTooLarge, map[string]any{
					"error": fmt.Sprintf("upload exceeds %d bytes", capBytes),
				})
				return nil, false
			}
			if err := tmp.Sync(); err != nil {
				tmp.Close()
				_ = os.Remove(tmpName)
				routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
				return nil, false
			}
			if err := tmp.Close(); err != nil {
				_ = os.Remove(tmpName)
				routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
				return nil, false
			}
			upload.Path = tmpName
			upload.Filename = filename
			continue
		}
		data, readErr := io.ReadAll(part)
		part.Close()
		if readErr != nil {
			if upload.Path != "" {
				_ = os.Remove(upload.Path)
			}
			routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": readErr.Error()})
			return nil, false
		}
		name := part.FormName()
		if name == "" {
			name = ""
		}
		upload.Form[name] = strings.TrimSpace(string(data))
	}
	if upload.Path == "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "missing 'file' part"})
		return nil, false
	}
	return upload, true
}

func handleImportColony(w http.ResponseWriter, r *http.Request, deps Deps) {
	upload, ok := readMultipartUpload(w, r, deps.maxUploadBytes())
	if !ok {
		return
	}
	defer os.Remove(upload.Path)

	replaceExisting := strings.ToLower(upload.Form["replace_existing"]) == "true"
	var nameOverride *string
	if text := strings.TrimSpace(upload.Form["name"]); text != "" {
		nameOverride = &text
	}
	deps.extractUploadedArchive(w, upload.Path, upload.Filename, replaceExisting, nameOverride)
}

// extractUploadedArchive validates the staged archive and dispatches to the
// multi-root or legacy single-root importer.
func (d Deps) extractUploadedArchive(w http.ResponseWriter, uploadPath, uploadFilename string, replaceExisting bool, nameOverride *string) {
	if message, valid := archiveLooksValid(uploadPath); !valid {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "invalid tar archive: " + message})
		return
	}
	if hasMultiRootPrefix(uploadPath) {
		d.importMultiRoot(w, uploadPath, uploadFilename, replaceExisting)
		return
	}
	d.importLegacySingleRoot(w, uploadPath, uploadFilename, replaceExisting, nameOverride)
}
