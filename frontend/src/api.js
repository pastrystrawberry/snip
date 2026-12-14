const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";
const ACCESS_TOKEN_KEY = "snip.accessToken";
const REFRESH_TOKEN_KEY = "snip.refreshToken";
let refreshPromise;

export const authTokens = {
  get access() {
    return localStorage.getItem(ACCESS_TOKEN_KEY);
  },
  get refresh() {
    return localStorage.getItem(REFRESH_TOKEN_KEY);
  },
  save(tokens) {
    localStorage.setItem(ACCESS_TOKEN_KEY, tokens.access_token);
    localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
  },
  clear() {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
  },
};

export function startGoogleLogin() {
  window.location.assign(`${API_BASE}/auth/google/login`);
}

async function refreshAccessToken() {
  if (refreshPromise) return refreshPromise;
  if (!authTokens.refresh) return false;

  refreshPromise = (async () => {
    const response = await fetch(`${API_BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: authTokens.refresh }),
    });

    if (!response.ok) {
      authTokens.clear();
      return false;
    }

    authTokens.save(await response.json());
    return true;
  })();

  try {
    return await refreshPromise;
  } finally {
    refreshPromise = undefined;
  }
}

export async function api(path, options = {}, canRefresh = true) {
  const headers = new Headers(options.headers || {});
  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (authTokens.access) {
    headers.set("Authorization", `Bearer ${authTokens.access}`);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  const isAuthBootstrapRequest =
    path === "/auth/login" ||
    path === "/auth/register" ||
    path === "/auth/refresh" ||
    path === "/auth/forgot-password" ||
    path === "/auth/reset-password";
  if (response.status === 401 && canRefresh && !isAuthBootstrapRequest) {
    const refreshed = await refreshAccessToken();
    if (refreshed) return api(path, options, false);
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const payload = await response.json();
      message = payload.detail || payload.message || message;
    } catch {
      // Keep the HTTP status message when the server response is not JSON.
    }
    throw new Error(typeof message === "string" ? message : JSON.stringify(message));
  }

  if (response.status === 204) return null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) return response.json();
  return response.blob();
}

export function jsonBody(value) {
  return JSON.stringify(value);
}

export function shortLink(uid) {
  const origin =
    import.meta.env.VITE_SHORT_LINK_ORIGIN || "http://127.0.0.1:8000";
  return `${origin.replace(/\/$/, "")}/${uid}`;
}

export function exportCsv(rows, filename) {
  const headers = ["Short link", "Destination", "Clicks", "Status", "Created"];
  const values = rows.map((row) => [
    shortLink(row.uid),
    row.original_url,
    row.clicks_count,
    row.is_active ? "Active" : "Inactive",
    row.created_at,
  ]);
  const escapeCell = (value) => `"${String(value ?? "").replaceAll('"', '""')}"`;
  const content = [headers, ...values]
    .map((row) => row.map(escapeCell).join(","))
    .join("\r\n");
  const href = URL.createObjectURL(
    new Blob([content], { type: "text/csv;charset=utf-8" }),
  );
  const link = document.createElement("a");
  link.href = href;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(href);
}
