# CI/CD — CloudForge

## Fluxo de Pipeline para Aplicações Gerenciadas e para o Próprio CloudForge

```mermaid
flowchart LR
    Push["Push / PR GitHub"] --> Lint["Lint & Typecheck\n(Ruff, Mypy, ESLint, TSC)"]
    Lint --> Tests["Testes Automatizados\n(Pytest + Vitest)"]
    Tests --> Sec["Análise Estática & Segredos\n(Bandit + Secret Scan)"]
    Sec --> Build["Docker Build\n(Imagens Multi-Stage)"]
    Build --> Trivy["Trivy Vulnerability Scan\n(Bloqueia CRITICAL/HIGH)"]
    Trivy --> PushReg["Push para Registry"]
    PushReg --> Staging["Deploy Automático: Staging"]
    Staging --> Health["Health Check"]
    Health --> Gate{"Aprovação Manual\nProdução"}
    Gate -->|Aprovado| Prod["Deploy: Production"]
    Prod --> Verify["Verificação Pós-Deploy"]
    Verify -->|Falha| Rollback["Rollback Automático"]
```

As políticas de bloqueio por severidade ficam versionadas no diretório `security/` e os workflows em `.github/workflows/`.
