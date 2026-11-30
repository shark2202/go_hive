package routesskills

import (
	"errors"
	"log"
	"net/http"
	"os"
	"path/filepath"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
	"github.com/shark2202/go_hive/go-hive/internal/skills"
)

// ---------------------------------------------------------------------------
// A queen's requests to add a skill to the shared library
// ---------------------------------------------------------------------------

// Parity: core/framework/server/routes_skills.py::handle_list_skill_installs
func (d Deps) handleListSkillInstalls(w http.ResponseWriter, r *http.Request) {
	sessionDir, ok := d.installSessionDir(r.PathValue("session_id"))
	if !ok {
		skillsRouteError(w, http.StatusNotFound, "session not found")
		return
	}
	library := filepath.Join(d.Home.Root, "skills")
	rows := []map[string]any{}
	for _, pending := range skills.PendingRequests(sessionDir) {
		replaces := false
		if _, err := os.Stat(filepath.Join(library, pending.Name)); err == nil {
			replaces = true
		}
		rows = append(rows, map[string]any{
			"id":           pending.ID,
			"name":         pending.Name,
			"description":  pending.Description,
			"body":         pending.Body,
			"files":        pending.Files,
			"requested_at": pending.RequestedAt,
			"replaces":     replaces,
		})
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"requests": rows})
}

// Parity: core/framework/server/routes_skills.py::handle_decide_skill_install
func (d Deps) handleDecideSkillInstall(w http.ResponseWriter, r *http.Request) {
	sessionID := r.PathValue("session_id")
	sessionDir, ok := d.installSessionDir(sessionID)
	if !ok {
		skillsRouteError(w, http.StatusNotFound, "session not found")
		return
	}
	payload, ok := skillsRouteDecodeJSONBody(r)
	if !ok {
		skillsRouteError(w, http.StatusBadRequest, "invalid JSON body")
		return
	}
	decision, _ := payload["decision"].(string)
	if decision != "approve" && decision != "deny" {
		skillsRouteError(w, http.StatusBadRequest, "decision must be 'approve' or 'deny'")
		return
	}
	requestID := r.PathValue("request_id")
	pending, err := skills.PendingRequest(sessionDir, requestID)
	if err != nil {
		var notFound *skills.RequestNotFound
		var decided *skills.RequestDecided
		switch {
		case errors.As(err, &notFound):
			skillsRouteError(w, http.StatusNotFound, err.Error())
		case errors.As(err, &decided):
			skillsRouteError(w, http.StatusConflict, err.Error())
		default:
			skillsRouteError(w, http.StatusInternalServerError, err.Error())
		}
		return
	}

	name := pending.Name
	result := map[string]any{"name": name, "decision": decision}
	note := ""
	if decision == "approve" {
		draft, draftErr := skills.DraftOf(pending)
		if draftErr != nil {
			skillsRouteError(w, http.StatusUnprocessableEntity, draftErr.Error())
			return
		}
		installed, writeErr, replaced := skills.WriteSkill(draft, filepath.Join(d.Home.Root, "skills"), true)
		if writeErr != "" || installed == "" {
			message := writeErr
			if message == "" {
				message = "failed to write skill folder"
			}
			skillsRouteError(w, http.StatusInternalServerError, message)
			return
		}
		if err := skills.MarkDecided(sessionDir, requestID, skills.InstallStatusApproved); err != nil {
			skillsRouteError(w, http.StatusInternalServerError, err.Error())
			return
		}
		d.reloadLiveSkills(nil)
		result["installed_path"] = installed
		result["replaced"] = replaced
		replacedText := ""
		if replaced {
			replacedText = ", replacing the shared skill of that name"
		}
		note = "[The user approved adding your skill '" + name + "' to the shared skill library" +
			replacedText + ". Every queen and colony can use it now, and it's in your skills catalog from your next turn.]"
	} else {
		if err := skills.MarkDecided(sessionDir, requestID, skills.InstallStatusDenied); err != nil {
			skillsRouteError(w, http.StatusInternalServerError, err.Error())
			return
		}
		note = "[The user declined adding your skill '" + name + "' to the shared skill library, so it isn't installed. Don't install it another way.]"
	}

	live := d.getSession(sessionID)
	queenTold := false
	if live != nil {
		queenTold = skillsRouteTellQueen(live, note)
	}
	result["queen_told"] = queenTold
	if live != nil && live.EventBus != nil {
		nodeID := "queen"
		executionID := live.ID
		event := eventbus.NewAgentEvent(eventbus.EventSkillInstallDecided, "queen")
		event.NodeID = &nodeID
		event.ExecutionID = &executionID
		event.Data = map[string]any{"request_id": requestID, "name": name, "decision": decision}
		live.EventBus.Publish(event)
	}
	routeutil.WriteJSON(w, http.StatusOK, result)
}

func (d Deps) getSession(sessionID string) *SessionRef {
	if d.GetSession == nil {
		return nil
	}
	return d.GetSession(sessionID)
}

// installSessionDir resolves the folder of the URL's session, running or not.
// A live session with a queen dir wins; otherwise the stored session tree is
// searched and must exist.
func (d Deps) installSessionDir(sessionID string) (string, bool) {
	if !skillsRouteSessionIDPattern.MatchString(sessionID) {
		return "", false
	}
	if live := d.getSession(sessionID); live != nil && live.QueenDir != "" {
		return live.QueenDir, true
	}
	if d.FindSessionDir == nil {
		return "", false
	}
	sessionDir, err := d.FindSessionDir(d.Home, sessionID)
	if err != nil {
		return "", false
	}
	info, statErr := os.Stat(sessionDir)
	if statErr != nil || !info.IsDir() {
		return "", false
	}
	return sessionDir, true
}

func skillsRouteTellQueen(session *SessionRef, message string) bool {
	if session == nil || session.TellQueen == nil {
		return false
	}
	return session.TellQueen(message)
}

// ---------------------------------------------------------------------------
// Reload fan-out
// ---------------------------------------------------------------------------

// reloadQueenSkills reloads the request-scoped admin manager and every live
// runtime the session manager exposes, mirroring _reload_scope. The returned
// report describes the live fan-out (how many catalogs rebuilt, which failed);
// per-runtime failures are logged and never fail the caller.
func (d Deps) reloadQueenSkills(scope *skillsRouteQueenScope) skills.ReloadReport {
	if scope == nil {
		return skills.ReloadReport{}
	}
	if scope.manager != nil {
		lock := scope.manager.MutationLock()
		lock.Lock()
		if err := scope.manager.Reload(); err != nil {
			log.Printf("skills: primary manager reload failed: %v", err)
		}
		lock.Unlock()
	}
	return d.reloadLiveSkills(&scope.queenID)
}

// reloadLiveSkills reloads the live catalogs a skill change reaches through the
// session manager's skills-facing view. The SessionManager cannot satisfy
// skills.LiveSessionManager itself (its ListSessions returns *Session), so the
// bridge in live_skills.go adapts it; a nil manager yields an empty report.
func (d Deps) reloadLiveSkills(queenID *string) skills.ReloadReport {
	if d.LiveSkills == nil {
		return skills.ReloadReport{}
	}
	return skills.ReloadLiveSkillsReport(d.LiveSkills(), queenID)
}
