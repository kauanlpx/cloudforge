import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../context/AuthContext";
import { apiRequest, EnvironmentItem } from "../lib/api";

export function EnvironmentsPage() {
  const { accessToken } = useAuth();
  const qc = useQueryClient();

  const { data } = useQuery({
    queryKey: ["environments"],
    queryFn: () => apiRequest<EnvironmentItem[]>("/environments", {}, accessToken),
    enabled: Boolean(accessToken)
  });

  const toggleApproval = useMutation({
    mutationFn: (env: EnvironmentItem) =>
      apiRequest(
        `/environments/${env.id}`,
        { method: "PATCH", body: JSON.stringify({ requires_approval: !env.requires_approval }) },
        accessToken
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["environments"] })
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Environments</h1>
        <p className="text-sm text-slate-400">Ambientes isolados com quotas e política de aprovação em produção.</p>
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        {(data || []).map((env) => (
          <div key={env.id} className="rounded-xl border border-forge-border bg-forge-card p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-white">{env.name}</h2>
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                  env.requires_approval
                    ? "bg-amber-500/15 text-amber-300"
                    : "bg-emerald-500/15 text-emerald-300"
                }`}
              >
                {env.requires_approval ? "Aprovação Obrigatória" : "Deploy Direto"}
              </span>
            </div>
            <div className="mt-4 space-y-1 text-sm text-slate-400">
              <div>Slug: <span className="font-mono text-slate-200">{env.slug}</span></div>
              <div>CPU Quota: <span className="text-slate-200">{env.cpu_quota}</span></div>
              <div>RAM Quota: <span className="text-slate-200">{env.memory_quota}</span></div>
            </div>
            <button
              type="button"
              onClick={() => toggleApproval.mutate(env)}
              className="mt-4 w-full rounded-lg border border-forge-border py-1.5 text-xs font-medium text-slate-200 hover:border-blue-400"
            >
              {env.requires_approval ? "Desativar Gate de Aprovação" : "Exigir Aprovação"}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
