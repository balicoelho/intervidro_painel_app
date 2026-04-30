"""Webhook de atualização de etapa de Ordem de Produção."""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from db.engine import AsyncSessionLocal
from db.models import PesquisaSatisfacao, ProducaoWebhookLog
from dashboards.producao_webhook.service import processar_evento_producao

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhook", tags=["webhook"])


class EventoProducao(BaseModel):
    nCodOP: int
    cEtapa: str
    cNumOP: str
    nCodProd: int | None = None


class WebhookPayload(BaseModel):
    event: EventoProducao | None = None


def _validar_secret(secret: str | None) -> None:
    esperado = os.getenv("WEBHOOK_SECRET", "")
    if not esperado:
        logger.warning("WEBHOOK_SECRET não configurado — endpoint desprotegido!")
        return
    if secret != esperado:
        raise HTTPException(status_code=401, detail="Webhook secret inválido.")


@router.post("/alterar-etapa-prod-omie")
async def alterar_etapa_producao(
    payload: WebhookPayload,
    secret: str | None = Query(default=None),
):
    _validar_secret(secret)

    if payload.event is None:
        return {"ok": True, "ping": True}

    ev = payload.event
    n_cod_op = str(ev.nCodOP)
    c_etapa = ev.cEtapa

    # Grava no banco ANTES de processar — o UniqueConstraint barra requisições
    # concorrentes do Omie para o mesmo evento sem depender de timing.
    async with AsyncSessionLocal() as db:
        log = ProducaoWebhookLog(
            n_cod_op=n_cod_op,
            c_etapa=c_etapa,
            c_num_op=ev.cNumOP,
            n_cod_prod=str(ev.nCodProd) if ev.nCodProd is not None else None,
            pedido_venda=None,
            created_at=datetime.utcnow(),
        )
        db.add(log)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            if c_etapa != "80" or await _pesquisa_existe(db, n_cod_op):
                logger.info("Evento duplicado ignorado: OP %s, etapa %s", n_cod_op, c_etapa)
                return {"ok": False, "reason": "duplicate"}
            logger.info(
                "Evento OP %s etapa 80 ja tinha log, mas ainda nao tinha pesquisa; processando.",
                n_cod_op,
            )

    logger.info("Processando evento: OP %s -> etapa %s", n_cod_op, c_etapa)

    loop = asyncio.get_event_loop()
    try:
        pedido_venda = await loop.run_in_executor(
            None,
            processar_evento_producao,
            ev.nCodOP,
            c_etapa,
            ev.cNumOP,
            ev.nCodProd,
        )
    except Exception:
        logger.exception("Falha ao processar evento OP %s etapa %s", n_cod_op, c_etapa)
        raise HTTPException(status_code=500, detail="Erro ao processar evento.")

    # Atualiza o registro com o pedido extraído
    async with AsyncSessionLocal() as db:
        resultado = await db.execute(
            select(ProducaoWebhookLog).where(
                ProducaoWebhookLog.n_cod_op == n_cod_op,
                ProducaoWebhookLog.c_etapa == c_etapa,
            )
        )
        registro = resultado.scalar_one_or_none()
        if registro and pedido_venda:
            registro.pedido_venda = pedido_venda
            await db.commit()

    return {"ok": True}


async def _pesquisa_existe(db, n_cod_op: str) -> bool:
    resultado = await db.execute(
        select(PesquisaSatisfacao.id).where(PesquisaSatisfacao.n_cod_op == n_cod_op)
    )
    return resultado.scalar_one_or_none() is not None
