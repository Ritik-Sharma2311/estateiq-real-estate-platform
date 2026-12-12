import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { FieldError, Label } from "@/components/ui/label";
import { useDocumentTitle } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { loginSchema, registerSchema, type LoginValues, type RegisterValues } from "@/lib/schemas";
import { useAuth } from "@/stores/auth";
import type { TokenResponse } from "@/types";

function useAfterAuth() {
  const navigate = useNavigate();
  const location = useLocation();
  const setSession = useAuth((s) => s.setSession);
  const qc = useQueryClient();
  return (tokens: TokenResponse) => {
    setSession(tokens);
    qc.clear();
    const from = (location.state as { from?: string } | null)?.from;
    navigate(from ?? (tokens.user.role === "CONSUMER" ? "/dashboard" : "/admin"), { replace: true });
  };
}

const DEMO = [
  ["Consumer", "consumer1@estateiq.demo"],
  ["Agent", "agent1@estateiq.demo"],
  ["Admin", "admin@estateiq.demo"],
];

export function Login() {
  useDocumentTitle("Sign in");
  const afterAuth = useAfterAuth();
  const form = useForm<LoginValues>({ resolver: zodResolver(loginSchema), defaultValues: { email: "", password: "" } });
  const mutation = useMutation({
    mutationFn: (v: LoginValues) => api<TokenResponse>("/api/v1/auth/login", { method: "POST", body: v, auth: false }),
    onSuccess: (t) => { toast.success(`Welcome back, ${t.user.full_name.split(" ")[0]}`); afterAuth(t); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const e = form.formState.errors;
  return (
    <div className="container flex justify-center py-12 md:py-20">
      <Card className="w-full max-w-md">
        <CardHeader><CardTitle className="text-2xl">Sign in</CardTitle><p className="text-sm text-muted-foreground">New here? <Link className="font-medium text-primary underline" to="/register">Create an account</Link></p></CardHeader>
        <CardContent>
          <form onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="space-y-4" noValidate>
            {mutation.isError && <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">{errorMessage(mutation.error)}</p>}
            <div><Label htmlFor="l-email">Email</Label><Input id="l-email" type="email" autoComplete="email" aria-invalid={!!e.email} {...form.register("email")} /><FieldError message={e.email?.message} /></div>
            <div><Label htmlFor="l-pass">Password</Label><Input id="l-pass" type="password" autoComplete="current-password" aria-invalid={!!e.password} {...form.register("password")} /><FieldError message={e.password?.message} /></div>
            <Button type="submit" className="w-full" disabled={mutation.isPending}>{mutation.isPending ? "Signing in…" : "Sign in"}</Button>
          </form>
          <div className="mt-6 rounded-lg bg-secondary p-3 text-xs">
            <p className="mb-2 font-medium">Demo accounts (local only · password <code>Demo@12345</code>)</p>
            <div className="flex flex-wrap gap-2">
              {DEMO.map(([label, email]) => (
                <Button key={label} type="button" size="sm" variant="outline" onClick={() => { form.setValue("email", email); form.setValue("password", "Demo@12345"); }}>{label}</Button>
              ))}
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

export function Register() {
  useDocumentTitle("Create account");
  const afterAuth = useAfterAuth();
  const form = useForm<RegisterValues>({ resolver: zodResolver(registerSchema), defaultValues: { full_name: "", email: "", phone: "", password: "" } });
  const mutation = useMutation({
    mutationFn: (v: RegisterValues) => api<TokenResponse>("/api/v1/auth/register", { method: "POST", body: { ...v, phone: v.phone || null }, auth: false }),
    onSuccess: (t) => { toast.success("Account created. Welcome to EstateIQ!"); afterAuth(t); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const e = form.formState.errors;
  return (
    <div className="container flex justify-center py-12 md:py-20">
      <Card className="w-full max-w-md">
        <CardHeader><CardTitle className="text-2xl">Create your account</CardTitle><p className="text-sm text-muted-foreground">Already registered? <Link className="font-medium text-primary underline" to="/login">Sign in</Link></p></CardHeader>
        <CardContent>
          <form onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="space-y-4" noValidate>
            <div><Label htmlFor="r-name">Full name</Label><Input id="r-name" autoComplete="name" aria-invalid={!!e.full_name} {...form.register("full_name")} /><FieldError message={e.full_name?.message} /></div>
            <div><Label htmlFor="r-email">Email</Label><Input id="r-email" type="email" autoComplete="email" aria-invalid={!!e.email} {...form.register("email")} /><FieldError message={e.email?.message} /></div>
            <div><Label htmlFor="r-phone">Phone (optional)</Label><Input id="r-phone" type="tel" autoComplete="tel" aria-invalid={!!e.phone} {...form.register("phone")} /><FieldError message={e.phone?.message} /></div>
            <div><Label htmlFor="r-pass">Password</Label><Input id="r-pass" type="password" autoComplete="new-password" aria-invalid={!!e.password} {...form.register("password")} /><FieldError message={e.password?.message} /><p className="mt-1 text-xs text-muted-foreground">At least 8 characters with a letter and a number.</p></div>
            <Button type="submit" className="w-full" disabled={mutation.isPending}>{mutation.isPending ? "Creating account…" : "Create account"}</Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
