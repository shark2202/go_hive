import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { queensApi } from "@/api/queens";
import { useColony } from "@/context/ColonyContext";
import { useI18n } from "@/i18n";

export default function NewQueenDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated?: () => void;
}) {
  const { t } = useI18n();
  const { refresh } = useColony();
  const navigate = useNavigate();
  const [position, setPosition] = useState("");
  const [name, setName] = useState("");
  const [persona, setPersona] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (!position.trim() || !name.trim() || saving) return;
    setSaving(true);
    setError(null);
    try {
      const { queen } = await queensApi.createQueen({
        name: name.trim(),
        title: position.trim(),
        persona: persona.trim() || undefined,
      });
      refresh();
      onCreated?.();
      onClose();
      navigate(`/queen/${queen.id}/profile`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setSaving(false);
    }
  };

  const inputCls =
    "w-full mb-3 rounded-md border border-border/60 bg-background px-2.5 py-1.5 text-xs text-foreground outline-none focus:border-primary/50";
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onMouseDown={onClose}>
      <div className="w-[26rem] max-w-[92vw] rounded-xl border border-border/60 bg-card p-5 shadow-xl" onMouseDown={(e) => e.stopPropagation()}>
        <div className="text-sm font-semibold text-foreground mb-3">{t("New Queen")}</div>
        <label className="block text-[11px] text-muted-foreground mb-1">{t("Position *")}</label>
        <input value={position} onChange={(e) => setPosition(e.target.value)} autoFocus className={inputCls} placeholder={t("e.g. Illustrator, Head of Archives")} />
        <label className="block text-[11px] text-muted-foreground mb-1">{t("Her name *")}</label>
        <input value={name} onChange={(e) => setName(e.target.value)} className={inputCls} placeholder={t("Who holds it")} />
        <label className="block text-[11px] text-muted-foreground mb-1">{t("Persona — free text, becomes her core traits")}</label>
        <textarea
          value={persona}
          onChange={(e) => setPersona(e.target.value)}
          rows={4}
          className={inputCls + " resize-y"}
          placeholder={t("Voice, temperament, duties… (her profile page can take it from here)")}
        />
        {error && <div className="mb-3 text-[11px] text-red-500">{error}</div>}
        <div className="flex justify-end gap-2">
          <button
            onClick={onClose}
            className="rounded-md border border-border/60 px-3 py-1.5 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground"
          >
            {t("Cancel")}
          </button>
          <button
            onClick={() => void submit()}
            disabled={!position.trim() || !name.trim() || saving}
            className="rounded-md border border-primary/40 bg-primary/10 px-3 py-1.5 text-xs font-medium text-primary transition-colors hover:bg-primary/20 disabled:opacity-50"
          >
            {saving ? t("Creating…") : t("Create")}
          </button>
        </div>
      </div>
    </div>
  );
}
