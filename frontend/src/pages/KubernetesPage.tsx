import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";

interface K8sOverview {
  status: string;
  detail?: string;
  clusters: Array<{ id: string; name: string; api_server: string; default_namespace: string; status: string }>;
}

export function KubernetesPage() {
  const { accessToken } = useAuth();
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [apiServer, setApiServer] = useState("");

  const { data } = useQuery({
    queryKey: ["k8s-overview"],
    queryFn: () => apiRequest<K8sOverview>("/kubernetes/overview", {}, accessToken),
    enabled: Boolean(accessToken)
  });

  const registerMut = useMutation({
    mutationFn: () =>
      apiRequest(
        "/kubernetes/clusters",
        { method: "POST", body: JSON.stringify({ name, api_server: apiServer }) },
        accessToken
      ),
    onSuccess: () => {
      setName("");
      setApiServer("");
      qc.invalidateQueries({ queryKey: ["k8s-overview"] });
    }
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Kubernetes Management</h1>
          <p className="text-sm text-slate-400">Integração com Kubernetes API sob RBAC mínimo ({data?.status}).</p>
        </div>
      </div>

      {data?.detail && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-amber-200">
          {data.detail} Configure `KUBECONFIG_PATH` ou implante no cluster via Helm/Manifests em `infrastructure/kubernetes/`.
        </div>
      )}

      <div className="flex flex-wrap gap-3 rounded-xl border border-forge-border bg-forge-card p-5">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Nome do cluster"
          className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white"
        />
        <input
          value={apiServer}
          onChange={(e) => setApiServer(e.target.value)}
          placeholder="https://k8s-api.empresa.internal:6443"
          className="min-w-72 flex-1 rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white"
        />
        <button
          type="button"
          disabled={!name || !apiServer}
          onClick={() => registerMut.mutate()}
          className="rounded-lg bg-forge-electric px-4 py-2 text-sm font-semibold text-white disabled:opacity-40"
        >
          Registrar Cluster
        </button>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {(data?.clusters || []).map((c) => (
          <div key={c.id} className="rounded-xl border border-forge-border bg-forge-card p-5">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-white">{c.name}</h2>
              <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs text-slate-300">{c.status}</span>
            </div>
            <p className="mt-2 font-mono text-xs text-slate-400">{c.api_server}</p>
            <p className="mt-1 text-xs text-slate-400">Namespace padrão: {c.default_namespace}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
