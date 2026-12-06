import { describe, it, expect } from "vitest";
import { isQueenDecommissioned, type MeSnapshot } from "./me";

function snapshot(queens: NonNullable<MeSnapshot["preferences"]>["queens"]): MeSnapshot {
  return { user: null, preferences: { queens }, subscription: null, balance: null };
}

describe("isQueenDecommissioned", () => {
  it("before any choice, every shipped queen is on the team", () => {
    const fresh = snapshot({});

    expect(isQueenDecommissioned(fresh, "queen_growth")).toBe(false);
    expect(isQueenDecommissioned(fresh, "queen_legal")).toBe(false);
    expect(isQueenDecommissioned(fresh, "queen_mira")).toBe(false);
  });

  it("never hides a queen locally; the server removed list owns disable/enable", () => {
    const chosen = snapshot({ queen_legal: { decommissioned: false }, queen_mira: { decommissioned: true } });

    expect(isQueenDecommissioned(chosen, "queen_legal")).toBe(false);
    expect(isQueenDecommissioned(chosen, "queen_mira")).toBe(false);
    expect(isQueenDecommissioned(chosen, "queen_lan")).toBe(false);
  });
});
