import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Check,
  Copy,
  Pencil,
  RefreshCw,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  User,
  Sparkles,
} from "lucide-react";
import VoicePlayer from "./VoicePlayer";

function CodeBlock({ inline, className, children, ...props }) {
  const [copied, setCopied] = useState(false);
  const code = String(children).replace(/\n$/, "");
  if (inline) {
    return (
      <code
        className="rounded bg-slate-200 px-1.5 py-0.5 font-mono text-[12px] text-slate-900 dark:bg-slate-800 dark:text-emerald-300"
        {...props}
      >
        {children}
      </code>
    );
  }
  const lang = (className || "").replace("language-", "") || "code";
  return (
    <div className="my-2 overflow-hidden rounded-xl border border-slate-200 bg-slate-950 text-slate-100 dark:border-slate-700">
      <div className="flex items-center justify-between border-b border-slate-800 bg-slate-900 px-3 py-1.5 text-[11px] text-slate-400">
        <span className="font-mono uppercase">{lang}</span>
        <button
          type="button"
          onClick={() => {
            navigator.clipboard.writeText(code);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          }}
          className="inline-flex items-center gap-1 hover:text-white"
        >
          {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
          <span>{copied ? "Copied" : "Copy"}</span>
        </button>
      </div>
      <pre className="overflow-x-auto p-3 font-mono text-xs leading-relaxed">
        <code {...props}>{code}</code>
      </pre>
    </div>
  );
}

export default function ChatMessage({
  message,
  voiceSettings,
  onCopy,
  onRegenerate,
  onEdit,
  onDelete,
  onFeedback,
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(message.content);
  const [copied, setCopied] = useState(false);
  const isUser = message.role === "user";

  const timeLabel = message.created_at
    ? new Date(message.created_at).toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
      })
    : "";

  return (
    <div className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-emerald-600 text-white shadow-xs">
          <Sparkles className="h-4 w-4" />
        </div>
      )}

      <div
        className={`group max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed sm:max-w-[75%] ${
          isUser
            ? "bg-emerald-600 text-white"
            : "border border-slate-200 bg-white text-slate-900 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100"
        }`}
      >
        {editing ? (
          <div className="space-y-2">
            <textarea
              rows={3}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              className="w-full rounded-xl border border-emerald-300 bg-white p-2 text-xs text-slate-900 outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  setEditing(false);
                  setDraft(message.content);
                }}
                className="rounded-lg bg-black/20 px-2.5 py-1 text-xs"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={async () => {
                  await onEdit(message.id, draft);
                  setEditing(false);
                }}
                className="rounded-lg bg-white px-2.5 py-1 text-xs font-medium text-emerald-700"
              >
                Save
              </button>
            </div>
          </div>
        ) : isUser ? (
          <div className="whitespace-pre-wrap">{message.content}</div>
        ) : (
          <div className="prose prose-sm max-w-none dark:prose-invert prose-p:my-1.5 prose-pre:my-0">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{ code: CodeBlock }}
            >
              {message.content}
            </ReactMarkdown>
          </div>
        )}

        {!isUser && message.sources?.length > 0 && (
          <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-slate-100 pt-2 dark:border-slate-800">
            {message.sources.map((src, idx) => (
              <span
                key={`${src.name}-${src.chunk}-${idx}`}
                className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-300"
              >
                {src.name} #{src.chunk + 1}
              </span>
            ))}
          </div>
        )}

        <div
          className={`mt-2 flex items-center justify-between gap-3 text-[11px] ${
            isUser
              ? "text-emerald-100/80"
              : "text-slate-400 dark:text-slate-500"
          }`}
        >
          <span>{timeLabel}</span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              title="Copy message"
              onClick={() => {
                onCopy(message.content);
                setCopied(true);
                setTimeout(() => setCopied(false), 1500);
              }}
              className="rounded p-1 hover:bg-black/10 dark:hover:bg-white/10"
            >
              {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            </button>

            {isUser && !editing && (
              <button
                type="button"
                title="Edit message"
                onClick={() => setEditing(true)}
                className="rounded p-1 hover:bg-black/10"
              >
                <Pencil className="h-3.5 w-3.5" />
              </button>
            )}

            {!isUser && (
              <>
                <VoicePlayer
                  text={message.content}
                  enabled={voiceSettings.voice_enabled}
                  speed={voiceSettings.voice_speed}
                  voiceName={voiceSettings.voice_name}
                />
                <button
                  type="button"
                  title="Regenerate response"
                  onClick={() => onRegenerate(message.id)}
                  className="rounded p-1 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  title="Helpful"
                  onClick={() =>
                    onFeedback(
                      message.id,
                      message.feedback === "like" ? "" : "like"
                    )
                  }
                  className={`rounded p-1 hover:bg-slate-100 dark:hover:bg-slate-800 ${
                    message.feedback === "like" ? "text-emerald-500" : ""
                  }`}
                >
                  <ThumbsUp className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  title="Not helpful"
                  onClick={() =>
                    onFeedback(
                      message.id,
                      message.feedback === "dislike" ? "" : "dislike"
                    )
                  }
                  className={`rounded p-1 hover:bg-slate-100 dark:hover:bg-slate-800 ${
                    message.feedback === "dislike" ? "text-rose-500" : ""
                  }`}
                >
                  <ThumbsDown className="h-3.5 w-3.5" />
                </button>
              </>
            )}

            <button
              type="button"
              title="Delete message"
              onClick={() => onDelete(message.id)}
              className="rounded p-1 hover:bg-black/10 dark:hover:bg-white/10"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>

      {isUser && (
        <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-200">
          <User className="h-4 w-4" />
        </div>
      )}
    </div>
  );
}
