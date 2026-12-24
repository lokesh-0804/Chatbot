import { useEffect, useRef, useState } from "react";
import { Pause, Play, Square, Volume2 } from "lucide-react";
import { textToSpeech } from "../services/api";

export default function VoicePlayer({
  text,
  voiceName = "Kore",
  speed = 1.0,
  enabled = true,
  autoPlay = false,
}) {
  const [state, setState] = useState("idle"); // idle | loading | playing | paused
  const audioRef = useRef(null);
  const urlRef = useRef(null);

  const stopAll = () => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
    }
    if (window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    setState("idle");
  };

  useEffect(() => {
    return () => {
      if (urlRef.current) URL.revokeObjectURL(urlRef.current);
      if (window.speechSynthesis) window.speechSynthesis.cancel();
    };
  }, []);

  useEffect(() => {
    if (autoPlay && enabled && text) {
      handlePlay();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoPlay]);

  if (!enabled) return null;

  const playWithBrowserSpeech = () => {
    if (!window.speechSynthesis) {
      setState("idle");
      return;
    }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text.slice(0, 4000));
    utterance.rate = speed;
    utterance.onend = () => setState("idle");
    utterance.onerror = () => setState("idle");
    setState("playing");
    window.speechSynthesis.speak(utterance);
  };

  const handlePlay = async () => {
    if (state === "paused" && audioRef.current) {
      audioRef.current.playbackRate = speed;
      audioRef.current.play();
      setState("playing");
      return;
    }
    if (state === "paused" && window.speechSynthesis?.paused) {
      window.speechSynthesis.resume();
      setState("playing");
      return;
    }

    setState("loading");
    try {
      const blob = await textToSpeech(text.slice(0, 4500), voiceName);
      if (urlRef.current) URL.revokeObjectURL(urlRef.current);
      const url = URL.createObjectURL(blob);
      urlRef.current = url;
      const audio = new Audio(url);
      audio.playbackRate = speed;
      audio.onended = () => setState("idle");
      audio.onerror = () => setState("idle");
      audioRef.current = audio;
      await audio.play();
      setState("playing");
    } catch {
      playWithBrowserSpeech();
    }
  };

  const handlePause = () => {
    if (audioRef.current && !audioRef.current.paused) {
      audioRef.current.pause();
      setState("paused");
    } else if (window.speechSynthesis?.speaking) {
      window.speechSynthesis.pause();
      setState("paused");
    }
  };

  return (
    <div className="inline-flex items-center gap-1">
      {state === "playing" ? (
        <button
          type="button"
          onClick={handlePause}
          title="Pause audio"
          className="rounded-md p-1 text-emerald-500 hover:bg-slate-200 dark:hover:bg-slate-800"
        >
          <Pause className="h-3.5 w-3.5" />
        </button>
      ) : (
        <button
          type="button"
          onClick={handlePlay}
          title={state === "paused" ? "Resume audio" : "Read aloud"}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
        >
          {state === "paused" ? (
            <Play className="h-3.5 w-3.5 text-emerald-500" />
          ) : (
            <Volume2 className="h-3.5 w-3.5" />
          )}
        </button>
      )}
      {(state === "playing" || state === "paused") && (
        <button
          type="button"
          onClick={stopAll}
          title="Stop audio"
          className="rounded-md p-1 text-rose-400 hover:bg-slate-200 dark:hover:bg-slate-800"
        >
          <Square className="h-3 w-3" />
        </button>
      )}
    </div>
  );
}
