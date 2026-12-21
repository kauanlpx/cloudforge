import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../context/AuthContext";
import { apiRequest, ApplicationItem } from "../lib/api";

interface PipelineItem {
  id: string;
  name: string;
  application_id: string;
  branch: string;
}

interface ExecutionItem {
  id: string;
  pipeline_id: string;
  status: string;
  commit_sha: string;
  requires_approval: boolean;
  logs: string;
  created_at: string;
}

export function PipelinesPage() {
  const { accessToken } = useAuth();
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [appId, setAppId] = useState("");

  const appsQ = useQuery({
    queryKey: ["applications"],
    queryFn: () => apiRequest<ApplicationItem[]>("/applications", {}, accessToken),
    enabled: Boolean(accessToken)
  });
  const pipesQ = useQuery({
    queryKey: ["pipelines"],
    queryFn: () => apiRequest<PipelineItem[]>("/pipelines", {}, accessToken),
    enabled: Boolean(accessToken)
  });
  const execsQ = useQuery({
    queryKey: ["pipeline-executions"],
    queryFn: () => apiRequest<ExecutionItem[]>("/pipelines/executions", {}, accessToken),
    enabled: Boolean(accessToken),
    refetchInterval: 5000
  });

  const createPipe = useMutation({
    mutationFn: () =>
      apiRequest(
        "/pipelines",
        {
          method: "POST",
          body: JSON.stringify({
            name,
            application_id: appId || appsQ.data?.[0]?.id
          })
        },
        accessToken
      ),
    onSuccess: () => {
      setName("");
      qc.invalidateQueries({ queryKey: ["pipelines"] });
    }
  });

  const triggerPipe = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/pipelines/${id}/run`, { method: "POST", body: JSON.stringify({ commit_sha: "HEAD" }) }, accessToken),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["pipeline-executions"] })
  });

  const approveExec = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/pipelines/executions/${id}/approve`, { method: "POST" }, accessToken),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["pipeline-executions"] })
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">CI/CD Pipelines</h1>
        <p className="text-sm text-slate-400">Orquestração com fila Redis, gate de aprovação para produção e logs detalhados.</p>
      </div>

      <div className="flex flex-wrap gap-3 rounded-xl border border-forge-border bg-forge-card p-5">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Nome do pipeline"
          className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white"
        />
        <select
          value={appId || appsQ.data?.[0]?.id || ""}
          onChange={(e) => setAppId(e.target.value)}
          className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white"
        >
          {(appsQ.data || []).map((a) => (
            <option key={a.id} value={a.id}>{a.name}</option>
          ))}
        </select>
        <button
          type="button"
          disabled={!name || !(appId || appsQ.data?.[0]?.id)}
          onClick={() => createPipe.mutate()}
          className="rounded-lg bg-forge-electric px-4 py-2 text-sm font-semibold text-white disabled:opacity-40"
        >
          Criar Pipeline
        </button>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {(pipesQ.data || []).map((p) => (
          <div key={p.id} className="flex items-center justify-between rounded-xl border border-forge-border bg-forge-card p-4">
            <div>
              <div className="font-semibold text-white">{p.name}</div>
              <div className="text-xs text-slate-400">Branch: {p.branch}</div>
            </div>
            <button
              type="button"
              onClick={() => triggerPipe.mutate(p.id)}
              className="rounded-lg bg-forge-electric px-3 py-1.5 text-xs font-semibold text-white"
            >
              Executar
            </button>
          </div>
        ))}
      </div>

      <section className="rounded-xl border border-forge-border bg-forge-card p-5">
        <h2 className="mb-3 font-semibold text-white">Histórico de Execuções</h2>
        <div className="space-y-3">
          {(execsQ.data || []).map((ex) => (
            <div key={ex.id} className="rounded-lg border border-forge-border bg-forge-bg p-4">
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs text-blue-300">{ex.id} · {ex.commit_sha}</span>
                <div className="flex items-center gap-2">
                  <span className="rounded-full border border-forge-border px-2.5 py-0.5 text-xs text-slate-200">
                    {ex.status}
                  </span>
                  {ex.status === "awaiting_approval" && (
                    <button
                      type="button"
                      onClick={() => approveExec.mutate(ex.id)}
                      className="rounded bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white"
                    >
                      Aprovar Produção
                    </button>
                  )}
                </div>
              </div>
              <pre className="mt-2 whitespace-pre-wrap font-mono text-xs text-slate-400">{ex.logs}</pre>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
