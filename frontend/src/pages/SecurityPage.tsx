import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";

interface ScansPayload {
  bandit_available: boolean;
  trivy_available: boolean;
  scans: Array<{
    id: string;
    scanner: string;
    target: string;
    high_count: number;
    medium_count: number;
    low_count: number;
    created_at: string;
  }>;
}

export function SecurityPage() {
  const { accessToken } = useAuth();
  const qc = useQueryClient();

  const scansQ = useQuery({
    queryKey: ["security-scans"],
    queryFn: () => apiRequest<ScansPayload>("/security/scans", {}, accessToken),
    enabled: Boolean(accessToken)
  });

  const auditQ = useQuery({
    queryKey: ["audit-logs"],
    queryFn: () =>
      apiRequest<Array<{ id: string; actor_email: string; action: string; status: string; created_at: string }>>(
        "/security/audit-logs",
        {},
        accessToken
      ),
    enabled: Boolean(accessToken)
  });

  const runBandit = useMutation({
    mutationFn: () => apiRequest("/security/scans/bandit", { method: "POST" }, accessToken),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["security-scans"] });
      qc.invalidateQueries({ queryKey: ["audit-logs"] });
    }
  });

  const runSecrets = useMutation({
    mutationFn: () => apiRequest("/security/scans/secrets", { method: "POST" }, accessToken),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["security-scans"] });
      qc.invalidateQueries({ queryKey: ["audit-logs"] });
    }
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">DevSecOps &amp; Auditoria</h1>
          <p className="text-sm text-slate-400">
            Bandit: {scansQ.data?.bandit_available ? "Disponível" : "Indisponível"} · Trivy: {scansQ.data?.trivy_available ? "Disponível" : "Não instalado neste container"}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => runSecrets.mutate()}
            disabled={runSecrets.isPending}
            className="rounded-lg border border-forge-border bg-forge-card px-4 py-2 text-sm font-semibold text-slate-200 hover:border-blue-400"
          >
            Executar Secret Scan
          </button>
          <button
            type="button"
            onClick={() => runBandit.mutate()}
            disabled={!scansQ.data?.bandit_available || runBandit.isPending}
            className="rounded-lg bg-forge-electric px-4 py-2 text-sm font-semibold text-white disabled:opacity-40"
          >
            Executar Scan Bandit Real
          </button>
        </div>
      </div>

      <section className="rounded-xl border border-forge-border bg-forge-card p-5">
        <h2 className="mb-3 font-semibold text-white">Histórico de Scans</h2>
        <div className="space-y-2">
          {(scansQ.data?.scans || []).map((s) => (
            <div key={s.id} className="flex items-center justify-between rounded-lg border border-forge-border bg-forge-bg px-4 py-2.5 text-sm">
              <span className="font-mono text-blue-300">{s.scanner} · {s.target}</span>
              <span className="text-xs text-slate-300">
                High: {s.high_count} · Medium: {s.medium_count} · Low: {s.low_count}
              </span>
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-xl border border-forge-border bg-forge-card p-5">
        <h2 className="mb-3 font-semibold text-white">Audit Logs</h2>
        <div className="max-h-72 space-y-2 overflow-auto">
          {(auditQ.data || []).map((l) => (
            <div key={l.id} className="flex justify-between rounded border border-forge-border bg-forge-bg px-3 py-2 font-mono text-xs">
              <span className="text-blue-300">{l.action}</span>
              <span className="text-slate-400">{l.actor_email} · {l.status}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
