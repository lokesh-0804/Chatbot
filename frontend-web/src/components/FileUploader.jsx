import { X, Upload, FileText, Image as ImageIcon, Video, Ban } from "lucide-react";

function formatBytes(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const idx = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / 1024 ** idx).toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

function fileIcon(file) {
  const name = file.name.toLowerCase();
  if (/\.(png|jpg|jpeg|webp)$/.test(name)) return ImageIcon;
  if (/\.(mp4|webm|mov|avi|mkv)$/.test(name)) return Video;
  return FileText;
}

export default function FileUploader({
  queuedFiles,
  uploadingMap,
  onRemoveQueued,
  onCancelUpload,
  onUploadAll,
  isUploading,
}) {
  if (!queuedFiles.length) return null;

  return (
    <div className="mb-2 rounded-xl border border-slate-200 bg-slate-50 p-2.5 dark:border-slate-800 dark:bg-slate-900/80">
      <div className="mb-2 flex items-center justify-between">
        <span className="text-xs font-medium text-slate-600 dark:text-slate-300">
          Selected files ({queuedFiles.length})
        </span>
        <button
          type="button"
          disabled={isUploading}
          onClick={onUploadAll}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
        >
          <Upload className="h-3.5 w-3.5" />
          <span>{isUploading ? "Uploading..." : "Upload & Index"}</span>
        </button>
      </div>

      <div className="max-h-36 space-y-1.5 overflow-y-auto">
        {queuedFiles.map((item) => {
          const Icon = fileIcon(item.file);
          const status = uploadingMap[item.id];
          return (
            <div
              key={item.id}
              className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-slate-800 dark:bg-slate-950"
            >
              <div className="flex min-w-0 items-center gap-2">
                <Icon className="h-4 w-4 shrink-0 text-emerald-500" />
                <div className="min-w-0">
                  <div className="truncate font-medium">
                    {item.file.webkitRelativePath || item.file.name}
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400">
                    {item.file.type || "file"} · {formatBytes(item.file.size)}
                    {status?.status === "error" && (
                      <span className="ml-2 text-rose-500">{status.error}</span>
                    )}
                    {status?.status === "done" && (
                      <span className="ml-2 text-emerald-500">Uploaded</span>
                    )}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {status?.status === "uploading" && (
                  <>
                    <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                      <div
                        className="h-full bg-emerald-500 transition-all"
                        style={{ width: `${status.progress || 0}%` }}
                      />
                    </div>
                    <button
                      type="button"
                      onClick={() => onCancelUpload(item.id)}
                      title="Cancel upload"
                      className="rounded p-1 text-rose-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                    >
                      <Ban className="h-3.5 w-3.5" />
                    </button>
                  </>
                )}
                {status?.status !== "uploading" && (
                  <button
                    type="button"
                    onClick={() => onRemoveQueued(item.id)}
                    title="Remove file"
                    className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
