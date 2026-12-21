import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, RotateCw, Square, Terminal } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";

interface DockerOverview {
  status: string;
  detail?: string;
  containers: Array<{ id: string; names: string[]; image: string; state: string; status: string }>;
  images: Array<{ id: string; tags: string[]; size_mb: number }>;
  volumes: Array<{ name: string; driver: string }>;
  networks: Array<{ name: string; driver: string }>;
}

export function DockerPage() {
  const { accessToken } = useAuth();
  const qc = useQueryClient();
  const [selectedLogs, setSelectedLogs] = useState<{ id: string; logs: string } | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["docker-overview"],
    queryFn: () => apiRequest<DockerOverview>("/docker/overview", {}, accessToken),
    enabled: Boolean(accessToken),
    refetchInterval: 10000
  });

  const actionMut = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "start" | "stop" | "restart" }) =>
      apiRequest(`/docker/containers/${id}/${action}`, { method: "POST" }, accessToken),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["docker-overview"] })
  });

  async function loadLogs(id: string) {
    const res = await apiRequest<{ container_id: string; logs: string }>(
      `/docker/containers/${id}/logs`,
      {},
      accessToken
    );
    setSelectedLogs({ id: res.container_id, logs: res.logs });
  }

  if (isLoading) return <div className="text-sm text-slate-400">Consultando Docker Proxy...</div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Docker Management</h1>
          <p className="text-sm text-slate-400">
            Inventário real via Docker Socket Proxy interno ({data?.status || "unknown"}).
          </p>
        </div>
        <span className="rounded-full border border-forge-border bg-forge-card px-3 py-1 text-xs text-slate-200">
          Status: {data?.status}
        </span>
      </div>

      <section className="rounded-xl border border-forge-border bg-forge-card p-5">
        <h2 className="mb-3 font-semibold text-white">Containers ({data?.containers.length || 0})</h2>
        <div className="space-y-2">
          {(data?.containers || []).map((c) => (
            <div key={c.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-forge-border bg-forge-bg px-4 py-3 text-sm">
              <div>
                <div className="font-semibold text-white">{c.names.join(", ") || c.id}</div>
                <div className="font-mono text-xs text-slate-400">{c.image} · {c.status}</div>
              </div>
              <div className="flex items-center gap-2">
                <button type="button" onClick={() => actionMut.mutate({ id: c.id, action: "start" })} className="rounded border border-forge-border p-1.5 text-emerald-300" title="Start">
                  <Play className="h-3.5 w-3.5" />
                </button>
                <button type="button" onClick={() => actionMut.mutate({ id: c.id, action: "restart" })} className="rounded border border-forge-border p-1.5 text-blue-300" title="Restart">
                  <RotateCw className="h-3.5 w-3.5" />
                </button>
                <button type="button" onClick={() => actionMut.mutate({ id: c.id, action: "stop" })} className="rounded border border-forge-border p-1.5 text-rose-300" title="Stop">
                  <Square className="h-3.5 w-3.5" />
                </button>
                <button type="button" onClick={() => loadLogs(c.id)} className="inline-flex items-center gap-1 rounded border border-forge-border px-2.5 py-1 text-xs text-slate-200">
                  <Terminal className="h-3.5 w-3.5" /> Logs
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {selectedLogs && (
        <section className="rounded-xl border border-forge-border bg-forge-card p-5">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="font-mono text-sm font-semibold text-blue-300">Logs: {selectedLogs.id}</h3>
            <button type="button" onClick={() => setSelectedLogs(null)} className="text-xs text-slate-400">Fechar</button>
          </div>
          <pre className="max-h-72 overflow-auto rounded-lg bg-black/50 p-4 font-mono text-xs text-slate-300">
            {selectedLogs.logs || "(sem saída recente)"}
          </pre>
        </section>
      )}

      <div className="grid gap-4 md:grid-cols-3">
        <div className="rounded-xl border border-forge-border bg-forge-card p-4">
          <h3 className="mb-2 font-semibold text-white">Imagens ({data?.images.length || 0})</h3>
          <div className="space-y-1 font-mono text-xs text-slate-400">
            {(data?.images || []).slice(0, 8).map((img) => (
              <div key={img.id} className="truncate">{img.tags[0]} ({img.size_mb} MB)</div>
            ))}
          </div>
        </div>
        <div className="rounded-xl border border-forge-border bg-forge-card p-4">
          <h3 className="mb-2 font-semibold text-white">Volumes ({data?.volumes.length || 0})</h3>
          <div className="space-y-1 font-mono text-xs text-slate-400">
            {(data?.volumes || []).slice(0, 8).map((v) => (
              <div key={v.name} className="truncate">{v.name} ({v.driver})</div>
            ))}
          </div>
        </div>
        <div className="rounded-xl border border-forge-border bg-forge-card p-4">
          <h3 className="mb-2 font-semibold text-white">Redes ({data?.networks.length || 0})</h3>
          <div className="space-y-1 font-mono text-xs text-slate-400">
            {(data?.networks || []).slice(0, 8).map((n) => (
              <div key={n.name} className="truncate">{n.name} ({n.driver})</div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
