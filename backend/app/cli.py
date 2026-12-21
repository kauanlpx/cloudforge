import argparse
from datetime import datetime, timezone
import getpass
import sys

from sqlalchemy import select, update

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.core import AuditLog, RefreshToken, User


def reset_password_cli(email: str) -> int:
    normalized = email.strip().lower()
    password = getpass.getpass("Nova senha (mínimo 10 caracteres): ")
    if len(password) < 10:
        print("Erro: a senha deve ter pelo menos 10 caracteres.", file=sys.stderr)
        return 1
    confirm = getpass.getpass("Confirme a nova senha: ")
    if password != confirm:
        print("Erro: as senhas não conferem.", file=sys.stderr)
        return 1

    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == normalized))
        if not user:
            print(f"Erro: usuário '{normalized}' não encontrado.", file=sys.stderr)
            return 1

        user.password_hash = hash_password(password)
        user.failed_login_attempts = 0
        user.locked_until = None
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.add(
            AuditLog(
                actor_id=user.id,
                actor_email=user.email,
                action="cli.password_reset",
                resource_type="user",
                resource_id=user.id,
                status="success",
                details={"method": "admin_cli"},
            )
        )
        db.commit()

    print(f"Senha atualizada com sucesso para {normalized}. Sessões antigas foram revogadas.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="CloudForge Admin CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    reset_cmd = sub.add_parser("reset-password", help="Redefine a senha de um usuário local")
    reset_cmd.add_argument("--email", required=True, help="E-mail do usuário")

    args = parser.parse_args()
    if args.command == "reset-password":
        return reset_password_cli(args.email)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
