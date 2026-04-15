"""Cliente genérico para chamadas à API Omie com suporte a paginação automática."""

import logging
from typing import Any

import requests

logger = logging.getLogger(__name__)


class OmieAPIClient:
    """Cliente HTTP para a API Omie.

    Encapsula autenticação, envio de requisições POST e
    iteração automática por todas as páginas de um endpoint.
    """

    BASE_URL = "https://app.omie.com.br/api/v1"
    REGISTROS_POR_PAGINA = 50

    def __init__(self, app_key: str, app_secret: str) -> None:
        """Inicializa o cliente com as credenciais da aplicação.

        Args:
            app_key: Chave da aplicação Omie.
            app_secret: Segredo da aplicação Omie.
        """
        self._app_key = app_key
        self._app_secret = app_secret
        self._session = requests.Session()
        # Ignore proxy env vars from the host machine.
        self._session.trust_env = False
        self._session.headers.update({"Content-Type": "application/json"})

    def _post(self, endpoint: str, call: str, param: dict[str, Any]) -> dict[str, Any]:
        """Executa uma requisição POST para um endpoint da API Omie.

        Args:
            endpoint: Caminho do endpoint relativo à BASE_URL (ex: "geral/produtos/").
            call: Nome da call a ser invocada na API.
            param: Dicionário com os parâmetros da requisição.

        Returns:
            Dicionário com a resposta da API.

        Raises:
            requests.HTTPError: Se o status HTTP da resposta não for 200.
            ValueError: Se a API retornar uma resposta de erro no corpo JSON.
        """
        url = f"{self.BASE_URL}/{endpoint}"
        payload = {
            "app_key": self._app_key,
            "app_secret": self._app_secret,
            "call": call,
            "param": [param],
        }

        logger.debug("POST %s | call=%s | pagina=%s", url, call, param.get("pagina", "—"))

        response = self._session.post(url, json=payload, timeout=60)

        if response.status_code != 200:
            logger.error(
                "Erro HTTP %s em %s (call=%s): %s",
                response.status_code,
                url,
                call,
                response.text[:500],
            )
            response.raise_for_status()

        data = response.json()

        if "faultstring" in data:
            raise ValueError(
                f"Erro da API Omie em '{endpoint}' (call='{call}'): {data['faultstring']}"
            )

        return data

    def paginar_npagina(
        self,
        endpoint: str,
        call: str,
        param_base: dict[str, Any],
        chave_lista: str,
    ) -> list[dict[str, Any]]:
        """Itera por todas as páginas usando o esquema nPagina/nTotPaginas da API Omie.

        Usar para endpoints que não aceitam pagina/registros_por_pagina mas
        aceitam nPagina (ex: estoque/consulta/ com ListarPosEstoque).

        Args:
            endpoint: Caminho do endpoint relativo à BASE_URL.
            call: Nome da call a ser invocada.
            param_base: Parâmetros base da requisição (sem nPagina).
            chave_lista: Nome da chave no JSON de resposta que contém a lista de registros.

        Returns:
            Lista com todos os registros de todas as páginas.
        """
        todos: list[dict[str, Any]] = []
        pagina = 1

        while True:
            param = {**param_base, "nPagina": pagina}
            data = self._post(endpoint, call, param)

            registros = data.get(chave_lista, [])
            total_paginas = int(data.get("nTotPaginas", 1))
            total_registros = int(data.get("nTotRegistros", len(registros)))

            logger.info(
                "  [%s | call=%s] Página %d/%d — %d registros nesta página (total: %d)",
                endpoint,
                call,
                pagina,
                total_paginas,
                len(registros),
                total_registros,
            )

            todos.extend(registros)

            if pagina >= total_paginas:
                break

            pagina += 1

        logger.info(
            "[%s | call=%s] Extração concluída — %d registros obtidos no total.",
            endpoint,
            call,
            len(todos),
        )
        return todos

    def paginar(
        self,
        endpoint: str,
        call: str,
        param_base: dict[str, Any],
        chave_lista: str,
    ) -> list[dict[str, Any]]:
        """Itera por todas as páginas de um endpoint e retorna a lista completa de registros.

        Args:
            endpoint: Caminho do endpoint relativo à BASE_URL.
            call: Nome da call a ser invocada.
            param_base: Parâmetros base da requisição (sem pagina/registros_por_pagina).
            chave_lista: Nome da chave no JSON de resposta que contém a lista de registros.

        Returns:
            Lista com todos os registros de todas as páginas.
        """
        todos: list[dict[str, Any]] = []
        pagina = 1

        while True:
            param = {
                **param_base,
                "pagina": pagina,
                "registros_por_pagina": self.REGISTROS_POR_PAGINA,
            }
            data = self._post(endpoint, call, param)

            registros = data.get(chave_lista, [])
            total_paginas = int(data.get("total_de_paginas", 1))
            total_registros = int(data.get("total_de_registros", len(registros)))

            logger.info(
                "  [%s | call=%s] Página %d/%d — %d registros nesta página (total: %d)",
                endpoint,
                call,
                pagina,
                total_paginas,
                len(registros),
                total_registros,
            )

            todos.extend(registros)

            if pagina >= total_paginas:
                break

            pagina += 1

        logger.info(
            "[%s | call=%s] Extração concluída — %d registros obtidos no total.",
            endpoint,
            call,
            len(todos),
        )
        return todos
