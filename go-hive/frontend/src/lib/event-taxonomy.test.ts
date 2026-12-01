import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";

import type { AgentEvent, EventTypeName } from "../api/types";
import { newReplayState, replayEvent, sseEventToChatMessage } from "./chat-helpers";

// The Go backend emits a per-turn lifecycle envelope that Python's permanent
// queen loop does not. contracts/event-taxonomy/extensions.json is the
// machine-checked allowlist behind that difference; this test keeps the
// frontend consumer contract honest: every registered name must remain a real
// EventTypeName, must not synthesize a duplicate chat bubble, and
// execution_started must still advance the replay turn counter that message
// ids depend on.

interface TaxonomyExtension {
  event: string;
  expected_in_chat_flow: boolean;
}

function registryPath(): string {
  const candidates = [
    // vitest runs with cwd = frontend root.
    path.resolve(process.cwd(), "../../contracts/event-taxonomy/extensions.json"),
    // Defensive alternative when invoked from the repository root.
    path.resolve(process.cwd(), "go_hive/contracts/event-taxonomy/extensions.json"),
  ];
  const found = candidates.find((candidate) => fs.existsSync(candidate));
  if (!found) {
    throw new Error(`extension registry not found; tried ${candidates.join(", ")}`);
  }
  return found;
}

function registeredEvents(): TaxonomyExtension[] {
  const document = JSON.parse(fs.readFileSync(registryPath(), "utf8")) as {
    extensions: TaxonomyExtension[];
  };
  return document.extensions;
}

let seq = 0;

function makeEvent(overrides: Partial<AgentEvent>): AgentEvent {
  seq += 1;
  return {
    type: "execution_started",
    stream_id: "queen",
    node_id: "queen",
    execution_id: "exec-1",
    data: {},
    timestamp: "2026-01-01T00:00:00Z",
    correlation_id: null,
    colony_id: null,
    seq,
    ...overrides,
  };
}

describe("Go chat lifecycle extension registry", () => {
  // Typed as EventTypeName[] on purpose: if the frontend union drops one of
  // these names, `tsc` fails here even though tests are outside the build.
  const EXPECTED_CHAT_FLOW: EventTypeName[] = [
    "execution_started",
    "execution_completed",
    "node_loop_started",
    "node_loop_completed",
  ];

  it("keeps the registry's expected chat-flow set equal to the typed contract", () => {
    const registered = registeredEvents()
      .filter((extension) => extension.expected_in_chat_flow)
      .map((extension) => extension.event);
    expect(new Set(registered)).toEqual(new Set(EXPECTED_CHAT_FLOW));
  });

  it("never renders a non-error lifecycle frame as a duplicate chat bubble", () => {
    for (const event of [
      "execution_started",
      "execution_completed",
      "node_loop_started",
      "node_loop_completed",
    ] as const) {
      const message = sseEventToChatMessage(makeEvent({ type: event }), "thread-1");
      expect(message, event).toBeNull();
    }
  });

  it("still renders execution_failed as the system error bubble", () => {
    const message = sseEventToChatMessage(
      makeEvent({ type: "execution_failed", data: { error: "boom" } }),
      "thread-1",
    );
    expect(message).not.toBeNull();
    expect(message!.type).toBe("system");
    expect(message!.content).toContain("boom");
  });

  it("still advances the replay turn counter on execution_started", () => {
    const state = newReplayState();
    const emitted = replayEvent(
      state,
      makeEvent({ type: "execution_started", stream_id: "queen" }),
      "thread-1",
      undefined,
    );
    expect(emitted).toEqual([]);
    expect(state.turnCounters.queen).toBe(1);
  });

  it("does not synthesize bubbles or turn counters for node loop boundaries", () => {
    const state = newReplayState();
    for (const type of ["node_loop_started", "node_loop_completed"] as const) {
      const emitted = replayEvent(
        state,
        makeEvent({ type, stream_id: "queen" }),
        "thread-1",
        undefined,
      );
      expect(emitted, type).toEqual([]);
    }
    expect(state.turnCounters.queen).toBeUndefined();
  });
});
