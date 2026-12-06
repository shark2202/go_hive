/**
 * Local, cloud-free replacement for the former `@/context/MeContext`.
 *
 * The desktop build consolidated a `/v1/me` cloud payload (account,
 * subscription, credit balance) with per-user queen preferences and persisted
 * everything to the cloud. In the OSS web SPA there is no account/billing
 * surface, so `user`, `subscription`, and `balance` are always `null` and any
 * UI that depended on them is removed. The one piece worth keeping is the
 * per-queen preference map (decommissioned flags, org-chart positions, and the
 * chosen lead persona) — a legitimately local feature. It is stored in
 * `localStorage` here, with a provider-free external store so any component can
 * read and mutate it via the same hook API the old context exposed.
 */

import { useCallback, useMemo, useSyncExternalStore } from "react";
import { type PortraitDescriptor } from "@/api/queens";
import { DEFAULT_ACTIVE_QUEEN_IDS } from "@/lib/colony-registry";

export type SubscriptionStatus =
  | "active"
  | "trialing"
  | "past_due"
  | "canceled"
  | "incomplete"
  | "incomplete_expired"
  | "unpaid";

/** Per-queen override (lead persona, decommission flag, org-chart position). */
export interface MeQueenOverride {
  n?: string | null;
  bio?: string | null;
  id?: string | null;
  t?: string | null;
  p?: PortraitDescriptor | Record<string, unknown> | null;
  decommissioned?: boolean | null;
  pos?: { x: number; y: number } | null;
  [k: string]: unknown;
}

export interface MePreferences {
  theme?: string | null;
  density?: string | null;
  queens?: Record<string, MeQueenOverride> | null;
  [k: string]: unknown;
}

export interface MeUser {
  email?: string | null;
  full_name?: string | null;
  [k: string]: unknown;
}

export interface MeSnapshot {
  user: MeUser | null;
  preferences: MePreferences | null;
  subscription: null;
  balance: null;
}

// --- localStorage-backed queen-preference store -------------------------

const STORAGE_KEY = "hive.queenPrefs.v2";
const LEGACY_STORAGE_KEY = "hive.queenPrefs";

function parseQueensMap(raw: string | null): Record<string, MeQueenOverride> | null {
  if (!raw) return null;
  const parsed = JSON.parse(raw);
  return parsed && typeof parsed === "object" ? (parsed as Record<string, MeQueenOverride>) : null;
}

function readQueensMap(): Record<string, MeQueenOverride> {
  try {
    const current = parseQueensMap(localStorage.getItem(STORAGE_KEY));
    if (current) return current;
    const legacy = parseQueensMap(localStorage.getItem(LEGACY_STORAGE_KEY));
    if (!legacy) return {};
    // One-time migration: the old default hid seven catalog queens by writing
    // decommissioned:true. Drop those flags so the all-enabled default applies,
    // while keeping the user's persona and org-chart choices.
    const migrated: Record<string, MeQueenOverride> = {};
    for (const [id, override] of Object.entries(legacy)) {
      if (!override || typeof override !== "object") {
        migrated[id] = override;
        continue;
      }
      const copy = { ...override };
      delete copy.decommissioned;
      migrated[id] = copy;
    }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(migrated));
    return migrated;
  } catch {
    return {};
  }
}

// Cached snapshot so `useSyncExternalStore`'s getSnapshot returns a stable
// reference between mutations (React bails on re-render when identity is equal).
let cachedSnapshot: MeSnapshot = buildSnapshot(readQueensMap());
const listeners = new Set<() => void>();

function buildSnapshot(queens: Record<string, MeQueenOverride>): MeSnapshot {
  return {
    user: null,
    preferences: { queens },
    subscription: null,
    balance: null,
  };
}

function writeQueensMap(next: Record<string, MeQueenOverride>): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    /* ignore quota/serialization errors — the in-memory snapshot still wins */
  }
  cachedSnapshot = buildSnapshot(next);
  for (const l of listeners) l();
}

function subscribe(cb: () => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

function getSnapshot(): MeSnapshot {
  return cachedSnapshot;
}

// --- Pure selectors -----------------------------------------------------

/**
 * Whether LLM calls are permitted. The OSS runtime has no credit/billing
 * gate, so this is always true.
 */
export function canMakeLLMCalls(_me: MeSnapshot | null): boolean {
  return true;
}

/**
 * Pick the queen the user is most likely to want when a single "preferred"
 * queen is needed. First configured queen (insertion order), else a
 * default-active queen present in the roster, else the static default.
 */
export function resolvePreferredQueenId(
  me: MeSnapshot | null,
  availableQueenIds?: string[],
): string {
  const roster =
    availableQueenIds && availableQueenIds.length ? new Set(availableQueenIds) : null;
  const usable = (id: string) => !roster || roster.has(id);

  const queens = me?.preferences?.queens;
  if (queens) {
    const preferred = Object.keys(queens).find(usable);
    if (preferred) return preferred;
  }
  const defaultActive = DEFAULT_ACTIVE_QUEEN_IDS.find(usable);
  if (defaultActive) return defaultActive;
  if (roster && availableQueenIds && availableQueenIds.length) {
    return availableQueenIds[0];
  }
  return DEFAULT_ACTIVE_QUEEN_IDS[0];
}

/**
 * Queen enable/disable is server-side (the catalog's removed list), so the
 * local preference no longer hides anyone. Kept as a compatibility selector
 * for call sites that still filter the roster.
 */
export function isQueenDecommissioned(_me: MeSnapshot | null, _queenId: string): boolean {
  return false;
}

// --- Hooks --------------------------------------------------------------

interface MeContextValue {
  me: MeSnapshot | null;
  refresh: () => Promise<MeSnapshot | null>;
  pendingCreditSpend: number;
  noteCreditSpend: (credits: number) => void;
}

/**
 * Read the local me snapshot. `refresh`/`noteCreditSpend` are no-ops kept for
 * call-site compatibility (there is no cloud account or credit ledger).
 */
export function useMe(): MeContextValue {
  const me = useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
  const refresh = useCallback(async () => me, [me]);
  const noteCreditSpend = useCallback(() => {}, []);
  return useMemo(
    () => ({ me, refresh, pendingCreditSpend: 0, noteCreditSpend }),
    [me, refresh, noteCreditSpend],
  );
}
