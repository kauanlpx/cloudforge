# Recuperação de Desastres (DR) — CloudForge

## Objetivos de Recuperação

- **RPO (Recovery Point Objective):** 15 minutos para banco PostgreSQL em produção (snapshots + WAL archiving).
- **RTO (Recovery Time Objective):** 30 minutos para restauração completa de API, banco e worker via Terraform/Helm.

## Procedimentos

1. **Backup Automatizado:** `pg_dump` criptografado agendado + backup de states Terraform com versionamento habilitado.
2. **Rollback de Aplicação:** Reversão para a última tag de imagem validada no registry via módulo de deployments.
3. **Rotação de Emergência:** Invalidação de tokens JWT rotacionando `JWT_SECRET_KEY` e revogação de segredos no Vault.
