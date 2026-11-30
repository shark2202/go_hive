package routesskills

import (
	"archive/zip"
	"bytes"
	"errors"
	"fmt"
	"io"
	"net/http"
	"path"
	"path/filepath"
	"sort"
	"strings"
	"unicode/utf8"

	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
	"github.com/shark2202/go_hive/go-hive/internal/skills"
)

// ---------------------------------------------------------------------------
// Upload (multipart: SKILL.md OR .zip)
// ---------------------------------------------------------------------------

// Parity: core/framework/server/routes_skills.py::handle_upload_skill
func (d Deps) handleUploadSkill(w http.ResponseWriter, r *http.Request) {
	if !strings.HasPrefix(r.Header.Get("Content-Type"), "multipart/") {
		skillsRouteError(w, http.StatusBadRequest, "expected multipart/form-data")
		return
	}
	reader, err := r.MultipartReader()
	if err != nil {
		skillsRouteError(w, http.StatusBadRequest, "expected multipart/form-data")
		return
	}
	var uploadBytes []byte
	uploadFilename := ""
	form := map[string]string{}
	for {
		part, partErr := reader.NextPart()
		if errors.Is(partErr, io.EOF) {
			break
		}
		if partErr != nil {
			skillsRouteError(w, http.StatusBadRequest, "invalid multipart body")
			return
		}
		fieldName := part.FormName()
		if fieldName == "file" {
			data, readErr := io.ReadAll(io.LimitReader(part, skillsRouteMaxUploadBytes+1))
			uploadFilename = part.FileName()
			_ = part.Close()
			if readErr != nil {
				skillsRouteError(w, http.StatusBadRequest, readErr.Error())
				return
			}
			if len(data) > skillsRouteMaxUploadBytes {
				skillsRouteError(w, http.StatusRequestEntityTooLarge,
					fmt.Sprintf("upload exceeds %d bytes", skillsRouteMaxUploadBytes))
				return
			}
			uploadBytes = data
			continue
		}
		data, readErr := io.ReadAll(io.LimitReader(part, 1<<20))
		_ = part.Close()
		if readErr != nil {
			skillsRouteError(w, http.StatusBadRequest, readErr.Error())
			return
		}
		form[fieldName] = strings.TrimSpace(string(data))
	}
	if uploadBytes == nil {
		skillsRouteError(w, http.StatusBadRequest, "missing 'file' part")
		return
	}

	scopeKind := strings.ToLower(form["scope"])
	if scopeKind != "user" && scopeKind != "queen" {
		skillsRouteError(w, http.StatusBadRequest, "scope must be user|queen")
		return
	}
	targetID := strings.TrimSpace(form["target_id"])
	if scopeKind == "queen" && targetID == "" {
		skillsRouteError(w, http.StatusBadRequest, "target_id required for scope=queen")
		return
	}
	enabledValue, present := form["enabled"]
	if !present {
		enabledValue = "true"
	}
	enabled := strings.ToLower(enabledValue) != "false"
	replaceExisting := strings.ToLower(form["replace_existing"]) == "true"
	var nameOverride string
	if trimmed := strings.TrimSpace(form["name"]); trimmed != "" {
		nameOverride = trimmed
	}

	writeDir := ""
	var targetScope *skillsRouteQueenScope
	if scopeKind == "user" {
		writeDir = filepath.Join(d.Home.Root, "skills")
	} else {
		targetScope = d.queenScope(targetID)
		if targetScope == nil {
			skillsRouteError(w, http.StatusNotFound, "queen not found")
			return
		}
		writeDir = targetScope.writeDir
	}

	var draftName, draftDescription, draftBody string
	var draftFiles []map[string]any
	var extractErr string
	if bytes.HasPrefix(uploadBytes, skillsRouteZipMagic) || strings.HasSuffix(uploadFilename, ".zip") {
		draftName, draftDescription, draftBody, draftFiles, extractErr = skillsRouteExtractFromZip(uploadBytes, nameOverride)
	} else {
		draftName, draftDescription, draftBody, draftFiles, extractErr = skillsRouteExtractFromMD(uploadBytes, uploadFilename, nameOverride)
	}
	if extractErr != "" {
		skillsRouteError(w, http.StatusBadRequest, extractErr)
		return
	}
	draft, draftErr := skills.BuildSkillDraft(draftName, draftDescription, draftBody, draftFiles)
	if draftErr != "" || draft == nil {
		skillsRouteError(w, http.StatusBadRequest, draftErr)
		return
	}
	installed, writeErr, replaced := skills.WriteSkill(draft, writeDir, replaceExisting)
	if writeErr != "" || installed == "" {
		status := http.StatusInternalServerError
		if strings.Contains(writeErr, "already exists") {
			status = http.StatusConflict
		}
		skillsRouteError(w, status, writeErr)
		return
	}
	if targetScope != nil {
		now := skills.UTCNow()
		createdBy := skillsRouteRequesterID(r)
		targetScope.store.Upsert(draft.Name, &skills.OverrideEntry{
			Enabled:    &enabled,
			Provenance: skills.ProvenanceUserUICreated,
			CreatedAt:  &now,
			CreatedBy:  &createdBy,
		})
		if err := targetScope.store.Save(); err != nil {
			skillsRouteError(w, http.StatusInternalServerError, err.Error())
			return
		}
		d.reloadLiveSkills(&targetID)
	}
	var targetOut any
	if targetID != "" {
		targetOut = targetID
	}
	routeutil.WriteJSON(w, http.StatusCreated, map[string]any{
		"name":           draft.Name,
		"installed_path": installed,
		"replaced":       replaced,
		"scope":          scopeKind,
		"target_id":      targetOut,
		"enabled":        enabled,
	})
}

// skillsRouteExtractFromMD parses a lone SKILL.md upload. It mirrors
// _extract_from_md: (name, description, body, files, error string).
func skillsRouteExtractFromMD(raw []byte, filename, nameHint string) (string, string, string, []map[string]any, string) {
	if !utf8.Valid(raw) {
		return "", "", "", nil, "upload is not valid UTF-8"
	}
	name, description, body, errMsg := skillsRouteParseSkillMDText(string(raw))
	if errMsg != "" {
		return "", "", "", nil, errMsg
	}
	if nameHint != "" {
		name = nameHint
	}
	if name == "" && filename != "" {
		base := path.Base(strings.ReplaceAll(filename, "\\", "/"))
		stem := strings.TrimSuffix(base, path.Ext(base))
		if stem != "" && strings.ToLower(stem) != "skill" {
			name = strings.ToLower(stem)
		}
	}
	if name == "" {
		return "", "", "", nil, "could not determine skill name (pass 'name' form field)"
	}
	return name, description, body, []map[string]any{}, ""
}

// skillsRouteExtractFromZip parses a .zip bundle. SKILL.md must be inside the
// archive (root or a single enclosing folder), mirroring _extract_from_zip.
func skillsRouteExtractFromZip(raw []byte, nameHint string) (string, string, string, []map[string]any, string) {
	reader, err := zip.NewReader(bytes.NewReader(raw), int64(len(raw)))
	if err != nil {
		return "", "", "", nil, "invalid zip file"
	}
	names := make([]string, 0, len(reader.File))
	byName := make(map[string]*zip.File, len(reader.File))
	for _, file := range reader.File {
		names = append(names, file.Name)
		byName[file.Name] = file
	}
	skillMDs := []string{}
	for _, name := range names {
		if name == "SKILL.md" || strings.HasSuffix(name, "/SKILL.md") {
			skillMDs = append(skillMDs, name)
		}
	}
	if len(skillMDs) == 0 {
		return "", "", "", nil, "zip must contain SKILL.md at root"
	}
	sort.SliceStable(skillMDs, func(i, j int) bool {
		return strings.Count(skillMDs[i], "/") < strings.Count(skillMDs[j], "/")
	})
	rootSkillMD := skillMDs[0]
	rootPrefix := ""
	if rootSkillMD != "SKILL.md" {
		rootPrefix = rootSkillMD[:len(rootSkillMD)-len("SKILL.md")]
	}
	skillFile := byName[rootSkillMD]
	data, readErr := skillsRouteReadZipFile(skillFile)
	if readErr != nil {
		return "", "", "", nil, fmt.Sprintf("invalid zip file: %v", readErr)
	}
	name, description, body, errMsg := skillsRouteParseSkillMDText(strings.ToValidUTF8(string(data), "\uFFFD"))
	if errMsg != "" {
		return "", "", "", nil, errMsg
	}
	if nameHint != "" {
		name = nameHint
	}
	if name == "" && rootPrefix != "" {
		name = strings.Trim(rootPrefix, "/")
	}
	if name == "" {
		return "", "", "", nil, "could not determine skill name from zip"
	}
	files := []map[string]any{}
	for _, entryName := range names {
		if entryName == rootSkillMD || strings.HasSuffix(entryName, "/") {
			continue
		}
		if !strings.HasPrefix(entryName, rootPrefix) {
			continue
		}
		rel := entryName[len(rootPrefix):]
		if rel == "" || rel == "SKILL.md" {
			continue
		}
		entry := byName[entryName]
		content, contentErr := skillsRouteReadZipFile(entry)
		if contentErr != nil {
			return "", "", "", nil, fmt.Sprintf("invalid zip file: %v", contentErr)
		}
		if !utf8.Valid(content) {
			return "", "", "", nil, fmt.Sprintf("binary file '%s' not supported yet", rel)
		}
		files = append(files, map[string]any{"path": rel, "content": string(content)})
	}
	return name, description, body, files, ""
}

func skillsRouteReadZipFile(file *zip.File) ([]byte, error) {
	if file == nil {
		return nil, errors.New("missing archive entry")
	}
	reader, err := file.Open()
	if err != nil {
		return nil, err
	}
	defer reader.Close()
	data, err := io.ReadAll(io.LimitReader(reader, skillsRouteMaxUploadBytes+1))
	if err != nil {
		return nil, err
	}
	if len(data) > skillsRouteMaxUploadBytes {
		return nil, fmt.Errorf("entry exceeds %d bytes", skillsRouteMaxUploadBytes)
	}
	return data, nil
}

// skillsRouteParseSkillMDText is the lightweight frontmatter split used by
// uploads, mirroring _parse_skill_md_text: only name/description/body.
func skillsRouteParseSkillMDText(text string) (string, string, string, string) {
	if !strings.HasPrefix(text, "---") {
		return "", "", "", "SKILL.md must start with '---' frontmatter"
	}
	parts := strings.SplitN(text, "---", 3)
	if len(parts) < 3 {
		return "", "", "", "SKILL.md frontmatter is malformed"
	}
	frontmatter := parts[1]
	body := strings.TrimLeft(parts[2], "\n")
	name := ""
	description := ""
	for _, line := range strings.Split(strings.ReplaceAll(frontmatter, "\r\n", "\n"), "\n") {
		line = strings.TrimSpace(line)
		if strings.HasPrefix(line, "name:") {
			name = strings.Trim(strings.TrimSpace(strings.SplitN(line, ":", 2)[1]), "\"'")
		} else if strings.HasPrefix(line, "description:") {
			description = strings.Trim(strings.TrimSpace(strings.SplitN(line, ":", 2)[1]), "\"'")
		}
	}
	return name, description, body, ""
}
