# Implantação — CloudForge

## 1. Execução Local com Docker Compose

```bash
cp .env.example .env
# Edite .env com JWT_SECRET_KEY e POSTGRES_PASSWORD fortes
docker compose up -d --build
```

## 2. Execução Local Direta (Backend + Frontend)

### Backend (Python 3.12)
```bash
cd backend
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend (Node 20+)
```bash
cd frontend
npm install
npm run dev
```

## 3. Implantação Kubernetes & Cloud

Os manifests Kubernetes com RBAC mínimo, Helm charts e módulos Terraform (AWS/Azure) residem em `infrastructure/` e são evoluídos nas etapas de Infraestrutura e Produção.
