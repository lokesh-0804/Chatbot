import { Loader2 } from "lucide-react";

export default function LoadingIndicator({ label = "Thinking..." }) {
  return (
    <div className="inline-flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
      <Loader2 className="h-4 w-4 animate-spin text-emerald-500" />
      <span>{label}</span>
    </div>
  );
}
