import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";

interface TfData {
  terraform_binary_available: boolean;
  projects: Array<{ id: string; name: string; provider: string; working_dir: string }>;
  executions: Array<{ id: string; command: string; status: string; output: string }>;
}

interface AnsibleData {
  ansible_binary_available: boolean;
  inventories: Array<{ id: string; name: string; groups: Record<string, string[]> }>;
  executions: Array<{ id: string; playbook_name: string; status: string; output: string }>;
}

export function InfrastructurePage({ mode }: { mode: "terraform" | "ansible" }) {
  const { accessToken } = useAuth();
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [dir, setDir] = useState("aws");

  const tfQ = useQuery({
    queryKey: ["terraform-projects"],
    queryFn: () => apiRequest<TfData>("/iac/terraform/projects", {}, accessToken),
    enabled: Boolean(accessToken) && mode === "terraform"
  });

  const ansQ = useQuery({
    queryKey: ["ansible-inventories"],
    queryFn: () => apiRequest<AnsibleData>("/iac/ansible/inventories", {}, accessToken),
    enabled: Boolean(accessToken) && mode === "ansible"
  });

  const createTf = useMutation({
    mutationFn: () =>
      apiRequest(
        "/iac/terraform/projects",
        { method: "POST", body: JSON.stringify({ name, provider: "aws", working_dir: dir }) },
        accessToken
      ),
    onSuccess: () => {
      setName("");
      qc.invalidateQueries({ queryKey: ["terraform-projects"] });
    }
  });

  const runTf = useMutation({
    mutationFn: ({ id, command }: { id: string; command: string }) =>
      apiRequest(`/iac/terraform/projects/${id}/run`, { method: "POST", body: JSON.stringify({ command }) }, accessToken),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["terraform-projects"] })
  });

  const approveTf = useMutation({
    mutationFn: (execId: string) =>
      apiRequest(`/iac/terraform/executions/${execId}/approve`, { method: "POST" }, accessToken),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["terraform-projects"] })
  });

  const createAns = useMutation({
    mutationFn: () =>
      apiRequest(
        "/iac/ansible/inventories",
        { method: "POST", body: JSON.stringify({ name, groups: { web: ["10.0.1.10"] } }) },
        accessToken
      ),
    onSuccess: () => {
      setName("");
      qc.invalidateQueries({ queryKey: ["ansible-inventories"] });
    }
  });

  if (mode === "ansible") {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-white">Automation (Ansible)</h1>
          <p className="text-sm text-slate-400">
            Inventários e playbooks aprovados · Binário disponível: {ansQ.data?.ansible_binary_available ? "Sim" : "Não"}
          </p>
        </div>
        <div className="flex gap-3 rounded-xl border border-forge-border bg-forge-card p-5">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Nome do inventário" className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white" />
          <button type="button" disabled={!name} onClick={() => createAns.mutate()} className="rounded-lg bg-forge-electric px-4 py-2 text-sm font-semibold text-white disabled:opacity-40">
            Criar Inventário
          </button>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          {(ansQ.data?.inventories || []).map((inv) => (
            <div key={inv.id} className="rounded-xl border border-forge-border bg-forge-card p-4">
              <div className="font-semibold text-white">{inv.name}</div>
              <pre className="mt-2 font-mono text-xs text-slate-400">{JSON.stringify(inv.groups, null, 2)}</pre>
            </div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Infrastructure as Code (Terraform)</h1>
        <p className="text-sm text-slate-400">
          Execução controlada de fmt, validate, plan e apply com aprovação · Binário disponível: {tfQ.data?.terraform_binary_available ? "Sim" : "Não"}
        </p>
      </div>
      <div className="flex flex-wrap gap-3 rounded-xl border border-forge-border bg-forge-card p-5">
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Nome do projeto IaC" className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white" />
        <input value={dir} onChange={(e) => setDir(e.target.value)} placeholder="Diretório (ex.: aws)" className="rounded-lg border border-forge-border bg-forge-bg px-3 py-2 text-sm text-white" />
        <button type="button" disabled={!name} onClick={() => createTf.mutate()} className="rounded-lg bg-forge-electric px-4 py-2 text-sm font-semibold text-white disabled:opacity-40">
          Cadastrar Projeto
        </button>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {(tfQ.data?.projects || []).map((p) => (
          <div key={p.id} className="rounded-xl border border-forge-border bg-forge-card p-4">
            <div className="font-semibold text-white">{p.name} ({p.provider})</div>
            <div className="mt-1 font-mono text-xs text-slate-400">infrastructure/terraform/{p.working_dir}</div>
            <div className="mt-3 flex flex-wrap gap-2">
              {(["fmt", "validate", "plan", "apply"] as const).map((cmd) => (
                <button
                  key={cmd}
                  type="button"
                  onClick={() => runTf.mutate({ id: p.id, command: cmd })}
                  className="rounded border border-forge-border px-2.5 py-1 text-xs text-slate-200 hover:border-blue-400"
                >
                  terraform {cmd}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>

      <section className="rounded-xl border border-forge-border bg-forge-card p-5">
        <h2 className="mb-3 font-semibold text-white">Execuções Terraform</h2>
        <div className="space-y-2">
          {(tfQ.data?.executions || []).map((ex) => (
            <div key={ex.id} className="rounded border border-forge-border bg-forge-bg p-3 text-xs">
              <div className="flex items-center justify-between font-mono text-blue-300">
                <span>terraform {ex.command}</span>
                <div className="flex items-center gap-2">
                  <span>{ex.status}</span>
                  {ex.status === "awaiting_approval" && (
                    <button
                      type="button"
                      onClick={() => approveTf.mutate(ex.id)}
                      className="rounded bg-emerald-600 px-2 py-0.5 text-white"
                    >
                      Aprovar
                    </button>
                  )}
                </div>
              </div>
              <pre className="mt-1 whitespace-pre-wrap text-slate-400">{ex.output}</pre>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
