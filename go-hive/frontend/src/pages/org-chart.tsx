import { useCallback, useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { apiUrl } from "@/api/client";
import { queensApi } from "@/api/queens";
import {
  Component, X, Calendar, Target, Activity, ArrowRight, Clock,
  Rocket, Globe, Mail, Search, Shield, TrendingUp, Briefcase, Code,
  Database, FileText, MessageSquare, Zap, BarChart3, Users, Bot, Network, SquareTerminal,
  type LucideIcon,
} from "lucide-react";
import { agentQueensApi, type AgentQueen } from "@/api/agent-queens";
import { useColony } from "@/context/ColonyContext";
import { agentsApi } from "@/api/agents";
import type { QueenProfileSummary, Colony } from "@/types/colony";
import QueenPortraitGlyph, { HEX_CLIP } from "@/components/QueenPortraitGlyph";
import NewQueenDialog from "@/components/NewQueenDialog";
import { orderQueens } from "@/lib/colony-registry";
import { useLiveSessions } from "@/hooks/use-live-sessions";
import { deriveColonyStatus, describeColonyStatus, STATUS_DOT_CLASS, STATUS_LABEL, STATUS_TEXT_CLASS } from "@/lib/colony-status";
import { Tooltip } from "@/components/Tooltip";
import { useI18n } from "@/i18n";

const COLONY_ICONS: Record<string, LucideIcon> = {
  component: Component, rocket: Rocket, globe: Globe, mail: Mail,
  search: Search, shield: Shield, trending: TrendingUp, briefcase: Briefcase,
  code: Code, database: Database, file: FileText, message: MessageSquare,
  zap: Zap, chart: BarChart3, users: Users, bot: Bot,
};
const COLONY_ICON_KEYS = Object.keys(COLONY_ICONS);

/* ── Colony tag ──────────────────────────────────────────────────────── */

function ColonyTag({ colony, onSelect }: { colony: Colony; onSelect: () => void }) {
  const Icon = (colony.icon && COLONY_ICONS[colony.icon]) || Component;
  return (
    <button
      onClick={onSelect}
      data-tour="tour-colony-tag"
      className="flex items-center gap-1.5 rounded-lg border border-border/50 bg-muted/40 px-2.5 py-1.5 text-xs text-muted-foreground hover:border-primary/30 hover:text-foreground transition-colors w-full text-left"
    >
      <Icon className="w-3 h-3 flex-shrink-0 text-primary/60" />
      <span className="truncate">{colony.name}</span>
    </button>
  );
}

/* ── Colony detail drawer ────────────────────────────────────────────── */

function ColonyDetailPanel({ colony, queenName, onClose, onIconChange }: {
  colony: Colony; queenName: string; onClose: () => void;
  onIconChange: (colonyId: string, icon: string) => void;
}) {
  const navigate = useNavigate();
  const { byColony } = useLiveSessions();
  const { t } = useI18n();
  const [iconPickerOpen, setIconPickerOpen] = useState(false);

  const formatDate = (iso: string | null) => {
    if (!iso) return "—";
    try {
      const d = new Date(iso);
      return t("{date} at {time}", {
        date: d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }),
        time: d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" }),
      });
    } catch { return "—"; }
  };

  const formatRelative = (iso: string | null) => {
    if (!iso) return null;
    try {
      const diff = Date.now() - new Date(iso).getTime();
      const mins = Math.floor(diff / 60000);
      if (mins < 1) return t("just now");
      if (mins < 60) return t("{n}m ago", { n: mins });
      const hrs = Math.floor(mins / 60);
      if (hrs < 24) return t("{n}h ago", { n: hrs });
      const days = Math.floor(hrs / 24);
      return t("{n}d ago", { n: days });
    } catch { return null; }
  };

  const currentIconKey = colony.icon || "component";
  const CurrentIcon = COLONY_ICONS[currentIconKey] || Component;

  const handlePickIcon = async (key: string) => {
    setIconPickerOpen(false);
    onIconChange(colony.id, key);
    await agentsApi.updateMetadata(colony.agentPath, { icon: key }).catch(() => {});
  };

  return (
    <aside className="w-[320px] min-w-[320px] max-w-[320px] flex-shrink-0 border-l border-border/60 bg-card overflow-y-auto overflow-x-hidden overscroll-contain">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-3.5 border-b border-border/60">
        <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
          <Component className="w-4 h-4 text-primary" />
          {t("Colony Details")}
        </div>
        <button onClick={onClose} className="p-1 rounded-md text-muted-foreground hover:text-foreground hover:bg-muted/60">
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="px-5 py-6">
        {/* Icon + Name */}
        <div className="mb-6 text-center">
          <div className="relative inline-block">
            <button
              onClick={() => setIconPickerOpen(!iconPickerOpen)}
              className="w-12 h-12 rounded-xl bg-primary/10 flex items-center justify-center mx-auto mb-3 hover:bg-primary/20 transition-colors"
              title={t("Change icon")}
            >
              <CurrentIcon className="w-6 h-6 text-primary" />
            </button>
            {iconPickerOpen && (
              <div className="absolute top-14 left-1/2 -translate-x-1/2 bg-card border border-border/60 rounded-lg shadow-xl z-20 p-2 w-[200px]">
                <p className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-2 px-1">{t("Choose icon")}</p>
                <div className="grid grid-cols-4 gap-1">
                  {COLONY_ICON_KEYS.map((key) => {
                    const Icon = COLONY_ICONS[key];
                    return (
                      <button key={key} onClick={() => handlePickIcon(key)}
                        className={`w-10 h-10 rounded-lg flex items-center justify-center ${key === currentIconKey ? "bg-primary/15 text-primary" : "text-muted-foreground hover:bg-muted/50 hover:text-foreground"}`}>
                        <Icon className="w-4.5 h-4.5" />
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
          <h3 className="text-base font-semibold text-foreground">{colony.name}</h3>
          {queenName && <p className="text-xs text-muted-foreground mt-0.5">{t("Managed by {name}", { name: queenName })}</p>}
        </div>

        {/* Go to colony */}
        <button
          onClick={() => navigate(`/colony/${colony.id}`)}
          className="w-full flex items-center justify-center gap-2 rounded-lg bg-primary text-primary-foreground py-2.5 text-sm font-medium hover:bg-primary/90 mb-6"
        >
          {t("Open Colony")}
          <ArrowRight className="w-4 h-4" />
        </button>

        {/* Metadata */}
        <div className="space-y-4">
          <div>
            <h4 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider mb-1.5">{t("Start Date")}</h4>
            <div className="flex items-center gap-2 text-sm text-foreground">
              <Calendar className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
              {formatDate(colony.createdAt)}
            </div>
          </div>

          <div>
            <h4 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider mb-1.5">{t("Project Goal")}</h4>
            <div className="flex items-start gap-2 text-sm text-foreground/80 min-w-0">
              <Target className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0 mt-0.5" />
              <p className="leading-relaxed break-words min-w-0">{colony.task || colony.description || t("No goal specified")}</p>
            </div>
          </div>

          <div>
            <h4 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider mb-1.5">{t("Current Status")}</h4>
            <div className="flex items-center gap-2 text-sm">
              <Activity className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
              {(() => {
                const liveness = byColony.get(colony.id);
                const s = deriveColonyStatus(colony.sessionId !== null, liveness);
                return (
                  <Tooltip label={describeColonyStatus(s, liveness)} atCursor>
                    <span className={`inline-flex items-center gap-1.5 ${STATUS_TEXT_CLASS[s]}`}>
                      <span className={`w-1.5 h-1.5 rounded-full ${STATUS_DOT_CLASS[s]}`} />
                      {STATUS_LABEL[s]}
                    </span>
                  </Tooltip>
                );
              })()}
            </div>
          </div>

          {colony.lastActive && (
            <div>
              <h4 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider mb-1.5">{t("Last Active")}</h4>
              <div className="flex items-center gap-2 text-sm text-foreground">
                <Clock className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
                {formatRelative(colony.lastActive) || formatDate(colony.lastActive)}
              </div>
            </div>
          )}

          <div>
            <h4 className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider mb-1.5">{t("Stats")}</h4>
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-lg bg-muted/30 px-3 py-2 text-center">
                <p className="text-lg font-semibold text-foreground">{colony.sessionCount}</p>
                <p className="text-[10px] text-muted-foreground">{t("Sessions")}</p>
              </div>
              <div className="rounded-lg bg-muted/30 px-3 py-2 text-center">
                <p className="text-lg font-semibold text-foreground">{colony.runCount}</p>
                <p className="text-[10px] text-muted-foreground">{t("Runs")}</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </aside>
  );
}

/* ── Queen avatar ────────────────────────────────────────────────────── */

function QueenAvatar({ queenId, name, size = "w-11 h-11" }: { queenId: string; name: string; size?: string }) {
  const { queenProfiles, queenAvatarVersion, queenHasAvatar } = useColony();
  const version = queenAvatarVersion(queenId);
  const [hasAvatar, setHasAvatar] = useState(() => queenHasAvatar(queenId));
  const url = apiUrl(`/queen/${queenId}/avatar?v=${version}`);
  // Re-sync the "has an avatar" guard whenever the version bumps (a fresh
  // upload just flipped the flag true) or the runtime confirms presence.
  useEffect(() => setHasAvatar(queenHasAvatar(queenId)), [version, queenId, queenHasAvatar]);
  const portrait = queenProfiles.find((q) => q.id === queenId)?.portrait;
  return (
    <div className={`${size} bg-primary/15 flex items-center justify-center overflow-hidden`} style={{ clipPath: HEX_CLIP }}>
      {hasAvatar ? (
        <img src={url} alt={name} className="w-full h-full object-cover" onError={() => setHasAvatar(false)} />
      ) : portrait ? (
        <QueenPortraitGlyph p={portrait} frame={false} className="w-full h-full" />
      ) : (
        <span className="text-sm font-bold text-primary">{name.charAt(0)}</span>
      )}
    </div>
  );
}

/* ── Queen card in the org grid ───────────────────────────────────────── */

function QueenCard({
  queen,
  colonies,
  onOpen,
  onDisable,
  onSelectColony,
}: {
  queen: QueenProfileSummary;
  colonies: Colony[];
  onOpen: () => void;
  onDisable: () => void;
  onSelectColony: (colony: Colony) => void;
}) {
  const { t } = useI18n();
  return (
    <div className="flex flex-col items-center w-full">
      {/* Fixed height so every card in the flat grid aligns. */}
      <div
        onClick={onOpen}
        data-tour="tour-queen-card"
        title={t("Open her profile")}
        className="group relative flex flex-col items-center justify-center rounded-xl border bg-card p-4 w-full h-[8.125rem] text-center select-none cursor-pointer transition-all duration-200 border-border/60 hover:border-primary/30 hover:bg-primary/[0.03]"
      >
        <button
          onClick={(e) => {
            e.stopPropagation();
            onDisable();
          }}
          onMouseDown={(e) => e.stopPropagation()}
          title={t("Disable")}
          className="absolute right-1.5 top-1.5 rounded px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground opacity-0 transition hover:text-red-600 hover:bg-red-500/10 group-hover:opacity-100"
        >
          {t("Disable")}
        </button>
        <div className="mb-2.5">
          <QueenAvatar queenId={queen.id} name={queen.name} />
        </div>
        <span className="text-[13px] font-semibold tracking-[-0.01em] transition-colors line-clamp-1 text-foreground group-hover:text-primary">
          {queen.name}
        </span>
        <span className="text-[11px] text-muted-foreground mt-0.5 line-clamp-1">{queen.title}</span>
      </div>

      {colonies.length > 0 && (
        <>
          <div className="w-px h-4 bg-border" />
          <div className="flex flex-col gap-1.5 w-full">
            {colonies.map((colony) => (
              <ColonyTag key={colony.id} colony={colony} onSelect={() => onSelectColony(colony)} />
            ))}
          </div>
        </>
      )}
    </div>
  );
}

/** A queen run by an external agent, opened read-only. */
function AgentCard({
  queen,
  onOpen,
}: {
  queen: AgentQueen;
  onOpen: () => void;
}) {
  const working = queen.conversations.some((c) => c.running);
  const { t } = useI18n();
  return (
    <div className="flex flex-col items-center w-full">
      <div
        onClick={onOpen}
        title={t("Run by {kind} · open her conversations", { kind: queen.kind })}
        className="group flex flex-col items-center justify-center rounded-xl border border-dashed bg-card p-4 w-full h-[8.125rem] text-center select-none cursor-pointer transition-all duration-200 border-border/80 hover:border-primary/30 hover:bg-primary/[0.03]"
      >
        <div className="mb-2.5 relative">
          <div className="w-11 h-11 rounded-full bg-primary/10 text-primary flex items-center justify-center">
            <SquareTerminal className="w-5 h-5" />
          </div>
          {working && (
            <span className="absolute -right-0.5 -top-0.5 w-2.5 h-2.5 rounded-full bg-emerald-500 ring-2 ring-card" title={t("Working now")} />
          )}
        </div>
        <span className="text-[13px] font-semibold tracking-[-0.01em] line-clamp-1 text-foreground group-hover:text-primary transition-colors">
          {queen.name}
        </span>
        <span className="text-[11px] text-muted-foreground mt-0.5 line-clamp-1">{queen.title}</span>
      </div>
      <div className="mt-1.5 text-[10px] uppercase tracking-wider text-muted-foreground">
        {queen.conversations.length === 1
          ? t("{kind} · {n} chat", { n: queen.conversations.length, kind: queen.kind })
          : t("{kind} · {n} chats", { n: queen.conversations.length, kind: queen.kind })}
      </div>
      {queen.kind === "claude-code" && queen.auth === "subscription" && (
        <div className="text-[10px] text-amber-600" title={t("Runs on a Claude subscription: at your own risk")}>
          {t("subscription · at your own risk")}
        </div>
      )}
    </div>
  );
}

type DisabledQueen = { id: string; name: string; title: string };

function DisabledQueenCard({ queen, onEnable }: { queen: DisabledQueen; onEnable: () => void }) {
  const { t } = useI18n();
  return (
    <div className="flex flex-col items-center w-full">
      <div className="flex flex-col items-center justify-center rounded-xl border border-border/60 bg-card p-4 w-full h-[8.125rem] text-center select-none opacity-50 grayscale">
        <div className="mb-2.5">
          <QueenAvatar queenId={queen.id} name={queen.name || queen.id} />
        </div>
        <span className="text-[13px] font-semibold tracking-[-0.01em] line-clamp-1 text-muted-foreground line-through">
          {queen.name || queen.id}
        </span>
        <span className="text-[11px] text-muted-foreground mt-0.5 line-clamp-1">{t("Disabled")}</span>
      </div>
      <button
        onClick={onEnable}
        className="mt-2 rounded-md border border-primary/30 px-2.5 py-1 text-[10px] font-medium text-primary transition-colors hover:bg-primary/10"
      >
        {t("Enable")}
      </button>
    </div>
  );
}

/* ── Main queens page ─────────────────────────────────────────────────── */

export default function OrgChart() {
  const navigate = useNavigate();
  const { t } = useI18n();
  const { queenProfiles: unsortedQueenProfiles, colonies, refresh } = useColony();
  const orderedQueens = orderQueens(unsortedQueenProfiles);
  const [agentQueens, setAgentQueens] = useState<AgentQueen[]>([]);
  useEffect(() => {
    agentQueensApi.list().then((r) => setAgentQueens(r.agents)).catch(() => {});
  }, []);
  const [disabledQueens, setDisabledQueens] = useState<DisabledQueen[]>([]);
  const loadDisabled = useCallback(async () => {
    try {
      setDisabledQueens((await queensApi.listRemoved()).queens);
    } catch {
      // An empty disabled list is a safe fallback.
    }
  }, []);
  useEffect(() => {
    void loadDisabled();
  }, [loadDisabled]);
  const enableQueen = async (queenId: string) => {
    try {
      await queensApi.restoreQueen(queenId);
      await loadDisabled();
      refresh();
    } catch {
      // Leave the card in place; the Manage panel shows the error.
    }
  };
  const [selectedColony, setSelectedColony] = useState<Colony | null>(null);
  const [newOpen, setNewOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const disableQueen = async (queenId: string) => {
    try {
      await queensApi.removeQueen(queenId);
      await loadDisabled();
      refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("Couldn't disable the queen"));
    }
  };

  // Group colonies by their queen profile ID.
  const coloniesByQueen = new Map<string, Colony[]>();
  for (const colony of colonies) {
    if (colony.queenProfileId) {
      const list = coloniesByQueen.get(colony.queenProfileId) ?? [];
      list.push(colony);
      coloniesByQueen.set(colony.queenProfileId, list);
    }
  }

  const handleSelectColony = (colony: Colony) => {
    setSelectedColony(selectedColony?.id === colony.id ? null : colony);
  };

  const colonyQueenName = selectedColony?.queenProfileId
    ? (orderedQueens.find((q) => q.id === selectedColony.queenProfileId)?.name ?? '')
    : '';

  const totalQueens = orderedQueens.length + agentQueens.length + disabledQueens.length;

  return (
    <div className="flex-1 flex flex-col overflow-hidden">
      <div className="px-6 py-4 border-b border-border/60">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
              <Network className="w-5 h-5 text-primary" />
              {t("Queens")}
            </h2>
            <span className="text-xs text-muted-foreground">
              {t("{n} queens · {m} colonies", { n: totalQueens, m: colonies.length })}
            </span>
          </div>
          <button
            onClick={() => setNewOpen(true)}
            className="text-xs px-3 py-1.5 rounded-lg border border-primary/40 bg-primary/10 text-primary hover:bg-primary/20 transition-colors"
          >
            + {t("New Queen")}
          </button>
        </div>
      </div>

      {error && (
        <div className="px-6 py-2 text-[11px] text-red-500 border-b border-border/60">{error}</div>
      )}

      <div className="flex-1 flex overflow-hidden">
        <div className="flex-1 overflow-auto p-6">
          <div className="text-[11px] uppercase tracking-wider text-muted-foreground mb-3">
            {t("Active queens")} · {orderedQueens.length + agentQueens.length}
          </div>
          <div
            className="grid gap-4"
            style={{ gridTemplateColumns: "repeat(auto-fill, minmax(10rem, 1fr))" }}
          >
            {orderedQueens.map((queen) => (
              <div key={queen.id} className="min-w-0">
                <QueenCard
                  queen={queen}
                  colonies={coloniesByQueen.get(queen.id) ?? []}
                  onOpen={() => navigate(`/queen/${queen.id}/profile`)}
                  onDisable={() => void disableQueen(queen.id)}
                  onSelectColony={handleSelectColony}
                />
              </div>
            ))}
            {agentQueens.map((queen) => (
              <div key={queen.id} className="min-w-0">
                <AgentCard
                  queen={queen}
                  onOpen={() => navigate(`/agent-queens/${queen.kind}/${queen.id}`)}
                />
              </div>
            ))}
          </div>

          {disabledQueens.length > 0 && (
            <div className="mt-8">
              <div className="text-[11px] uppercase tracking-wider text-muted-foreground mb-3">
                {t("Disabled queens")} · {disabledQueens.length}
              </div>
              <div
                className="grid gap-4"
                style={{ gridTemplateColumns: "repeat(auto-fill, minmax(10rem, 1fr))" }}
              >
                {disabledQueens.map((queen) => (
                  <div key={queen.id} className="min-w-0">
                    <DisabledQueenCard queen={queen} onEnable={() => void enableQueen(queen.id)} />
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {selectedColony && (
          <ColonyDetailPanel
            colony={selectedColony}
            queenName={colonyQueenName}
            onClose={() => setSelectedColony(null)}
            onIconChange={(colonyId, icon) => {
              setSelectedColony((prev) => prev && prev.id === colonyId ? { ...prev, icon } : prev);
            }}
          />
        )}
      </div>
      {newOpen && (
        <NewQueenDialog onClose={() => setNewOpen(false)} onCreated={() => void loadDisabled()} />
      )}
    </div>
  );
}
