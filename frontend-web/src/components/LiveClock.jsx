import { useEffect, useState } from "react";
import { Clock } from "lucide-react";

export default function LiveClock() {
  const [now, setNow] = useState(() => new Date());
  const [use24Hour, setUse24Hour] = useState(false);

  const timeZone =
    Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const dateText = now.toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone,
  });

  const timeText = now.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: !use24Hour,
    timeZone,
  });

  return (
    <button
      type="button"
      onClick={() => setUse24Hour((v) => !v)}
      title={`Timezone: ${timeZone} (click to switch 12h/24h)`}
      className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1 text-xs text-slate-700 transition hover:border-emerald-500/50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300"
    >
      <Clock className="h-3.5 w-3.5 text-emerald-500" />
      <span className="hidden sm:inline">{dateText}</span>
      <span className="font-mono font-medium">{timeText}</span>
      <span className="hidden lg:inline text-[10px] text-slate-400">
        {timeZone}
      </span>
    </button>
  );
}
