// Thin client for the single-origin Twiggy Genie API.

async function request(path, options = {}) {
  const res = await fetch(path, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.message || data.detail || `Request failed (${res.status})`);
    err.status = res.status;
    err.code = data.code;
    throw err;
  }
  return data;
}

export const api = {
  me: () => request("/api/me"),
  updateMe: (profile) =>
    request("/api/me", { method: "PUT", body: JSON.stringify(profile) }),
  signup: (payload) =>
    request("/api/auth/signup", { method: "POST", body: JSON.stringify(payload) }),
  login: (payload) =>
    request("/api/auth/login", { method: "POST", body: JSON.stringify(payload) }),
  logout: () => request("/api/auth/logout", { method: "POST" }),

  listSessions: () => request("/api/chat/sessions"),
  createSession: () => request("/api/chat/sessions", { method: "POST" }),
  listMessages: (sessionId) => request(`/api/chat/sessions/${sessionId}/messages`),

  getCart: () => request("/api/cart"),
  clearCart: () => request("/api/cart", { method: "DELETE" }),
  latestOrder: () => request("/api/orders/latest"),
  usualOrders: () => request("/api/orders/usuals"),
  cancelOrder: (orderId) =>
    request(`/api/orders/${orderId}/cancel`, { method: "POST" }),
};

/**
 * Subscribe to live deterministic status transitions for an order (one DB read).
 */
export function streamOrderTracking(orderId, onStatus) {
  const source = new EventSource(`/api/orders/${orderId}/events`, {
    withCredentials: true,
  });
  source.addEventListener("status", (event) => {
    try {
      const parsed = JSON.parse(event.data);
      onStatus(parsed);
      if (parsed.status === "DELIVERED" || parsed.status === "CANCELLED") {
        source.close();
      }
    } catch {
      // Ignore malformed SSE event.
    }
  });
  source.onerror = () => source.close();
  return () => source.close();
}

/**
 * Transcribe a recorded audio blob in any language via /api/chat/transcribe.
 */
export async function transcribeAudio(blob, language = "auto") {
  const form = new FormData();
  const ext = (blob.type || "audio/webm").includes("mp4")
    ? "m4a"
    : (blob.type || "").includes("ogg")
      ? "ogg"
      : "webm";
  form.append("audio", blob, `voice.${ext}`);
  if (language && language !== "auto") {
    form.append("language", language);
  }
  const res = await fetch("/api/chat/transcribe", {
    method: "POST",
    credentials: "same-origin",
    body: form,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || data.message || `Transcription failed (${res.status})`);
  }
  return data.text || "";
}

/**
 * Send a chat message and invoke onEvent({ type, ... }) for each SSE event.
 */
export async function streamChatMessage(sessionId, message, onEvent, language = "auto") {
  const body = { message };
  if (language && language !== "auto") {
    body.language = language;
  }
  const res = await fetch(`/api/chat/sessions/${sessionId}/messages`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || data.message || `Chat failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() || "";

    for (const chunk of chunks) {
      const dataLine = chunk
        .split("\n")
        .find((line) => line.startsWith("data: "));
      if (!dataLine) continue;
      try {
        const parsed = JSON.parse(dataLine.slice(6));
        onEvent(parsed);
      } catch {
        // Ignore malformed frame fragments.
      }
    }
  }
}
