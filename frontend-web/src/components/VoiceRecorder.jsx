import { useRef, useState } from "react";
import { Mic, Square, Loader2 } from "lucide-react";
import { transcribeAudio } from "../services/api";

export default function VoiceRecorder({ onTranscript, onError, disabled }) {
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);
  const recognitionRef = useRef(null);

  const startRecording = async () => {
    if (disabled || transcribing) return;
    onError?.("");
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;

    // Prefer live browser SpeechRecognition when available for instant editable transcript,
    // and fall back to MediaRecorder + backend /api/voice/transcribe/ otherwise.
    if (SpeechRecognition) {
      try {
        const recognition = new SpeechRecognition();
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.onresult = (event) => {
          let finalTranscript = "";
          for (let i = 0; i < event.results.length; i++) {
            finalTranscript += event.results[i][0].transcript;
          }
          if (finalTranscript.trim()) {
            onTranscript(finalTranscript.trim(), false);
          }
        };
        recognition.onerror = (event) => {
          onError?.(`Microphone error: ${event.error}`);
          setRecording(false);
        };
        recognition.onend = () => {
          setRecording(false);
        };
        recognitionRef.current = recognition;
        recognition.start();
        setRecording(true);
        return;
      } catch {
        // Fall through to MediaRecorder
      }
    }

    if (!navigator.mediaDevices?.getUserMedia) {
      onError?.("Microphone recording is not supported in this browser.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: "audio/webm" });
        setTranscribing(true);
        try {
          const data = await transcribeAudio(blob, "recording.webm");
          if (data?.transcript) {
            onTranscript(data.transcript, true);
          }
        } catch (err) {
          onError?.(err.message || "Audio transcription failed.");
        } finally {
          setTranscribing(false);
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      onError?.("Microphone permission denied or unavailable.");
    }
  };

  const stopRecording = () => {
    if (recognitionRef.current) {
      recognitionRef.current.stop();
      recognitionRef.current = null;
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
    setRecording(false);
  };

  return (
    <button
      type="button"
      disabled={disabled || transcribing}
      onClick={recording ? stopRecording : startRecording}
      title={recording ? "Stop recording" : "Voice input"}
      className={`rounded-xl p-2 transition ${
        recording
          ? "bg-rose-600 text-white animate-pulse"
          : "text-slate-500 hover:bg-slate-200 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
      }`}
    >
      {transcribing ? (
        <Loader2 className="h-4 w-4 animate-spin" />
      ) : recording ? (
        <Square className="h-4 w-4" />
      ) : (
        <Mic className="h-4 w-4" />
      )}
    </button>
  );
}
