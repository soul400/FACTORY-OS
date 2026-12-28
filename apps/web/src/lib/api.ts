export const API_URL = "";

export async function apiFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const response = await fetch(input, { ...init, credentials: "include" });
  if (response.status === 401 && typeof window !== "undefined") {
    window.dispatchEvent(new Event("factory-session-expired"));
  }
  return response;
}

export async function dashboardGet<T>(path: string): Promise<T> {
  const response = await apiFetch(API_URL + path, { cache: "no-store" });
  // FastAPI returns component details even when readiness is degraded.
  if (!response.ok && !(path === "/health" && response.status === 503)) {
    throw new Error(`${path} (HTTP ${response.status})`);
  }
  return response.json();
}
