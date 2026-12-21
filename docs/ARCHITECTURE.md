# Arquitetura do CloudForge

## 1. Visão Geral

O **CloudForge** adota uma arquitetura modular orientada a serviços, separando interface web, API REST/WebSocket, workers assíncronos de automação, persistência transacional/cache e stack de observabilidade. Todas as integrações externas (Docker Engine via proxy restrito, Kubernetes API, Terraform, Ansible, Prometheus, Loki, GitHub, Vault) são mediadas pelo backend com validação RBAC, auditoria e isolamento de credenciais.

## 2. Diagrama de Componentes

```mermaid
flowchart TB
    User["Usuário / Engenheiro DevOps"] --> Nginx["Nginx Reverse Proxy / TLS"]
    Nginx --> FE["Frontend SPA\n(React + TS + Vite + Tailwind)"]
    Nginx --> API["Backend API\n(FastAPI + Pydantic + RBAC + WS)"]

    API --> PG["PostgreSQL 16\n(Estado, Usuários, Auditoria)"]
    API --> Redis["Redis 7\n(Cache, Rate Limit, Filas, Pub/Sub)"]
    Redis --> Worker["Worker Assíncrono\n(Pipelines, Terraform, Ansible, Trivy)"]

    API --> DockerProxy["Docker Socket Proxy\n(Leitura/Operações Permitidas)"]
    API --> K8s["Kubernetes API\n(ServiceAccount RBAC Mínimo)"]
    Worker --> DockerProxy
    Worker --> K8s
    Worker --> TF["Terraform Runner\n(Sandbox Workspace)"]
    Worker --> Ansible["Ansible Runner\n(Playbooks Aprovados)"]
    Worker --> Trivy["Trivy / Bandit\n(DevSecOps Scans)"]

    API --> Prom["Prometheus\n(Métricas)"]
    API --> Loki["Loki\n(Logs Centralizados)"]
    Prom --> NodeExp["Node Exporter / cAdvisor"]
    Alloy["Promtail / Grafana Alloy"] --> Loki
    Grafana["Grafana"] --> Prom
    Grafana --> Loki
    API --> Vault["Secret Manager / Vault"]
```

## 3. Fluxo de Comunicação entre Serviços

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Engenheiro DevOps
    participant FE as Frontend (React)
    participant API as FastAPI Backend
    participant RBAC as Guardiao RBAC & Auditoria
    participant PG as PostgreSQL
    participant Q as Redis Queue
    participant W as Worker
    participant K8s as K8s / Docker / Terraform
    participant Obs as Prometheus / Loki

    Dev->>FE: Solicita deploy / pipeline / ação
    FE->>API: HTTPS + Bearer JWT (Access Token)
    API->>RBAC: Valida token, escopo do ambiente e permissão
    RBAC->>PG: Registra AuditLog (pendente/autorizado)
    API->>Q: Enfileira tarefa assíncrona (job_id)
    API-->>FE: HTTP 202 Accepted (job_id)
    FE->>API: WebSocket /ws/events (subscribe job_id)
    W->>Q: Consome job_id
    W->>K8s: Executa ação validada (sem shell arbitrário)
    W->>Obs: Envia logs estruturados e métricas
    W->>PG: Atualiza estado do Deploy/Pipeline
    W->>Q: Publica evento no Redis Pub/Sub
    Q-->>API: Encaminha atualização em tempo real
    API-->>FE: Frame WebSocket com progresso e logs
```

## 4. Decisões Arquiteturais

1. **Zero acesso direto do frontend à infraestrutura:** O frontend comunica-se exclusivamente via API REST/WebSocket autenticada. O Docker socket nunca é montado no container do backend principal sem proxy de filtragem ou validação estrita.
2. **Execução assíncrona por filas:** Pipelines CI/CD, `terraform plan/apply`, playbooks Ansible e varreduras Trivy rodam em workers isolados via Redis, evitando bloqueio do event loop HTTP.
3. **Transparência de dados reais:** Endpoints de métricas/containers/clusters reportam explicitamente `status: "unconfigured"` ou `status: "unavailable"` quando o serviço externo não está conectado, sem simular métricas fictícias.
4. **Aprovação explícita para ações destrutivas/produção:** Alterações em `Production` e `terraform apply` com destruição de recursos exigem etapa de aprovação registrada em banco e auditada.
