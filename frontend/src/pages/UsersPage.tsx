import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";

interface UsersPayload {
  users: Array<{ id: string; email: string; full_name: string; is_active: boolean; roles: string[] }>;
  available_roles: Array<{ id: string; name: string; description: string }>;
}

export function UsersPage({ mode }: { mode: "users" | "notifications" | "settings" }) {
  const { accessToken, user: currentUser } = useAuth();
  const qc = useQueryClient();
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [roleName, setRoleName] = useState("developer");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const usersQ = useQuery({
    queryKey: ["users-list"],
    queryFn: () => apiRequest<UsersPayload>("/users", {}, accessToken),
    enabled: Boolean(accessToken) && mode === "users"
  });

  const notifQ = useQuery({
    queryKey: ["notifications-list"],
    queryFn: () =>
      apiRequest<Array<{ id: string; title: string; message: string; category: string; is_read: boolean }>>(
        "/notifications",
        {},
        accessToken
      ),
    enabled: Boolean(accessToken) && mode === "notifications"
  });

  const createUser = useMutation({
    mutationFn: () =>
      apiRequest(
        "/users",
        { method: "POST", body: JSON.stringify({ email, full_name: fullName, password, role_name: roleName }) },
        accessToken
      ),
    onSuccess: () => {
      setEmail("");
      setFullName("");
      setPassword("");
      setErrorMsg(null);
      qc.invalidateQueries({ queryKey: ["users-list"] });
    },
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Erro ao criar usuário")
  });

  const toggleStatus = useMutation({
    mutationFn: ({ id, isActive }: { id: string; isActive: boolean }) =>
      apiRequest(`/users/${id}/status`, { method: "PATCH", body: JSON.stringify({ is_active: isActive }) }, accessToken),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users-list"] }),
    onError: (e) => setErrorMsg(e instanceof Error ? e.message : "Erro ao atualizar status")
  });

  const markRead = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/notifications/${id}/read`, { method: "POST" }, accessToken),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications-list"] })
  });

  if (mode === "notifications") {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-white">Notifications</h1>
        {(notifQ.data || []).map((n) => (
          <div key={n.id} className="flex items-center justify-between rounded-xl border border-forge-border bg-forge-card p-4">
            <div>
              <div className="font-semibold text-white">{n.title}</div>
              <div className="text-sm text-slate-400">{n.message}</div>
            </div>
            {!n.is_read ? (
              <button
                type="button"
                onClick={() => markRead.mutate(n.id)}
                className="rounded-lg border border-forge-border px-3 py-1 text-xs text-blue-300"
              >
                Marcar como lida
              </button>
            ) : (
              <span className="text-xs text-slate-500">Lida</span>
            )}
          </div>
        ))}
      </div>
    );
  }

  if (mode === "settings") {
    return (
      <div className="rounded-xl border border-forge-border bg-forge-card p-6">
        <h1 className="text-2xl font-bold text-white">Settings</h1>
        <p className="mt-2 text-sm text-slate-400">
          Credenciais externas (Vault, SMTP, GitHub Webhook, Kubeconfig) são gerenciadas exclusivamente por variáveis de ambiente no servidor e referências seguras, nunca enviadas ao frontend.
        </p>
      </div>
    );
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    createUser.mutate();
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-white">Users &amp; RBAC</h1>
      <form onSubmit={onSubmit} className="grid gap-3 rounded-xl border border-forge-border bg-forge-card p-5 md:grid-cols-5">
        <input required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Nome" className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white" />
        <input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="E-mail" className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white" />
        <input required type="password" minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Senha (10+)" className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white" />
        <select value={roleName} onChange={(e) => setRoleName(e.target.value)} className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white">
          {(usersQ.data?.available_roles || []).map((r) => (
            <option key={r.id} value={r.name}>{r.name}</option>
          ))}
        </select>
        <button type="submit" className="rounded-lg bg-forge-electric px-4 py-2 text-sm font-semibold text-white">
          Criar Usuário
        </button>
        {errorMsg && <p className="text-sm text-rose-400 md:col-span-5">{errorMsg}</p>}
      </form>

      <div className="space-y-2">
        {(usersQ.data?.users || []).map((u) => (
          <div key={u.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-forge-border bg-forge-card px-4 py-3 text-sm">
            <div>
              <div className="font-semibold text-white">
                {u.full_name} {!u.is_active && <span className="ml-2 text-xs text-rose-400">(inativo)</span>}
              </div>
              <div className="text-xs text-slate-400">{u.email}</div>
            </div>
            <div className="flex items-center gap-3">
              <span className="rounded-full bg-blue-500/15 px-3 py-0.5 text-xs text-blue-300">
                {u.roles.join(", ")}
              </span>
              {u.id !== currentUser?.id && (
                <button
                  type="button"
                  onClick={() => toggleStatus.mutate({ id: u.id, isActive: !u.is_active })}
                  className="rounded-lg border border-forge-border px-2.5 py-1 text-xs text-slate-200 hover:border-blue-400"
                >
                  {u.is_active ? "Desativar" : "Ativar"}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
