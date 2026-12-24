import { useRef } from "react";
import {
  Send,
  Paperclip,
  Image as ImageIcon,
  FolderUp,
  Trash2,
  AudioLines,
  Languages,
  Square,
} from "lucide-react";
import FileUploader from "./FileUploader";
import VoiceRecorder from "./VoiceRecorder";
import LanguageSelector from "./LanguageSelector";

export default function ChatInput({
  input,
  onInputChange,
  onSend,
  isStreaming,
  onStopStreaming,
  language,
  onLanguageChange,
  voiceConversationMode,
  onToggleVoiceMode,
  onClearConversation,
  onTranslateInput,
  queuedFiles,
  uploadingMap,
  onFilesSelected,
  onRemoveQueued,
  onCancelUpload,
  onUploadAll,
  isUploading,
  attachedDocIds,
  conversationDocuments,
  onToggleAttachDoc,
  onVoiceError,
}) {
  const fileRef = useRef(null);
  const imageRef = useRef(null);
  const folderRef = useRef(null);

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!isStreaming && input.trim()) onSend();
    }
  };

  return (
    <div className="border-t border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-950 sm:px-8">
      <div className="mx-auto max-w-3xl">
        <FileUploader
          queuedFiles={queuedFiles}
          uploadingMap={uploadingMap}
          onRemoveQueued={onRemoveQueued}
          onCancelUpload={onCancelUpload}
          onUploadAll={onUploadAll}
          isUploading={isUploading}
        />

        {conversationDocuments.length > 0 && (
          <div className="mb-2 flex flex-wrap gap-1.5">
            {conversationDocuments.map((doc) => {
              const selected = attachedDocIds.includes(doc.id);
              return (
                <button
                  key={doc.id}
                  type="button"
                  onClick={() => onToggleAttachDoc(doc.id)}
                  className={`rounded-lg border px-2 py-1 text-[11px] transition ${
                    selected
                      ? "border-emerald-500 bg-emerald-500/15 text-emerald-600 dark:text-emerald-300"
                      : "border-slate-200 text-slate-500 hover:bg-slate-100 dark:border-slate-800 dark:text-slate-400 dark:hover:bg-slate-900"
                  }`}
                >
                  {selected ? "✓ " : ""}
                  {doc.original_name}
                </button>
              );
            })}
          </div>
        )}

        <div className="rounded-2xl border border-slate-200 bg-slate-50 p-2 shadow-xs focus-within:border-emerald-500 dark:border-slate-800 dark:bg-slate-900">
          <textarea
            rows={2}
            value={input}
            onChange={(e) => onInputChange(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Message Atlas AI... (Shift+Enter for newline, or drop files here)"
            className="w-full resize-none bg-transparent px-2 py-1 text-sm outline-none placeholder:text-slate-400"
          />

          <div className="mt-1 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200/70 pt-2 dark:border-slate-800">
            <div className="flex flex-wrap items-center gap-1">
              <input
                ref={fileRef}
                type="file"
                multiple
                accept=".pdf,.docx,.txt,.md,.json,.csv,.xlsx,.xls,.mp4,.webm,.mov,.avi,.mkv"
                className="hidden"
                onChange={(e) => {
                  if (e.target.files?.length) onFilesSelected(e.target.files);
                  e.target.value = "";
                }}
              />
              <input
                ref={imageRef}
                type="file"
                multiple
                accept="image/png,image/jpeg,image/webp"
                className="hidden"
                onChange={(e) => {
                  if (e.target.files?.length) onFilesSelected(e.target.files);
                  e.target.value = "";
                }}
              />
              <input
                ref={folderRef}
                type="file"
                multiple
                webkitdirectory=""
                directory=""
                className="hidden"
                onChange={(e) => {
                  if (e.target.files?.length) onFilesSelected(e.target.files);
                  e.target.value = "";
                }}
              />

              <button
                type="button"
                title="Attach files or video"
                onClick={() => fileRef.current?.click()}
                className="rounded-xl p-2 text-slate-500 hover:bg-slate-200 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
              >
                <Paperclip className="h-4 w-4" />
              </button>
              <button
                type="button"
                title="Upload image"
                onClick={() => imageRef.current?.click()}
                className="rounded-xl p-2 text-slate-500 hover:bg-slate-200 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
              >
                <ImageIcon className="h-4 w-4" />
              </button>
              <button
                type="button"
                title="Upload folder"
                onClick={() => folderRef.current?.click()}
                className="rounded-xl p-2 text-slate-500 hover:bg-slate-200 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
              >
                <FolderUp className="h-4 w-4" />
              </button>

              <VoiceRecorder
                disabled={isStreaming}
                onError={onVoiceError}
                onTranscript={(text, append) =>
                  onInputChange(append && input ? `${input} ${text}` : text)
                }
              />

              <button
                type="button"
                onClick={onToggleVoiceMode}
                title="Voice Conversation Mode"
                className={`rounded-xl p-2 transition ${
                  voiceConversationMode
                    ? "bg-emerald-600 text-white"
                    : "text-slate-500 hover:bg-slate-200 dark:text-slate-400 dark:hover:bg-slate-800"
                }`}
              >
                <AudioLines className="h-4 w-4" />
              </button>

              <LanguageSelector
                value={language}
                onChange={onLanguageChange}
                compact
              />

              {input.trim() && language !== "auto" && (
                <button
                  type="button"
                  title="Translate draft to selected language"
                  onClick={onTranslateInput}
                  className="rounded-xl p-2 text-slate-500 hover:bg-slate-200 dark:text-slate-400 dark:hover:bg-slate-800"
                >
                  <Languages className="h-4 w-4" />
                </button>
              )}
            </div>

            <div className="flex items-center gap-1.5">
              <button
                type="button"
                title="Clear conversation"
                onClick={onClearConversation}
                className="rounded-xl p-2 text-slate-400 hover:bg-slate-200 hover:text-rose-500 dark:hover:bg-slate-800"
              >
                <Trash2 className="h-4 w-4" />
              </button>

              {isStreaming ? (
                <button
                  type="button"
                  onClick={onStopStreaming}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-rose-500"
                >
                  <Square className="h-3.5 w-3.5" />
                  <span>Stop</span>
                </button>
              ) : (
                <button
                  type="button"
                  disabled={!input.trim()}
                  onClick={onSend}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-medium text-white transition hover:bg-emerald-500 disabled:opacity-40"
                >
                  <Send className="h-3.5 w-3.5" />
                  <span>Send</span>
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
