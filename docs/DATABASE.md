# Modelo de Banco de Dados — CloudForge

O banco principal é **PostgreSQL 16**, gerenciado via **SQLAlchemy 2.0** e migrations versionadas com **Alembic**.

## Diagrama Entidade-Relacionamento (Núcleo)

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : possui
    ROLES ||--o{ USER_ROLES : atribuida
    ROLES ||--o{ ROLE_PERMISSIONS : contem
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : referencia
    TEAMS ||--o{ TEAM_MEMBERS : agrupa
    USERS ||--o{ TEAM_MEMBERS : participa

    ENVIRONMENTS ||--o{ APPLICATIONS : hospeda
    APPLICATIONS ||--o{ DEPLOYMENTS : gera
    APPLICATIONS ||--o{ PIPELINES : possui
    PIPELINES ||--o{ PIPELINE_EXECUTIONS : executa

    ENVIRONMENTS ||--o{ MONITORING_ALERTS : monitora
    APPLICATIONS ||--o{ INCIDENTS : sofre
    INCIDENTS ||--o{ MONITORING_ALERTS : relaciona

    USERS ||--o{ AUDIT_LOGS : gera
    USERS ||--o{ NOTIFICATIONS : recebe
```

## Entidades Planejadas (22 Tabelas)

1. `users`: Identidade, e-mail único, hash Argon2id, status ativo, bloqueio por brute-force (`failed_login_attempts`, `locked_until`).
2. `roles`: Perfis padrão (`super_admin`, `administrator`, `devops_engineer`, `developer`, `viewer`).
3. `permissions`: Permissões granulares no formato `recurso:acao` (ex.: `deployments:approve_prod`).
4. `teams`: Equipes organizacionais e vínculo N:N com usuários e aplicações.
5. `applications`: Nome, slug único, repositório Git, branch, linguagem, caminho do Dockerfile, ambiente padrão, status e versão atual.
6. `environments`: `development`, `staging`, `production` com políticas de aprovação e variáveis encriptadas por referência.
7. `deployments`: Histórico de implantações, versão/commit SHA, status, rollback target e autor.
8. `pipelines`: Definição de pipeline por aplicação e triggers.
9. `pipeline_executions`: Execuções individuais com etapas, duração, status, aprovação manual e referência de logs.
10. `docker_containers`: Inventário sincronizado com o Docker Engine (sem expor socket ao cliente).
11. `kubernetes_clusters`: Referência de clusters, endpoints, namespace padrão e status de conectividade.
12. `infrastructure_projects`: Projetos Terraform cadastrados, caminho seguro no workspace e backend de state.
13. `terraform_executions`: Histórico de `fmt`, `validate`, `plan`, resumo de diff, aprovação e `apply`.
14. `ansible_inventories`: Inventários e grupos de hosts gerenciados.
15. `ansible_executions`: Execuções de playbooks aprovados, agendamentos e logs.
16. `monitoring_alerts`: Regras de alerta (CPU, RAM, disco, latência, pods) e estado atual.
17. `incidents`: Título, severidade, status (`open`, `investigating`, `mitigating`, `resolved`, `closed`), causa raiz e solução.
18. `notifications`: Fila e histórico de notificações por usuário/canal (e-mail, webhook, in-app).
19. `audit_logs`: Registro imutável (append-only) de toda operação privilegiada, IP, ator, recurso e resultado.
20. `security_scans`: Resultados de Trivy, Bandit e secret scans com contagem por severidade.
21. `integrations`: Status e configuração não-secreta de conectores (GitHub, Prometheus, Loki, Grafana, Vault).
22. `credentials_references`: Ponteiros para segredos (ex.: chave no Vault ou variável de ambiente), nunca armazenando segredos em texto claro.

## Estratégia de Migrations

- Toda alteração de schema passa por `alembic revision --autogenerate -m "..."` e revisão manual.
- Constraints explícitas (`UNIQUE`, `FOREIGN KEY` com `ON DELETE RESTRICT/CASCADE` adequados, índices compostos por `(environment_id, created_at)`).
