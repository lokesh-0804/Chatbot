import { useEffect, useState } from "react";
import { X, Eye, Sparkles, FileText, BarChart3, Video } from "lucide-react";
import {
  analyzeDataset,
  analyzeVideo,
  fetchProtectedMediaBlobUrl,
  previewDocument,
  summarizeDocument,
  understandImage,
} from "../services/api";
import LoadingIndicator from "./LoadingIndicator";

export default function MediaPreview({ document, onClose }) {
  const [mediaUrl, setMediaUrl] = useState("");
  const [output, setOutput] = useState("");
  const [videoQuestion, setVideoQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!document) return;
    setOutput("");
    setError("");
    setMediaUrl("");
    let revoked = false;
    let currentUrl = "";

    if (document.kind === "image" || document.kind === "video") {
      fetchProtectedMediaBlobUrl(document.id)
        .then((url) => {
          if (revoked) URL.revokeObjectURL(url);
          else {
            currentUrl = url;
            setMediaUrl(url);
          }
        })
        .catch((err) => setError(err.message));
    } else {
      setLoading(true);
      previewDocument(document.id)
        .then((data) => setOutput(data.text || "No extracted text available."))
        .catch((err) => setError(err.message))
        .finally(() => setLoading(false));
    }

    return () => {
      revoked = true;
      if (currentUrl) URL.revokeObjectURL(currentUrl);
    };
  }, [document]);

  if (!document) return null;

  const runAction = async (fn) => {
    setError("");
    setLoading(true);
    try {
      const result = await fn();
      setOutput(result);
    } catch (err) {
      setError(err.message || "Action failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs">
      <div className="flex max-h-[90vh] w-full max-w-2xl flex-col rounded-2xl border border-slate-200 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3 dark:border-slate-800">
          <div className="min-w-0">
            <h3 className="truncate text-sm font-semibold">
              {document.original_name}
            </h3>
            <p className="text-[11px] text-slate-500 dark:text-slate-400">
              {document.content_type} · {(document.size / 1024).toFixed(1)} KB
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {document.kind === "image" && mediaUrl && (
            <img
              src={mediaUrl}
              alt={document.original_name}
              className="mx-auto max-h-72 rounded-xl border border-slate-200 object-contain dark:border-slate-800"
            />
          )}

          {document.kind === "video" && mediaUrl && (
            <video
              src={mediaUrl}
              controls
              className="mx-auto max-h-72 w-full rounded-xl border border-slate-200 bg-black dark:border-slate-800"
            />
          )}

          <div className="flex flex-wrap gap-2">
            {document.kind === "image" && (
              <>
                <button
                  onClick={() =>
                    runAction(async () => (await understandImage(document.id, "describe")).result)
                  }
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
                >
                  <Eye className="h-3.5 w-3.5" /> Describe Image
                </button>
                <button
                  onClick={() =>
                    runAction(async () => (await understandImage(document.id, "ocr")).result)
                  }
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                >
                  <FileText className="h-3.5 w-3.5" /> Extract OCR Text
                </button>
              </>
            )}

            {document.kind === "video" && (
              <div className="flex w-full flex-col gap-2 sm:flex-row">
                <input
                  type="text"
                  value={videoQuestion}
                  onChange={(e) => setVideoQuestion(e.target.value)}
                  placeholder="Optional question about the video..."
                  className="flex-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                />
                <button
                  onClick={() =>
                    runAction(async () => {
                      const data = await analyzeVideo(document.id, videoQuestion);
                      return `Metadata: ${data.metadata.width}x${data.metadata.height}, ${data.metadata.duration_seconds}s @ ${data.metadata.fps} fps\n\n${data.summary}`;
                    })
                  }
                  className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
                >
                  <Video className="h-3.5 w-3.5" /> Analyze Video
                </button>
              </div>
            )}

            {document.kind === "document" && (
              <>
                <button
                  onClick={() =>
                    runAction(async () => (await summarizeDocument(document.id)).summary)
                  }
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
                >
                  <Sparkles className="h-3.5 w-3.5" /> Summarize Document
                </button>
                {/\.(csv|xlsx|xls)$/i.test(document.original_name) && (
                  <button
                    onClick={() =>
                      runAction(async () => JSON.stringify(await analyzeDataset(document.id), null, 2))
                    }
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                  >
                    <BarChart3 className="h-3.5 w-3.5" /> Dataset Stats
                  </button>
                )}
              </>
            )}
          </div>

          {loading && <LoadingIndicator label="Processing with AI..." />}
          {error && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-500">
              {error}
            </div>
          )}
          {output && (
            <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs leading-relaxed dark:border-slate-800 dark:bg-slate-950">
              {output}
            </pre>
          )}
        </div>
      </div>
    </div>
  );
}
