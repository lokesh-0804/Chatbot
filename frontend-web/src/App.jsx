import { useCallback, useEffect, useRef, useState } from "react";
import { Menu, AlertCircle, X, AudioLines } from "lucide-react";
import {
  clearConversation,
  createConversation,
  createGuestSession,
  deleteConversation,
  deleteDocument,
  deleteMessage,
  editMessage,
  exportConversation,
  getAuthToken,
  getProfile,
  listConversations,
  listDocuments,
  listMessages,
  logout,
  regenerateMessage,
  renameConversation,
  sendFeedback,
  setAuthToken,
  streamMessage,
  translateText,
  updateProfile,
  uploadDocument,
} from "./services/api";
import Sidebar from "./components/Sidebar";
import ChatWindow from "./components/ChatWindow";
import ChatInput from "./components/ChatInput";
import SettingsModal from "./components/SettingsModal";
import HelpModal from "./components/HelpModal";
import MediaPreview from "./components/MediaPreview";
import LoadingIndicator from "./components/LoadingIndicator";
import LiveClock from "./components/LiveClock";

const DEFAULT_SETTINGS = {
  theme: "dark",
  preferred_language: "auto",
  voice_enabled: true,
  voice_speed: 1.0,
  voice_name: "Kore",
  system_prompt: "",
};

export default function App() {
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(true);
  const [settings, setSettings] = useState(() => {
    try {
      return { ...DEFAULT_SETTINGS, ...JSON.parse(localStorage.getItem("atlas_settings") || "{}") };
    } catch {
      return DEFAULT_SETTINGS;
    }
  });

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [conversations, setConversations] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [messages, setMessages] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [attachedDocIds, setAttachedDocIds] = useState([]);

  const [input, setInput] = useState("");
  const [language, setLanguage] = useState(settings.preferred_language || "auto");
  const [voiceMode, setVoiceMode] = useState(false);
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamingText, setStreamingText] = useState("");
  const streamAbortRef = useRef(null);

  const [queuedFiles, setQueuedFiles] = useState([]);
  const [uploadingMap, setUploadingMap] = useState({});
  const uploadControllersRef = useRef({});
  const [isUploading, setIsUploading] = useState(false);
  const [isDragging, setIsDragging] = useState(false);

  const [previewDoc, setPreviewDoc] = useState(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [errorBanner, setErrorBanner] = useState("");

  // Sync Tailwind dark class with theme setting
  useEffect(() => {
    document.documentElement.classList.toggle("dark", settings.theme !== "light");
  }, [settings.theme]);

  const loadWorkspace = useCallback(async (search = "") => {
    const [convData, docData] = await Promise.all([
      listConversations(search),
      listDocuments(),
    ]);
    const list = convData?.results || [];
    setConversations(list);
    setDocuments(docData || []);
    return list;
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function init() {
      try {
        if (!getAuthToken()) {
          const session = await createGuestSession();
          setAuthToken(session.token);
        }
        const prof = await getProfile();
        if (!cancelled) {
          setUser(prof);
          if (!prof.is_guest && prof.profile) {
            setSettings((prev) => ({ ...prev, ...prof.profile }));
            setLanguage(prof.profile.preferred_language || "auto");
          }
          const list = await loadWorkspace();
          if (!cancelled && list.length > 0) {
            setActiveId(list[0].id);
          }
        }
      } catch {
        // Retry with a fresh workspace session if stored token expired
        try {
          const session = await createGuestSession();
          setAuthToken(session.token);
          const prof = await getProfile();
          if (!cancelled) {
            setUser(prof);
            const list = await loadWorkspace();
            if (!cancelled && list.length > 0) {
              setActiveId(list[0].id);
            }
          }
        } catch (err) {
          if (!cancelled) setErrorBanner(err.message || "Unable to connect to backend.");
        }
      } finally {
        if (!cancelled) setBooting(false);
      }
    }
    init();
    return () => {
      cancelled = true;
    };
  }, [loadWorkspace]);

  useEffect(() => {
    if (!user) return;
    const timer = setTimeout(() => {
      loadWorkspace(searchQuery).catch(() => {});
    }, 200);
    return () => clearTimeout(timer);
  }, [searchQuery, user, loadWorkspace]);

  useEffect(() => {
    if (!activeId) {
      setMessages([]);
      return;
    }
    listMessages(activeId)
      .then((data) => setMessages(data?.results || []))
      .catch((err) => setErrorBanner(err.message));
  }, [activeId]);

  const handleLogout = async () => {
    await logout().catch(() => {});
    const session = await createGuestSession();
    setAuthToken(session.token);
    const prof = await getProfile();
    setUser(prof);
    setConversations([]);
    setMessages([]);
    setDocuments([]);
    setActiveId(null);
  };

  const handleNewChat = async () => {
    setErrorBanner("");
    try {
      const created = await createConversation("New conversation");
      setConversations((prev) => [created, ...prev]);
      setActiveId(created.id);
      setMessages([]);
      setAttachedDocIds([]);
      setMobileSidebarOpen(false);
    } catch (err) {
      setErrorBanner(err.message);
    }
  };

  const speakIfVoiceMode = (text) => {
    if (!voiceMode || !settings.voice_enabled || !text || !window.speechSynthesis) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text.slice(0, 3500));
    utterance.rate = settings.voice_speed || 1.0;
    window.speechSynthesis.speak(utterance);
  };

  const handleSend = async (overrideText = null) => {
    const prompt = (overrideText ?? input).trim();
    if (!prompt || isStreaming) return;
    setErrorBanner("");

    let targetId = activeId;
    if (!targetId) {
      const created = await createConversation(prompt.slice(0, 60));
      setConversations((prev) => [created, ...prev]);
      setActiveId(created.id);
      targetId = created.id;
    }

    if (overrideText === null) setInput("");
    const tempUserMsg = {
      id: `temp-${Date.now()}`,
      role: "user",
      content: prompt,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, tempUserMsg]);
    setIsStreaming(true);
    setStreamingText("");

    const controller = new AbortController();
    streamAbortRef.current = controller;

    try {
      await streamMessage(
        targetId,
        {
          content: prompt,
          document_ids: attachedDocIds,
          language,
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
        },
        {
          signal: controller.signal,
          onChunk: (chunk) => setStreamingText((prev) => prev + chunk),
          onDone: (event) => {
            setMessages((prev) => [
              ...prev.filter((m) => m.id !== tempUserMsg.id),
              event.user_message,
              event.assistant_message,
            ]);
            setStreamingText("");
            setAttachedDocIds([]);
            loadWorkspace(searchQuery).catch(() => {});
            speakIfVoiceMode(event.assistant_message.content);
          },
          onError: (err) => {
            setErrorBanner(err.message);
          },
        }
      );
    } catch (err) {
      if (err.name !== "AbortError") {
        setErrorBanner(err.message || "Failed to send message.");
      }
    } finally {
      setIsStreaming(false);
      setStreamingText("");
      streamAbortRef.current = null;
    }
  };

  const handleStopStreaming = () => {
    streamAbortRef.current?.abort();
    setIsStreaming(false);
  };

  const handleFilesSelected = (fileList) => {
    const allowedExt = /\.(pdf|docx|txt|md|json|csv|xlsx|xls|jpg|jpeg|png|webp|mp4|webm|mov|avi|mkv)$/i;
    const added = Array.from(fileList)
      .filter((file) => allowedExt.test(file.name))
      .map((file, idx) => ({
        id: `${Date.now()}-${idx}-${file.name}`,
        file,
      }));
    if (added.length === 0) {
      setErrorBanner("No supported files found in selection.");
      return;
    }
    setQueuedFiles((prev) => [...prev, ...added]);
  };

  const handleUploadAll = async () => {
    if (!queuedFiles.length || isUploading) return;
    setErrorBanner("");
    let targetId = activeId;
    if (!targetId) {
      const created = await createConversation("New conversation");
      setConversations((prev) => [created, ...prev]);
      setActiveId(created.id);
      targetId = created.id;
    }

    setIsUploading(true);
    const newlyUploadedIds = [];
    for (const item of queuedFiles) {
      if (uploadingMap[item.id]?.status === "done") continue;
      const controller = new AbortController();
      uploadControllersRef.current[item.id] = controller;
      setUploadingMap((prev) => ({
        ...prev,
        [item.id]: { status: "uploading", progress: 0 },
      }));
      try {
        const res = await uploadDocument(item.file, targetId, {
          signal: controller.signal,
          onProgress: (progress) =>
            setUploadingMap((prev) => ({
              ...prev,
              [item.id]: { status: "uploading", progress },
            })),
        });
        newlyUploadedIds.push(res.id);
        setUploadingMap((prev) => ({
          ...prev,
          [item.id]: { status: "done", progress: 100 },
        }));
      } catch (err) {
        setUploadingMap((prev) => ({
          ...prev,
          [item.id]: { status: "error", error: err.message },
        }));
      } finally {
        delete uploadControllersRef.current[item.id];
      }
    }
    await loadWorkspace(searchQuery).catch(() => {});
    if (newlyUploadedIds.length) {
      setAttachedDocIds((prev) => [...new Set([...prev, ...newlyUploadedIds])]);
    }
    setIsUploading(false);
    setQueuedFiles((prev) =>
      prev.filter((item) => uploadingMap[item.id]?.status === "error")
    );
  };

  const handleSaveSettings = async (nextSettings) => {
    setSettings(nextSettings);
    setLanguage(nextSettings.preferred_language || "auto");
    localStorage.setItem("atlas_settings", JSON.stringify(nextSettings));
    if (!user?.is_guest) {
      const updated = await updateProfile(nextSettings);
      setUser(updated);
    }
  };

  if (booting || !user) {
    return (
      <div className="flex h-screen items-center justify-center bg-slate-950 text-slate-200">
        <LoadingIndicator label="Loading Atlas AI..." />
      </div>
    );
  }

  const conversationDocs = documents.filter(
    (d) => !d.conversation_id || d.conversation_id === activeId
  );

  return (
    <div
      className="flex h-screen overflow-hidden bg-white text-slate-900 dark:bg-slate-950 dark:text-slate-100"
      onDragOver={(e) => {
        e.preventDefault();
        setIsDragging(true);
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setIsDragging(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setIsDragging(false);
        if (e.dataTransfer?.files?.length) {
          handleFilesSelected(e.dataTransfer.files);
        }
      }}
    >
      {/* Desktop sidebar */}
      <div className="hidden md:flex">
        <Sidebar
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((v) => !v)}
          conversations={conversations}
          activeId={activeId}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          onSelectConversation={(id) => {
            setActiveId(id);
            setAttachedDocIds([]);
          }}
          onNewChat={handleNewChat}
          onRenameConversation={async (id, title) => {
            await renameConversation(id, title);
            loadWorkspace(searchQuery);
          }}
          onDeleteConversation={async (id) => {
            await deleteConversation(id);
            const next = await loadWorkspace(searchQuery);
            if (activeId === id) setActiveId(next[0]?.id || null);
          }}
          onExportConversation={async (id) => {
            const md = await exportConversation(id, "markdown");
            const blob = new Blob([md], { type: "text/markdown" });
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `conversation-${id.slice(0, 8)}.md`;
            a.click();
            URL.revokeObjectURL(url);
          }}
          documents={documents}
          onPreviewDocument={setPreviewDoc}
          onDeleteDocument={async (id) => {
            await deleteDocument(id);
            setAttachedDocIds((prev) => prev.filter((x) => x !== id));
            loadWorkspace(searchQuery);
          }}
          user={user}
          onOpenSettings={() => setSettingsOpen(true)}
          onOpenHelp={() => setHelpOpen(true)}
          onLogout={handleLogout}
        />
      </div>

      {/* Mobile sidebar drawer */}
      {mobileSidebarOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div className="relative z-50 flex">
            <Sidebar
              collapsed={false}
              onToggleCollapse={() => setMobileSidebarOpen(false)}
              conversations={conversations}
              activeId={activeId}
              searchQuery={searchQuery}
              onSearchChange={setSearchQuery}
              onSelectConversation={(id) => {
                setActiveId(id);
                setMobileSidebarOpen(false);
              }}
              onNewChat={handleNewChat}
              onRenameConversation={async (id, title) => {
                await renameConversation(id, title);
                loadWorkspace(searchQuery);
              }}
              onDeleteConversation={async (id) => {
                await deleteConversation(id);
                const next = await loadWorkspace(searchQuery);
                if (activeId === id) setActiveId(next[0]?.id || null);
              }}
              onExportConversation={async (id) => {
                const md = await exportConversation(id, "markdown");
                const blob = new Blob([md], { type: "text/markdown" });
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = `conversation-${id.slice(0, 8)}.md`;
                a.click();
                URL.revokeObjectURL(url);
              }}
              documents={documents}
              onPreviewDocument={setPreviewDoc}
              onDeleteDocument={async (id) => {
                await deleteDocument(id);
                loadWorkspace(searchQuery);
              }}
              user={user}
              onOpenSettings={() => setSettingsOpen(true)}
              onOpenHelp={() => setHelpOpen(true)}
              onLogout={handleLogout}
            />
          </div>
          <div
            className="flex-1 bg-black/50"
            onClick={() => setMobileSidebarOpen(false)}
          />
        </div>
      )}

      {/* Main chat area */}
      <main className="relative flex flex-1 flex-col overflow-hidden">
        <header className="flex items-center justify-between border-b border-slate-200 px-4 py-2 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <button
              onClick={() => setMobileSidebarOpen(true)}
              className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 md:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-sm font-semibold md:hidden">Atlas AI</span>
          </div>
          <LiveClock />
        </header>

        {voiceMode && (
          <div className="flex items-center justify-between border-b border-emerald-500/20 bg-emerald-500/10 px-4 py-1.5 text-xs text-emerald-700 dark:text-emerald-300">
            <div className="flex items-center gap-2">
              <AudioLines className="h-4 w-4" />
              <span>Voice Conversation Mode active — AI replies will be spoken aloud.</span>
            </div>
            <button
              onClick={() => setVoiceMode(false)}
              className="rounded px-2 py-0.5 hover:bg-emerald-500/20"
            >
              Turn off
            </button>
          </div>
        )}

        {errorBanner && (
          <div className="flex items-center justify-between border-b border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-600 dark:text-rose-300">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{errorBanner}</span>
            </div>
            <button onClick={() => setErrorBanner("")}>
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        <ChatWindow
          user={user}
          messages={messages}
          streamingText={streamingText}
          isStreaming={isStreaming}
          voiceSettings={settings}
          onStopStreaming={handleStopStreaming}
          onPromptSelect={(prompt) => handleSend(prompt)}
          onCopy={(text) => navigator.clipboard.writeText(text)}
          onRegenerate={async (msgId) => {
            try {
              const data = await regenerateMessage(activeId, msgId);
              setMessages((prev) =>
                prev.map((m) => (m.id === msgId ? data.assistant_message : m))
              );
            } catch (err) {
              setErrorBanner(err.message);
            }
          }}
          onEdit={async (msgId, content) => {
            try {
              const updated = await editMessage(activeId, msgId, content);
              setMessages((prev) =>
                prev.map((m) => (m.id === msgId ? updated : m))
              );
            } catch (err) {
              setErrorBanner(err.message);
            }
          }}
          onDelete={async (msgId) => {
            try {
              await deleteMessage(activeId, msgId);
              setMessages((prev) => prev.filter((m) => m.id !== msgId));
            } catch (err) {
              setErrorBanner(err.message);
            }
          }}
          onFeedback={async (msgId, feedback) => {
            try {
              const updated = await sendFeedback(activeId, msgId, feedback);
              setMessages((prev) =>
                prev.map((m) => (m.id === msgId ? updated : m))
              );
            } catch (err) {
              setErrorBanner(err.message);
            }
          }}
        />

        <ChatInput
          input={input}
          onInputChange={setInput}
          onSend={() => handleSend()}
          isStreaming={isStreaming}
          onStopStreaming={handleStopStreaming}
          language={language}
          onLanguageChange={setLanguage}
          voiceConversationMode={voiceMode}
          onToggleVoiceMode={() => setVoiceMode((v) => !v)}
          onClearConversation={async () => {
            if (!activeId) return;
            await clearConversation(activeId);
            setMessages([]);
          }}
          onTranslateInput={async () => {
            try {
              const res = await translateText(input, language);
              setInput(res.translated_text);
            } catch (err) {
              setErrorBanner(err.message);
            }
          }}
          queuedFiles={queuedFiles}
          uploadingMap={uploadingMap}
          onFilesSelected={handleFilesSelected}
          onRemoveQueued={(id) =>
            setQueuedFiles((prev) => prev.filter((item) => item.id !== id))
          }
          onCancelUpload={(id) => uploadControllersRef.current[id]?.abort()}
          onUploadAll={handleUploadAll}
          isUploading={isUploading}
          attachedDocIds={attachedDocIds}
          conversationDocuments={conversationDocs}
          onToggleAttachDoc={(id) =>
            setAttachedDocIds((prev) =>
              prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
            )
          }
          onVoiceError={setErrorBanner}
        />

        {isDragging && (
          <div className="pointer-events-none absolute inset-0 z-30 flex items-center justify-center bg-emerald-600/15 backdrop-blur-xs">
            <div className="rounded-2xl border-2 border-dashed border-emerald-500 bg-white px-8 py-6 text-sm font-medium text-emerald-700 shadow-xl dark:bg-slate-900 dark:text-emerald-300">
              Drop files, images, or videos to upload
            </div>
          </div>
        )}
      </main>

      <MediaPreview document={previewDoc} onClose={() => setPreviewDoc(null)} />
      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        settings={settings}
        onSave={handleSaveSettings}
        isGuest={user?.is_guest}
      />
      <HelpModal open={helpOpen} onClose={() => setHelpOpen(false)} />
    </div>
  );
}
