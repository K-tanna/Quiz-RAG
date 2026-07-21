const BASE = import.meta.env.VITE_API_URL || "/api/v1";

async function request(path, options = {}) {
  const url = `${BASE}${path}`;
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...options.headers },
    ...options,
  });

  const data = await res.json().catch(() => ({ error: "Invalid server response" }));

  if (!res.ok) {
    const err = new Error(data.error || `HTTP ${res.status}`);
    err.errorCode = data.errorCode || "HTTP_ERROR";
    err.detail = data.detail || null;
    err.status = res.status;
    throw err;
  }

  return data;
}

export const api = {
  health: () => request("/health"),

  ingest: (lessonId, content) =>
    request("/ingest", {
      method: "POST",
      body: JSON.stringify({ lessonId, content }),
    }),

  ingestFile: async (file, lessonId) => {
    const formData = new FormData();
    formData.append("file", file);
    if (lessonId) formData.append("lessonId", lessonId);

    const res = await fetch(`${BASE}/ingest/file`, {
      method: "POST",
      body: formData,
    });
    const data = await res.json().catch(() => ({ error: "Invalid server response" }));
    if (!res.ok) {
      const err = new Error(data.error || `HTTP ${res.status}`);
      err.errorCode = data.errorCode || "HTTP_ERROR";
      err.detail = data.detail || null;
      err.status = res.status;
      throw err;
    }
    return data;
  },

  generateQuiz: (payload) =>
    request("/generate-quiz", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listLessons: () => request("/lessons"),
  getLesson: (id) => request(`/lessons/${id}`),
  deleteLesson: (id) => request(`/lessons/${id}`, { method: "DELETE" }),
};
