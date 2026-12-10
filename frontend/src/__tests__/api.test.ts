import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/stores/auth";

const user = { id: "u1", email: "a@b.co", full_name: "A", role: "CONSUMER" } as never;
const json = (status: number, body: unknown) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

beforeEach(() => useAuth.getState().setSession({ access_token: "old", refresh_token: "r1", token_type: "bearer", expires_in: 900, user } as never));
afterEach(() => vi.restoreAllMocks());

describe("api client", () => {
  it("shares one refresh between concurrent 401s and retries with the new token", async () => {
    let refreshCalls = 0;
    const seen: string[] = [];
    vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
      if (url === "/api/v1/auth/refresh") {
        refreshCalls++;
        return json(200, { access_token: "new", refresh_token: "r2", token_type: "bearer", expires_in: 900, user });
      }
      const auth = (init?.headers as Record<string, string>).Authorization;
      seen.push(auth);
      return auth === "Bearer new" ? json(200, { ok: true }) : json(401, { error: { code: "unauthorized", message: "expired" } });
    }));
    const results = await Promise.all([api("/api/v1/a"), api("/api/v1/b"), api("/api/v1/c")]);
    expect(results).toEqual([{ ok: true }, { ok: true }, { ok: true }]);
    expect(refreshCalls).toBe(1);
    expect(useAuth.getState().refreshToken).toBe("r2");
  });

  it("surfaces structured API errors", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json(409, { error: { code: "conflict", message: "Already exists", correlation_id: "abc" } })));
    await expect(api("/api/v1/x", { method: "POST", body: {} })).rejects.toMatchObject({ status: 409, code: "conflict", message: "Already exists" });
  });

  it("clears the session when refresh fails", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => (url.includes("refresh") ? json(401, {}) : json(401, { error: { code: "unauthorized", message: "no" } }))));
    await expect(api("/api/v1/x")).rejects.toBeInstanceOf(ApiError);
    expect(useAuth.getState().user).toBeNull();
  });

  it("maps network failures to a friendly error", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("fail"))));
    await expect(api("/api/v1/x", { auth: false })).rejects.toMatchObject({ code: "network_error" });
  });
});
