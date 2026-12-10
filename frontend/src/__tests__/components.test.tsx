import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { Login } from "@/pages/Auth";
import { useAuth } from "@/stores/auth";

const wrap = (ui: React.ReactNode, path = "/") => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
  </QueryClientProvider>
);

beforeEach(() => useAuth.getState().clear());
afterEach(() => vi.restoreAllMocks());

describe("ProtectedRoute", () => {
  const routes = (
    <Routes>
      <Route path="/login" element={<p>login page</p>} />
      <Route element={<ProtectedRoute roles={["ADMIN"]} />}><Route path="/admin" element={<p>admin area</p>} /></Route>
      <Route path="/dashboard" element={<p>consumer area</p>} />
    </Routes>
  );
  it("redirects anonymous visitors to login", () => {
    render(wrap(routes, "/admin"));
    expect(screen.getByText("login page")).toBeInTheDocument();
  });
  it("sends a consumer away from admin pages", () => {
    useAuth.getState().setUser({ id: "1", role: "CONSUMER" } as never);
    render(wrap(routes, "/admin"));
    expect(screen.getByText("consumer area")).toBeInTheDocument();
  });
  it("lets an admin in", () => {
    useAuth.getState().setUser({ id: "1", role: "ADMIN" } as never);
    render(wrap(routes, "/admin"));
    expect(screen.getByText("admin area")).toBeInTheDocument();
  });
});

describe("Login form", () => {
  it("validates before submitting", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    render(wrap(<Login />));
    await userEvent.type(screen.getByLabelText("Email"), "not-an-email");
    await userEvent.click(screen.getByRole("button", { name: /^sign in$/i }));
    expect(await screen.findByText(/valid email/i)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("signs in and stores the session", async () => {
    const user = { id: "u1", email: "a@b.co", full_name: "Asha", role: "CONSUMER" };
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify({ access_token: "t", refresh_token: "r", token_type: "bearer", expires_in: 900, user }), { status: 200, headers: { "Content-Type": "application/json" } }))));
    render(wrap(<Routes><Route path="/" element={<Login />} /><Route path="/dashboard" element={<p>welcome</p>} /></Routes>));
    await userEvent.type(screen.getByLabelText("Email"), "a@b.co");
    await userEvent.type(screen.getByLabelText("Password"), "Passw0rd1");
    await userEvent.click(screen.getByRole("button", { name: /^sign in$/i }));
    await waitFor(() => expect(useAuth.getState().accessToken).toBe("t"));
  });

  it("shows server errors", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify({ error: { code: "invalid_credentials", message: "Incorrect email or password" } }), { status: 401, headers: { "Content-Type": "application/json" } }))));
    render(wrap(<Login />));
    await userEvent.type(screen.getByLabelText("Email"), "a@b.co");
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: /^sign in$/i }));
    expect(await screen.findByText(/incorrect email or password/i)).toBeInTheDocument();
  });
});
