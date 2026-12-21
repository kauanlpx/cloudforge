from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import Environment, Permission, Role

DEFAULT_PERMISSIONS = [
    ("dashboard:read", "Visualizar indicadores e status da plataforma"),
    ("applications:read", "Listar e visualizar aplicações"),
    ("applications:write", "Cadastrar, editar e suspender aplicações"),
    ("deployments:execute", "Executar deploys em ambientes não produtivos"),
    ("deployments:approve_prod", "Aprovar e executar deploys/rollbacks em produção"),
    ("environments:read", "Visualizar ambientes e variáveis não sensíveis"),
    ("environments:write", "Gerenciar ambientes e políticas"),
    ("infra:read", "Visualizar Docker, Kubernetes, Terraform e Ansible"),
    ("infra:execute", "Executar ações operacionais em infraestrutura"),
    ("security:read", "Visualizar vulnerabilidades e auditoria"),
    ("users:manage", "Gerenciar usuários, equipes e permissões RBAC"),
]

ROLE_MATRIX = {
    "super_admin": [p[0] for p in DEFAULT_PERMISSIONS],
    "administrator": [
        "dashboard:read",
        "applications:read",
        "applications:write",
        "environments:read",
        "environments:write",
        "infra:read",
        "security:read",
        "users:manage",
    ],
    "devops_engineer": [
        "dashboard:read",
        "applications:read",
        "applications:write",
        "deployments:execute",
        "deployments:approve_prod",
        "environments:read",
        "environments:write",
        "infra:read",
        "infra:execute",
        "security:read",
    ],
    "developer": [
        "dashboard:read",
        "applications:read",
        "applications:write",
        "deployments:execute",
        "environments:read",
        "infra:read",
    ],
    "viewer": [
        "dashboard:read",
        "applications:read",
        "environments:read",
        "infra:read",
    ],
}

DEFAULT_ENVIRONMENTS = [
    {"name": "Development", "slug": "development", "requires_approval": False},
    {"name": "Staging", "slug": "staging", "requires_approval": False},
    {"name": "Production", "slug": "production", "requires_approval": True},
]


def seed_defaults(db: Session) -> None:
    perm_map: dict[str, Permission] = {}
    for code, desc in DEFAULT_PERMISSIONS:
        perm = db.scalar(select(Permission).where(Permission.code == code))
        if not perm:
            perm = Permission(code=code, description=desc)
            db.add(perm)
            db.flush()
        perm_map[code] = perm

    for role_name, perm_codes in ROLE_MATRIX.items():
        role = db.scalar(select(Role).where(Role.name == role_name))
        if not role:
            role = Role(name=role_name, description=f"Perfil padrão {role_name}")
            db.add(role)
            db.flush()
        role.permissions = [perm_map[code] for code in perm_codes]

    for env_data in DEFAULT_ENVIRONMENTS:
        env = db.scalar(select(Environment).where(Environment.slug == env_data["slug"]))
        if not env:
            db.add(Environment(**env_data))

    db.commit()
