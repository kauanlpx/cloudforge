import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { History, PauseCircle, Rocket, RotateCcw, Trash2 } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { apiRequest, ApplicationItem, EnvironmentItem } from "../lib/api";

interface DeploymentRow {
  id: string;
  version: string;
  previous_version: string;
  status: string;
  is_rollback: boolean;
  notes: string;
  created_at: string;
}

export function ApplicationsPage() {
  const { accessToken } = useAuth();
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [gitRepo, setGitRepo] = useState("");
  const [language, setLanguage] = useState("Python");
  const [envId, setEnvId] = useState("");
  const [historyApp, setHistoryApp] = useState<ApplicationItem | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const envsQuery = useQuery({
    queryKey: ["environments"],
    queryFn: () => apiRequest<EnvironmentItem[]>("/environments", {}, accessToken),
    enabled: Boolean(accessToken)
  });

  const appsQuery = useQuery({
    queryKey: ["applications"],
    queryFn: () => apiRequest<ApplicationItem[]>("/applications", {}, accessToken),
    enabled: Boolean(accessToken)
  });

  const historyQuery = useQuery({
    queryKey: ["app-deployments", historyApp?.id],
    queryFn: () =>
      apiRequest<DeploymentRow[]>(`/applications/${historyApp!.id}/deployments`, {}, accessToken),
    enabled: Boolean(accessToken) && Boolean(historyApp)
  });

  const invalidateAll = () => {
    queryClient.invalidateQueries({ queryKey: ["applications"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] });
    queryClient.invalidateQueries({ queryKey: ["app-deployments"] });
  };

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<ApplicationItem>(
        "/applications",
        {
          method: "POST",
          body: JSON.stringify({
            name,
            git_repo: gitRepo,
            language,
            environment_id: envId || envsQuery.data?.[0]?.id
          })
        },
        accessToken
      ),
    onSuccess: () => {
      setName("");
      setGitRepo("");
      setFeedback("Aplicação cadastrada.");
      invalidateAll();
    },
    onError: (e) => setFeedback(e instanceof Error ? e.message : "Erro ao cadastrar")
  });

  const deployMutation = useMutation({
    mutationFn: (app: ApplicationItem) => {
      const parts = app.current_version.split(".").map((n) => parseInt(n, 10) || 0);
      const nextVersion = `${parts[0]}.${parts[1]}.${(parts[2] || 0) + 1}`;
      return apiRequest(
        `/applications/${app.id}/deploy`,
        {
          method: "POST",
          body: JSON.stringify({ version: nextVersion, notes: "Deploy via Console CloudForge" })
        },
        accessToken
      );
    },
    onSuccess: () => {
      setFeedback("Deploy concluído com sucesso.");
      invalidateAll();
    },
    onError: (e) => setFeedback(e instanceof Error ? e.message : "Erro no deploy")
  });

  const rollbackMutation = useMutation({
    mutationFn: (appId: string) =>
      apiRequest(`/applications/${appId}/rollback`, { method: "POST", body: JSON.stringify({}) }, accessToken),
    onSuccess: () => {
      setFeedback("Rollback executado.");
      invalidateAll();
    },
    onError: (e) => setFeedback(e instanceof Error ? e.message : "Erro no rollback")
  });

  const suspendMutation = useMutation({
    mutationFn: (appId: string) =>
      apiRequest(`/applications/${appId}/suspend`, { method: "POST" }, accessToken),
    onSuccess: () => invalidateAll()
  });

  const deleteMutation = useMutation({
    mutationFn: (appId: string) =>
      apiRequest(`/applications/${appId}`, { method: "DELETE" }, accessToken),
    onSuccess: () => invalidateAll()
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    createMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Applications</h1>
        <p className="text-sm text-slate-400">Gerencie aplicações, execute deploys, consulte histórico, faça rollback e suspenda serviços.</p>
      </div>

      <form onSubmit={onSubmit} className="grid gap-4 rounded-xl border border-forge-border bg-forge-card p-5 md:grid-cols-4">
        <input
          required
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Nome da aplicação"
          className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white"
        />
        <input
          required
          value={gitRepo}
          onChange={(e) => setGitRepo(e.target.value)}
          placeholder="https://github.com/org/repo"
          className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white"
        />
        <select
          value={envId || envsQuery.data?.[0]?.id || ""}
          onChange={(e) => setEnvId(e.target.value)}
          className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white"
        >
          {(envsQuery.data || []).map((env) => (
            <option key={env.id} value={env.id}>
              {env.name}
            </option>
          ))}
        </select>
        <div className="flex gap-2">
          <input
            required
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            placeholder="Linguagem"
            className="w-full rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white"
          />
          <button
            type="submit"
            disabled={createMutation.isPending}
            className="shrink-0 rounded-lg bg-forge-electric px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500"
          >
            Cadastrar
          </button>
        </div>
        {feedback && <p className="text-sm text-blue-300 md:col-span-4">{feedback}</p>}
      </form>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {(appsQuery.data || []).map((app) => (
          <div key={app.id} className="flex flex-col justify-between rounded-xl border border-forge-border bg-forge-card p-5">
            <div>
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-white">{app.name}</h2>
                <span className="rounded-full bg-blue-500/15 px-2.5 py-0.5 text-xs text-blue-300">
                  {app.language}
                </span>
              </div>
              <p className="mt-2 truncate text-xs text-slate-400">{app.git_repo}</p>
              <div className="mt-3 flex items-center justify-between text-xs text-slate-300">
                <span>Status: <strong>{app.status}</strong></span>
                <span className="font-mono">v{app.current_version}</span>
              </div>
            </div>

            <div className="mt-4 flex flex-wrap gap-2 border-t border-forge-border pt-3">
              <button
                type="button"
                onClick={() => deployMutation.mutate(app)}
                className="inline-flex items-center gap-1 rounded-lg bg-forge-electric px-2.5 py-1.5 text-xs font-medium text-white hover:bg-blue-500"
              >
                <Rocket className="h-3.5 w-3.5" /> Deploy
              </button>
              <button
                type="button"
                onClick={() => rollbackMutation.mutate(app.id)}
                className="inline-flex items-center gap-1 rounded-lg border border-forge-border px-2.5 py-1.5 text-xs text-slate-200 hover:border-blue-400"
              >
                <RotateCcw className="h-3.5 w-3.5" /> Rollback
              </button>
              <button
                type="button"
                onClick={() => setHistoryApp(app)}
                className="inline-flex items-center gap-1 rounded-lg border border-forge-border px-2.5 py-1.5 text-xs text-slate-200 hover:border-blue-400"
              >
                <History className="h-3.5 w-3.5" /> Histórico
              </button>
              <button
                type="button"
                onClick={() => suspendMutation.mutate(app.id)}
                className="inline-flex items-center gap-1 rounded-lg border border-forge-border px-2.5 py-1.5 text-xs text-amber-300 hover:border-amber-400"
              >
                <PauseCircle className="h-3.5 w-3.5" /> {app.status === "suspended" ? "Ativar" : "Suspender"}
              </button>
              <button
                type="button"
                onClick={() => {
                  if (window.confirm(`Remover ${app.name}?`)) deleteMutation.mutate(app.id);
                }}
                className="ml-auto inline-flex items-center gap-1 rounded-lg border border-rose-500/30 px-2.5 py-1.5 text-xs text-rose-300 hover:bg-rose-500/10"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        ))}
      </div>

      {historyApp && (
        <section className="rounded-xl border border-forge-border bg-forge-card p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-semibold text-white">Histórico de Deploys — {historyApp.name}</h2>
            <button type="button" onClick={() => setHistoryApp(null)} className="text-xs text-slate-400">
              Fechar
            </button>
          </div>
          <div className="space-y-2">
            {(historyQuery.data || []).length === 0 ? (
              <p className="text-xs text-slate-400">Nenhum deploy registrado para esta aplicação.</p>
            ) : (
              (historyQuery.data || []).map((d) => (
                <div key={d.id} className="flex items-center justify-between rounded border border-forge-border bg-forge-bg px-3 py-2 text-xs">
                  <div>
                    <span className="font-mono font-semibold text-blue-300">
                      v{d.previous_version} → v{d.version}
                    </span>
                    {d.is_rollback && <span className="ml-2 text-amber-300">(rollback)</span>}
                    {d.notes && <span className="ml-2 text-slate-400">· {d.notes}</span>}
                  </div>
                  <span className="text-emerald-300">{d.status}</span>
                </div>
              ))
            )}
          </div>
        </section>
      )}
    </div>
  );
}
