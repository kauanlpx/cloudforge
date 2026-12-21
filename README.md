# CloudForge

Plataforma empresarial de gerenciamento, automação e observabilidade de infraestrutura DevOps, projetada para centralizar aplicações, ambientes, pipelines CI/CD, containers Docker, clusters Kubernetes, Terraform, Ansible, DevSecOps, métricas, logs e incidentes.

## Objetivo

Fornecer uma plataforma única, modular e auditável para equipes de Engenharia de Software, DevOps e SRE operarem ciclos completos de entrega e confiabilidade com controle de acesso granular (RBAC) e observabilidade baseada em integrações reais.

## Stack Tecnológica

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Shadcn/UI, Recharts, React Router, TanStack Query
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, Argon2id, JWT, WebSockets
- **Dados & Filas:** PostgreSQL 16, Redis 7
- **Infraestrutura & Automação:** Docker, Docker Compose, Kubernetes, Helm, Terraform, Ansible, Nginx
- **Observabilidade:** Prometheus, Grafana (dashboards e datasources pré-provisionados), Node Exporter, Loki e Promtail
- **DevSecOps & CI/CD:** GitHub Actions, Trivy, Bandit, Dependabot, integração com Vault/Secrets

## Status de Implementação

- [x] **Etapa 1 — Planejamento:** Arquitetura, diagramas Mermaid, modelo de dados (22 entidades), estratégia de segurança, plano de etapas e dependências.
- [x] **Etapa 2 — Fundação:** Backend FastAPI + PostgreSQL 16 + Redis 7 + Argon2id/JWT/RBAC + Worker + Docker Compose.
- [x] **Etapas 3 a 8 — Módulos Operacionais:** Dashboard com Recharts e WebSockets, Aplicações/Deploys/Rollback, Ambientes, Pipelines CI/CD, Docker Proxy, Kubernetes, Terraform/Ansible, Prometheus/Loki/Alertas/Incidentes, DevSecOps (Bandit/Trivy policy) e RBAC/Usuários.
- [x] **Etapa 9 — Produção (Local Docker & E2E):** Worker sincronizado com PostgreSQL, regras de alerta Prometheus, scripts de backup (`scripts/backup_postgres.ps1` / `.sh`), verificação automatizada (`scripts/verify_stack.ps1`) e validação ponta a ponta no navegador (`http://127.0.0.1:8080`).

## Estrutura do Repositório

```text
cloudforge/
├── frontend/                  # SPA React + TypeScript + Vite + Tailwind
├── backend/                   # API FastAPI + SQLAlchemy + Alembic + RBAC
├── worker/                    # Workers assíncronos (Redis/arq) para pipelines e scans
├── infrastructure/
│   ├── docker/                # Dockerfiles endurecidos (multi-stage, non-root)
│   ├── kubernetes/            # Manifests K8s com RBAC mínimo
│   ├── helm/                  # Helm charts do CloudForge
│   ├── terraform/             # Módulos IaC (AWS/Azure)
│   └── ansible/               # Inventários e playbooks aprovados
├── monitoring/
│   ├── prometheus/            # Scrape configs e alert rules
│   ├── grafana/               # Provisioning de datasources e dashboards
│   └── loki/                  # Configuração de retenção e Alloy/Promtail
├── security/                  # Políticas Trivy, Bandit e secret scanning
├── tests/                     # Testes ponta a ponta e validação de infraestrutura
├── docs/                      # Documentação técnica e diagramas Mermaid
├── scripts/                   # Scripts de inicialização, backup e verificação
├── .github/workflows/         # CI/CD do próprio CloudForge
├── docker-compose.yml
├── .env.example
└── README.md
```

## Execução Local (Etapa 2+)

Consulte [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) para instruções detalhadas de inicialização local com Docker Compose ou execução direta do backend e frontend.

## Documentação Técnica

- [Arquitetura](docs/ARCHITECTURE.md)
- [Banco de Dados](docs/DATABASE.md)
- [API REST & WebSockets](docs/API.md)
- [Segurança & RBAC](docs/SECURITY.md)
- [CI/CD](docs/CI-CD.md)
- [Monitoramento & Logs](docs/MONITORING.md)
- [Implantação](docs/DEPLOYMENT.md)
- [Recuperação de Desastres](docs/DISASTER-RECOVERY.md)
