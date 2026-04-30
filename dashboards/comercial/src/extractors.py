"""
Funções de extração de dados por endpoint da API Omie — módulo Comercial.

Endpoints utilizados:
  - crm/oportunidades/  → ListarOportunidades
  - crm/tarefas/        → ListarTarefas
  - geral/clientes/     → ListarClientes
  - financas/contareceber/ → ListarContasReceber
"""

from __future__ import annotations

import logging
from typing import Any

from .api_client import OmieAPIClient, OmieAPIError

logger = logging.getLogger(__name__)


def extrair_oportunidades(
    client: OmieAPIClient,
    page_size: int = 50,
) -> list[dict[str, Any]]:
    logger.info("=== Extraindo Oportunidades CRM ===")
    oportunidades: list[dict[str, Any]] = []
    for status in ("A", "V", "P", "C", "S"):
        registros = client.paginate(
            endpoint="crm/oportunidades",
            call="ListarOportunidades",
            params={"status": status, "exibir_detalhes": "S"},
            list_key=("oportunidades", "cadastros", "oportunidade_cadastro"),
            page_size=page_size,
        )
        for op in registros:
            op["_status_filtro"] = status
        oportunidades.extend(registros)
        logger.info("  Status '%s': %d oportunidade(s)", status, len(registros))
    logger.info("Total de oportunidades CRM: %d", len(oportunidades))
    return oportunidades


def extrair_fases(
    client: OmieAPIClient,
    page_size: int = 100,
) -> list[dict[str, Any]]:
    logger.info("=== Extraindo Fases CRM ===")
    return client.paginate(
        endpoint="crm/fases",
        call="ListarFases",
        params={},
        list_key="cadastros",
        page_size=page_size,
    )


def extrair_status(
    client: OmieAPIClient,
    page_size: int = 100,
) -> list[dict[str, Any]]:
    logger.info("=== Extraindo Status CRM ===")
    return client.paginate(
        endpoint="crm/status",
        call="ListarStatus",
        params={},
        list_key="cadastros",
        page_size=page_size,
    )


def extrair_motivos(
    client: OmieAPIClient,
    page_size: int = 100,
) -> list[dict[str, Any]]:
    logger.info("=== Extraindo Motivos CRM ===")
    return client.paginate(
        endpoint="crm/motivos",
        call="ListarMotivos",
        params={},
        list_key="cadastros",
        page_size=page_size,
    )


def extrair_vendedores(
    client: OmieAPIClient,
    page_size: int = 100,
) -> list[dict[str, Any]]:
    logger.info("=== Extraindo Vendedores ===")
    return client.paginate(
        endpoint="geral/vendedores",
        call="ListarVendedores",
        params={"apenas_importado_api": "N"},
        list_key="cadastro",
        page_size=page_size,
    )


def extrair_tarefas(
    client: OmieAPIClient,
    page_size: int = 50,
) -> list[dict[str, Any]]:
    logger.info("=== Extraindo Tarefas CRM ===")
    # Busca apenas tarefas abertas (não concluídas)
    tarefas = client.paginate(
        endpoint="crm/tarefas",
        call="ListarTarefas",
        params={"cRealizada": "N", "exibir_detalhes": "S"},
        list_key="cadastros",
        page_size=page_size,
    )
    abertas = [t for t in tarefas if _tarefa_aberta(t)]
    logger.info("Tarefas abertas: %d/%d", len(abertas), len(tarefas))
    return abertas


def _tarefa_aberta(tarefa: dict[str, Any]) -> bool:
    realizada = str(tarefa.get("cRealizada") or "").strip().upper()
    if realizada == "S":
        return False

    status = str(
        tarefa.get("cStatus")
        or tarefa.get("cStatusTarefa")
        or tarefa.get("status")
        or ""
    ).strip().lower()

    if not status:
        return True

    status_concluidos = {
        "concluida",
        "concluído",
        "concluida com sucesso",
        "concluído com sucesso",
        "finalizada",
        "finalizado",
        "cancelada",
        "cancelado",
        "encerrada",
        "encerrado",
    }
    return status not in status_concluidos


def extrair_clientes(
    client: OmieAPIClient,
    page_size: int = 50,
) -> list[dict[str, Any]]:
    logger.info("=== Extraindo Clientes ===")
    clientes = client.paginate(
        endpoint="geral/clientes",
        call="ListarClientes",
        params={},
        list_key="clientes_cadastro",
        page_size=page_size,
    )
    ativos = [c for c in clientes if str(c.get("inativo") or "N").upper() != "S"]
    logger.info("Clientes ativos: %d/%d", len(ativos), len(clientes))
    return ativos


def extrair_contas_receber(
    client: OmieAPIClient,
    page_size: int = 50,
) -> list[dict[str, Any]]:
    logger.info("=== Extraindo Contas a Receber ===")
    # Busca títulos em aberto (não liquidados)
    titulos: list[dict[str, Any]] = []

    for status in ("ATRASADO", "A VENCER"):
        try:
            registros = client.paginate(
                endpoint="financas/contareceber",
                call="ListarContasReceber",
                params={
                    "filtrar_por_status": status,
                    "filtrar_apenas_titulos_em_aberto": "S",
                },
                list_key="conta_receber_cadastro",
                page_size=page_size,
            )
            titulos.extend(registros)
            logger.info("  Status '%s': %d títulos", status, len(registros))
        except OmieAPIError as exc:
            logger.warning("Falha ao extrair contas a receber com status '%s': %s", status, exc)

    logger.info("Total de títulos em aberto: %d", len(titulos))
    return titulos
