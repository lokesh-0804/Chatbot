import { useState } from "react";
import { Sparkles, KeyRound, ShieldCheck, Copy, Check, ArrowRight } from "lucide-react";
import { generateApiKey, loginWithApiKey } from "../services/api";

export default function LoginPage({ onAuthenticated }) {
  const [keyName, setKeyName] = useState("My Workspace Key");
  const [existingKey, setExistingKey] = useState("");
  const [generatedKey, setGeneratedKey] = useState(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleGenerateKey = async () => {
    setError("");
    setLoading(true);
    try {
      const data = await generateApiKey(keyName.trim() || "Workspace API Key");
      setGeneratedKey(data);
    } catch (err) {
      setError(err.message || "Unable to generate API key.");
    } finally {
      setLoading(false);
    }
  };

  const handleEnterWithGenerated = () => {
    if (!generatedKey?.api_key) return;
    onAuthenticated(generatedKey.api_key, {
      id: generatedKey.id,
      name: generatedKey.name,
      email: generatedKey.prefix,
      avatar_url: "",
      is_guest: false,
      profile: {
        theme: "dark",
        preferred_language: "auto",
        voice_enabled: true,
        voice_speed: 1.0,
        voice_name: "Kore",
        system_prompt: "",
      },
    });
  };

  const handleLoginWithKey = async (e) => {
    e.preventDefault();
    if (!existingKey.trim()) return;
    setError("");
    setLoading(true);
    try {
      const data = await loginWithApiKey(existingKey.trim());
      onAuthenticated(data.token, data.user);
    } catch (err) {
      setError(err.message || "Invalid API key.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-600 text-white shadow-sm">
            <Sparkles className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight">Atlas AI</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Multimodal Assistant · Own API Key Workspace
            </p>
          </div>
        </div>

        <p className="mt-4 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
          Generate your own workspace API key or sign in with an existing{" "}
          <code className="font-mono text-xs text-emerald-500">atlas_...</code>{" "}
          key.
        </p>

        {error && (
          <div className="mt-4 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-600 dark:text-rose-300">
            {error}
          </div>
        )}

        {generatedKey ? (
          <div className="mt-5 space-y-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
            <div className="text-xs font-semibold text-emerald-700 dark:text-emerald-300">
              Your New API Key (save this key):
            </div>
            <div className="flex items-center justify-between gap-2 rounded-lg bg-slate-950 px-3 py-2 font-mono text-xs text-emerald-400">
              <span className="truncate">{generatedKey.api_key}</span>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard.writeText(generatedKey.api_key);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1500);
                }}
                className="shrink-0 text-slate-300 hover:text-white"
              >
                {copied ? <Check className="h-4 w-4 text-emerald-400" /> : <Copy className="h-4 w-4" />}
              </button>
            </div>
            <button
              type="button"
              onClick={handleEnterWithGenerated}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-emerald-500"
            >
              <span>Continue to Dashboard</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        ) : (
          <div className="mt-5 space-y-4">
            <div className="space-y-2 rounded-xl border border-slate-200 p-3 dark:border-slate-800">
              <label className="block text-xs font-medium text-slate-500 dark:text-slate-400">
                Create New API Key
              </label>
              <input
                type="text"
                value={keyName}
                onChange={(e) => setKeyName(e.target.value)}
                placeholder="Key label (e.g. My Laptop)"
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs outline-none focus:border-emerald-500 dark:border-slate-700 dark:bg-slate-950"
              />
              <button
                type="button"
                disabled={loading}
                onClick={handleGenerateKey}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-medium text-white transition hover:bg-emerald-500 disabled:opacity-50"
              >
                <KeyRound className="h-4 w-4" />
                <span>{loading ? "Generating..." : "Generate Own API Key"}</span>
              </button>
            </div>

            <form onSubmit={handleLoginWithKey} className="space-y-2">
              <label className="block text-xs font-medium text-slate-500 dark:text-slate-400">
                Or Sign In with Existing API Key
              </label>
              <div className="flex gap-2">
                <input
                  type="password"
                  value={existingKey}
                  onChange={(e) => setExistingKey(e.target.value)}
                  placeholder="atlas_..."
                  className="flex-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs outline-none focus:border-emerald-500 dark:border-slate-700 dark:bg-slate-950"
                />
                <button
                  type="submit"
                  disabled={loading || !existingKey.trim()}
                  className="rounded-xl border border-slate-300 bg-slate-100 px-4 py-2 text-xs font-medium hover:bg-slate-200 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:hover:bg-slate-700"
                >
                  Sign In
                </button>
              </div>
            </form>
          </div>
        )}

        <div className="mt-6 flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
          <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-500" />
          <span>
            Keys are hashed with SHA-256 on the backend and isolate your workspace.
          </span>
        </div>
      </div>
    </div>
  );
}
