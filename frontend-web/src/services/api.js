const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

let authToken = localStorage.getItem("atlas_token") || "";

export function setAuthToken(token) {
  authToken = token || "";
  if (authToken) {
    localStorage.setItem("atlas_token", authToken);
  } else {
    localStorage.removeItem("atlas_token");
  }
}

export function getAuthToken() {
  return authToken;
}

function authHeaders(extra = {}) {
  const headers = { ...extra };
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }
  return headers;
}

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: authHeaders(options.headers || {}),
  });
  if (response.status === 204) {
    return null;
  }
  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await response.json().catch(() => ({}))
    : await response.text();
  if (!response.ok) {
    const isHtml =
      typeof data === "string" && data.trim().toLowerCase().startsWith("<!doctype");
    const detail =
      (typeof data === "object" && data?.detail) ||
      (typeof data === "string" && !isHtml && data) ||
      `Request failed (${response.status})`;
    const err = new Error(detail);
    err.status = response.status;
    throw err;
  }
  return data;
}

// Auth, Own API Keys & Profile
export const generateApiKey = (name = "Workspace API Key") =>
  request("/api/v2/auth/keys/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
export const listApiKeys = () => request("/api/v2/auth/keys/");
export const revokeApiKey = (id) =>
  request(`/api/v2/auth/keys/${id}/`, { method: "DELETE" });
export const loginWithApiKey = (apiKey) =>
  request("/api/v2/auth/login/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ api_key: apiKey }),
  });
export const createGuestSession = () =>
  request("/api/v2/auth/guest/", { method: "POST" });
export const getProfile = () => request("/api/v2/auth/profile/");
export const updateProfile = (payload) =>
  request("/api/v2/auth/profile/", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
export const logout = () => request("/api/v2/auth/logout/", { method: "POST" });

// Conversations
export const listConversations = (search = "") => {
  const query = search.trim()
    ? `?search=${encodeURIComponent(search.trim())}&page_size=100`
    : "?page_size=100";
  return request(`/api/v2/conversations/${query}`);
};
export const createConversation = (title = "New conversation") =>
  request("/api/v2/conversations/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
export const renameConversation = (id, title) =>
  request(`/api/v2/conversations/${id}/`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
export const deleteConversation = (id) =>
  request(`/api/v2/conversations/${id}/`, { method: "DELETE" });
export const clearConversation = (id) =>
  request(`/api/v2/conversations/${id}/clear/`, { method: "POST" });
export const exportConversation = async (id, format = "markdown") => {
  const res = await fetch(
    `${API_BASE}/api/v2/conversations/${id}/export/?export_format=${format}`,
    { headers: authHeaders() }
  );
  if (!res.ok) throw new Error("Failed to export conversation.");
  return res.text();
};

// Messages
export const listMessages = (conversationId) =>
  request(`/api/v2/conversations/${conversationId}/messages/?page_size=100`);

export async function streamMessage(
  conversationId,
  payload,
  { onChunk, onDone, onError, signal }
) {
  const response = await fetch(
    `${API_BASE}/api/v2/conversations/${conversationId}/messages/stream/`,
    {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(payload),
      signal,
    }
  );
  if (!response.ok) {
    const errData = await response.json().catch(() => ({}));
    throw new Error(errData.detail || `Streaming failed (${response.status})`);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n\n");
    buffer = lines.pop() || "";
    for (const block of lines) {
      const dataLine = block
        .split("\n")
        .find((line) => line.startsWith("data:"));
      if (!dataLine) continue;
      const event = JSON.parse(dataLine.slice(5).trim());
      if (event.type === "chunk" && onChunk) onChunk(event.content);
      if (event.type === "done" && onDone) onDone(event);
      if (event.type === "error") {
        if (onError) onError(new Error(event.detail));
        else throw new Error(event.detail);
      }
    }
  }
}

export const editMessage = (conversationId, messageId, content) =>
  request(`/api/v2/conversations/${conversationId}/messages/${messageId}/`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content }),
  });

export const deleteMessage = (conversationId, messageId) =>
  request(`/api/v2/conversations/${conversationId}/messages/${messageId}/`, {
    method: "DELETE",
  });

export const regenerateMessage = (conversationId, messageId) =>
  request(
    `/api/v2/conversations/${conversationId}/messages/${messageId}/regenerate/`,
    { method: "POST" }
  );

export const sendFeedback = (conversationId, messageId, feedback) =>
  request(
    `/api/v2/conversations/${conversationId}/messages/${messageId}/feedback/`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ feedback }),
    }
  );

// Documents, Vision & Video
export const listDocuments = () => request("/api/v2/documents/");

export function uploadDocument(file, conversationId, { onProgress, signal } = {}) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/api/v2/documents/`);
    if (authToken) {
      xhr.setRequestHeader("Authorization", `Bearer ${authToken}`);
    }
    if (signal) {
      signal.addEventListener("abort", () => xhr.abort(), { once: true });
    }
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };
    xhr.onload = () => {
      let data = {};
      try {
        data = JSON.parse(xhr.responseText || "{}");
      } catch {
        // ignore parse error
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(data);
      } else {
        reject(new Error(data.detail || `Upload failed (${xhr.status})`));
      }
    };
    xhr.onerror = () => reject(new Error("Network error while uploading file."));
    xhr.onabort = () => reject(new Error("Upload cancelled."));

    const form = new FormData();
    form.append("file", file);
    if (conversationId) {
      form.append("conversation_id", conversationId);
    }
    xhr.send(form);
  });
}

export const deleteDocument = (id) =>
  request(`/api/v2/documents/${id}/`, { method: "DELETE" });
export const previewDocument = (id) => request(`/api/v2/documents/${id}/preview/`);
export const summarizeDocument = (id) =>
  request(`/api/v2/documents/${id}/summarize/`, { method: "POST" });
export const analyzeDataset = (id) => request(`/api/v2/documents/${id}/analysis/`);
export const understandImage = (id, task = "describe") =>
  request(`/api/v2/documents/${id}/understand/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ task }),
  });
export const analyzeVideo = (id, question = "") =>
  request(`/api/v2/documents/${id}/analyze-video/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });

export async function fetchProtectedMediaBlobUrl(documentId) {
  const res = await fetch(`${API_BASE}/api/v2/documents/${documentId}/content/`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Unable to load media preview.");
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

// Voice, NLP & Translation
export const transcribeAudio = async (audioBlob, filename = "recording.webm") => {
  const form = new FormData();
  form.append("audio", audioBlob, filename);
  return request("/api/v2/voice/transcribe/", { method: "POST", body: form });
};

export const textToSpeech = async (text, voice = "Kore") => {
  const res = await fetch(`${API_BASE}/api/v2/voice/speech/`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ text, voice }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "TTS unavailable.");
  }
  return res.blob();
};

export const translateText = (text, targetLanguage, sourceLanguage = "auto") =>
  request("/api/v2/languages/translate/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      text,
      target_language: targetLanguage,
      source_language: sourceLanguage,
    }),
  });

export const analyzeNlp = (text) =>
  request("/api/v2/nlp/analyze/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
