import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, History, PauseCircle, Pencil, Rocket, RotateCcw, Trash2 } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { apiRequest, ApplicationItem, EnvironmentItem } from "../lib/api";

interface DeploymentRow {
  id: string;
  version: string;
  previous_version: string;
  status: string;
  is_rollback: boolean;
  notes: string;
  logs?: string;
  created_at: string;
}

export function ApplicationsPage() {
  const { accessToken } = useAuth();
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [gitRepo, setGitRepo] = useState("");
  const [branch, setBranch] = useState("main");
  const [dockerfilePath, setDockerfilePath] = useState("Dockerfile");
  const [language, setLanguage] = useState("Python");
  const [envId, setEnvId] = useState("");
  const [historyApp, setHistoryApp] = useState<ApplicationItem | null>(null);
  const [editingApp, setEditingApp] = useState<ApplicationItem | null>(null);
  const [editBranch, setEditBranch] = useState("");
  const [editDockerfile, setEditDockerfile] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const envsQuery = useQuery({
    queryKey: ["environments"],
    queryFn: () => apiRequest<EnvironmentItem[]>("/environments", {}, accessToken),
    enabled: Boolean(accessToken)
  });

  const appsQuery = useQuery({
    queryKey: ["applications"],
    queryFn: () => apiRequest<ApplicationItem[]>("/applications", {}, accessToken),
    enabled: Boolean(accessToken),
    refetchInterval: (query) => {
      const rows = query.state.data || [];
      return rows.some((a) => a.status === "deploying") ? 2500 : false;
    }
  });

  const historyQuery = useQuery({
    queryKey: ["app-deployments", historyApp?.id],
    queryFn: () =>
      apiRequest<DeploymentRow[]>(`/applications/${historyApp!.id}/deployments`, {}, accessToken),
    enabled: Boolean(accessToken) && Boolean(historyApp),
    refetchInterval: 3000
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
            branch,
            dockerfile_path: dockerfilePath,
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

  const updateMutation = useMutation({
    mutationFn: () =>
      apiRequest<ApplicationItem>(
        `/applications/${editingApp!.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            branch: editBranch,
            dockerfile_path: editDockerfile
          })
        },
        accessToken
      ),
    onSuccess: () => {
      setEditingApp(null);
      setFeedback("Configuração da aplicação atualizada.");
      invalidateAll();
    },
    onError: (e) => setFeedback(e instanceof Error ? e.message : "Erro ao atualizar")
  });

  const deployMutation = useMutation({
    mutationFn: (app: ApplicationItem) => {
      const parts = app.current_version.split(".").map((n) => parseInt(n, 10) || 0);
      const nextVersion = `${parts[0]}.${parts[1]}.${(parts[2] || 0) + 1}`;
      return apiRequest<{ status: string }>(
        `/applications/${app.id}/deploy`,
        {
          method: "POST",
          body: JSON.stringify({ version: nextVersion, notes: "Deploy via Console CloudForge" })
        },
        accessToken
      );
    },
    onSuccess: (res) => {
      setFeedback(
        res.status === "queued"
          ? "Build e container enfileirados! Acompanhe o status do card ou clique em Histórico."
          : "Deploy concluído com sucesso."
      );
      invalidateAll();
    },
    onError: (e) => setFeedback(e instanceof Error ? e.message : "Erro no deploy")
  });

  const rollbackMutation = useMutation({
    mutationFn: (appId: string) =>
      apiRequest(`/applications/${appId}/rollback`, { method: "POST", body: JSON.stringify({}) }, accessToken),
    onSuccess: () => {
      setFeedback("Rollback enfileirado/executado.");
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
        <p className="text-sm text-slate-400">
          Cadastre repositórios Git informando o caminho do Dockerfile (ex.: <code>Dockerfile</code>, <code>backend/Dockerfile</code> ou <code>frontend/Dockerfile</code>).
        </p>
      </div>

      <form onSubmit={onSubmit} className="grid gap-3 rounded-xl border border-forge-border bg-forge-card p-5 md:grid-cols-6">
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
          className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white md:col-span-2"
        />
        <input
          required
          value={branch}
          onChange={(e) => setBranch(e.target.value)}
          placeholder="Branch (main)"
          className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white"
        />
        <input
          required
          value={dockerfilePath}
          onChange={(e) => setDockerfilePath(e.target.value)}
          placeholder="Dockerfile ou pasta/Dockerfile"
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
        <input
          required
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
          placeholder="Linguagem"
          className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white md:col-span-2"
        />
        <button
          type="submit"
          disabled={createMutation.isPending}
          className="rounded-lg bg-forge-electric px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500"
        >
          Cadastrar
        </button>
        {feedback && <p className="text-sm text-blue-300 md:col-span-6">{feedback}</p>}
      </form>

      {editingApp && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-blue-500/40 bg-forge-card p-4">
          <span className="text-sm font-semibold text-white">Editar {editingApp.name}:</span>
          <input
            value={editBranch}
            onChange={(e) => setEditBranch(e.target.value)}
            placeholder="Branch"
            className="rounded-lg border border-forge-border bg-forge-bg px-3 py-1.5 text-sm text-white"
          />
          <input
            value={editDockerfile}
            onChange={(e) => setEditDockerfile(e.target.value)}
            placeholder="Caminho do Dockerfile (ex: backend/Dockerfile)"
            className="min-w-72 flex-1 rounded-lg border border-forge-border bg-forge-bg px-3 py-1.5 text-sm text-white"
          />
          <button
            type="button"
            onClick={() => updateMutation.mutate()}
            className="rounded-lg bg-forge-electric px-3 py-1.5 text-xs font-semibold text-white"
          >
            Salvar
          </button>
          <button
            type="button"
            onClick={() => setEditingApp(null)}
            className="rounded-lg border border-forge-border px-3 py-1.5 text-xs text-slate-300"
          >
            Cancelar
          </button>
        </div>
      )}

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
              <p className="mt-2 truncate text-xs text-slate-400">
                {app.git_repo} ({app.branch}) · <code>{app.dockerfile_path}</code>
              </p>
              <div className="mt-3 flex items-center justify-between text-xs text-slate-300">
                <span>
                  Status:{" "}
                  <strong
                    className={
                      app.status === "failed"
                        ? "text-rose-400"
                        : app.status === "deploying"
                          ? "text-amber-300"
                          : "text-emerald-300"
                    }
                  >
                    {app.status}
                  </strong>
                </span>
                <span className="font-mono">v{app.current_version}</span>
              </div>
              {app.status === "failed" && (
                <p className="mt-1.5 text-xs text-rose-300">
                  Falha no último deploy — clique em <strong>Histórico</strong> para ver o motivo exato.
                </p>
              )}
              {app.container_name && (
                <div className="mt-2 flex items-center justify-between rounded border border-forge-border bg-forge-bg px-2.5 py-1.5 font-mono text-xs">
                  <span className="truncate text-slate-300">{app.container_name}</span>
                  {app.runtime_url && (
                    <a
                      href={app.runtime_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-cyan-300 hover:underline"
                    >
                      Abrir <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              )}
            </div>

            <div className="mt-4 flex flex-wrap gap-2 border-t border-forge-border pt-3">
              <button
                type="button"
                onClick={() => deployMutation.mutate(app)}
                disabled={app.status === "deploying"}
                className="inline-flex items-center gap-1 rounded-lg bg-forge-electric px-2.5 py-1.5 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
              >
                <Rocket className="h-3.5 w-3.5" /> Deploy
              </button>
              <button
                type="button"
                onClick={() => {
                  setEditingApp(app);
                  setEditBranch(app.branch);
                  setEditDockerfile(app.dockerfile_path);
                }}
                className="inline-flex items-center gap-1 rounded-lg border border-forge-border px-2.5 py-1.5 text-xs text-slate-200 hover:border-blue-400"
              >
                <Pencil className="h-3.5 w-3.5" /> Editar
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
                  if (window.confirm(`Remover ${app.name} e seu container?`)) deleteMutation.mutate(app.id);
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
            <h2 className="font-semibold text-white">Histórico &amp; Logs de Build — {historyApp.name}</h2>
            <button type="button" onClick={() => setHistoryApp(null)} className="text-xs text-slate-400">
              Fechar
            </button>
          </div>
          <div className="space-y-3">
            {(historyQuery.data || []).length === 0 ? (
              <p className="text-xs text-slate-400">Nenhum deploy registrado para esta aplicação.</p>
            ) : (
              (historyQuery.data || []).map((d) => (
                <div key={d.id} className="rounded border border-forge-border bg-forge-bg p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="font-mono font-semibold text-blue-300">
                        v{d.previous_version} → v{d.version}
                      </span>
                      {d.is_rollback && <span className="ml-2 text-amber-300">(rollback)</span>}
                      {d.notes && <span className="ml-2 text-slate-400">· {d.notes}</span>}
                    </div>
                    <span className={d.status === "failed" ? "text-rose-400" : "text-emerald-300"}>
                      {d.status}
                    </span>
                  </div>
                  {d.logs && (
                    <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap rounded bg-black/40 p-2 font-mono text-[11px] text-slate-300">
                      {d.logs}
                    </pre>
                  )}
                </div>
              ))
            )}
          </div>
        </section>
      )}
    </div>
  );
}
