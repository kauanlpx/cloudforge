import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";

export function ObservabilityPage({ tab }: { tab: "monitoring" | "logs" | "incidents" }) {
  const { accessToken } = useAuth();
  const qc = useQueryClient();
  const [promQuery, setPromQuery] = useState("up");
  const [lokiQuery, setLokiQuery] = useState('{job=~".+"}');
  const [incTitle, setIncTitle] = useState("");
  const [incSeverity, setIncSeverity] = useState("medium");

  const metricsQ = useQuery({
    queryKey: ["obs-metrics", promQuery],
    queryFn: () =>
      apiRequest<{ status: string; result: unknown[] }>(
        `/observability/metrics?query=${encodeURIComponent(promQuery)}`,
        {},
        accessToken
      ),
    enabled: Boolean(accessToken) && tab === "monitoring"
  });

  const alertsQ = useQuery({
    queryKey: ["obs-alerts"],
    queryFn: () =>
      apiRequest<Array<{ id: string; name: string; metric_query: string; threshold: number; severity: string; state: string }>>(
        "/observability/alerts",
        {},
        accessToken
      ),
    enabled: Boolean(accessToken) && tab === "monitoring"
  });

  const logsQ = useQuery({
    queryKey: ["obs-logs", lokiQuery],
    queryFn: () =>
      apiRequest<{ status: string; entries: Array<{ timestamp: string; line: string }> }>(
        `/observability/logs?query=${encodeURIComponent(lokiQuery)}`,
        {},
        accessToken
      ),
    enabled: Boolean(accessToken) && tab === "logs"
  });

  const incidentsQ = useQuery({
    queryKey: ["obs-incidents"],
    queryFn: () =>
      apiRequest<Array<{ id: string; title: string; severity: string; status: string }>>(
        "/observability/incidents",
        {},
        accessToken
      ),
    enabled: Boolean(accessToken) && tab === "incidents"
  });

  const createInc = useMutation({
    mutationFn: () =>
      apiRequest(
        "/observability/incidents",
        { method: "POST", body: JSON.stringify({ title: incTitle, severity: incSeverity }) },
        accessToken
      ),
    onSuccess: () => {
      setIncTitle("");
      qc.invalidateQueries({ queryKey: ["obs-incidents"] });
    }
  });

  const resolveInc = useMutation({
    mutationFn: (id: string) =>
      apiRequest(
        `/observability/incidents/${id}`,
        { method: "PATCH", body: JSON.stringify({ status: "resolved", resolution: "Resolvido via CloudForge" }) },
        accessToken
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["obs-incidents"] })
  });

  if (tab === "logs") {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-bold text-white">Centralized Logs (Loki)</h1>
        <div className="flex gap-3">
          <input value={lokiQuery} onChange={(e) => setLokiQuery(e.target.value)} className="flex-1 rounded-lg border border-forge-border bg-forge-card px-3 py-2 font-mono text-sm text-white" />
        </div>
        <div className="rounded-xl border border-forge-border bg-forge-card p-5">
          <div className="mb-3 text-xs text-slate-400">Status Loki: {logsQ.data?.status}</div>
          <pre className="max-h-96 overflow-auto font-mono text-xs text-slate-300">
            {logsQ.data?.entries.length
              ? logsQ.data.entries.map((e) => `${e.timestamp} ${e.line}`).join("\n")
              : "Nenhuma entrada retornada para a consulta atual."}
          </pre>
        </div>
      </div>
    );
  }

  if (tab === "incidents") {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-bold text-white">Incidents Management</h1>
        <div className="flex flex-wrap gap-3 rounded-xl border border-forge-border bg-forge-card p-5">
          <input value={incTitle} onChange={(e) => setIncTitle(e.target.value)} placeholder="Título do incidente" className="min-w-64 flex-1 rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white" />
          <select value={incSeverity} onChange={(e) => setIncSeverity(e.target.value)} className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white">
            <option value="low">low</option>
            <option value="medium">medium</option>
            <option value="high">high</option>
            <option value="critical">critical</option>
          </select>
          <button type="button" disabled={!incTitle} onClick={() => createInc.mutate()} className="rounded-lg bg-forge-electric px-4 py-2 text-sm font-semibold text-white disabled:opacity-40">
            Abrir Incidente
          </button>
        </div>

        <div className="space-y-3">
          {(incidentsQ.data || []).map((inc) => (
            <div key={inc.id} className="flex items-center justify-between rounded-xl border border-forge-border bg-forge-card p-4">
              <div>
                <div className="font-semibold text-white">{inc.title}</div>
                <div className="text-xs text-slate-400">Severidade: {inc.severity} · Status: {inc.status}</div>
              </div>
              {inc.status !== "resolved" && (
                <button type="button" onClick={() => resolveInc.mutate(inc.id)} className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white">
                  Resolver
                </button>
              )}
            </div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-white">Monitoring (Prometheus &amp; Grafana)</h1>
      <div className="flex gap-3">
        <input value={promQuery} onChange={(e) => setPromQuery(e.target.value)} className="flex-1 rounded-lg border border-forge-border bg-forge-card px-3 py-2 font-mono text-sm text-white" />
      </div>
      <div className="rounded-xl border border-forge-border bg-forge-card p-5">
        <div className="mb-2 text-xs text-slate-400">Status Prometheus: {metricsQ.data?.status}</div>
        <pre className="max-h-72 overflow-auto font-mono text-xs text-cyan-300">
          {JSON.stringify(metricsQ.data?.result || [], null, 2)}
        </pre>
      </div>
      <div className="rounded-xl border border-forge-border bg-forge-card p-5">
        <h2 className="mb-3 font-semibold text-white">Regras de Alerta ({alertsQ.data?.length || 0})</h2>
        {(alertsQ.data || []).map((a) => (
          <div key={a.id} className="flex justify-between border-t border-forge-border py-2 text-sm">
            <span>{a.name} ({a.metric_query} &gt; {a.threshold})</span>
            <span className="text-xs text-slate-400">{a.severity} · {a.state}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
