const BASE = import.meta.env.VITE_API_BASE || "";

async function post(path, body) {
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(res.status === 429 ? "Too many requests. Please wait a minute." : detail.detail?.[0]?.msg || detail.detail || `Request failed (${res.status})`);
  }
  return res.json();
}

export const recommend = (payload) => post("/api/recommend", payload);
export const health = () => fetch(`${BASE}/api/health`).then((r) => r.json());
