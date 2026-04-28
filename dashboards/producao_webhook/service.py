"""Lógica de negócio do webhook de atualização de etapa de produção."""

from __future__ import annotations

import logging
import os
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

from dashboards.programacao.src.api_client import OmieAPIClient

logger = logging.getLogger(__name__)

# Só envia e-mail quando a OP é criada (enviada para produção)
ETAPA_NOTIFICAR = "10"


def _omie_client() -> OmieAPIClient:
    app_key = os.getenv("OMIE_APP_KEY", "").strip()
    app_secret = os.getenv("OMIE_APP_SECRET", "").strip()
    if not app_key or not app_secret:
        raise RuntimeError("OMIE_APP_KEY e OMIE_APP_SECRET são obrigatórios.")
    return OmieAPIClient(app_key, app_secret)


def extrair_pedido_venda(obs: str) -> str | None:
    m = re.search(r"pedido\s+de\s+venda\s+n[°oº]?\s*(\d+)", obs, re.IGNORECASE)
    return m.group(1) if m else None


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


def enviar_email_etapa(
    *,
    c_num_op: str,
    pedido_venda: str | None,
    nome_cliente: str,
    data_entrega: str,
) -> None:
    smtp_host = os.getenv("WEBHOOK_SMTP_HOST", "")
    smtp_port = int(os.getenv("WEBHOOK_SMTP_PORT", "587"))
    smtp_user = os.getenv("WEBHOOK_SMTP_USER", "")
    smtp_password = os.getenv("WEBHOOK_SMTP_PASSWORD", "").strip()
    email_from = os.getenv("WEBHOOK_EMAIL_FROM", smtp_user)
    email_to = os.getenv("WEBHOOK_EMAIL_TO", "izabela.ponciano@intervidro.com.br")

    if not smtp_host or not smtp_user or not smtp_password:
        raise RuntimeError(
            "Configuracoes SMTP do webhook ausentes. "
            "Verifique WEBHOOK_SMTP_HOST, WEBHOOK_SMTP_USER e WEBHOOK_SMTP_PASSWORD."
        )

    saudacao = f"Ola, {nome_cliente}" if nome_cliente else "Ola"
    pedido_linha = f"Pedido nº {pedido_venda}" if pedido_venda else "N/A"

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

      <!-- Header -->
      <tr>
        <td style="background:#0d2e4e;padding:26px 36px;">
          <span style="color:#ffffff;font-size:22px;font-weight:bold;letter-spacing:4px;font-family:Arial,sans-serif;">INTERVIDRO</span>
        </td>
      </tr>

      <!-- Body -->
      <tr>
        <td style="padding:36px 36px 28px;">

          <p style="margin:0 0 8px;font-size:16px;color:#1a1a2e;font-family:Arial,sans-serif;">
            Ol&#225;, <strong style="color:#0d2e4e;">{nome_exibir}</strong>
          </p>

          <p style="margin:0 0 28px;font-size:15px;color:#4a5568;line-height:1.7;font-family:Arial,sans-serif;">
            Gostar&#237;amos de informar que o seu pedido foi enviado para produ&#231;&#227;o
            e j&#225; est&#225; sendo preparado pela nossa equipe.
          </p>

          <!-- Info box -->
          <table width="100%" cellpadding="0" cellspacing="0" border="0"
                 style="border-left:4px solid #0d2e4e;background:#f7fafc;border-radius:0 6px 6px 0;">
            <tr>
              <td style="padding:14px 20px;border-bottom:1px solid #e2e8f0;">
                <span style="display:block;font-size:10px;color:#718096;text-transform:uppercase;letter-spacing:1px;font-family:Arial,sans-serif;">Pedido</span>
                <span style="font-size:16px;color:#0d2e4e;font-weight:bold;font-family:Arial,sans-serif;">{pedido_exibir}</span>
              </td>
            </tr>
            <tr>
              <td style="padding:14px 20px;border-bottom:1px solid #e2e8f0;">
                <span style="display:block;font-size:10px;color:#718096;text-transform:uppercase;letter-spacing:1px;font-family:Arial,sans-serif;">Ordem de Produ&#231;&#227;o</span>
                <span style="font-size:16px;color:#0d2e4e;font-weight:bold;font-family:Arial,sans-serif;">{c_num_op}</span>
              </td>
            </tr>
            <tr>
              <td style="padding:14px 20px;">
                <span style="display:block;font-size:10px;color:#718096;text-transform:uppercase;letter-spacing:1px;font-family:Arial,sans-serif;">Previs&#227;o de Entrega</span>
                <span style="font-size:16px;color:#0d2e4e;font-weight:bold;font-family:Arial,sans-serif;">{data_exibir}</span>
              </td>
            </tr>
          </table>

          <p style="margin:28px 0 0;font-size:14px;color:#4a5568;line-height:1.7;font-family:Arial,sans-serif;">
            Em caso de d&#250;vidas, entre em contato com nosso time comercial.
          </p>

          <p style="margin:20px 0 0;font-size:15px;color:#1a1a2e;font-family:Arial,sans-serif;">
            Atenciosamente,<br>
            <strong>Equipe INTERVIDRO</strong>
          </p>

        </td>
      </tr>

      <!-- Footer -->
      <tr>
        <td style="background:#f7fafc;border-top:1px solid #e2e8f0;padding:16px 36px;text-align:center;">
          <span style="font-size:11px;color:#a0aec0;font-family:Arial,sans-serif;">
            Este &#233; um e-mail autom&#225;tico. Por favor, n&#227;o responda diretamente a esta mensagem.
          </span>
        </td>
      </tr>

    </table>
  </td></tr>
</table>
</body>
</html>"""

    text_body = (
        f"{saudacao},\n\n"
        f"Seu pedido foi enviado para producao.\n\n"
        f"Pedido: {pedido_venda or 'N/A'}\n"
        f"Ordem de Producao: {c_num_op}\n"
        f"Previsao de Entrega: {data_entrega or 'A confirmar'}\n\n"
        f"Atenciosamente,\nEquipe INTERVIDRO\n"
    )

    num_pedido_assunto = f" nº {pedido_venda}" if pedido_venda else ""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"INTERVIDRO - Seu pedido{num_pedido_assunto} entrou em producao"
    msg["From"] = email_from
    msg["To"] = email_to
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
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
        logger.info("E-mail de producao enviado para %s (OP %s)", email_to, c_num_op)
    except Exception:
        logger.exception("Falha ao enviar e-mail para OP %s", c_num_op)
        raise


def processar_evento_producao(
    n_cod_op: int,
    c_etapa: str,
    c_num_op: str,
    n_cod_prod: int | None,
) -> str | None:
    """Orquestracao sincrona — executada em thread pool."""
    if c_etapa != ETAPA_NOTIFICAR:
        logger.info("OP %s etapa %s ignorada (sem email)", n_cod_op, c_etapa)
        return None

    client = _omie_client()

    try:
        op = consultar_ordem_producao(client, n_cod_op)
    except Exception:
        logger.exception("Erro ao consultar OP %s no Omie", n_cod_op)
        raise

    obs: str = op.get("observacoes", {}).get("cObs", "")
    data_entrega: str = op.get("infAdicionais", {}).get("dDtConclusao", "") or op.get("identificacao", {}).get("dDtPrevisao", "")

    pedido_venda = extrair_pedido_venda(obs)
    if pedido_venda is None:
        logger.warning("Pedido de venda nao encontrado nas observacoes da OP %s: %r", n_cod_op, obs)

    nome_cliente = ""

    if pedido_venda:
        try:
            pedido = consultar_pedido(client, int(pedido_venda))
            cab = pedido.get("pedido_venda_produto", {}).get("cabecalho", {})
            codigo_cliente = cab.get("codigo_cliente")
            if codigo_cliente:
                try:
                    cli = consultar_cliente(client, codigo_cliente)
                    nome_cliente = (cli.get("nome_fantasia") or cli.get("razao_social", "")).strip()
                except Exception:
                    logger.warning("Falha ao consultar cliente %s", codigo_cliente)
        except Exception:
            logger.warning("Falha ao consultar pedido %s", pedido_venda)

    enviar_email_etapa(
        c_num_op=c_num_op,
        pedido_venda=pedido_venda,
        nome_cliente=nome_cliente,
        data_entrega=data_entrega,
    )

    return pedido_venda
