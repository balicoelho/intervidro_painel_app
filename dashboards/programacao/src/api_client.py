"""
Generic client for Omie REST API calls.

Omie uses POST requests with app_key/app_secret in the JSON payload and
typically paginates list responses with `pagina` and `total_de_paginas`.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

# Timeout (seconds) per HTTP request
REQUEST_TIMEOUT = 30
# Base number of retries for network/server instability
REQUEST_RETRIES = 4
# Extra retries reserved for temporary Omie throttle errors (REDUNDANT)
REDUNDANT_EXTRA_RETRIES = 4
# Exponential backoff base (seconds)
RETRY_BACKOFF_BASE = 1.0
# Default/max wait when Omie asks to "aguarde X segundos"
REDUNDANT_WAIT_DEFAULT = 60
REDUNDANT_WAIT_MAX = 180


class OmieAPIError(Exception):
    """Raised when Omie returns an API or transport error."""


class OmiePedidoNaoEncontrado(OmieAPIError):
    """Omie confirmed that the requested sales order does not exist."""


class OmieAPIClient:
    """HTTP client for Omie API with pagination helpers."""

    BASE_URL = "https://app.omie.com.br/api/v1"

    def __init__(
        self,
        app_key: str,
        app_secret: str,
        base_url: str | None = None,
    ) -> None:
        self.app_key = app_key
        self.app_secret = app_secret
        self.base_url = (base_url or self.BASE_URL).rstrip("/")
        self._session = requests.Session()
        # Ignore host proxy env vars that can break local execution.
        self._session.trust_env = False
        self._session.headers.update({"Content-Type": "application/json"})

    def call(
        self,
        endpoint: str,
        call: str,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Execute one Omie API call.

        Retries are automatic for:
        - network errors
        - HTTP >= 500
        - Omie "REDUNDANT" throttle errors, respecting the wait time informed by Omie
        """
        url = f"{self.base_url}/{endpoint}/"
        payload = {
            "call": call,
            "app_key": self.app_key,
            "app_secret": self.app_secret,
            "param": [params],
        }

        logger.debug("POST %s | call=%s | params=%s", url, call, params)

        response: requests.Response | None = None
        total_attempts = REQUEST_RETRIES + REDUNDANT_EXTRA_RETRIES

        for attempt in range(1, total_attempts + 1):
            try:
                response = self._session.post(url, json=payload, timeout=REQUEST_TIMEOUT)
            except requests.RequestException as exc:
                if attempt >= total_attempts:
                    raise OmieAPIError(
                        f"Falha de rede ao chamar {call} em {endpoint} apos "
                        f"{total_attempts} tentativa(s): {exc}"
                    ) from exc

                wait_seconds = RETRY_BACKOFF_BASE * (2 ** (attempt - 1))
                logger.warning(
                    "Falha de rede em %s/%s (tentativa %d/%d). "
                    "Nova tentativa em %.1fs: %s",
                    endpoint,
                    call,
                    attempt,
                    total_attempts,
                    wait_seconds,
                    exc,
                )
                time.sleep(wait_seconds)
                continue

            if endpoint == "produtos/pedido" and call == "ConsultarPedido":
                try:
                    fault = response.json()
                except ValueError:
                    fault = None
                if isinstance(fault, dict) and fault.get("faultcode") == "SOAP-ENV:Client-107":
                    raise OmiePedidoNaoEncontrado("Pedido não cadastrado no Omie.")

            redundant_wait = self._extract_redundant_wait_seconds(response)
            if redundant_wait is not None:
                if attempt >= total_attempts:
                    raise OmieAPIError(
                        "Atualização temporariamente bloqueada pela Omie. "
                        f"Aguarde {redundant_wait} segundos e tente novamente."
                    )

                logger.warning(
                    "Consumo redundante em %s/%s (tentativa %d/%d). "
                    "Aguardando %ds antes de tentar novamente.",
                    endpoint,
                    call,
                    attempt,
                    total_attempts,
                    redundant_wait,
                )
                time.sleep(redundant_wait)
                continue

            if response.status_code >= 500 and attempt < total_attempts:
                wait_seconds = RETRY_BACKOFF_BASE * (2 ** (attempt - 1))
                logger.warning(
                    "HTTP %d em %s/%s (tentativa %d/%d). "
                    "Nova tentativa em %.1fs.",
                    response.status_code,
                    endpoint,
                    call,
                    attempt,
                    total_attempts,
                    wait_seconds,
                )
                time.sleep(wait_seconds)
                continue

            break

        if response is None:
            raise OmieAPIError(
                f"Falha inesperada ao chamar {call} em {endpoint}: resposta HTTP ausente."
            )

        if response.status_code != 200:
            raise OmieAPIError(
                f"Erro HTTP {response.status_code} ao chamar {call} em {endpoint}: "
                f"{response.text}"
            )

        data = response.json()

        # Omie can return HTTP 200 with a fault in the JSON body
        if "faultstring" in data:
            raise OmieAPIError(f"Erro da API Omie ao chamar {call}: {data['faultstring']}")

        return data

    @staticmethod
    def _extract_redundant_wait_seconds(response: requests.Response) -> int | None:
        """
        Returns wait time (seconds) when Omie reports REDUNDANT consumption.
        Expected pattern:
        "Consumo redundante detectado. Aguarde 53 segundos ... (REDUNDANT)."
        """
        try:
            data = response.json()
        except ValueError:
            return None

        faultstring = str(data.get("faultstring", "") or "")
        if "REDUNDANT" not in faultstring.upper():
            return None

        match = re.search(r"aguarde\s+(\d+)\s+segundos", faultstring, re.IGNORECASE)
        if not match:
            return REDUNDANT_WAIT_DEFAULT

        seconds = int(match.group(1))
        return max(1, min(seconds, REDUNDANT_WAIT_MAX))

    def paginate(
        self,
        endpoint: str,
        call: str,
        params: dict[str, Any],
        list_key: str,
        page_size: int = 50,
        max_paginas: int | None = None,
    ) -> list[dict[str, Any]]:
        """
        Iterate over all pages of an Omie endpoint and return all records.
        """
        all_records: list[dict[str, Any]] = []
        page = 1
        total_pages = 1

        mode = f"(limitado a {max_paginas} pagina(s))" if max_paginas else ""
        logger.info(
            "Iniciando extracao paginada: endpoint=%s | call=%s %s",
            endpoint,
            call,
            mode,
        )

        while page <= total_pages:
            if max_paginas is not None and page > max_paginas:
                logger.info("  Limite de %d pagina(s) atingido. Interrompendo.", max_paginas)
                break

            page_params = {
                **params,
                "pagina": page,
                "registros_por_pagina": page_size,
            }

            data = self.call(endpoint, call, page_params)

            total_pages = int(data.get("total_de_paginas", 1))
            records: list[dict[str, Any]] = data.get(list_key, [])
            all_records.extend(records)

            logger.info(
                "  Pagina %d/%d obtida - %d registros nesta pagina",
                page,
                total_pages,
                len(records),
            )

            page += 1

        logger.info(
            "Extracao concluida: endpoint=%s | total=%d registros",
            endpoint,
            len(all_records),
        )

        return all_records
