# Estratégia de Segurança — CloudForge

## 1. Princípios Fundamentais

- **Menor Privilégio (Least Privilege):** Perfis RBAC granulares e separação estrita entre `development`, `staging` e `production`.
- **Zero Credenciais no Código ou Frontend:** Segredos são referenciados via `credentials_references` (variáveis de ambiente seguras ou HashiCorp Vault) e jamais retornados em respostas da API ou gravados em logs.
- **Execução Restrita de Infraestrutura:** Nenhuma entrada do usuário é concatenada em `shell=True`. Comandos de Terraform, Ansible, Docker e Kubernetes utilizam listas de argumentos validadas (allowlists) e workspaces isolados.

## 2. Autenticação & Sessão

- **Senhas:** Hash com **Argon2id** (`argon2-cffi`), com salt aleatório por usuário e verificação de política mínima de complexidade.
- **JWT:**
  - *Access Token* de curta duração (15 min) em memória/header `Authorization: Bearer`.
  - *Refresh Token* rotacionável (7 dias), armazenado por hash no Redis/PostgreSQL para permitir revogação imediata no logout ou comprometimento.
- **Proteção contra Brute Force:** Contagem de falhas de login no Redis + bloqueio progressivo por IP/usuário.
- **Recuperação de Senha:** Tokens aleatórios armazenados apenas por hash SHA-256 com expiração de 30 minutos (`POST /api/v1/auth/forgot-password` e `/reset-password`) e revogação de refresh tokens antigos. Para ambientes locais sem SMTP, operadores podem usar a CLI administrativa (`python -m app.cli reset-password --email ...`).

## 3. Autorização (RBAC)

| Perfil | Escopo Principal |
| :--- | :--- |
| `super_admin` | Administração integral da plataforma, configurações globais e políticas |
| `administrator` | Gestão de usuários, equipes, roles e integrações |
| `devops_engineer` | Pipelines, deploys, Docker, Kubernetes, Terraform, Ansible e alertas |
| `developer` | Visualização de recursos, disparo de builds/deploys em dev/staging conforme política |
| `viewer` | Acesso somente leitura em dashboards, logs e relatórios |

## 4. Auditoria & Hardening de Rede

- **AuditLogs:** Toda mutação (login, alteração de permissão, deploy, rollback, `terraform apply`, restart de container/pod) registra ator, timestamp UTC, IP, recurso, payload sanitizado e status.
- **Cabeçalhos & Transporte:** CORS restritivo por lista explícita, proteção XSS/CSRF, rate limiting por IP/usuário via Redis, HTTPS via Nginx em produção e sanitização de logs para mascarar tokens/senhas.
