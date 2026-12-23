import type { TokenPair, User } from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

const ACCESS = "gn_access";
const REFRESH = "gn_refresh";

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

// Phase 1 keeps tokens in localStorage for simplicity; moving to httpOnly cookies via a
// Next.js route handler is tracked in docs/SYSTEM_ARCHITECTURE.md (security roadmap).
export const tokens = {
  get access() {
    return typeof window === "undefined" ? null : localStorage.getItem(ACCESS);
  },
  get refresh() {
    return typeof window === "undefined" ? null : localStorage.getItem(REFRESH);
  },
  set(pair: TokenPair) {
    localStorage.setItem(ACCESS, pair.access_token);
    localStorage.setItem(REFRESH, pair.refresh_token);
  },
  clear() {
    localStorage.removeItem(ACCESS);
    localStorage.removeItem(REFRESH);
  },
};

function describe(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // The API writes each validation message as a full sentence that names its field.
    return [...new Set(detail.map((d) => String(d.msg)))].join(" ");
  }
  return "Request failed";
}

/**
 * The request never got an answer: the device is offline, the server is unreachable, or it took too long.
 * Deliberately not an ApiError, so callers that only surface ApiError messages keep their own fallback text.
 */
export class NetworkError extends Error {
  constructor(public kind: "offline" | "timeout", options?: { cause?: unknown }) {
    super(kind === "timeout" ? "Request timed out" : "Network unavailable");
    if (options) this.cause = options.cause;
  }
}

/** Words for a person, for any error a request can throw. `fallback` covers unexpected failures. */
export function problemMessage(err: unknown, fallback = "Something went wrong on our side. Please try again in a moment."): string {
  if (err instanceof NetworkError) {
    return err.kind === "timeout"
      ? "This is taking longer than it should. Please try again."
      : "We're having trouble connecting. Check your internet connection and try again.";
  }
  if (err instanceof ApiError && err.status === 429) return "That's a lot of tries in a short time. Please wait a while and try again.";
  if (err instanceof ApiError && err.status < 500) return err.message;
  return fallback;
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  form?: FormData;
  auth?: boolean;
  /** Abort and throw NetworkError("timeout") after this long. Off unless set (some staff actions run long). */
  timeoutMs?: number;
}

async function refreshTokens(): Promise<boolean> {
  const refresh = tokens.refresh;
  if (!refresh) return false;
  const res = await fetch(`${API_URL}/api/v1/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refresh }),
  });
  if (!res.ok) return false;
  tokens.set(await res.json());
  return true;
}

export async function api<T>(path: string, opts: RequestOptions = {}, retried = false): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (opts.auth !== false && tokens.access) headers.Authorization = `Bearer ${tokens.access}`;

  const controller = opts.timeoutMs ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), opts.timeoutMs) : null;
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/v1${path}`, {
      method: opts.method ?? (opts.body !== undefined || opts.form ? "POST" : "GET"),
      headers,
      body: opts.form ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined),
      signal: controller?.signal,
    });
  } catch (err) {
    throw new NetworkError(controller?.signal.aborted ? "timeout" : "offline", { cause: err });
  } finally {
    if (timer) clearTimeout(timer);
  }

  if (res.status === 401 && opts.auth !== false && !retried && (await refreshTokens())) {
    return api<T>(path, opts, true);
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new ApiError(res.status, data.error ?? "error", describe(data.detail));
  }
  return data as T;
}

/** Authenticated binary fetch → object URL (for previews of private uploads). Caller revokes it. */
export async function apiBlobUrl(path: string): Promise<string> {
  const res = await fetch(`${API_URL}/api/v1${path}`, {
    headers: tokens.access ? { Authorization: `Bearer ${tokens.access}` } : {},
  });
  if (!res.ok) throw new ApiError(res.status, "error", "Image unavailable");
  return URL.createObjectURL(await res.blob());
}

export async function login(email: string, password: string): Promise<User> {
  tokens.set(await api<TokenPair>("/auth/login", { body: { email, password }, auth: false }));
  return api<User>("/auth/me");
}

/** Sign out and go to `to`: staff go back to the staff sign-in, owners to theirs. */
export function logout(to: "/login" | "/admin/login" = "/login") {
  tokens.clear();
  window.location.href = to;
}

/** "₱499", "$7.50": cents only when there are some, so a price is never rounded on screen. */
export function money(cents: number, currency = "PHP"): string {
  const digits = cents % 100 ? 2 : 0;
  return new Intl.NumberFormat("en-PH", {
    style: "currency", currency, currencyDisplay: "narrowSymbol", minimumFractionDigits: digits, maximumFractionDigits: digits,
  }).format(cents / 100);
}
