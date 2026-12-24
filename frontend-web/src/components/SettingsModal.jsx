import { useEffect, useState } from "react";
import { X, Sun, Moon, Volume2, Globe, Sliders, KeyRound, Copy, Check, Trash2 } from "lucide-react";
import { SUPPORTED_LANGUAGES } from "./LanguageSelector";
import { generateApiKey, listApiKeys, revokeApiKey } from "../services/api";

const VOICES = [
  "Kore",
  "Aoede",
  "Charon",
  "Fenrir",
  "Puck",
  "Zephyr",
  "Leda",
  "Orus",
];

export default function SettingsModal({
  open,
  onClose,
  settings,
  onSave,
  isGuest,
}) {
  const [form, setForm] = useState(settings);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [apiKeys, setApiKeys] = useState([]);
  const [newKeyValue, setNewKeyValue] = useState("");
  const [copiedKey, setCopiedKey] = useState(false);

  useEffect(() => {
    if (!open) return;
    listApiKeys().then(setApiKeys).catch(() => {});
    setNewKeyValue("");
  }, [open]);

  if (!open) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setNotice("");
    try {
      await onSave(form);
      setNotice("Settings saved.");
      setTimeout(onClose, 400);
    } catch (err) {
      setNotice(err.message || "Saved locally.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <Sliders className="h-5 w-5 text-emerald-500" />
            <h2 className="text-base font-semibold">Settings & Preferences</h2>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4 text-sm">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-500 dark:text-slate-400">
              Theme
            </label>
            <div className="grid grid-cols-2 gap-2">
              {[
                { id: "dark", label: "Dark", Icon: Moon },
                { id: "light", label: "Light", Icon: Sun },
              ].map(({ id, label, Icon }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setForm({ ...form, theme: id })}
                  className={`flex items-center justify-center gap-2 rounded-xl border px-3 py-2 text-xs font-medium transition ${
                    form.theme === id
                      ? "border-emerald-500 bg-emerald-500/10 text-emerald-600 dark:text-emerald-300"
                      : "border-slate-200 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  <span>{label}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-500 dark:text-slate-400">
                <Globe className="h-3.5 w-3.5" /> Default Language
              </label>
              <select
                value={form.preferred_language}
                onChange={(e) =>
                  setForm({ ...form, preferred_language: e.target.value })
                }
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-800"
              >
                {SUPPORTED_LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-500 dark:text-slate-400">
                <Volume2 className="h-3.5 w-3.5" /> Voice
              </label>
              <select
                value={form.voice_name}
                onChange={(e) =>
                  setForm({ ...form, voice_name: e.target.value })
                }
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-800"
              >
                {VOICES.map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex items-center justify-between rounded-xl border border-slate-200 px-3 py-2.5 dark:border-slate-800">
            <div>
              <div className="text-xs font-medium">Voice Output</div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400">
                Enable spoken AI responses & Voice Conversation Mode
              </div>
            </div>
            <input
              type="checkbox"
              checked={form.voice_enabled}
              onChange={(e) =>
                setForm({ ...form, voice_enabled: e.target.checked })
              }
              className="h-4 w-4 accent-emerald-600"
            />
          </div>

          <div>
            <div className="mb-1 flex justify-between text-xs text-slate-500 dark:text-slate-400">
              <span>Speaking Speed</span>
              <span>{Number(form.voice_speed).toFixed(2)}x</span>
            </div>
            <input
              type="range"
              min="0.75"
              max="1.5"
              step="0.05"
              value={form.voice_speed}
              onChange={(e) =>
                setForm({ ...form, voice_speed: parseFloat(e.target.value) })
              }
              className="w-full accent-emerald-600"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-500 dark:text-slate-400">
              Custom System Prompt (Optional)
            </label>
            <textarea
              rows={2}
              value={form.system_prompt}
              onChange={(e) =>
                setForm({ ...form, system_prompt: e.target.value })
              }
              placeholder="e.g., Be concise, cite sources, and provide code examples in Python."
              className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs outline-none focus:border-emerald-500 dark:border-slate-700 dark:bg-slate-800"
            />
          </div>

          <div className="space-y-2 rounded-xl border border-slate-200 p-3 dark:border-slate-800">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-medium">
                <KeyRound className="h-3.5 w-3.5 text-emerald-500" /> Own API Keys
              </span>
              <button
                type="button"
                onClick={async () => {
                  const created = await generateApiKey("Generated Key");
                  setNewKeyValue(created.api_key);
                  setApiKeys((prev) => [created, ...prev]);
                }}
                className="rounded-lg bg-emerald-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-emerald-500"
              >
                + Generate Key
              </button>
            </div>
            {newKeyValue && (
              <div className="flex items-center justify-between gap-2 rounded-lg bg-slate-950 px-2.5 py-1.5 font-mono text-[11px] text-emerald-400">
                <span className="truncate">{newKeyValue}</span>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard.writeText(newKeyValue);
                    setCopiedKey(true);
                    setTimeout(() => setCopiedKey(false), 1500);
                  }}
                >
                  {copiedKey ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                </button>
              </div>
            )}
            <div className="max-h-24 space-y-1 overflow-y-auto">
              {apiKeys.map((k) => (
                <div
                  key={k.id}
                  className="flex items-center justify-between rounded-lg bg-slate-100 px-2.5 py-1 text-[11px] dark:bg-slate-800"
                >
                  <span className="truncate font-mono">
                    {k.name} · {k.prefix}
                  </span>
                  <button
                    type="button"
                    onClick={async () => {
                      await revokeApiKey(k.id);
                      setApiKeys((prev) => prev.filter((item) => item.id !== k.id));
                    }}
                    className="text-rose-500 hover:text-rose-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>

          {notice && (
            <p className="text-xs text-emerald-600 dark:text-emerald-400">
              {notice}
            </p>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              {saving ? "Saving..." : "Save Settings"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
