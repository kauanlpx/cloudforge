from email.message import EmailMessage
import smtplib

from app.core.config import get_settings


def send_reset_email(to_email: str, reset_token: str) -> bool:
    settings = get_settings()
    if not settings.smtp_host.strip():
        return False

    msg = EmailMessage()
    msg["Subject"] = "CloudForge — Recuperação de senha"
    msg["From"] = settings.smtp_from or settings.smtp_user or "noreply@cloudforge.local"
    msg["To"] = to_email
    msg.set_content(
        f"Você solicitou a recuperação de senha no CloudForge.\n\n"
        f"Token de redefinição (válido por 30 minutos):\n{reset_token}\n\n"
        f"Acesse {settings.app_public_url} e utilize a opção 'Já tenho um token de redefinição'.\n"
        f"Se você não solicitou, ignore este e-mail."
    )

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        server.starttls()
        if settings.smtp_user and settings.smtp_password:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)
    return True
