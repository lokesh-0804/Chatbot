import { useState } from "react";
import {
  Sparkles,
  Plus,
  Search,
  MessageSquare,
  FileText,
  Image as ImageIcon,
  Video,
  Trash2,
  Pencil,
  Settings,
  HelpCircle,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  Download,
} from "lucide-react";

function groupByDate(conversations) {
  const groups = { Today: [], Yesterday: [], "Previous 7 Days": [], Older: [] };
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startOfYesterday = new Date(startOfToday);
  startOfYesterday.setDate(startOfYesterday.getDate() - 1);
  const sevenDaysAgo = new Date(startOfToday);
  sevenDaysAgo.setDate(sevenDaysAgo.getDate() - 7);

  for (const conv of conversations) {
    const dt = new Date(conv.updated_at || conv.created_at);
    if (dt >= startOfToday) groups.Today.push(conv);
    else if (dt >= startOfYesterday) groups.Yesterday.push(conv);
    else if (dt >= sevenDaysAgo) groups["Previous 7 Days"].push(conv);
    else groups.Older.push(conv);
  }
  return groups;
}

export default function Sidebar({
  collapsed,
  onToggleCollapse,
  conversations,
  activeId,
  searchQuery,
  onSearchChange,
  onSelectConversation,
  onNewChat,
  onRenameConversation,
  onDeleteConversation,
  onExportConversation,
  documents,
  onPreviewDocument,
  onDeleteDocument,
  user,
  onOpenSettings,
  onOpenHelp,
  onLogout,
}) {
  const [renamingId, setRenamingId] = useState(null);
  const [renameText, setRenameText] = useState("");
  const grouped = groupByDate(conversations);

  if (collapsed) {
    return (
      <aside className="flex w-14 flex-col items-center justify-between border-r border-slate-200 bg-slate-50 py-3 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-col items-center gap-3">
          <button
            onClick={onToggleCollapse}
            title="Expand sidebar"
            className="rounded-xl p-2 text-slate-500 hover:bg-slate-200 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            <PanelLeftOpen className="h-5 w-5" />
          </button>
          <button
            onClick={onNewChat}
            title="New Chat"
            className="rounded-xl bg-emerald-600 p-2 text-white hover:bg-emerald-500"
          >
            <Plus className="h-5 w-5" />
          </button>
        </div>
        <div className="flex flex-col items-center gap-2">
          <button
            onClick={onOpenSettings}
            title="Settings"
            className="rounded-xl p-2 text-slate-500 hover:bg-slate-200 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            <Settings className="h-5 w-5" />
          </button>
          <button
            onClick={onOpenHelp}
            title="Help & Support"
            className="rounded-xl p-2 text-slate-500 hover:bg-slate-200 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            <HelpCircle className="h-5 w-5" />
          </button>
        </div>
      </aside>
    );
  }

  return (
    <aside className="flex w-72 shrink-0 flex-col border-r border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3 dark:border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-600 text-white">
            <Sparkles className="h-4 w-4" />
          </div>
          <span className="text-sm font-semibold tracking-tight">Atlas AI</span>
        </div>
        <button
          onClick={onToggleCollapse}
          title="Collapse sidebar"
          className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-200 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
        >
          <PanelLeftClose className="h-4 w-4" />
        </button>
      </div>

      <div className="space-y-2 p-3">
        <button
          onClick={onNewChat}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-3 py-2 text-xs font-medium text-white transition hover:bg-emerald-500"
        >
          <Plus className="h-4 w-4" />
          <span>New Chat</span>
        </button>

        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search chat history..."
            className="w-full rounded-xl border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-xs outline-none focus:border-emerald-500 dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto px-3 pb-3">
        {Object.entries(grouped).map(([label, items]) =>
          items.length ? (
            <div key={label}>
              <div className="mb-1 px-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                {label}
              </div>
              <div className="space-y-0.5">
                {items.map((conv) => {
                  const active = conv.id === activeId;
                  return (
                    <div
                      key={conv.id}
                      className={`group flex items-center justify-between rounded-xl px-2.5 py-2 text-xs transition ${
                        active
                          ? "bg-emerald-600/15 font-medium text-emerald-700 dark:text-emerald-300"
                          : "text-slate-700 hover:bg-slate-200/70 dark:text-slate-300 dark:hover:bg-slate-800/70"
                      }`}
                    >
                      {renamingId === conv.id ? (
                        <input
                          autoFocus
                          value={renameText}
                          onChange={(e) => setRenameText(e.target.value)}
                          onBlur={async () => {
                            if (renameText.trim()) {
                              await onRenameConversation(conv.id, renameText.trim());
                            }
                            setRenamingId(null);
                          }}
                          onKeyDown={async (e) => {
                            if (e.key === "Enter" && renameText.trim()) {
                              await onRenameConversation(conv.id, renameText.trim());
                              setRenamingId(null);
                            } else if (e.key === "Escape") {
                              setRenamingId(null);
                            }
                          }}
                          className="w-full rounded bg-white px-1.5 py-0.5 text-xs text-slate-900 outline-none dark:bg-slate-950 dark:text-slate-100"
                        />
                      ) : (
                        <>
                          <button
                            onClick={() => onSelectConversation(conv.id)}
                            className="flex min-w-0 flex-1 items-center gap-2 text-left"
                          >
                            <MessageSquare className="h-3.5 w-3.5 shrink-0 opacity-70" />
                            <span className="truncate">{conv.title}</span>
                          </button>
                          <div className="hidden items-center gap-0.5 group-hover:flex">
                            <button
                              title="Export Markdown"
                              onClick={() => onExportConversation(conv.id)}
                              className="rounded p-1 hover:bg-slate-300/60 dark:hover:bg-slate-700"
                            >
                              <Download className="h-3 w-3" />
                            </button>
                            <button
                              title="Rename"
                              onClick={() => {
                                setRenamingId(conv.id);
                                setRenameText(conv.title);
                              }}
                              className="rounded p-1 hover:bg-slate-300/60 dark:hover:bg-slate-700"
                            >
                              <Pencil className="h-3 w-3" />
                            </button>
                            <button
                              title="Delete"
                              onClick={() => onDeleteConversation(conv.id)}
                              className="rounded p-1 text-rose-500 hover:bg-slate-300/60 dark:hover:bg-slate-700"
                            >
                              <Trash2 className="h-3 w-3" />
                            </button>
                          </div>
                        </>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          ) : null
        )}

        <div>
          <div className="mb-1 px-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Uploaded Files ({documents.length})
          </div>
          <div className="space-y-1">
            {documents.slice(0, 12).map((doc) => {
              const Icon =
                doc.kind === "image"
                  ? ImageIcon
                  : doc.kind === "video"
                  ? Video
                  : FileText;
              return (
                <div
                  key={doc.id}
                  className="group flex items-center justify-between rounded-lg px-2 py-1.5 text-xs text-slate-600 hover:bg-slate-200/70 dark:text-slate-400 dark:hover:bg-slate-800/70"
                >
                  <button
                    onClick={() => onPreviewDocument(doc)}
                    className="flex min-w-0 flex-1 items-center gap-2 text-left"
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0 text-emerald-500" />
                    <span className="truncate">{doc.original_name}</span>
                  </button>
                  <button
                    title="Delete file"
                    onClick={() => onDeleteDocument(doc.id)}
                    className="hidden rounded p-1 text-rose-500 hover:bg-slate-300/60 group-hover:block dark:hover:bg-slate-700"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              );
            })}
            {documents.length === 0 && (
              <p className="px-2 text-[11px] text-slate-400">
                No files uploaded yet.
              </p>
            )}
          </div>
        </div>
      </div>

      <div className="border-t border-slate-200 p-3 dark:border-slate-800">
        <div className="mb-2 flex items-center gap-2.5 rounded-xl bg-white p-2 dark:bg-slate-950">
          {user?.avatar_url ? (
            <img
              src={user.avatar_url}
              alt={user.name}
              className="h-8 w-8 rounded-full object-cover"
            />
          ) : (
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-emerald-600/20 text-xs font-semibold text-emerald-500">
              {(user?.name || "G")[0].toUpperCase()}
            </div>
          )}
          <div className="min-w-0 flex-1">
            <div className="truncate text-xs font-medium">
              {user?.name || "Guest Session"}
            </div>
            <div className="truncate text-[10px] text-slate-500 dark:text-slate-400">
              {user?.email || "Workspace Session"}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-3 gap-1 text-[11px]">
          <button
            onClick={onOpenSettings}
            className="flex items-center justify-center gap-1 rounded-lg py-1.5 text-slate-600 hover:bg-slate-200 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <Settings className="h-3.5 w-3.5" />
            <span>Settings</span>
          </button>
          <button
            onClick={onOpenHelp}
            className="flex items-center justify-center gap-1 rounded-lg py-1.5 text-slate-600 hover:bg-slate-200 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <HelpCircle className="h-3.5 w-3.5" />
            <span>Help</span>
          </button>
          <button
            onClick={onLogout}
            className="flex items-center justify-center gap-1 rounded-lg py-1.5 text-rose-500 hover:bg-rose-500/10"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>Logout</span>
          </button>
        </div>
      </div>
    </aside>
  );
}
