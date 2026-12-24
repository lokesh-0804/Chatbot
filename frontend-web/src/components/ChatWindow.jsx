import { useEffect, useRef } from "react";
import { Sparkles, Square, FileText, Image, Code, Languages } from "lucide-react";
import ChatMessage from "./ChatMessage";
import LoadingIndicator from "./LoadingIndicator";

const SUGGESTED_PROMPTS = [
  {
    Icon: FileText,
    title: "Summarize & Query Documents",
    prompt: "Summarize the key points and action items from my uploaded files.",
  },
  {
    Icon: Image,
    title: "Analyze Images & Diagrams",
    prompt: "Describe the uploaded image, extract any visible text, and explain the main details.",
  },
  {
    Icon: Code,
    title: "Code & Architecture Help",
    prompt: "Write a clean Python function with error handling and unit tests.",
  },
  {
    Icon: Languages,
    title: "Multilingual Assistant",
    prompt: "Explain quantum computing in simple terms in Tamil and English.",
  },
];

export default function ChatWindow({
  user,
  messages,
  streamingText,
  isStreaming,
  voiceSettings,
  onStopStreaming,
  onPromptSelect,
  onCopy,
  onRegenerate,
  onEdit,
  onDelete,
  onFeedback,
}) {
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, streamingText]);

  const firstName = user?.name && !user?.is_guest ? user.name.split(" ")[0] : "there";

  return (
    <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-8">
      {messages.length === 0 && !isStreaming ? (
        <div className="mx-auto flex h-full max-w-2xl flex-col items-center justify-center text-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-600 text-white shadow-lg">
            <Sparkles className="h-7 w-7" />
          </div>
          <h1 className="mt-4 text-2xl font-semibold tracking-tight">
            Hello {firstName}, how can I help today?
          </h1>
          <p className="mt-2 max-w-lg text-sm text-slate-500 dark:text-slate-400">
            Ask questions, upload documents or folders, analyze images & videos,
            or converse by voice in English, Tamil, Hindi, and more.
          </p>

          <div className="mt-8 grid w-full grid-cols-1 gap-3 sm:grid-cols-2">
            {SUGGESTED_PROMPTS.map(({ Icon, title, prompt }) => (
              <button
                key={title}
                onClick={() => onPromptSelect(prompt)}
                className="flex items-start gap-3 rounded-2xl border border-slate-200 bg-white p-4 text-left transition hover:border-emerald-500/60 hover:shadow-sm dark:border-slate-800 dark:bg-slate-900"
              >
                <Icon className="mt-0.5 h-5 w-5 shrink-0 text-emerald-500" />
                <div>
                  <div className="text-xs font-semibold">{title}</div>
                  <div className="mt-1 text-xs text-slate-500 dark:text-slate-400 line-clamp-2">
                    {prompt}
                  </div>
                </div>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div className="mx-auto max-w-3xl space-y-5">
          {messages.map((msg) => (
            <ChatMessage
              key={msg.id}
              message={msg}
              voiceSettings={voiceSettings}
              onCopy={onCopy}
              onRegenerate={onRegenerate}
              onEdit={onEdit}
              onDelete={onDelete}
              onFeedback={onFeedback}
            />
          ))}

          {isStreaming && (
            <div className="flex items-start gap-3">
              <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-emerald-600 text-white">
                <Sparkles className="h-4 w-4" />
              </div>
              <div className="max-w-[85%] rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm leading-relaxed dark:border-slate-800 dark:bg-slate-900 sm:max-w-[75%]">
                {streamingText ? (
                  <div className="whitespace-pre-wrap">{streamingText}</div>
                ) : (
                  <LoadingIndicator label="Generating response..." />
                )}
                <button
                  type="button"
                  onClick={onStopStreaming}
                  className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-[11px] font-medium text-rose-500 hover:bg-rose-500/20"
                >
                  <Square className="h-3 w-3" />
                  <span>Stop generating</span>
                </button>
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      )}
    </div>
  );
}
