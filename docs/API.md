# API REST & WebSockets — CloudForge

A documentação interativa OpenAPI fica disponível automaticamente em `/docs` (Swagger UI) e `/redoc` quando o backend está em execução.

## Prefixo Base

`/api/v1`

## Endpoints Principais (Fundação)

| Método | Rota | Autenticação | Descrição |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Pública | Saúde da API e conectividade real com PostgreSQL/Redis |
| `POST` | `/api/v1/auth/bootstrap` | Somente 1º usuário | Cria o primeiro `super_admin` quando o banco está vazio |
| `POST` | `/api/v1/auth/login` | Pública | Autentica usuário com Argon2id e retorna JWT Access + Refresh |
| `POST` | `/api/v1/auth/refresh` | Refresh Token | Rotaciona par de tokens JWT |
| `POST` | `/api/v1/auth/logout` | Bearer JWT | Registra logout e invalida refresh token |
| `POST` | `/api/v1/auth/forgot-password` | Pública | Gera token de recuperação (envia por SMTP se configurado) |
| `POST` | `/api/v1/auth/reset-password` | Token de reset | Redefine senha e revoga sessões antigas |
| `GET` | `/api/v1/auth/me` | Bearer JWT | Retorna perfil e permissões RBAC do usuário autenticado |
| `GET` | `/api/v1/dashboard/overview` | Bearer JWT | Contagens reais do banco e status real de integrações |
| `WS` | `/api/v1/ws/events?token=...` | JWT | Canal em tempo real para eventos de pipeline, deploy e alertas |
