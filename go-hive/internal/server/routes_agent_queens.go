package server

import "net/http"

// The additive dashboard routes for every external agent queen. The legacy
// /api/claude-code-queens routes keep their own envelope and fields; these
// routes use the new {agents:[...]} envelope and never replace them.

// RegisterAgentQueenRoutes mounts the generic agent-queen views.
func RegisterAgentQueenRoutes(mux *http.ServeMux, deps AgentQueenRouteDeps) {
	mux.HandleFunc("GET /api/agent-queens", func(w http.ResponseWriter, r *http.Request) {
		if !deps.Enabled || deps.Agents == nil {
			writeJSON(w, http.StatusOK, map[string]any{"agents": []any{}})
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"agents": deps.Agents()})
	})
	mux.HandleFunc("GET /api/agent-queens/{kind}/{queen_id}/conversations/{conversation_id}", func(w http.ResponseWriter, r *http.Request) {
		kind := r.PathValue("kind")
		queenID := r.PathValue("queen_id")
		conversationID := r.PathValue("conversation_id")
		if deps.Transcript == nil {
			writeJSON(w, http.StatusNotFound, map[string]any{"error": "no agent runtime"})
			return
		}
		entries, known := deps.Transcript(kind, queenID, conversationID)
		if !known {
			writeJSON(w, http.StatusNotFound, map[string]any{"error": "unknown conversation"})
			return
		}
		if entries == nil {
			entries = []map[string]any{}
		}
		writeJSON(w, http.StatusOK, map[string]any{"entries": entries})
	})
}
