import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

const client = axios.create({
  baseURL: API_BASE_URL,
  headers: { "Content-Type": "application/json" },
});

// Turns an axios error into a single user-facing string. Backend error
// shapes vary: domain errors (404/409/410/429/500) send {detail: string},
// but FastAPI's own request validation (422) sends {detail: [{msg, ...}]}.
export function extractErrorMessage(error) {
  if (!error?.response) {
    return "Could not reach the server. Is the backend running?";
  }

  const { status, data, headers } = error.response;

  if (status === 429) {
    const retryAfter = headers?.["retry-after"];
    return retryAfter
      ? `You're doing that too fast. Try again in ${retryAfter}s.`
      : "You're doing that too fast. Please try again shortly.";
  }

  const detail = data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => item.msg).filter(Boolean);
    if (messages.length > 0) return messages.join("; ");
  }

  return "Something went wrong. Please try again.";
}

export async function shortenUrl({ originalUrl, customAlias }) {
  const payload = { original_url: originalUrl };
  if (customAlias) {
    payload.custom_alias = customAlias;
  }
  const { data } = await client.post("/shorten", payload);
  return data;
}

export async function getAnalytics(shortCode, limit = 20) {
  const { data } = await client.get(`/analytics/${encodeURIComponent(shortCode)}`, {
    params: { limit },
  });
  return data;
}
