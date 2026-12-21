const API_BASE = "/api/v1";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  roles: string[];
  permissions: string[];
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface IntegrationState {
  status: string;
  endpoint?: string | null;
  latency_ms?: number | null;
  detail?: string;
}

export interface DashboardOverview {
  counts: {
    applications_total: number;
    applications_running: number;
    environments_total: number;
    deployments_total: number;
    deployments_failed: number;
    incidents_active: number;
  };
  infrastructure_metrics: {
    status: string;
    cpu_percent: number | null;
    memory_percent: number | null;
    disk_percent: number | null;
    http_requests_total?: number | null;
  };
  integrations: Record<string, IntegrationState>;
  recent_operations: Array<{
    id: string;
    actor_email: string;
    action: string;
    resource_type: string;
    resource_id: string;
    status: string;
    created_at: string;
  }>;
}

export interface EnvironmentItem {
  id: string;
  name: string;
  slug: string;
  requires_approval: boolean;
  cpu_quota: string;
  memory_quota: string;
}

export interface ApplicationItem {
  id: string;
  name: string;
  description: string;
  git_repo: string;
  branch: string;
  language: string;
  dockerfile_path: string;
  environment_id: string;
  status: string;
  current_version: string;
  container_name?: string;
  runtime_url?: string;
  created_at: string;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    let message = `Erro HTTP ${res.status}`;
    if (typeof body.detail === "string") {
      message = body.detail;
    } else if (Array.isArray(body.detail) && body.detail.length > 0) {
      message = body.detail
        .map((item: { msg?: string }) => item?.msg || JSON.stringify(item))
        .join("; ");
    }
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}
