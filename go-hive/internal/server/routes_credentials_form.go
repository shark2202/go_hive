package server

// Parity: framework/server/routes_credentials.py::handle_credential_form
//
// The credential-form handler, its key-hint order and its persistence path
// live in internal/server/routescredentials; that subpackage owns the route the
// credential registration mounts. This file keeps the parent-side session
// projection the handler reads: the live SessionManager is projected onto the
// narrow SessionRef seam instead of exposing *Session.

import "github.com/shark2202/go_hive/go-hive/internal/server/routescredentials"

// credentialFormSession projects the live SessionManager onto the narrow
// session seam the moved credential-form handler reads. A nil manager or an
// unknown session id reports "not found", which the handler answers with the
// historical 404 envelope; a known session with no live chat runtime reaches
// the handler as a nil Chat and answers 503 "Queen not available".
func credentialFormSession(manager *SessionManager) func(string) (routescredentials.SessionRef, bool) {
	return func(sessionID string) (routescredentials.SessionRef, bool) {
		if manager == nil {
			return routescredentials.SessionRef{}, false
		}
		session := manager.GetSession(sessionID)
		if session == nil {
			return routescredentials.SessionRef{}, false
		}
		return routescredentials.SessionRef{Chat: session.Chat}, true
	}
}
