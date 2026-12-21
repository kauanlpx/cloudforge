import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Boxes, Layers, Radio, Rocket, Server } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import { useAuth } from "../context/AuthContext";
import { apiRequest, DashboardOverview } from "../lib/api";

function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    connected: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
    configured: "border-blue-500/40 bg-blue-500/10 text-blue-300",
    success: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
    unconfigured: "border-slate-600 bg-slate-800/60 text-slate-300",
    unavailable: "border-amber-500/40 bg-amber-500/10 text-amber-300",
    degraded: "border-rose-500/40 bg-rose-500/10 text-rose-300",
    failed: "border-rose-500/40 bg-rose-500/10 text-rose-300",
    blocked: "border-rose-500/40 bg-rose-500/10 text-rose-300"
  };
  return (
    <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${styles[status] || styles.unconfigured}`}>
      {status}
    </span>
  );
}

export function DashboardPage() {
  const { accessToken } = useAuth();
  const [wsEvents, setWsEvents] = useState<string[]>([]);
  const [wsConnected, setWsConnected] = useState(false);

  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard-overview"],
    queryFn: () => apiRequest<DashboardOverview>("/dashboard/overview", {}, accessToken),
    enabled: Boolean(accessToken),
    refetchInterval: 15000
  });

  useEffect(() => {
    if (!accessToken) return;
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${window.location.host}/api/v1/ws/events?token=${encodeURIComponent(accessToken)}`);
    ws.onopen = () => setWsConnected(true);
    ws.onclose = () => setWsConnected(false);
    ws.onmessage = (ev) => {
      setWsEvents((prev) => [ev.data, ...prev].slice(0, 6));
    };
    return () => ws.close();
  }, [accessToken]);

  if (isLoading) return <div className="text-sm text-slate-400">Carregando telemetria real...</div>;
  if (error || !data) {
    return (
      <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-300">
        Erro ao consultar `/api/v1/dashboard/overview`.
      </div>
    );
  }

  const cards = [
    { label: "Aplicações cadastradas", value: data.counts.applications_total, icon: Boxes },
    { label: "Aplicações em execução", value: data.counts.applications_running, icon: Layers },
    { label: "Deploys realizados", value: data.counts.deployments_total, icon: Rocket },
    { label: "Incidentes ativos", value: data.counts.incidents_active, icon: AlertTriangle }
  ];

  const chartData = [
    { name: "Apps Total", value: data.counts.applications_total },
    { name: "Apps Running", value: data.counts.applications_running },
    { name: "Ambientes", value: data.counts.environments_total },
    { name: "Deploys", value: data.counts.deployments_total },
    { name: "Falhas", value: data.counts.deployments_failed },
    { name: "Incidentes", value: data.counts.incidents_active }
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">Dashboard Operacional</h1>
          <p className="text-sm text-slate-400">
            Contagens reais do banco PostgreSQL, sondas reais de integração e canal WebSocket ao vivo.
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-full border border-forge-border bg-forge-card px-3 py-1 text-xs">
          <Radio className={`h-3.5 w-3.5 ${wsConnected ? "text-emerald-400" : "text-slate-500"}`} />
          <span className="text-slate-300">{wsConnected ? "WebSocket Conectado" : "WebSocket Reconectando"}</span>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map(({ label, value, icon: Icon }) => (
          <div key={label} className="rounded-xl border border-forge-border bg-forge-card p-5">
            <div className="flex items-center justify-between text-slate-400">
              <span className="text-sm">{label}</span>
              <Icon className="h-4 w-4 text-forge-electric" />
            </div>
            <div className="mt-3 text-3xl font-bold text-white">{value}</div>
          </div>
        ))}
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-xl border border-forge-border bg-forge-card p-4">
          <div className="text-xs text-slate-400">CPU Host (Prometheus)</div>
          <div className="mt-1 text-xl font-bold text-cyan-300">
            {data.infrastructure_metrics.cpu_percent !== null
              ? `${data.infrastructure_metrics.cpu_percent}%`
              : data.infrastructure_metrics.status}
          </div>
        </div>
        <div className="rounded-xl border border-forge-border bg-forge-card p-4">
          <div className="text-xs text-slate-400">Memória RAM (Prometheus)</div>
          <div className="mt-1 text-xl font-bold text-cyan-300">
            {data.infrastructure_metrics.memory_percent !== null
              ? `${data.infrastructure_metrics.memory_percent}%`
              : data.infrastructure_metrics.status}
          </div>
        </div>
        <div className="rounded-xl border border-forge-border bg-forge-card p-4">
          <div className="text-xs text-slate-400">Uso de Disco (/)</div>
          <div className="mt-1 text-xl font-bold text-cyan-300">
            {data.infrastructure_metrics.disk_percent !== null
              ? `${data.infrastructure_metrics.disk_percent}%`
              : data.infrastructure_metrics.status}
          </div>
        </div>
        <div className="rounded-xl border border-forge-border bg-forge-card p-4">
          <div className="text-xs text-slate-400">Requisições HTTP API</div>
          <div className="mt-1 text-xl font-bold text-blue-300">
            {data.infrastructure_metrics.http_requests_total ?? data.infrastructure_metrics.status}
          </div>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-forge-border bg-forge-card p-5">
          <h2 className="mb-4 font-semibold text-white">Resumo Quantitativo Real (Recharts)</h2>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="name" stroke="#94A3B8" fontSize={12} />
                <YAxis allowDecimals={false} stroke="#94A3B8" fontSize={12} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0B1120",
                    borderColor: "#1E293B",
                    color: "#F8FAFC"
                  }}
                />
                <Bar dataKey="value" fill="#3B82F6" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="rounded-xl border border-forge-border bg-forge-card p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-semibold text-white">Estado das Integrações Reais</h2>
            <Server className="h-4 w-4 text-forge-electric" />
          </div>
          <div className="divide-y divide-forge-border">
            {Object.entries(data.integrations).map(([name, info]) => (
              <div key={name} className="flex items-center justify-between py-2.5 text-sm">
                <span className="font-medium capitalize text-slate-200">{name.replace("_", " ")}</span>
                <div className="flex items-center gap-3">
                  {info.latency_ms !== null && info.latency_ms !== undefined && (
                    <span className="font-mono text-xs text-slate-400">{info.latency_ms} ms</span>
                  )}
                  <StatusBadge status={info.status} />
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-forge-border bg-forge-card p-5">
          <h2 className="mb-4 font-semibold text-white">Últimas Operações Auditadas</h2>
          <div className="space-y-2.5">
            {data.recent_operations.length === 0 ? (
              <p className="text-sm text-slate-400">Nenhuma operação registrada ainda.</p>
            ) : (
              data.recent_operations.map((op) => (
                <div
                  key={op.id}
                  className="flex items-center justify-between rounded-lg border border-forge-border bg-forge-bg/60 px-3.5 py-2 text-xs"
                >
                  <div>
                    <div className="font-mono font-semibold text-blue-300">{op.action}</div>
                    <div className="text-slate-400">{op.actor_email}</div>
                  </div>
                  <StatusBadge status={op.status} />
                </div>
              ))
            )}
          </div>
        </section>

        <section className="rounded-xl border border-forge-border bg-forge-card p-5">
          <h2 className="mb-4 font-semibold text-white">Stream de Eventos em Tempo Real</h2>
          <div className="space-y-2 font-mono text-xs">
            {wsEvents.length === 0 ? (
              <p className="text-slate-400">Aguardando eventos do backend/worker via WebSocket.</p>
            ) : (
              wsEvents.map((ev, i) => (
                <div key={i} className="truncate rounded border border-forge-border bg-forge-bg px-3 py-2 text-cyan-300">
                  {ev}
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
