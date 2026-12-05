import { api } from "./client";

/** One conversation of an external agent queen. */
export interface AgentConversation {
  session_id: string;
  peer: string;
  peer_name: string;
  /** A turn of hers is running in it now. */
  running: boolean;
  letters: number;
  last_at: string | null;
  flags?: {
    interrupted?: boolean;
    context_reset?: boolean;
    process_lost?: boolean;
    mcp?: "on" | "off";
  };
}

/** What an agent kind can do; the dashboard renders only declared abilities. */
export interface AgentCapabilities {
  streaming: boolean;
  resume: boolean;
  mcp: boolean;
  transcript: boolean;
}

/** A queen run by an external agent (`queen_mail.runners.<kind>`). */
export interface AgentQueen {
  kind: string;
  id: string;
  name: string;
  title: string;
  auth: string;
  model: string | null;
  capabilities: AgentCapabilities;
  conversations: AgentConversation[];
}

/** One thing in a conversation: a letter, words, a tool, a permission, or an end. */
export interface AgentTranscriptEntry {
  at: string;
  kind:
    | "letter"
    | "text"
    | "thinking"
    | "tool"
    | "tool_call"
    | "tool_result"
    | "plan"
    | "permission"
    | "usage"
    | "done"
    | "error";
  text: string;
  tool?: string;
  error?: boolean;
  flags?: Record<string, unknown>;
}

export const agentQueensApi = {
  list: () => api.get<{ agents: AgentQueen[] }>("/agent-queens"),

  transcript: (kind: string, queenId: string, conversationId: string) =>
    api.get<{ entries: AgentTranscriptEntry[] }>(
      `/agent-queens/${encodeURIComponent(kind)}/${encodeURIComponent(queenId)}/conversations/${encodeURIComponent(conversationId)}`,
    ),
};
