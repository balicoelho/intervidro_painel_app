"""Envio de e-mails via SMTP para reset de senha."""

import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)


def send_password_reset_email(to_email: str, reset_url: str) -> None:
    """
    Envia e-mail de reset de senha.

    Configuração via variáveis de ambiente:
        SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, EMAIL_FROM
    """
    smtp_host = os.getenv("SMTP_HOST", "")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_password = os.getenv("SMTP_PASSWORD", "")
    email_from = os.getenv("EMAIL_FROM", smtp_user)

    if not smtp_host or not smtp_user or not smtp_password:
        logger.error("Configurações SMTP ausentes. E-mail não enviado.")
        raise RuntimeError("Configurações SMTP ausentes. Verifique SMTP_HOST, SMTP_USER e SMTP_PASSWORD.")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = "Redefinição de senha — Painel Intervidro"
    msg["From"] = email_from
    msg["To"] = to_email

    text_body = f"""Você solicitou a redefinição de senha do Painel Intervidro.

Clique no link abaixo para criar uma nova senha (válido por 1 hora):

{reset_url}

Se você não solicitou a redefinição, ignore este e-mail.
"""

    html_body = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="UTF-8"></head>
<body style="font-family: 'Segoe UI', sans-serif; color: #1f2937; background: #f4f7fb; padding: 32px;">
  <div style="max-width: 480px; margin: 0 auto; background: #fff; border-radius: 12px; padding: 32px; box-shadow: 0 2px 8px rgba(0,0,0,0.06);">
    <h2 style="margin: 0 0 16px; color: #0b4f6c;">Redefinição de senha</h2>
    <p style="margin: 0 0 24px; line-height: 1.6;">
      Você solicitou a redefinição de senha do <strong>Painel Intervidro</strong>.
      Clique no botão abaixo para criar uma nova senha. O link é válido por <strong>1 hora</strong>.
    </p>
    <a href="{reset_url}"
       style="display: inline-block; background: #0b4f6c; color: #fff; padding: 12px 24px;
              border-radius: 8px; text-decoration: none; font-weight: 600;">
      Redefinir minha senha
    </a>
    <p style="margin: 24px 0 0; font-size: 0.85rem; color: #6b7280;">
      Se você não solicitou a redefinição, ignore este e-mail.
    </p>
  </div>
</body>
</html>"""

    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port) as server:
                server.login(smtp_user, smtp_password)
                server.sendmail(email_from, [to_email], msg.as_string())
        else:
            with smtplib.SMTP(smtp_host, smtp_port) as server:
                server.ehlo()
                server.starttls()
                server.login(smtp_user, smtp_password)
                server.sendmail(email_from, [to_email], msg.as_string())

        logger.info("E-mail de reset enviado para %s", to_email)
    except Exception as exc:
        logger.exception("Falha ao enviar e-mail de reset para %s: %s", to_email, exc)
        raise
