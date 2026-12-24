import { X, HelpCircle, FileText, Image, Video, Mic, Globe } from "lucide-react";

export default function HelpModal({ open, onClose }) {
  if (!open) return null;

  const items = [
    {
      Icon: FileText,
      title: "Documents, OCR & Batch Folders",
      desc: "Upload PDFs (including scanned PDFs via RapidOCR), DOCX, TXT, MD, JSON, CSV, or Excel files—or select an entire folder to index and query across all files.",
    },
    {
      Icon: Image,
      title: "Image Understanding & OCR",
      desc: "Drag-and-drop PNG, JPG, or WEBP images to ask visual questions, describe diagrams, or extract printed text.",
    },
    {
      Icon: Video,
      title: "Video Recognition",
      desc: "Upload MP4, WEBM, MOV, AVI, or MKV videos (up to 100 MB). OpenCV extracts key frames and summarizes scenes, objects, and actions.",
    },
    {
      Icon: Mic,
      title: "Voice Input, Output & Conversation Mode",
      desc: "Use the microphone for speech-to-text (editable before sending), listen to responses with speed control, or toggle Voice Conversation Mode.",
    },
    {
      Icon: Globe,
      title: "Multilingual Assistant",
      desc: "Communicate naturally in English, Tamil, Hindi, Spanish, French, German, Japanese, Chinese, Arabic, and more.",
    },
  ];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <HelpCircle className="h-5 w-5 text-emerald-500" />
            <h2 className="text-base font-semibold">Help & Support</h2>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-4 space-y-3">
          {items.map(({ Icon, title, desc }) => (
            <div
              key={title}
              className="flex gap-3 rounded-xl border border-slate-200 p-3 dark:border-slate-800"
            >
              <Icon className="h-5 w-5 shrink-0 text-emerald-500 mt-0.5" />
              <div>
                <h3 className="text-xs font-semibold">{title}</h3>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                  {desc}
                </p>
              </div>
            </div>
          ))}
        </div>

        <div className="mt-4 flex justify-end">
          <button
            onClick={onClose}
            className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500"
          >
            Got it
          </button>
        </div>
      </div>
    </div>
  );
}
