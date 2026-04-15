"""Funções de extração de dados por endpoint da API Omie."""

import logging
from typing import Any

from .api_client import OmieAPIClient

logger = logging.getLogger(__name__)

# ID da família MATÉRIA PRIMA no Omie
FAMILIA_MATERIA_PRIMA_ID = 8409533564


def extrair_posicao_estoque(
    client: OmieAPIClient, data_posicao: str
) -> dict[str, dict[str, Any]]:
    logger.info(
        "Iniciando extração de posição de estoque (estoque/consulta/) para %s...",
        data_posicao,
    )

    registros = client.paginar_npagina(
        endpoint="estoque/consulta/",
        call="ListarPosEstoque",
        param_base={"dDataPosicao": data_posicao},
        chave_lista="produtos",
    )

    estoque: dict[str, dict[str, Any]] = {}

    for item in registros:
        codigo = item.get("cCodigo", "").strip()
        if not codigo:
            continue

        saldo = float(item.get("nSaldo", 0) or 0)
        quantidade = float(item.get("fisico", 0) or 0)
        reservado = float(item.get("reservado", 0) or 0)
        disponivel = round(saldo - reservado, 4)
        previsao_saida = float(item.get("nPendente", 0) or 0)

        estoque[codigo] = {
            "saldo": saldo,
            "quantidade": quantidade,
            "reservado": reservado,
            "disponivel": disponivel,
            "previsao_saida": previsao_saida,
        }

    logger.info(
        "Posição de estoque extraída: %d registros indexados por cCodigo.", len(estoque)
    )
    return estoque


def extrair_produtos(client: OmieAPIClient) -> tuple[dict[str, dict[str, Any]], int]:
    logger.info("Iniciando extração de produtos (geral/produtos/)...")

    param_base = {
        "apenas_importado_api": "N",
        "filtrar_apenas_omiepdv": "N",
        "inativo": "N",
        "filtrar_apenas_familia": FAMILIA_MATERIA_PRIMA_ID,
    }

    registros = client.paginar(
        endpoint="geral/produtos/",
        call="ListarProdutos",
        param_base=param_base,
        chave_lista="produto_servico_cadastro",
    )

    total_antes = len(registros)
    produtos: dict[str, dict[str, Any]] = {}
    total_bloqueados = 0

    for item in registros:
        bloqueado = item.get("bloqueado", "N")

        if bloqueado != "N":
            total_bloqueados += 1
            continue

        codigo = item.get("codigo", "").strip()
        if not codigo:
            continue

        produtos[codigo] = {
            "cCodigo": codigo,
            "descricao": item.get("descricao", ""),
        }

    logger.info(
        "Produtos extraídos: %d total recebidos | %d bloqueados excluídos | %d no universo final.",
        total_antes,
        total_bloqueados,
        len(produtos),
    )

    return produtos, total_bloqueados


def extrair_previsao_saida(
    client: OmieAPIClient, codigos: list[str], data_posicao: str
) -> dict[str, float]:
    logger.info(
        "Iniciando extração de previsão de saída (estoque/resumo/) para %d produtos...",
        len(codigos),
    )

    previsao: dict[str, float] = {}

    for codigo in codigos:
        try:
            data = client._post(
                endpoint="estoque/resumo/",
                call="ObterEstoqueProduto",
                param={"cCodigo": codigo, "dDia": data_posicao},
            )
            lista = data.get("listaEstoque", [])
            if lista:
                previsao[codigo] = float(lista[0].get("nPrevisaoSaida", 0) or 0)
            else:
                previsao[codigo] = 0.0
        except Exception as exc:
            logger.warning(
                "Erro ao buscar previsão de saída para cCodigo=%s: %s", codigo, exc
            )
            previsao[codigo] = 0.0

    logger.info(
        "Previsão de saída extraída: %d produtos consultados.", len(previsao)
    )
    return previsao
