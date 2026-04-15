"""Pipeline de coleta de dados do dashboard de estoque."""

import asyncio
import logging
import os
from typing import Any

from dashboards.time_utils import next_hourly_refresh_in_window, now_recife

from .src.api_client import OmieAPIClient
from .src.extractors import extrair_posicao_estoque, extrair_previsao_saida, extrair_produtos
from .src.transformers import montar_linhas
from .state import EstadoDashboard

logger = logging.getLogger(__name__)


def _normalizar_valor_numerico(valor: Any) -> Any:
    if isinstance(valor, float):
        return round(valor, 4)
    return valor


def _mapear_linha_dashboard(linha: dict[str, Any]) -> dict[str, Any]:
    qtd_saldo = linha.get("Qtd. Chapas — Saldo", linha.get("Qtd. Chapas - Saldo", ""))
    qtd_previsao = linha.get(
        "Qtd. Chapas — Previsão Saída",
        linha.get("Qtd. Chapas - Previsao Saida", ""),
    )
    disponivel_chapas = linha.get("Disponível Chapas", linha.get("Disponivel Chapas", ""))
    codigo = linha.get("Código", linha.get("Codigo", ""))
    descricao = linha.get("Descrição do Produto", linha.get("Descricao do Produto", ""))

    mapped = {
        "cod": codigo,
        "descrição do produto": descricao,
        "descricao do produto": descricao,
        "qtd chapa saldo": _normalizar_valor_numerico(qtd_saldo),
        "qtd chapa - previsao de saida": _normalizar_valor_numerico(qtd_previsao),
        "disponivel chapas": _normalizar_valor_numerico(disponivel_chapas),
    }
    return mapped


def coletar_dados_estoque() -> dict[str, Any]:
    """Executa o pipeline completo e retorna os dados do dashboard."""
    logger.info("Iniciando coleta de dados para dashboard de estoque.")

    app_key = os.getenv("OMIE_APP_KEY", "").strip()
    app_secret = os.getenv("OMIE_APP_SECRET", "").strip()
    if not app_key or not app_secret:
        raise RuntimeError(
            "Credenciais nao encontradas. Verifique OMIE_APP_KEY e OMIE_APP_SECRET no .env."
        )

    data_posicao = now_recife().strftime("%d/%m/%Y")
    client = OmieAPIClient(app_key=app_key, app_secret=app_secret)

    estoque = extrair_posicao_estoque(client, data_posicao)
    if not estoque:
        raise RuntimeError("Nenhum registro de estoque encontrado para MATERIA PRIMA.")

    produtos, total_bloqueados = extrair_produtos(client)
    codigos_validos = estoque.keys() & produtos.keys()
    produtos = {codigo: produtos[codigo] for codigo in codigos_validos}
    estoque = {codigo: estoque[codigo] for codigo in codigos_validos}

    if not produtos:
        raise RuntimeError("Nenhum produto valido apos cruzamento estoque x produtos.")

    previsao = extrair_previsao_saida(client, list(produtos.keys()), data_posicao)
    linhas = montar_linhas(produtos, estoque, previsao)
    itens_dashboard = [_mapear_linha_dashboard(linha) for linha in linhas]

    logger.info(
        "Coleta de dados concluida. Produtos: %d | Bloqueados: %d",
        len(itens_dashboard),
        total_bloqueados,
    )

    return {
        "itens": itens_dashboard,
        "total_produtos": len(itens_dashboard),
        "total_bloqueados": total_bloqueados,
        "data_posicao": data_posicao,
    }


async def atualizar_cache(estado: EstadoDashboard) -> dict[str, Any]:
    if not estado.tentar_iniciar_atualizacao():
        logger.info("Atualizacao ignorada: ja existe uma coleta em andamento.")
        return estado.snapshot()

    logger.info("Coleta iniciada.")
    try:
        dados = await asyncio.to_thread(coletar_dados_estoque)
        estado.finalizar_atualizacao_sucesso(dados)
        logger.info(
            "Coleta concluida. Ultima atualizacao: %s",
            estado.snapshot()["ultima_atualizacao"],
        )
    except Exception as exc:
        logger.exception("Falha na coleta de dados: %s", exc)
        estado.finalizar_atualizacao_erro(str(exc))
    return estado.snapshot()


async def loop_atualizacao(estado: EstadoDashboard) -> None:
    while True:
        try:
            agora = now_recife()
            proxima_execucao = next_hourly_refresh_in_window(agora)
            espera_segundos = max(1, int((proxima_execucao - agora).total_seconds()))
            logger.info(
                "Proxima atualizacao automatica de estoque agendada para %s (Recife).",
                proxima_execucao.strftime("%d/%m/%Y %H:%M"),
            )
            await asyncio.sleep(espera_segundos)
            logger.info("Disparando atualizacao automatica de estoque.")
            await atualizar_cache(estado)
        except asyncio.CancelledError:
            logger.info("Loop de atualizacao de estoque encerrado.")
            raise
        except Exception as exc:
            logger.exception("Erro inesperado no loop de atualizacao: %s", exc)
