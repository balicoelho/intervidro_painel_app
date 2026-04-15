"""Pipeline de coleta e transformação das Ordens de Produção."""

from __future__ import annotations

import logging
import os
from threading import Thread
from typing import Any

from .src.api_client import OmieAPIClient
from .src.extractors import (
    extrair_clientes,
    extrair_descricoes_produtos_por_codigos,
    extrair_detalhes_ops,
    extrair_ordens_de_producao,
    extrair_pedidos_por_numeros,
)
from .src.transformers import (
    coletar_numeros_pedido,
    construir_lookup_clientes,
    construir_lookup_enderecos_clientes,
    construir_lookup_pedido_para_cliente,
    construir_lookup_pedido_valor_peso,
    transformar_ops,
)
from .state import DashboardState

logger = logging.getLogger(__name__)

ETAPAS_PERMITIDAS = [10, 20, 30, 40, 60]


def _build_api_base_url() -> str:
    raw_base = os.getenv("API_BASE_URL", "").strip()
    if not raw_base:
        return OmieAPIClient.BASE_URL

    api_port = os.getenv("API_PORT", "").strip()
    base = raw_base.rstrip("/")

    has_port = ":" in base.split("//")[-1]
    if api_port and not has_port:
        base = f"{base}:{api_port}"

    if "/api/" not in base:
        base = f"{base}/api/v1"

    return base.rstrip("/")


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name, str(default)).strip().lower()
    return raw in {"1", "true", "yes", "on", "sim"}


def _carregar_credenciais() -> tuple[str, str]:
    app_key = (os.getenv("AMCP_API_KEY", "") or os.getenv("OMIE_APP_KEY", "")).strip()
    app_secret = (
        os.getenv("AMCP_API_SECRET", "") or os.getenv("OMIE_APP_SECRET", "")
    ).strip()
    if not app_key or not app_secret:
        raise RuntimeError(
            "Credenciais ausentes. Defina AMCP_API_KEY/AMCP_API_SECRET "
            "ou OMIE_APP_KEY/OMIE_APP_SECRET no .env."
        )
    return app_key, app_secret


def _coletar_codigos_produto(
    ops_resumidas: list[dict[str, Any]],
    detalhes_por_cod: dict[int, dict[str, Any]],
) -> set[int]:
    codigos: set[int] = set()

    for op in ops_resumidas:
        n_cod_produto = op.get("identificacao", {}).get("nCodProduto")
        if n_cod_produto is not None:
            codigos.add(int(n_cod_produto))

    for detalhe in detalhes_por_cod.values():
        itens = detalhe.get("itensDetalhes")
        if isinstance(itens, list):
            for item in itens:
                n_id_produto_malha = item.get("nIdProdutoMalha")
                if n_id_produto_malha is not None:
                    codigos.add(int(n_id_produto_malha))

    return codigos


def _extrair_e_transformar(client: OmieAPIClient) -> list[dict[str, Any]]:
    """Executa o pipeline completo e retorna os registros já transformados."""
    clientes_brutos = extrair_clientes(client)
    lookup_clientes = construir_lookup_clientes(clientes_brutos)
    lookup_enderecos = construir_lookup_enderecos_clientes(clientes_brutos)

    ops_resumidas = extrair_ordens_de_producao(
        client,
        etapas_permitidas=ETAPAS_PERMITIDAS,
    )
    if not ops_resumidas:
        return []

    numeros_pedido = coletar_numeros_pedido(ops_resumidas)
    pedidos_brutos = extrair_pedidos_por_numeros(client, numeros_pedido)
    lookup_pedido_para_cliente = construir_lookup_pedido_para_cliente(pedidos_brutos)
    lookup_pedido_valor, lookup_pedido_peso = construir_lookup_pedido_valor_peso(
        pedidos_brutos
    )

    detalhes_por_cod = extrair_detalhes_ops(client, ops_resumidas)
    codigos_produto = _coletar_codigos_produto(ops_resumidas, detalhes_por_cod)
    lookup_produtos = extrair_descricoes_produtos_por_codigos(client, codigos_produto)

    return transformar_ops(
        ops_resumidas=ops_resumidas,
        detalhes_por_cod=detalhes_por_cod,
        lookup_clientes=lookup_clientes,
        lookup_produtos=lookup_produtos,
        lookup_pedido_para_cliente=lookup_pedido_para_cliente,
        lookup_enderecos=lookup_enderecos,
        lookup_pedido_valor=lookup_pedido_valor,
        lookup_pedido_peso=lookup_pedido_peso,
    )


def criar_client() -> OmieAPIClient:
    app_key, app_secret = _carregar_credenciais()
    base_url = _build_api_base_url()
    return OmieAPIClient(app_key=app_key, app_secret=app_secret, base_url=base_url)


def criar_refresh_func(state: DashboardState) -> Any:
    """Cria a função de refresh que será agendada pelo APScheduler."""
    client = criar_client()

    def refresh_data() -> None:
        with state.lock:
            if state.is_updating:
                return
            state.is_updating = True

        try:
            registros = _extrair_e_transformar(client)
            with state.lock:
                state.data = registros
                from datetime import datetime
                state.last_update = datetime.now()
                state.last_error = None
            logger.info("Atualização concluída: %d registro(s).", len(registros))
        except Exception as exc:
            logger.exception("Falha na atualização agendada: %s", exc)
            with state.lock:
                state.last_error = str(exc)
        finally:
            with state.lock:
                state.is_updating = False

    return refresh_data
