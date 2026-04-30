"""Logica de negocio do webhook de atualizacao de etapa de producao."""

from __future__ import annotations

import asyncio
from datetime import datetime
import logging
import os
import re
import secrets
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

from db.engine import AsyncSessionLocal
from db.models import PesquisaSatisfacao
from dashboards.programacao.src.api_client import OmieAPIClient
from sqlalchemy.exc import IntegrityError

logger = logging.getLogger(__name__)

ETAPA_NOTIFICAR = "10"
ETAPA_PESQUISA = "80"
PESQUISA_EMAIL_TESTE = "balicoelho@gmail.com"


def _omie_client() -> OmieAPIClient:
    app_key = os.getenv("OMIE_APP_KEY", "").strip()
    app_secret = os.getenv("OMIE_APP_SECRET", "").strip()
    if not app_key or not app_secret:
        raise RuntimeError("OMIE_APP_KEY e OMIE_APP_SECRET sao obrigatorios.")
    return OmieAPIClient(app_key, app_secret)


def extrair_pedido_venda(obs: str) -> str | None:
    match = re.search(r"pedido\s+de\s+venda\s+n[°oº]?\s*(\d+)", obs, re.IGNORECASE)
    if match:
        return match.group(1)
    match = re.search(r"\bpedido(?:\s+de\s+venda)?(?:\s*[^\d]{0,18})?(\d{3,})(?!\d)", obs, re.IGNORECASE)
    return match.group(1) if match else None


def consultar_ordem_producao(client: OmieAPIClient, n_cod_op: int) -> dict[str, Any]:
    return client.call(
        endpoint="produtos/op",
        call="ConsultarOrdemProducao",
        params={"cCodIntOP": "", "nCodOP": n_cod_op},
    )


def consultar_pedido(client: OmieAPIClient, numero_pedido: int) -> dict[str, Any]:
    return client.call(
        endpoint="produtos/pedido",
        call="ConsultarPedido",
        params={"numero_pedido": numero_pedido},
    )


def consultar_cliente(client: OmieAPIClient, codigo_cliente: int) -> dict[str, Any]:
    return client.call(
        endpoint="geral/clientes",
        call="ConsultarCliente",
        params={"codigo_cliente_omie": codigo_cliente, "codigo_cliente_integracao": ""},
    )


def _smtp_config() -> tuple[str, int, str, str, str]:
    smtp_host = os.getenv("WEBHOOK_SMTP_HOST", "")
    smtp_port = int(os.getenv("WEBHOOK_SMTP_PORT", "587"))
    smtp_user = os.getenv("WEBHOOK_SMTP_USER", "")
    smtp_password = os.getenv("WEBHOOK_SMTP_PASSWORD", "").strip()
    email_from = os.getenv("WEBHOOK_EMAIL_FROM", smtp_user)

    if not smtp_host or not smtp_user or not smtp_password:
        raise RuntimeError(
            "Configuracoes SMTP do webhook ausentes. "
            "Verifique WEBHOOK_SMTP_HOST, WEBHOOK_SMTP_USER e WEBHOOK_SMTP_PASSWORD."
        )

    return smtp_host, smtp_port, smtp_user, smtp_password, email_from


def _enviar_email(email_to: str, msg: MIMEMultipart) -> None:
    smtp_host, smtp_port, smtp_user, smtp_password, email_from = _smtp_config()
    msg["From"] = email_from
    msg["To"] = email_to

    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port) as server:
            server.login(smtp_user, smtp_password)
            server.sendmail(email_from, [email_to], msg.as_string())
    else:
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.ehlo()
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.sendmail(email_from, [email_to], msg.as_string())


def enviar_email_etapa(
    *,
    c_num_op: str,
    pedido_venda: str | None,
    nome_cliente: str,
    data_entrega: str,
) -> None:
    email_to = os.getenv("WEBHOOK_EMAIL_TO", "izabela.ponciano@intervidro.com.br")
    nome_exibir = nome_cliente if nome_cliente else "prezado(a)"
    pedido_exibir = pedido_venda or "N/A"
    data_exibir = data_entrega or "A confirmar"

    html_body = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"></head>
<body style="margin:0;padding:0;background-color:#edf2f7;font-family:Arial,Helvetica,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#edf2f7;padding:40px 16px;">
  <tr><td align="center">
    <table width="520" cellpadding="0" cellspacing="0" border="0" style="background:#ffffff;border-radius:8px;overflow:hidden;">
      <tr><td style="background:#0d2e4e;padding:26px 36px;"><span style="color:#ffffff;font-size:22px;font-weight:bold;letter-spacing:4px;">INTERVIDRO</span></td></tr>
      <tr><td style="padding:36px 36px 28px;">
        <p style="margin:0 0 8px;font-size:16px;color:#1a1a2e;">Ola, <strong style="color:#0d2e4e;">{nome_exibir}</strong></p>
        <p style="margin:0 0 28px;font-size:15px;color:#4a5568;line-height:1.7;">Gostariamos de informar que o seu pedido foi enviado para producao e ja esta sendo preparado pela nossa equipe.</p>
        <table width="100%" cellpadding="0" cellspacing="0" border="0" style="border-left:4px solid #0d2e4e;background:#f7fafc;border-radius:0 6px 6px 0;">
          <tr><td style="padding:14px 20px;border-bottom:1px solid #e2e8f0;"><span style="display:block;font-size:10px;color:#718096;text-transform:uppercase;letter-spacing:1px;">Pedido</span><span style="font-size:16px;color:#0d2e4e;font-weight:bold;">{pedido_exibir}</span></td></tr>
          <tr><td style="padding:14px 20px;border-bottom:1px solid #e2e8f0;"><span style="display:block;font-size:10px;color:#718096;text-transform:uppercase;letter-spacing:1px;">Ordem de Producao</span><span style="font-size:16px;color:#0d2e4e;font-weight:bold;">{c_num_op}</span></td></tr>
          <tr><td style="padding:14px 20px;"><span style="display:block;font-size:10px;color:#718096;text-transform:uppercase;letter-spacing:1px;">Previsao de Entrega</span><span style="font-size:16px;color:#0d2e4e;font-weight:bold;">{data_exibir}</span></td></tr>
        </table>
        <p style="margin:28px 0 0;font-size:14px;color:#4a5568;line-height:1.7;">Em caso de duvidas, entre em contato com nosso time comercial.</p>
        <p style="margin:20px 0 0;font-size:15px;color:#1a1a2e;">Atenciosamente,<br><strong>Equipe INTERVIDRO</strong></p>
      </td></tr>
      <tr><td style="background:#f7fafc;border-top:1px solid #e2e8f0;padding:16px 36px;text-align:center;"><span style="font-size:11px;color:#a0aec0;">Este e um e-mail automatico. Por favor, nao responda diretamente a esta mensagem.</span></td></tr>
    </table>
  </td></tr>
</table>
</body>
</html>"""

    text_body = (
        f"Ola, {nome_exibir}\n\n"
        "Seu pedido foi enviado para producao.\n\n"
        f"Pedido: {pedido_exibir}\n"
        f"Ordem de Producao: {c_num_op}\n"
        f"Previsao de Entrega: {data_exibir}\n\n"
        "Atenciosamente,\nEquipe INTERVIDRO\n"
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"INTERVIDRO - Seu pedido {pedido_exibir} entrou em producao"
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    _enviar_email(email_to, msg)
    logger.info("E-mail de producao enviado para %s (OP %s)", email_to, c_num_op)


def enviar_email_pesquisa(
    *,
    nome_cliente: str,
    pedido_venda: str | None,
    survey_url: str,
    email_to: str,
) -> None:
    nome_exibir = nome_cliente or "prezado(a) cliente"
    pedido_exibir = pedido_venda or "N/A"
    score_buttons = "".join(
        f'<a href="{survey_url}?nota={nota}" style="display:inline-block;width:38px;height:38px;line-height:38px;margin:4px;border-radius:999px;background:{_cor_nota(nota)};color:#ffffff;text-decoration:none;font-weight:bold;text-align:center;">{nota}</a>'
        for nota in range(1, 11)
    )

    html_body = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"></head>
<body style="margin:0;padding:0;background-color:#edf2f7;font-family:Arial,Helvetica,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#edf2f7;padding:40px 16px;">
  <tr><td align="center">
    <table width="560" cellpadding="0" cellspacing="0" border="0" style="background:#ffffff;border-radius:8px;overflow:hidden;">
      <tr><td style="background:#0d2e4e;padding:26px 36px;"><span style="color:#ffffff;font-size:22px;font-weight:bold;letter-spacing:4px;">INTERVIDRO</span></td></tr>
      <tr><td style="padding:34px 36px 30px;">
        <p style="margin:0 0 8px;font-size:16px;color:#1a1a2e;">Ola, <strong style="color:#0d2e4e;">{nome_exibir}</strong></p>
        <p style="margin:0 0 22px;font-size:15px;color:#4a5568;line-height:1.7;">Seu pedido <strong>{pedido_exibir}</strong> foi entregue. Queremos saber como foi sua experiencia com a Intervidro.</p>
        <p style="margin:0 0 12px;font-size:15px;color:#1a1a2e;font-weight:bold;">De 1 a 10, qual nota voce daria?</p>
        <div style="margin:0 0 26px;">{score_buttons}</div>
        <table cellpadding="0" cellspacing="0" border="0"><tr><td style="background:#0d2e4e;border-radius:6px;"><a href="{survey_url}" style="display:inline-block;padding:14px 22px;color:#ffffff;text-decoration:none;font-size:15px;font-weight:bold;">Responder pesquisa</a></td></tr></table>
        <p style="margin:28px 0 0;font-size:12px;color:#718096;line-height:1.5;">Esta pesquisa leva menos de um minuto.</p>
      </td></tr>
    </table>
  </td></tr>
</table>
</body>
</html>"""

    text_body = (
        f"Ola, {nome_exibir}\n\n"
        f"Seu pedido {pedido_exibir} foi entregue.\n"
        f"Responda nossa pesquisa de satisfacao: {survey_url}\n\n"
        "Obrigado,\nEquipe INTERVIDRO\n"
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"INTERVIDRO - Pesquisa de satisfacao do pedido {pedido_exibir}"
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    _enviar_email(email_to, msg)
    logger.info("E-mail de pesquisa enviado para %s (pedido %s)", email_to, pedido_exibir)


def _cor_nota(nota: int) -> str:
    if nota <= 3:
        return "#dc2626"
    if nota <= 6:
        return "#f97316"
    if nota <= 8:
        return "#eab308"
    return "#16a34a"


def _dados_cliente_do_pedido(client: OmieAPIClient, pedido_venda: str | None) -> tuple[str, str | None]:
    if not pedido_venda:
        return "", None

    try:
        pedido = consultar_pedido(client, int(pedido_venda))
        cab = pedido.get("pedido_venda_produto", {}).get("cabecalho", {})
        codigo_cliente = cab.get("codigo_cliente")
        if not codigo_cliente:
            return "", None
        cliente = consultar_cliente(client, int(codigo_cliente))
        nome = (cliente.get("nome_fantasia") or cliente.get("razao_social") or "").strip()
        email = (cliente.get("email") or "").strip() or None
        return nome, email
    except Exception:
        logger.warning("Falha ao consultar dados do pedido/cliente %s", pedido_venda, exc_info=True)
        return "", None


async def _salvar_pesquisa(
    *,
    token: str,
    n_cod_op: int,
    c_num_op: str,
    pedido_venda: str | None,
    nome_cliente: str,
    email_cliente: str | None,
    email_to: str,
) -> None:
    async with AsyncSessionLocal() as db:
        db.add(
            PesquisaSatisfacao(
                token=token,
                n_cod_op=str(n_cod_op),
                c_num_op=c_num_op,
                pedido_venda=pedido_venda,
                nome_cliente=nome_cliente or None,
                email_cliente=email_cliente,
                email_enviado_para=email_to,
                enviado_em=datetime.utcnow(),
                status="pendente",
            )
        )
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            logger.info("Pesquisa ja existente para OP %s; ignorando novo envio.", n_cod_op)
            raise


def _processar_pesquisa_entrega(
    *,
    client: OmieAPIClient,
    n_cod_op: int,
    c_num_op: str,
    pedido_venda: str | None,
) -> str | None:
    nome_cliente, email_cliente = _dados_cliente_do_pedido(client, pedido_venda)
    token = secrets.token_hex(32)
    base_url = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
    survey_url = f"{base_url}/pesquisa/{token}"

    # Fase de teste: enviar sempre para o e-mail fixo.
    email_to = PESQUISA_EMAIL_TESTE
    # Producao futura:
    # email_to = email_cliente or os.getenv("WEBHOOK_EMAIL_TO", PESQUISA_EMAIL_TESTE)

    try:
        asyncio.run(
            _salvar_pesquisa(
                token=token,
                n_cod_op=n_cod_op,
                c_num_op=c_num_op,
                pedido_venda=pedido_venda,
                nome_cliente=nome_cliente,
                email_cliente=email_cliente,
                email_to=email_to,
            )
        )
    except IntegrityError:
        return pedido_venda

    enviar_email_pesquisa(
        nome_cliente=nome_cliente,
        pedido_venda=pedido_venda,
        survey_url=survey_url,
        email_to=email_to,
    )
    return pedido_venda


def _dados_basicos_evento(client: OmieAPIClient, n_cod_op: int) -> tuple[dict[str, Any], str | None, str]:
    op = consultar_ordem_producao(client, n_cod_op)
    obs = op.get("observacoes", {}).get("cObs", "") or ""
    data_entrega = (
        op.get("infAdicionais", {}).get("dDtConclusao", "")
        or op.get("identificacao", {}).get("dDtPrevisao", "")
    )
    return op, extrair_pedido_venda(obs), data_entrega


def processar_evento_producao(
    n_cod_op: int,
    c_etapa: str,
    c_num_op: str,
    n_cod_prod: int | None,
) -> str | None:
    """Orquestracao sincrona executada em thread pool."""
    if c_etapa not in {ETAPA_NOTIFICAR, ETAPA_PESQUISA}:
        logger.info("OP %s etapa %s ignorada (sem acao)", n_cod_op, c_etapa)
        return None

    client = _omie_client()

    try:
        _op, pedido_venda, data_entrega = _dados_basicos_evento(client, n_cod_op)
    except Exception:
        logger.exception("Erro ao consultar OP %s no Omie", n_cod_op)
        raise

    if pedido_venda is None:
        logger.warning("Pedido de venda nao encontrado nas observacoes da OP %s", n_cod_op)

    if c_etapa == ETAPA_PESQUISA:
        return _processar_pesquisa_entrega(
            client=client,
            n_cod_op=n_cod_op,
            c_num_op=c_num_op,
            pedido_venda=pedido_venda,
        )

    nome_cliente, _email_cliente = _dados_cliente_do_pedido(client, pedido_venda)
    enviar_email_etapa(
        c_num_op=c_num_op,
        pedido_venda=pedido_venda,
        nome_cliente=nome_cliente,
        data_entrega=data_entrega,
    )
    return pedido_venda
