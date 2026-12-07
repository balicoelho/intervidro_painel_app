"""
Funções de extração de dados por endpoint da API Omie.

Cada função é responsável por buscar todos os registros de um único endpoint,
lidando com a paginação completa via OmieAPIClient.paginate() ou chamadas
individuais via OmieAPIClient.call().
"""

import logging
from typing import Any

from .api_client import OmieAPIClient, OmieAPIError, OmiePedidoNaoEncontrado

logger = logging.getLogger(__name__)


def extrair_ordens_de_producao(
    client: OmieAPIClient,
    max_paginas: int | None = None,
    page_size: int = 50,
    etapas_permitidas: list[int] | None = None,
) -> list[dict[str, Any]]:
    logger.info("=== Extraindo Ordens de Produção ===")
    ops = client.paginate(
        endpoint="produtos/op",
        call="ListarOrdemProducao",
        params={},
        list_key="cadastros",
        page_size=page_size,
        max_paginas=max_paginas,
    )

    if not etapas_permitidas:
        return ops

    etapas_set = {str(e) for e in etapas_permitidas}
    ops_filtradas = [
        op
        for op in ops
        if str(op.get("infAdicionais", {}).get("cEtapa", "")).strip() in etapas_set
    ]

    logger.info(
        "Filtro de etapa aplicado (cEtapa in %s): %d -> %d OP(s).",
        sorted(etapas_set),
        len(ops),
        len(ops_filtradas),
    )
    return ops_filtradas


def extrair_detalhe_op(
    client: OmieAPIClient,
    n_cod_op: int,
) -> dict[str, Any] | None:
    try:
        data = client.call(
            endpoint="produtos/op",
            call="ConsultarOrdemProducao",
            params={"nCodOP": n_cod_op},
        )
        return data
    except OmieAPIError as exc:
        logger.warning(
            "Falha ao consultar detalhe da OP %s: %s. Campos de malha e "
            "cliente ficarão vazios para este registro.",
            n_cod_op,
            exc,
        )
        return None


def extrair_detalhes_ops(
    client: OmieAPIClient,
    ops_resumidas: list[dict[str, Any]],
) -> dict[int, dict[str, Any]]:
    total = len(ops_resumidas)
    logger.info(
        "=== Consultando detalhes de %d OP(s) (1 chamada por OP) ===", total
    )

    detalhes: dict[int, dict[str, Any]] = {}

    for idx, op in enumerate(ops_resumidas, start=1):
        n_cod_op: int | None = op.get("identificacao", {}).get("nCodOP")
        if n_cod_op is None:
            logger.warning("OP sem nCodOP ignorada (índice %d).", idx)
            continue

        logger.debug("  Consultando OP %d/%d — nCodOP=%s", idx, total, n_cod_op)
        detalhe = extrair_detalhe_op(client, int(n_cod_op))
        if detalhe:
            detalhes[int(n_cod_op)] = detalhe

    logger.info(
        "Detalhes obtidos: %d/%d OPs consultadas com sucesso.",
        len(detalhes),
        total,
    )
    return detalhes


def extrair_clientes(
    client: OmieAPIClient,
    max_paginas: int | None = None,
    page_size: int = 50,
) -> list[dict[str, Any]]:
    logger.info("=== Extraindo Clientes ===")
    return client.paginate(
        endpoint="geral/clientes",
        call="ListarClientes",
        params={},
        list_key="clientes_cadastro",
        page_size=page_size,
        max_paginas=max_paginas,
    )


def extrair_produtos(
    client: OmieAPIClient,
    max_paginas: int | None = None,
    page_size: int = 50,
) -> list[dict[str, Any]]:
    logger.info("=== Extraindo Produtos ===")
    return client.paginate(
        endpoint="geral/produtos",
        call="ListarProdutos",
        params={},
        list_key="produto_servico_cadastro",
        page_size=page_size,
        max_paginas=max_paginas,
    )


def extrair_descricoes_produtos_por_codigos(
    client: OmieAPIClient,
    codigos_produto: set[int],
) -> dict[int, str]:
    if not codigos_produto:
        logger.info("Nenhum código de produto para consultar via ConsultarProduto.")
        return {}

    logger.info(
        "=== Consultando descrições de %d produto(s) via ConsultarProduto ===",
        len(codigos_produto),
    )

    lookup: dict[int, str] = {}
    total = len(codigos_produto)

    for idx, codigo in enumerate(sorted(codigos_produto), start=1):
        try:
            data = client.call(
                endpoint="geral/produtos",
                call="ConsultarProduto",
                params={
                    "codigo_produto": int(codigo),
                    "codigo_produto_integracao": "",
                    "codigo": "",
                },
            )
            descricao = str(data.get("descricao") or "").strip()
            lookup[int(codigo)] = descricao
            logger.debug(
                "  Produto %d/%d consultado com sucesso: codigo=%s",
                idx,
                total,
                codigo,
            )
        except OmieAPIError as exc:
            logger.warning(
                "Falha ao consultar produto %s via ConsultarProduto: %s",
                codigo,
                exc,
            )

    logger.info(
        "Descrições de produto obtidas: %d/%d códigos consultados com sucesso.",
        len(lookup),
        total,
    )
    return lookup


def extrair_pedidos_por_numeros(
    client: OmieAPIClient,
    numeros_pedido: list[str],
) -> list[dict[str, Any]]:
    if not numeros_pedido:
        logger.info("Nenhum número de pedido identificado nas OPs. Etapa ignorada.")
        return []

    numeros_set = {str(n) for n in numeros_pedido}
    logger.info(
        "=== Extraindo Pedidos (%d número(s) único(s)) ===", len(numeros_set)
    )

    pedidos_filtrados = []
    for numero in sorted(numeros_set):
        try:
            resposta = client.call(
                endpoint="produtos/pedido",
                call="ConsultarPedido",
                params={"numero_pedido": numero},
            )
        except OmiePedidoNaoEncontrado:
            logger.warning("Pedido %s não cadastrado no Omie.", numero)
            continue

        pedido = resposta.get("pedido_venda_produto")
        cabecalho = pedido.get("cabecalho") if isinstance(pedido, dict) else None
        if not isinstance(cabecalho, dict) or str(cabecalho.get("numero_pedido", "")) != numero:
            raise OmieAPIError(f"Resposta inesperada ao consultar o pedido {numero}.")

        pedidos_filtrados.append(pedido)

    logger.info(
        "%d pedido(s) encontrado(s) para os %d número(s) solicitados.",
        len(pedidos_filtrados),
        len(numeros_set),
    )

    return pedidos_filtrados
