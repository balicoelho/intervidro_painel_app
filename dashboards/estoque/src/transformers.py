"""Enriquecimento de dados e cálculos derivados para o relatório de estoque."""

import logging
from typing import Any

logger = logging.getLogger(__name__)


def extrair_medida(descricao: str) -> tuple[str, float | None]:
    """Extrai a medida (largura x altura) do final da descrição do produto.

    O formato esperado é o último token da string separado por espaço,
    no padrão 'L*A' (ex: '3,30*2,20').

    Args:
        descricao: Texto completo da descrição do produto.

    Returns:
        Tupla (token_medida, area) onde token_medida é a string original
        extraída e area é o produto largura * altura como float.
        Retorna (None, None) se a medida não puder ser extraída ou parseada.
    """
    partes = descricao.strip().split()
    if not partes:
        return None, None

    token = partes[-1]

    if "*" not in token:
        return None, None

    fragmentos = token.split("*", 1)
    if len(fragmentos) != 2:
        return None, None

    try:
        largura = float(fragmentos[0].replace(",", "."))
        altura = float(fragmentos[1].replace(",", "."))
    except ValueError:
        return None, None

    if largura <= 0 or altura <= 0:
        return None, None

    return token, largura * altura


def montar_linhas(
    produtos: dict[str, dict[str, Any]],
    estoque: dict[str, dict[str, Any]],
    previsao: dict[str, float],
) -> list[dict[str, Any]]:
    """Cruza os dados de produtos, estoque e previsão de saída e calcula chapas.

    Para cada produto do universo filtrado, busca os dados de estoque
    (saldo, quantidade, reservado, disponivel) e previsão de saída
    (nPrevisaoSaida via estoque/resumo/).
    Calcula a medida em chapas a partir da descrição.
    Produtos sem dados de estoque são incluídos com campos numéricos zerados
    e um warning é registrado no log.

    Args:
        produtos: Dicionário indexado por codigo com cCodigo e descricao.
        estoque: Dicionário indexado por cCodigo com saldo, quantidade,
                 reservado e disponivel.
        previsao: Dicionário indexado por cCodigo com nPrevisaoSaida.

    Returns:
        Lista de dicionários, cada um representando uma linha da planilha.
    """
    linhas: list[dict[str, Any]] = []

    for codigo, produto in produtos.items():
        descricao = produto.get("descricao", "")

        # Dados de estoque
        dados_estoque = estoque.get(codigo)
        if dados_estoque is None:
            logger.warning(
                "Produto sem dados de estoque: cCodigo=%s | descricao=%s — campos zerados.",
                codigo,
                descricao,
            )
            saldo = 0.0
            quantidade = 0.0
            reservado = 0.0
            disponivel = 0.0
        else:
            saldo = dados_estoque["saldo"]
            quantidade = dados_estoque["quantidade"]
            reservado = dados_estoque["reservado"]
            disponivel = dados_estoque["disponivel"]

        # Previsão de saída via estoque/resumo/ (nPrevisaoSaida)
        n_previsao = previsao.get(codigo, 0.0)

        # Medida e cálculo em chapas
        token_medida, area = extrair_medida(descricao)

        if token_medida is None or area is None:
            logger.warning(
                "Medida não extraída: cCodigo=%s | descricao=%s",
                codigo,
                descricao,
            )
            medida = ""
            chapas_saldo = ""
            chapas_reservado = ""
            chapas_previsao = ""
        else:
            medida = token_medida
            chapas_saldo = round(saldo / area, 4) if area else ""
            chapas_reservado = round(reservado / area, 4) if area else ""
            chapas_previsao = round(n_previsao / area, 4) if area else ""

        if isinstance(chapas_saldo, float) and isinstance(chapas_previsao, float):
            disponivel_chapas = round(chapas_saldo - chapas_previsao, 4)
        else:
            disponivel_chapas = ""

        linhas.append(
            {
                "Código": codigo,
                "Descrição do Produto": descricao,
                "Saldo": saldo,
                "Reservado": reservado,
                "Disponível": disponivel,
                "Medida": medida,
                "Qtd. Chapas — Saldo": chapas_saldo,
                "Qtd. Chapas — Reservado": chapas_reservado,
                "Previsão de Saída": n_previsao,
                "Qtd. Chapas — Previsão Saída": chapas_previsao,
                "Disponível Chapas": disponivel_chapas,
            }
        )

    logger.info("Cruzamento concluído: %d linhas montadas para a planilha.", len(linhas))
    return linhas
