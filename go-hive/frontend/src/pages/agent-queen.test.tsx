import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

const list = vi.fn();
const transcript = vi.fn();

vi.mock("@/api/agent-queens", () => ({
  agentQueensApi: {
    list: () => list(),
    transcript: (kind: string, queenId: string, conversationId: string) => transcript(kind, queenId, conversationId),
  },
}));

import AgentQueenPage from "./agent-queen";

const ACP = {
  kind: "acp",
  id: "queen_acp",
  name: "Hermes",
  title: "ACP",
  auth: "agent",
  model: null,
  capabilities: { streaming: true, resume: true, mcp: true, transcript: true },
  conversations: [
    {
      session_id: "conv-1",
      peer: "queen_ava",
      peer_name: "Ava",
      running: true,
      letters: 2,
      last_at: "2026-10-25T10:00:04Z",
      flags: { interrupted: true, context_reset: true },
    },
  ],
};

function renderPage(kind = "acp", queenId = "queen_acp") {
  return render(
    <MemoryRouter initialEntries={[`/agent-queens/${kind}/${queenId}`]}>
      <Routes>
        <Route path="/agent-queens/:kind/:queenId" element={<AgentQueenPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("AgentQueenPage", () => {
  beforeEach(() => {
    list.mockReset();
    transcript.mockReset();
    list.mockResolvedValue({ agents: [ACP] });
    transcript.mockResolvedValue({
      entries: [
        { at: "2026-10-25T10:00:00Z", kind: "letter", text: "[Ava(queen_ava)]: Ping?" },
        { at: "2026-10-25T10:00:01Z", kind: "tool_call", tool: "Bash", text: "ls" },
        { at: "2026-10-25T10:00:02Z", kind: "text", text: "pong." },
        { at: "2026-10-25T10:00:04Z", kind: "done", text: "pong." },
      ],
    });
  });

  it("lists an ACP queen and renders her transcript", async () => {
    renderPage();

    expect(await screen.findByText("[Ava(queen_ava)]: Ping?")).toBeTruthy();
    expect(screen.getByText("Bash")).toBeTruthy();
    expect(screen.getAllByText("pong.").length).toBeGreaterThan(0);
    expect(screen.getByText(/acp · ACP · agent · read only/)).toBeTruthy();
    expect(screen.getByText("interrupted")).toBeTruthy();
    expect(screen.getByText("context reset")).toBeTruthy();
    expect(transcript).toHaveBeenCalledWith("acp", "queen_acp", "conv-1");
  });

  it("does not match a queen of another kind", async () => {
    renderPage("claude-code", "queen_acp");

    expect(await screen.findByText(/No queen queen_acp runs as claude-code here/)).toBeTruthy();
  });
});
