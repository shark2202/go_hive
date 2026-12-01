package routescoloniesimport

// Tar reading, member planning and safe extraction for the import routes.
//
// Parity: framework/server/routes_colonies.py::_safe_extract_tar
// Parity: framework/server/routes_colonies.py::_plan_multi_root
//
// The extractor never trusts a member name: absolute paths, ".." segments,
// symlinks/hardlinks and device nodes are refused, and every resolved target
// (including through pre-existing symlinked parents) must stay under the
// destination. Multi-root archives are planned first so a bad member aborts
// before anything is written.

import (
	"archive/tar"
	"bufio"
	"compress/bzip2"
	"compress/gzip"
	"errors"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strings"

	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

type archiveStream struct {
	file *os.File
	gz   *gzip.Reader
}

func (s *archiveStream) Close() error {
	if s.gz != nil {
		_ = s.gz.Close()
	}
	return s.file.Close()
}

func openColonyArchive(archivePath string) (*tar.Reader, io.Closer, error) {
	file, err := os.Open(archivePath)
	if err != nil {
		return nil, nil, err
	}
	buffered := bufio.NewReader(file)
	stream := &archiveStream{file: file}
	header, _ := buffered.Peek(6)
	switch {
	case len(header) >= 2 && header[0] == 0x1f && header[1] == 0x8b:
		gz, err := gzip.NewReader(buffered)
		if err != nil {
			file.Close()
			return nil, nil, err
		}
		stream.gz = gz
		return tar.NewReader(gz), stream, nil
	case len(header) >= 3 && string(header[:3]) == "BZh":
		return tar.NewReader(bzip2.NewReader(buffered)), stream, nil
	case len(header) >= 6 && header[0] == 0xfd && header[1] == 0x37 && header[2] == 0x7a && header[3] == 0x58 && header[4] == 0x5a && header[5] == 0x00:
		file.Close()
		return nil, nil, errors.New("xz compression is not supported")
	case len(header) >= 4 && header[0] == 0x28 && header[1] == 0xb5 && header[2] == 0x2f && header[3] == 0xfd:
		file.Close()
		return nil, nil, errors.New("zstd compression is not supported")
	default:
		return tar.NewReader(buffered), stream, nil
	}
}

func forEachArchiveMember(archivePath string, fn func(*tar.Header) error) error {
	reader, closer, err := openColonyArchive(archivePath)
	if err != nil {
		return err
	}
	defer closer.Close()
	for {
		header, err := reader.Next()
		if errors.Is(err, io.EOF) {
			return nil
		}
		if err != nil {
			return err
		}
		if err := fn(header); err != nil {
			return err
		}
	}
}

func normaliseMemberName(name string) string {
	return strings.TrimPrefix(name, "./")
}

func memberPathParts(name string) []string {
	parts := []string{}
	for _, segment := range strings.Split(name, "/") {
		if segment == "" || segment == "." {
			continue
		}
		parts = append(parts, segment)
	}
	return parts
}

func containsDotDot(parts []string) bool {
	for _, part := range parts {
		if part == ".." {
			return true
		}
	}
	return false
}

func hasMultiRootPrefix(archivePath string) bool {
	found := false
	_ = forEachArchiveMember(archivePath, func(header *tar.Header) error {
		name := normaliseMemberName(header.Name)
		if strings.HasPrefix(name, "colonies/") || strings.HasPrefix(name, "agents/") ||
			strings.HasPrefix(name, "queens/") || strings.HasPrefix(name, "memories/") {
			found = true
			return io.EOF
		}
		return nil
	})
	return found
}

func archiveTopLevel(archivePath string) (string, string) {
	tops := map[string]struct{}{}
	var scanErr string
	err := forEachArchiveMember(archivePath, func(header *tar.Header) error {
		name := header.Name
		if name == "" || strings.HasPrefix(name, "/") {
			scanErr = "invalid member path: '" + name + "'"
			return io.EOF
		}
		parts := memberPathParts(name)
		if len(parts) == 0 || parts[0] == ".." {
			scanErr = "invalid member path: '" + name + "'"
			return io.EOF
		}
		first := parts[0]
		if first == "." && len(parts) > 1 {
			first = parts[1]
		}
		if first != "" {
			tops[first] = struct{}{}
		}
		return nil
	})
	if err != nil && !errors.Is(err, io.EOF) {
		return "", "invalid tar archive: " + err.Error()
	}
	if scanErr != "" {
		return "", scanErr
	}
	if len(tops) != 1 {
		return "", "archive must contain exactly one top-level directory"
	}
	for top := range tops {
		return top, ""
	}
	return "", "archive must contain exactly one top-level directory"
}

type multiRootGroup struct {
	Prefix string
	Dest   string
}

type multiRootPlan struct {
	Kinds map[string][]multiRootGroup
}

func classifyMultiRootMember(name string) (string, string, bool) {
	parts := memberPathParts(name)
	if len(parts) == 0 {
		return "", "", false
	}
	switch parts[0] {
	case "colonies":
		if len(parts) >= 2 {
			return "colonies", "colonies/" + parts[1], true
		}
	case "queens":
		if len(parts) >= 2 {
			return "queens", "queens/" + parts[1], true
		}
	case "memories":
		return "memories", "memories", true
	case "agents":
		if len(parts) >= 2 {
			if parts[1] == "queens" {
				if len(parts) >= 5 && parts[3] == "sessions" {
					return "agents_queen", "agents/queens/" + parts[2] + "/sessions/" + parts[4], true
				}
				return "", "", false
			}
			if len(parts) >= 3 && parts[2] == "worker" {
				return "agents_worker", "agents/" + parts[1] + "/worker", true
			}
		}
	}
	return "", "", false
}

func planMultiRoot(deps Deps, archivePath string) (multiRootPlan, string) {
	plan := multiRootPlan{Kinds: map[string][]multiRootGroup{
		"colonies":      {},
		"queens":        {},
		"memories":      {},
		"agents_worker": {},
		"agents_queen":  {},
	}}
	seenPrefixes := map[string]map[string]struct{}{}
	unrecognised := map[string]struct{}{}
	var planErr string

	err := forEachArchiveMember(archivePath, func(header *tar.Header) error {
		name := normaliseMemberName(header.Name)
		parts := memberPathParts(name)
		if name == "" || strings.HasPrefix(name, "/") || containsDotDot(parts) {
			planErr = "invalid member path: '" + header.Name + "'"
			return io.EOF
		}
		kind, prefix, ok := classifyMultiRootMember(name)
		if !ok {
			if len(parts) > 0 {
				unrecognised[parts[0]] = struct{}{}
			}
			return nil
		}
		if seenPrefixes[kind] == nil {
			seenPrefixes[kind] = map[string]struct{}{}
		}
		if _, duplicate := seenPrefixes[kind][prefix]; duplicate {
			return nil
		}
		prefixParts := memberPathParts(prefix)
		var dest string
		switch kind {
		case "colonies":
			if message := ValidateColonyName(prefixParts[1]); message != "" {
				planErr = message
				return io.EOF
			}
			dest = filepath.Join(deps.Home.ColoniesDir(), prefixParts[1])
		case "queens":
			if message := validateColonySessionSegment(prefixParts[1], "queen id"); message != "" {
				planErr = message
				return io.EOF
			}
			dest = filepath.Join(deps.Home.Root, "queens", prefixParts[1])
		case "memories":
			dest = deps.Home.MemoriesDir()
		case "agents_worker":
			if message := ValidateColonyName(prefixParts[1]); message != "" {
				planErr = message
				return io.EOF
			}
			dest = filepath.Join(deps.Home.Root, "agents", prefixParts[1], "worker")
		case "agents_queen":
			queen, sessionID := prefixParts[2], prefixParts[4]
			if message := validateColonySessionSegment(queen, "queen name"); message != "" {
				planErr = message
				return io.EOF
			}
			if message := validateColonySessionSegment(sessionID, "queen session id"); message != "" {
				planErr = message
				return io.EOF
			}
			dest = filepath.Join(deps.Home.Root, "agents", "queens", queen, "sessions", sessionID)
		}
		seenPrefixes[kind][prefix] = struct{}{}
		plan.Kinds[kind] = append(plan.Kinds[kind], multiRootGroup{Prefix: prefix, Dest: dest})
		return nil
	})
	if err != nil && !errors.Is(err, io.EOF) {
		return plan, "invalid tar archive: " + err.Error()
	}
	if planErr != "" {
		return plan, planErr
	}
	hasGroups := false
	for _, groups := range plan.Kinds {
		if len(groups) > 0 {
			hasGroups = true
			break
		}
	}
	if !hasGroups {
		roots := make([]string, 0, len(unrecognised))
		for root := range unrecognised {
			roots = append(roots, root)
		}
		sort.Strings(roots)
		got := strings.Join(roots, ", ")
		if got == "" {
			got = "(none)"
		}
		return plan, "tar has no recognised top-level prefix " +
			"(expected colonies/, queens/, memories/, agents/<name>/worker/, " +
			"agents/queens/<queen>/sessions/<sid>/; got: " + got + ")"
	}
	return plan, ""
}

func secureTarget(base, rel string) (string, bool) {
	target := filepath.Join(base, rel)
	if !PathWithin(target, base) {
		return "", false
	}
	if _, err := os.Lstat(target); err == nil {
		resolved, resolveErr := filepath.EvalSymlinks(target)
		if resolveErr != nil || !PathWithin(resolved, base) {
			return "", false
		}
		return resolved, true
	}
	parent := filepath.Dir(target)
	existing := parent
	var tail []string
	for {
		if _, err := os.Lstat(existing); err == nil {
			break
		}
		tail = append([]string{filepath.Base(existing)}, tail...)
		next := filepath.Dir(existing)
		if next == existing {
			break
		}
		existing = next
	}
	resolved, err := filepath.EvalSymlinks(existing)
	if err != nil {
		resolved = existing
	}
	if !PathWithin(resolved, base) {
		return "", false
	}
	for _, segment := range tail {
		resolved = filepath.Join(resolved, segment)
	}
	return filepath.Join(resolved, filepath.Base(target)), true
}

func safeExtractArchive(archivePath, dest, stripPrefix string, exclude []string, atomic bool) (int, string) {
	base, err := filepath.Abs(dest)
	if err != nil {
		return 0, err.Error()
	}
	if err := os.MkdirAll(base, 0o755); err != nil {
		return 0, err.Error()
	}
	if resolved, err := filepath.EvalSymlinks(base); err == nil {
		base = resolved
	}
	prefixWithSep := ""
	if stripPrefix != "" {
		prefixWithSep = stripPrefix + "/"
	}

	reader, closer, openErr := openColonyArchive(archivePath)
	if openErr != nil {
		return 0, "invalid tar archive: " + openErr.Error()
	}
	defer closer.Close()

	filesExtracted := 0
	for {
		header, nextErr := reader.Next()
		if errors.Is(nextErr, io.EOF) {
			break
		}
		if nextErr != nil {
			return filesExtracted, "invalid tar archive: " + nextErr.Error()
		}
		name := normaliseMemberName(header.Name)
		if name == "" {
			continue
		}
		rel := name
		if stripPrefix != "" {
			if name == stripPrefix {
				continue
			}
			if !strings.HasPrefix(name, prefixWithSep) {
				continue
			}
			rel = name[len(prefixWithSep):]
		}
		if rel == "" || rel == "." {
			continue
		}
		skip := false
		for _, excluded := range exclude {
			if rel == excluded || strings.HasPrefix(rel, excluded+"/") {
				skip = true
				break
			}
		}
		if skip {
			continue
		}
		parts := memberPathParts(rel)
		if containsDotDot(parts) {
			return filesExtracted, "path traversal in member: '" + header.Name + "'"
		}
		switch header.Typeflag {
		case tar.TypeSymlink, tar.TypeLink:
			return filesExtracted, "symlinks/hardlinks not supported: '" + header.Name + "'"
		case tar.TypeChar, tar.TypeBlock, tar.TypeFifo:
			return filesExtracted, "device/fifo not supported: '" + header.Name + "'"
		}

		target, ok := secureTarget(base, filepath.FromSlash(rel))
		if !ok {
			return filesExtracted, "member escapes destination: '" + header.Name + "'"
		}
		if header.Typeflag == tar.TypeDir {
			if err := os.MkdirAll(target, 0o755); err != nil {
				return filesExtracted, err.Error()
			}
			continue
		}
		if header.Typeflag != tar.TypeReg && header.Typeflag != tar.TypeRegA {
			return filesExtracted, "unsupported member: '" + header.Name + "'"
		}
		if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
			return filesExtracted, err.Error()
		}

		mode := os.FileMode(0o644)
		if header.Mode != 0 {
			mode = os.FileMode(header.Mode) & 0o755
		}
		if atomic {
			tmp, err := os.CreateTemp(filepath.Dir(target), ".import.*.tmp")
			if err != nil {
				return filesExtracted, err.Error()
			}
			tmpName := tmp.Name()
			if _, err := io.Copy(tmp, reader); err != nil {
				tmp.Close()
				_ = os.Remove(tmpName)
				return filesExtracted, err.Error()
			}
			if err := tmp.Chmod(mode); err != nil {
				tmp.Close()
				_ = os.Remove(tmpName)
				return filesExtracted, err.Error()
			}
			if err := tmp.Close(); err != nil {
				_ = os.Remove(tmpName)
				return filesExtracted, err.Error()
			}
			if err := os.Rename(tmpName, target); err != nil {
				_ = os.Remove(tmpName)
				return filesExtracted, err.Error()
			}
		} else {
			out, err := os.Create(target)
			if err != nil {
				return filesExtracted, err.Error()
			}
			if _, err := io.Copy(out, reader); err != nil {
				out.Close()
				return filesExtracted, err.Error()
			}
			if err := out.Chmod(mode); err != nil {
				out.Close()
				return filesExtracted, err.Error()
			}
			if err := out.Close(); err != nil {
				return filesExtracted, err.Error()
			}
		}
		filesExtracted++
	}
	return filesExtracted, ""
}

func archiveHasMemberPrefix(archivePath, prefix string) bool {
	found := false
	_ = forEachArchiveMember(archivePath, func(header *tar.Header) error {
		if strings.HasPrefix(normaliseMemberName(header.Name), prefix) {
			found = true
			return io.EOF
		}
		return nil
	})
	return found
}

func removeMatchingGlob(dir, pattern string) {
	matches, err := filepath.Glob(filepath.Join(dir, pattern))
	if err != nil {
		return
	}
	for _, match := range matches {
		_ = os.Remove(match)
	}
}

func archiveLooksValid(archivePath string) (string, bool) {
	reader, closer, err := openColonyArchive(archivePath)
	if err != nil {
		return err.Error(), false
	}
	defer closer.Close()
	_, err = reader.Next()
	if err == nil || errors.Is(err, io.EOF) {
		return "", true
	}
	return err.Error(), false
}

func (d Deps) importLegacySingleRoot(w http.ResponseWriter, archivePath, uploadFilename string, replaceExisting bool, nameOverride *string) {
	top, topErr := archiveTopLevel(archivePath)
	if topErr != "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": topErr})
		return
	}
	colonyID := top
	if nameOverride != nil && *nameOverride != "" {
		colonyID = *nameOverride
	}
	if message := ValidateColonyName(colonyID); message != "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": message})
		return
	}
	target := filepath.Join(d.Home.ColoniesDir(), colonyID)
	if _, err := os.Stat(target); err == nil {
		if !replaceExisting {
			routeutil.WriteJSON(w, http.StatusConflict, map[string]any{
				"error": "colony already exists",
				"name":  colonyID,
				"hint":  "set replace_existing=true to overwrite",
			})
			return
		}
		if err := os.RemoveAll(target); err != nil {
			routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
			return
		}
	}

	files, extractErr := safeExtractArchive(archivePath, target, top, nil, false)
	if extractErr != "" {
		_ = os.RemoveAll(target)
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": extractErr})
		return
	}
	routeutil.WriteJSON(w, http.StatusCreated, map[string]any{
		"name":           colonyID,
		"path":           target,
		"files_imported": files,
		"replaced":       replaceExisting,
	})
}

func (d Deps) importMultiRoot(w http.ResponseWriter, archivePath, uploadFilename string, replaceExisting bool) {
	plan, planErr := planMultiRoot(d, archivePath)
	if planErr != "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": planErr})
		return
	}

	primaryColonyID := ""
	primaryColonyTarget := ""
	for _, group := range plan.Kinds["colonies"] {
		parts := memberPathParts(group.Prefix)
		primaryColonyID = parts[1]
		primaryColonyTarget = group.Dest
		if _, err := os.Stat(group.Dest); err == nil {
			if !replaceExisting {
				routeutil.WriteJSON(w, http.StatusConflict, map[string]any{
					"error": "colony already exists",
					"name":  primaryColonyID,
					"hint":  "set replace_existing=true to overwrite",
				})
				return
			}
			if err := os.RemoveAll(group.Dest); err != nil {
				routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
				return
			}
		}
	}
	if len(plan.Kinds["colonies"]) == 0 {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "tar missing required colonies/<name>/ root"})
		return
	}

	for _, group := range plan.Kinds["queens"] {
		if archiveHasMemberPrefix(archivePath, group.Prefix+"/avatar.") {
			removeMatchingGlob(group.Dest, "avatar.*")
		}
	}

	summary := map[string]map[string]int{}
	extractedDests := []string{}
	abort := func(message string) {
		for _, dest := range extractedDests {
			_ = os.RemoveAll(dest)
		}
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": message})
	}

	for _, kind := range []string{"colonies", "queens", "memories", "agents_worker", "agents_queen"} {
		inPlace := kind == "queens" || kind == "memories"
		for _, group := range plan.Kinds[kind] {
			var exclude []string
			if kind == "queens" {
				exclude = []string{"sessions"}
			}
			files, extractErr := safeExtractArchive(archivePath, group.Dest, group.Prefix, exclude, inPlace)
			if extractErr != "" {
				abort(extractErr)
				return
			}
			if _, ok := summary[kind]; !ok {
				summary[kind] = map[string]int{"files": 0}
			}
			summary[kind]["files"] += files
			if !inPlace {
				extractedDests = append(extractedDests, group.Dest)
			}
		}
	}

	totalFiles := 0
	byRoot := map[string]any{}
	for kind, entry := range summary {
		totalFiles += entry["files"]
		byRoot[kind] = map[string]any{"files": entry["files"]}
	}
	var primaryPath any
	if primaryColonyTarget != "" {
		primaryPath = primaryColonyTarget
	}
	routeutil.WriteJSON(w, http.StatusCreated, map[string]any{
		"name":           primaryColonyID,
		"path":           primaryPath,
		"files_imported": totalFiles,
		"by_root":        byRoot,
		"replaced":       replaceExisting,
	})
}
