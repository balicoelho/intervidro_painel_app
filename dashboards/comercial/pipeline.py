"""Pipeline de coleta e transformacao dos dashboards comerciais."""

from __future__ import annotations

import logging
import os
from typing import Any

from dashboards.time_utils import now_recife

from .src.api_client import OmieAPIClient
from .src.extractors import (
    extrair_clientes,
    extrair_contas_receber,
    extrair_fases,
    extrair_motivos,
    extrair_oportunidades,
    extrair_status,
    extrair_tarefas,
    extrair_vendedores,
)
from .src.transformers import (
    classificar_tarefas,
    transformar_clientes,
    transformar_contas_receber,
    transformar_funil,
)
from .state import EstadoComercial

logger = logging.getLogger(__name__)


def _carregar_credenciais() -> tuple[str, str]:
    app_key = os.getenv("OMIE_APP_KEY", "").strip()
    app_secret = os.getenv("OMIE_APP_SECRET", "").strip()
    if not app_key or not app_secret:
        raise RuntimeError(
            "Credenciais ausentes. Defina OMIE_APP_KEY/OMIE_APP_SECRET no .env."
        )
    return app_key, app_secret


def criar_client() -> OmieAPIClient:
    app_key, app_secret = _carregar_credenciais()
    return OmieAPIClient(app_key=app_key, app_secret=app_secret)


def _extrair_e_transformar(
    client: OmieAPIClient,
) -> dict[str, Any]:
    """Executa o pipeline completo e retorna dicionario com todos os dados."""
    oportunidades_raw = extrair_oportunidades(client)
    fases_raw = _extrair_opcional("fases", lambda: extrair_fases(client))
    status_raw = _extrair_opcional("status", lambda: extrair_status(client))
    motivos_raw = _extrair_opcional("motivos", lambda: extrair_motivos(client))
    vendedores_raw = _extrair_opcional("vendedores", lambda: extrair_vendedores(client))
    tarefas_raw = extrair_tarefas(client)
    clientes_raw = extrair_clientes(client)
    contas_raw = extrair_contas_receber(client)

    oportunidades, etapas_funil = transformar_funil(
        oportunidades_raw,
        fases_raw=fases_raw,
        status_raw=status_raw,
        motivos_raw=motivos_raw,
        vendedores_raw=vendedores_raw,
    )
    contas_receber, aging = transformar_contas_receber(contas_raw)
    clientes = transformar_clientes(clientes_raw, contas_receber)
    tarefas_hoje, tarefas_atrasadas, tarefas_semana = classificar_tarefas(tarefas_raw)

    return {
        "oportunidades": oportunidades,
        "etapas_funil": etapas_funil,
        "clientes": clientes,
        "contas_receber": contas_receber,
        "aging": aging,
        "tarefas_hoje": tarefas_hoje,
        "tarefas_atrasadas": tarefas_atrasadas,
        "tarefas_semana": tarefas_semana,
    }


def _extrair_opcional(nome: str, func) -> list[dict[str, Any]]:
    try:
        return func()
    except Exception as exc:
        logger.warning("Falha ao extrair %s do CRM; seguindo com codigos: %s", nome, exc)
        return []


def criar_refresh_func(estado: EstadoComercial):
    """Cria a funcao de refresh enfileirada que sera agendada pelo APScheduler."""
    client = criar_client()

    def refresh_data() -> None:
        with estado.lock:
            estado.cargas_pendentes += 1
            if estado.atualizando:
                logger.info(
                    "Carga CRM enfileirada. Pendentes: %d",
                    estado.cargas_pendentes,
                )
                return
            estado.atualizando = True

        while True:
            with estado.lock:
                if estado.cargas_pendentes <= 0:
                    estado.atualizando = False
                    return
                estado.cargas_pendentes -= 1
                pendentes_depois_desta = estado.cargas_pendentes

            logger.info(
                "Iniciando carga CRM. Cargas pendentes apos esta: %d",
                pendentes_depois_desta,
            )

            try:
                dados = _extrair_e_transformar(client)
                with estado.lock:
                    estado.oportunidades = dados["oportunidades"]
                    estado.etapas_funil = dados["etapas_funil"]
                    estado.clientes = dados["clientes"]
                    estado.contas_receber = dados["contas_receber"]
                    estado.aging = dados["aging"]
                    estado.tarefas_hoje = dados["tarefas_hoje"]
                    estado.tarefas_atrasadas = dados["tarefas_atrasadas"]
                    estado.tarefas_semana = dados["tarefas_semana"]
                    estado.ultima_atualizacao = now_recife()
                    estado.erro = None
                logger.info(
                    "CRM atualizado: %d oportunidades | %d titulos | %d clientes",
                    len(dados["oportunidades"]),
                    len(dados["contas_receber"]),
                    len(dados["clientes"]),
                )
            except Exception as exc:
                logger.exception("Falha na atualizacao dos dados comerciais: %s", exc)
                with estado.lock:
                    estado.erro = str(exc)

    return refresh_data
