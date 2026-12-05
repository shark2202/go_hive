// Package acp runs queens through ACP v1 agents (Hermes today, adapters for
// Claude Code and Codex later): a JSON-RPC client over stdio, one process per
// conversation, session/new|resume|load, permission decisions, a workspace-
// confined FS bridge, and an append-only replayable transcript.
package acp
