import { useAuth } from "@/stores/auth";
import { useServerStatus } from "@/stores/server";
import type { TokenResponse } from "@/types";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: unknown,
    public correlationId?: string,
  ) {
    super(message);
  }
}

type Params = Record<string, string | number | boolean | null | undefined | (string | number)[]>;

export function buildQuery(params?: Params): string {
  if (!params) return "";
  const q = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) value.forEach((v) => q.append(key, String(v)));
    else q.append(key, String(value));
  }
  const s = q.toString();
  return s ? `?${s}` : "";
}

let refreshing: Promise<boolean> | null = null;

/** Single-flight refresh: concurrent 401s share one refresh request (the server rotates tokens on every use). */
export function refreshSession(): Promise<boolean> {
  if (refreshing) return refreshing;
  const { refreshToken, setSession, clear } = useAuth.getState();
  if (!refreshToken) return Promise.resolve(false);
  refreshing = fetch("/api/v1/auth/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  })
    .then(async (res) => {
      if (!res.ok) {
        clear();
        return false;
      }
      setSession((await res.json()) as TokenResponse);
      return true;
    })
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

interface Options {
  method?: string;
  params?: Params;
  body?: unknown;
  form?: FormData;
  raw?: Blob; // sent as is (e.g. a recorded utterance)
  auth?: boolean;
  signal?: AbortSignal;
}

export async function api<T>(path: string, opts: Options = {}, retried = false): Promise<T> {
  const { method = "GET", params, body, form, raw, auth = true, signal } = opts;
  const headers: Record<string, string> = {};
  const token = useAuth.getState().accessToken;
  if (auth && token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (raw) headers["Content-Type"] = raw.type || "application/octet-stream";

  let res: Response;
  try {
    res = await fetch(`${path}${buildQuery(params)}`, {
      method,
      headers,
      body: raw ?? form ?? (body !== undefined ? JSON.stringify(body) : undefined),
      signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    useServerStatus.getState().set(true);
    throw new ApiError(0, "network_error", "Unable to reach the server. Check your connection and try again.");
  }
  useServerStatus.getState().set([502, 503, 504].includes(res.status));

  if (res.status === 401 && auth && !retried && useAuth.getState().refreshToken) {
    if (await refreshSession()) return api<T>(path, opts, true);
  }
  if (res.status === 204) return undefined as T;

  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const err = data?.error;
    if (res.status === 401 && auth && token) useAuth.getState().clear();
    throw new ApiError(res.status, err?.code ?? "error", err?.message ?? "Something went wrong", err?.details, err?.correlation_id);
  }
  return data as T;
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "validation_error" && Array.isArray(error.details)) {
      const first = error.details[0] as { loc?: string[]; msg?: string } | undefined;
      if (first?.msg) return `${first.loc?.slice(-1)[0] ?? "Input"}: ${first.msg}`;
    }
    return error.message;
  }
  return error instanceof Error ? error.message : "Something went wrong";
}
