# Monitoramento e Observabilidade — CloudForge

## Stack

- **Prometheus:** Coleta métricas do backend (`/metrics`), Node Exporter (CPU/RAM/disco/rede) e cAdvisor (containers).
- **Grafana:** Visualização unificada de métricas e logs provisionados automaticamente via `monitoring/grafana/`.
- **Loki + Promtail / Alloy:** Agregação de logs estruturados com retenção configurável e mascaramento de dados sensíveis.

## Política de Dados Reais

O CloudForge consulta as URLs configuradas (`PROMETHEUS_URL`, `LOKI_URL`, `GRAFANA_URL`). Caso não estejam configuradas ou acessíveis, os endpoints retornam explicitamente `status: "unconfigured"` ou `status: "unavailable"`, sem inventar valores de CPU, RAM ou tráfego.
