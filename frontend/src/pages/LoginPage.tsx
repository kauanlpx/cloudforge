import { FormEvent, useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { apiRequest } from "../lib/api";
import { useAuth } from "../context/AuthContext";

type AuthMode = "login" | "bootstrap" | "forgot" | "reset";

export function LoginPage() {
  const { login, bootstrapAdmin } = useAuth();
  const [mode, setMode] = useState<AuthMode>("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    apiRequest<{ needs_bootstrap: boolean }>("/auth/bootstrap-status")
      .then((res) => {
        if (res.needs_bootstrap) setMode("bootstrap");
      })
      .catch(() => undefined);
  }, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setSubmitting(true);
    try {
      if (mode === "bootstrap") {
        await bootstrapAdmin(email, fullName, password);
      } else if (mode === "login") {
        await login(email, password);
      } else if (mode === "forgot") {
        const res = await apiRequest<{ smtp_configured: boolean; message: string }>(
          "/auth/forgot-password",
          { method: "POST", body: JSON.stringify({ email }) }
        );
        setInfo(res.message);
      } else if (mode === "reset") {
        await apiRequest("/auth/reset-password", {
          method: "POST",
          body: JSON.stringify({ token: resetToken, new_password: password })
        });
        setInfo("Senha redefinida com sucesso. Faça login com a nova senha.");
        setPassword("");
        setResetToken("");
        setMode("login");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Falha na autenticação");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-forge-bg px-4">
      <div className="w-full max-w-md rounded-2xl border border-forge-border bg-forge-card p-8 shadow-2xl">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-forge-electric text-white">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-white">CloudForge</h1>
            <p className="text-sm text-slate-400">
              {mode === "bootstrap" && "Configuração inicial do Super Admin"}
              {mode === "login" && "Autenticação segura da plataforma"}
              {mode === "forgot" && "Recuperação de senha"}
              {mode === "reset" && "Definir nova senha com token"}
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-sm text-rose-300">
            {error}
          </div>
        )}
        {info && (
          <div className="mb-4 rounded-lg border border-blue-500/40 bg-blue-500/10 px-4 py-2.5 text-sm text-blue-200">
            {info}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "bootstrap" && (
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-300">Nome completo</label>
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full rounded-lg border border-forge-border bg-forge-bg px-3.5 py-2.5 text-sm text-white focus:border-forge-electric focus:outline-none"
                placeholder="Ex.: Kauan Lopes"
              />
            </div>
          )}

          {(mode === "bootstrap" || mode === "login" || mode === "forgot") && (
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-300">E-mail corporativo</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg border border-forge-border bg-forge-bg px-3.5 py-2.5 text-sm text-white focus:border-forge-electric focus:outline-none"
                placeholder="kauanlopes@gmail.com"
              />
            </div>
          )}

          {mode === "reset" && (
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-300">Token de redefinição</label>
              <input
                type="text"
                required
                value={resetToken}
                onChange={(e) => setResetToken(e.target.value)}
                className="w-full rounded-lg border border-forge-border bg-forge-bg px-3.5 py-2.5 font-mono text-sm text-white focus:border-forge-electric focus:outline-none"
                placeholder="Cole o token recebido por e-mail"
              />
            </div>
          )}

          {(mode === "bootstrap" || mode === "login" || mode === "reset") && (
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-300">
                {mode === "reset" ? "Nova senha" : "Senha"}
              </label>
              <input
                type="password"
                required
                minLength={mode === "login" ? 1 : 10}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-forge-border bg-forge-bg px-3.5 py-2.5 text-sm text-white focus:border-forge-electric focus:outline-none"
                placeholder={mode === "login" ? "••••••••••" : "Mínimo 10 caracteres"}
              />
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-forge-electric py-2.5 text-sm font-semibold text-white transition hover:bg-blue-500 disabled:opacity-50"
          >
            {submitting
              ? "Processando..."
              : mode === "bootstrap"
                ? "Criar Super Admin e Entrar"
                : mode === "forgot"
                  ? "Solicitar recuperação"
                  : mode === "reset"
                    ? "Redefinir senha"
                    : "Entrar no CloudForge"}
          </button>
        </form>

        {mode !== "bootstrap" && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
            {mode === "login" ? (
              <button
                type="button"
                onClick={() => {
                  setError(null);
                  setInfo(null);
                  setMode("forgot");
                }}
                className="text-blue-400 hover:underline"
              >
                Esqueci minha senha
              </button>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setError(null);
                  setInfo(null);
                  setMode("login");
                }}
                className="text-blue-400 hover:underline"
              >
                Voltar para login
              </button>
            )}

            {mode === "forgot" && (
              <button
                type="button"
                onClick={() => {
                  setError(null);
                  setInfo(null);
                  setMode("reset");
                }}
                className="text-slate-300 hover:underline"
              >
                Já tenho um token
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
