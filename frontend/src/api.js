const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

/** POST JSON to the backend; throws an Error with a readable message on failure. */
export async function post(path, body) {
  let res;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error(`Can't reach the backend at ${API_URL}. Is it running?`);
  }

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    // FastAPI validation errors are a list of {msg}; our own errors are a string
    const message = Array.isArray(detail) ? detail.map((d) => d.msg).join("; ") : detail;
    throw new Error(message || `Request failed (${res.status}).`);
  }
  return data;
}

export const processVideo = (url) => post("/process", { url });
export const askQuestion = (videoId, question) => post("/chat", { video_id: videoId, question });
export const getNotes = (videoId) => post("/notes", { video_id: videoId });
export const getQuiz = (videoId, numQuestions = 10) =>
  post("/quiz", { video_id: videoId, num_questions: numQuestions });
