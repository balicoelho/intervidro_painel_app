"""
Lógica de enriquecimento e transformação das Ordens de Produção.

Este módulo é responsável por:
  - Construir dicionários de lookup (O(1)) para clientes, produtos e pedidos.
  - Extrair o número de pedido embutido no texto de observações da OP.
  - Enriquecer cada OP combinando dados do listing e do detalhe completo.
  - Calcular a coluna "Quantidade em Chapas" com base na medida embutida
    no nome do produto malha.

Mapeamento de campos confirmado pelos JSONs reais da API:

  ListarOrdemProducao (resumo):
    identificacao.cNumOP          → número legível da OP
    identificacao.nCodOP          → chave primária da OP
    identificacao.nCodProduto     → código do produto principal
    identificacao.nQtde           → quantidade do produto principal
    identificacao.dDtPrevisao     → data de previsão
    infAdicionais.dDtConclusao    → data de entrega/conclusão  (NÃO em identificacao)
    infAdicionais.dDtInicio       → data de início             (NÃO em identificacao)
    observacoes.cObs              → texto livre com nº do pedido embutido

  ConsultarOrdemProducao (detalhe):
    itensDetalhes[].nIdProdutoMalha → código do produto malha  (itens vem null)
    itensDetalhes[].nQtde           → quantidade de malha
    NOTA: nCodCliente NÃO existe em nenhum endpoint de OP.

  Rota para o nome do cliente:
    observacoes.cObs → regex → numero_pedido
    → ConsultarPedido.pedido_venda_produto.cabecalho.codigo_cliente
    → ListarClientes.codigo_cliente → nome_fantasia / razao_social
"""

import html
import logging
import re
import unicodedata
from typing import Any

from .zona_classifier import classificar_zona

logger = logging.getLogger(__name__)

# Sentinela para campos não encontrados no lookup
NAO_ENCONTRADO = "[NÃO ENCONTRADO]"
SEM_PEDIDO_VENDA = "Sem pedido de venda"

ETAPAS_POR_CODIGO: dict[str, str] = {
    "10": "A Produzir",
    "20": "Corte",
    "30": "Lapidação",
    "40": "Produção concluida",
    "60": "Expedição",
    "80": "Entregue",
}

# Regex para extrair o token de medida no formato L*A (ex: "3,21*2,40")
_MEDIDA_RE = re.compile(r"^(\d+[,.]?\d*)\*(\d+[,.]?\d*)$")

# Regex para extrair número do pedido no texto de observações.
# Cobre padrões já vistos no sistema:
#   - "...pedido de venda nº 13399..."
#   - "...PEDIDO 13796"
_PEDIDO_OBS_RE = re.compile(
    r"\bpedido(?:\s+de\s+venda)?(?:\s*[^\d]{0,18})?(\d{3,})(?!\d)",
    re.IGNORECASE,
)
_APROVEITAMENTO_RE = re.compile(
    r"(\d{1,3})\s*%\s*(bom|otimo|ótimo|pessimo|péssimo|ruim)",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Builders de lookup
# ---------------------------------------------------------------------------


def construir_lookup_clientes(clientes: list[dict[str, Any]]) -> dict[int, str]:
    """
    Constrói um dicionário indexado por código interno de cliente.

    Usa `nome_fantasia` quando preenchido, caso contrário `razao_social`.

    Args:
        clientes: Lista de clientes retornada pela API geral/clientes.

    Returns:
        Dicionário no formato { codigo_cliente: nome }.
    """
    lookup: dict[int, str] = {}

    for cliente in clientes:
        # Campo confirmado pelo JSON real da API: codigo_cliente_omie
        codigo = cliente.get("codigo_cliente_omie")
        if codigo is None:
            continue

        nome = (cliente.get("nome_fantasia") or "").strip()
        if not nome:
            nome = (cliente.get("razao_social") or "").strip()

        lookup[int(codigo)] = html.unescape(nome) or NAO_ENCONTRADO

    logger.info("Lookup de clientes construído: %d entradas.", len(lookup))
    return lookup


def construir_lookup_produtos(produtos: list[dict[str, Any]]) -> dict[int, str]:
    """
    Constrói um dicionário indexado por código interno de produto.

    Args:
        produtos: Lista de produtos retornada pela API geral/produtos.

    Returns:
        Dicionário no formato { codigo_produto: descricao }.
    """
    lookup: dict[int, str] = {}

    for produto in produtos:
        codigo = produto.get("codigo_produto")
        if codigo is None:
            continue

        descricao = (produto.get("descricao") or "").strip()
        lookup[int(codigo)] = html.unescape(descricao) or NAO_ENCONTRADO

    logger.info("Lookup de produtos construído: %d entradas.", len(lookup))
    return lookup


def construir_lookup_pedido_para_cliente(
    pedidos: list[dict[str, Any]],
) -> dict[str, int]:
    """
    Constrói um dicionário que mapeia número do pedido ao código do cliente.

    Como `nCodCliente` não existe em nenhum endpoint de OP, a rota para o
    cliente é: número do pedido (extraído de observacoes.cObs) →
    cabecalho.codigo_cliente do pedido de venda.

    Args:
        pedidos: Lista de pedidos retornada pela API produtos/pedido.

    Returns:
        Dicionário no formato { str(numero_pedido): codigo_cliente }.
    """
    lookup: dict[str, int] = {}

    for pedido in pedidos:
        cabecalho = pedido.get("cabecalho", {})
        # numero_pedido vem como string na API (ex: "4167") — confirmado pelo JSON real
        numero = cabecalho.get("numero_pedido")
        # codigo_cliente vem como int (ex: 1816929730) — confirmado pelo JSON real
        cod_cliente = cabecalho.get("codigo_cliente")

        if numero is not None and cod_cliente is not None:
            lookup[str(numero)] = int(cod_cliente)

    logger.info(
        "Lookup pedido->cliente construido: %d entradas.", len(lookup)
    )
    return lookup


# ---------------------------------------------------------------------------
# Extração do número de pedido a partir do texto de observações
# ---------------------------------------------------------------------------


def extrair_numero_pedido_do_obs(cobs: str | None) -> str:
    """
    Tenta extrair o número do pedido de venda do campo `observacoes.cObs`.

    Padrão observado na API:
        "Criada automaticamente a partir do item do pedido de venda nº 13399Observações..."

    Args:
        cobs: Texto do campo observacoes.cObs.

    Returns:
        Número do pedido como string, ou string vazia se não encontrado.
    """
    if not cobs:
        return ""

    match = _PEDIDO_OBS_RE.search(cobs)
    return match.group(1) if match else ""


def _normalizar_sem_acentos(valor: str) -> str:
    """Normaliza texto removendo acentos e convertendo para maiúsculas."""
    sem_acentos = "".join(
        c for c in unicodedata.normalize("NFD", valor) if unicodedata.category(c) != "Mn"
    )
    return sem_acentos.upper()


def extrair_percentual_aproveitamento_do_obs(cobs: str | None) -> tuple[str, str]:
    """
    Extrai percentual (%) e aproveitamento do texto `observacoes.cObs`.

    Exemplo:
        "...NATURÊ92%OTIMO" -> ("92%", "OTIMO")
    """
    if not cobs:
        return "", ""

    match = _APROVEITAMENTO_RE.search(cobs)
    if not match:
        return "", ""

    percentual = f"{match.group(1)}%"
    aproveitamento = _normalizar_sem_acentos(match.group(2))
    return percentual, aproveitamento


def construir_lookup_enderecos_clientes(
    clientes: list[dict[str, Any]],
) -> dict[int, dict[str, str]]:
    """
    Constrói lookup { codigo_cliente: {bairro, cidade, uf} }.

    Args:
        clientes: Lista de clientes retornada pela API geral/clientes.

    Returns:
        Dicionário no formato { codigo_cliente: {bairro, cidade, uf} }.
    """
    lookup: dict[int, dict[str, str]] = {}
    for cliente in clientes:
        codigo = cliente.get("codigo_cliente_omie")
        if codigo is None:
            continue
        lookup[int(codigo)] = {
            "bairro": (cliente.get("bairro") or "").strip(),
            "cidade": (cliente.get("cidade") or "").strip(),
            "uf": (cliente.get("estado") or "").strip(),
        }
    logger.info("Lookup de endereços construído: %d entradas.", len(lookup))
    return lookup


def construir_lookup_pedido_valor_peso(
    pedidos: list[dict[str, Any]],
) -> tuple[dict[tuple[str, int], float], dict[str, float]]:
    """
    Constrói dois lookups a partir da lista de pedidos de venda:
      - lookup_valor: { (numero_pedido, codigo_produto): valor_total }
      - lookup_peso:  { numero_pedido: peso_bruto }

    O valor_total é obtido de det[].produto.valor_total (para o produto
    cujo codigo_produto coincide com o nCodProduto da OP).
    O peso_bruto é obtido de frete.peso_bruto do pedido.

    Args:
        pedidos: Lista de pedidos retornada por extrair_pedidos_por_numeros.

    Returns:
        Tupla (lookup_valor, lookup_peso).
    """
    lookup_valor: dict[tuple[str, int], float] = {}
    lookup_peso: dict[str, float] = {}

    for pedido in pedidos:
        cabecalho = pedido.get("cabecalho", {})
        numero = str(cabecalho.get("numero_pedido", ""))
        if not numero:
            continue

        frete = pedido.get("frete", {})
        peso = frete.get("peso_bruto")
        if peso is not None:
            try:
                lookup_peso[numero] = float(peso)
            except (TypeError, ValueError):
                pass

        for det in pedido.get("det", []):
            produto = det.get("produto", {})
            cod_produto = produto.get("codigo_produto")
            valor = produto.get("valor_total")
            if cod_produto is not None and valor is not None:
                try:
                    lookup_valor[(numero, int(cod_produto))] = float(valor)
                except (TypeError, ValueError):
                    pass

    logger.info(
        "Lookup valor (pedido,produto): %d entradas; peso: %d entradas.",
        len(lookup_valor),
        len(lookup_peso),
    )
    return lookup_valor, lookup_peso


def coletar_numeros_pedido(ops: list[dict[str, Any]]) -> list[str]:
    """
    Coleta os números de pedido únicos embutidos nas observações das OPs.

    Args:
        ops: Lista de OPs brutas retornadas por ListarOrdemProducao.

    Returns:
        Lista de números de pedido únicos (sem duplicatas).
    """
    numeros: set[str] = set()

    for op in ops:
        cobs = op.get("observacoes", {}).get("cObs", "")
        numero = extrair_numero_pedido_do_obs(cobs)
        if numero:
            numeros.add(numero)

    logger.info(
        "%d número(s) de pedido único(s) identificado(s) nas observações das OPs.",
        len(numeros),
    )
    return list(numeros)


# ---------------------------------------------------------------------------
# Regra de negócio — Quantidade em Chapas
# ---------------------------------------------------------------------------


def _parse_medida(token: str) -> tuple[float, float] | None:
    """
    Tenta extrair largura e altura de um token no formato "L*A".

    Aceita vírgula ou ponto como separador decimal.

    Args:
        token: String do tipo "3,21*2,40" ou "3.21*2.40".

    Returns:
        Tupla (largura, altura) ou None se o token não corresponder ao padrão.
    """
    match = _MEDIDA_RE.match(token.strip())
    if not match:
        return None

    try:
        largura = float(match.group(1).replace(",", "."))
        altura = float(match.group(2).replace(",", "."))
        return largura, altura
    except ValueError:
        return None


def calcular_quantidade_chapas(
    nome_produto_malha: str | None,
    qtde_malha: float | None,
) -> float | None:
    """
    Calcula a quantidade de chapas necessária para a OP.

    A medida da chapa é extraída do último token do nome do produto malha,
    no formato "L*A" (ex: "3,21*2,40").

    Fórmula: qtde_malha / (largura * altura), arredondado em 4 casas decimais.

    Args:
        nome_produto_malha: Descrição completa do produto malha (ex:
            "Vidro Laminado Cool Lite 150 ST 8mm 3,21*2,40").
        qtde_malha: Quantidade do produto malha na OP.

    Returns:
        Quantidade em chapas arredondada em 4 casas decimais, ou None se
        não for possível calcular (medida ausente, inválida ou qtde zero).
    """
    if not nome_produto_malha or qtde_malha is None:
        return None

    partes = nome_produto_malha.strip().split()
    if not partes:
        return None

    ultimo_token = partes[-1]
    medida = _parse_medida(ultimo_token)

    if medida is None:
        logger.warning(
            "Não foi possível extrair a medida do produto malha: '%s'. "
            "Token analisado: '%s'. Coluna 'Quantidade em Chapas' ficará vazia.",
            nome_produto_malha,
            ultimo_token,
        )
        return None

    largura, altura = medida
    area = largura * altura

    if area == 0:
        logger.warning(
            "Área calculada é zero para o produto malha '%s'. "
            "Coluna 'Quantidade em Chapas' ficará vazia.",
            nome_produto_malha,
        )
        return None

    return round(qtde_malha / area, 4)


# ---------------------------------------------------------------------------
# Extração de campos de malha do detalhe da OP
# ---------------------------------------------------------------------------


def _extrair_malha_do_detalhe(detalhe: dict[str, Any]) -> dict[str, Any]:
    """
    Extrai os campos de malha do detalhe completo de uma OP
    (retornado por ConsultarOrdemProducao).

    Confirmado pela API real: os itens de malha estão em `itensDetalhes`.
    A chave `itens` vem como null nessa versão da API.

    Args:
        detalhe: Dicionário completo da OP retornado por ConsultarOrdemProducao.

    Returns:
        Dicionário com `nIdProdutoMalha` e `nQtde`, possivelmente None.
    """
    # Ordem de prioridade: chave confirmada primeiro, demais como fallback
    for chave_lista in ("itensDetalhes", "malha", "itens_malha", "componentes"):
        itens = detalhe.get(chave_lista)
        if isinstance(itens, list) and itens:
            primeiro = itens[0]
            if "nIdProdutoMalha" in primeiro or "nQtde" in primeiro:
                return {
                    "nIdProdutoMalha": primeiro.get("nIdProdutoMalha"),
                    "nQtde": primeiro.get("nQtde"),
                }

    return {"nIdProdutoMalha": None, "nQtde": None}


# ---------------------------------------------------------------------------
# Enriquecimento de OPs
# ---------------------------------------------------------------------------


def enriquecer_op(
    op_resumida: dict[str, Any],
    detalhe_op: dict[str, Any] | None,
    lookup_clientes: dict[int, str],
    lookup_produtos: dict[int, str],
    lookup_pedido_para_cliente: dict[str, int],
    lookup_enderecos: dict[int, dict[str, str]] | None = None,
    lookup_pedido_valor: dict[tuple[str, int], float] | None = None,
    lookup_pedido_peso: dict[str, float] | None = None,
) -> dict[str, Any]:
    """
    Enriquece uma Ordem de Produção com dados de clientes, produtos e pedidos.

    Fluxo de campos:
      - Resumo  (ListarOrdemProducao)  → cNumOP, nCodProduto, nQtde, datas, cObs
      - Detalhe (ConsultarOrdemProducao) → itensDetalhes (malha)
      - cObs → regex → numero_pedido → lookup_pedido_para_cliente → cod_cliente
        → lookup_clientes → nome_cliente

    Args:
        op_resumida: Dicionário da OP no formato do listing.
        detalhe_op: Dicionário completo da OP (ConsultarOrdemProducao),
                    ou None se a consulta falhou.
        lookup_clientes: Dicionário { codigo_cliente: nome }.
        lookup_produtos: Dicionário { codigo_produto: descricao }.
        lookup_pedido_para_cliente: Dicionário { str(numero_pedido): codigo_cliente }.

    Returns:
        Dicionário com todos os campos necessários para a planilha Excel.
    """
    # --- Blocos do resumo ---
    identificacao: dict[str, Any] = op_resumida.get("identificacao", {})
    inf_adicionais: dict[str, Any] = op_resumida.get("infAdicionais", {})
    observacoes: dict[str, Any] = op_resumida.get("observacoes", {})

    num_op: str = str(identificacao.get("cNumOP", ""))
    cod_produto: int | None = identificacao.get("nCodProduto")
    qtde_produto: float | None = identificacao.get("nQtde")

    # dDtPrevisao fica em identificacao; dDtConclusao e dDtInicio em infAdicionais
    dt_previsao: str = identificacao.get("dDtPrevisao", "")
    dt_conclusao: str = inf_adicionais.get("dDtConclusao", "")
    dt_inicio: str = inf_adicionais.get("dDtInicio", "")
    c_etapa: str = str(inf_adicionais.get("cEtapa", "") or "")

    # Número do pedido extraído do texto livre de observações
    cobs: str = observacoes.get("cObs", "")
    numero_pedido: str = extrair_numero_pedido_do_obs(cobs)
    percentual, aproveitamento = extrair_percentual_aproveitamento_do_obs(cobs)

    # --- Campos do detalhe (malha) ---
    cod_produto_malha: int | None = None
    qtde_malha: float | None = None

    if detalhe_op is not None:
        malha = _extrair_malha_do_detalhe(detalhe_op)
        cod_produto_malha = malha.get("nIdProdutoMalha")
        qtde_malha = malha.get("nQtde")
        c_etapa_detalhe = detalhe_op.get("infAdicionais", {}).get("cEtapa")
        if c_etapa_detalhe is not None:
            c_etapa = str(c_etapa_detalhe)
    nome_etapa: str = ETAPAS_POR_CODIGO.get(c_etapa, c_etapa)

    # --- Rota cliente: pedido → codigo_cliente → nome + endereço ---
    nome_cliente = NAO_ENCONTRADO
    bairro = ""
    cidade = ""
    uf = ""
    if numero_pedido:
        cod_cliente = lookup_pedido_para_cliente.get(numero_pedido)
        if cod_cliente is not None:
            nome_cliente = lookup_clientes.get(cod_cliente, NAO_ENCONTRADO)
            if nome_cliente == NAO_ENCONTRADO:
                logger.warning(
                    "Cliente não encontrado: codigo_cliente=%s "
                    "(pedido %s, OP %s)",
                    cod_cliente,
                    numero_pedido,
                    num_op,
                )
            if lookup_enderecos:
                end = lookup_enderecos.get(cod_cliente, {})
                bairro = end.get("bairro", "")
                cidade = end.get("cidade", "")
                uf = end.get("uf", "")
        else:
            nome_cliente = "Pedido não localizado"
            logger.warning(
                "Pedido %s não encontrado no lookup de pedidos (OP %s).",
                numero_pedido,
                num_op,
            )
    else:
        nome_cliente = SEM_PEDIDO_VENDA
        logger.warning(
            "Número de pedido não identificado no cObs da OP %s. "
            "Nome do cliente será '%s'.",
            num_op,
            SEM_PEDIDO_VENDA,
        )

    # --- Valor BRL e Peso do pedido ---
    valor_brl: float | None = None
    if lookup_pedido_valor and numero_pedido and cod_produto is not None:
        valor_brl = lookup_pedido_valor.get((numero_pedido, int(cod_produto)))

    peso: float | None = None
    if lookup_pedido_peso and numero_pedido:
        peso = lookup_pedido_peso.get(numero_pedido)

    # --- Lookup do produto principal ---
    nome_produto = NAO_ENCONTRADO
    if cod_produto is not None:
        nome_produto = lookup_produtos.get(int(cod_produto), NAO_ENCONTRADO)
        if nome_produto == NAO_ENCONTRADO:
            logger.warning(
                "Produto principal não encontrado: nCodProduto=%s (OP %s)",
                cod_produto,
                num_op,
            )

    # --- Lookup do produto malha ---
    nome_produto_malha = NAO_ENCONTRADO
    if cod_produto_malha is not None:
        nome_produto_malha = lookup_produtos.get(
            int(cod_produto_malha), NAO_ENCONTRADO
        )
        if nome_produto_malha == NAO_ENCONTRADO:
            logger.warning(
                "Produto malha não encontrado: nIdProdutoMalha=%s (OP %s)",
                cod_produto_malha,
                num_op,
            )

    # --- Cálculo de Quantidade em Chapas ---
    nome_malha_para_calculo = (
        nome_produto_malha if nome_produto_malha != NAO_ENCONTRADO else None
    )
    qtde_chapas = calcular_quantidade_chapas(nome_malha_para_calculo, qtde_malha)

    return {
        "num_op": num_op,
        "nome_cliente": html.unescape(nome_cliente or ""),
        "bairro": bairro,
        "cidade": cidade,
        "uf": uf,
        "zona": classificar_zona(bairro, cidade),
        "nome_produto": html.unescape(nome_produto or ""),
        "nome_produto_malha": html.unescape(nome_produto_malha or ""),
        "qtde_produto": qtde_produto,
        "qtde_malha": qtde_malha,
        "dt_previsao": dt_previsao,
        "dt_conclusao": dt_conclusao,
        "dt_inicio": dt_inicio,
        "qtde_chapas": qtde_chapas,
        "numero_pedido": numero_pedido,
        "etapa": nome_etapa,
        "percentual": percentual,
        "aproveitamento": aproveitamento,
        "valor_brl": valor_brl,
        "peso": peso,
    }


def transformar_ops(
    ops_resumidas: list[dict[str, Any]],
    detalhes_por_cod: dict[int, dict[str, Any]],
    lookup_clientes: dict[int, str],
    lookup_produtos: dict[int, str],
    lookup_pedido_para_cliente: dict[str, int],
    lookup_enderecos: dict[int, dict[str, str]] | None = None,
    lookup_pedido_valor: dict[tuple[str, int], float] | None = None,
    lookup_pedido_peso: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    """
    Aplica `enriquecer_op` a todas as Ordens de Produção.

    Args:
        ops_resumidas: Lista de OPs no formato do listing (ListarOrdemProducao).
        detalhes_por_cod: Dicionário { nCodOP: detalhe_completo } obtido via
                          ConsultarOrdemProducao.
        lookup_clientes: Dicionário { codigo_cliente: nome }.
        lookup_produtos: Dicionário { codigo_produto: descricao }.
        lookup_pedido_para_cliente: Dicionário { str(numero_pedido): codigo_cliente }.

    Returns:
        Lista de dicionários prontos para exportação ao Excel.
    """
    logger.info("Transformando %d Ordens de Produção...", len(ops_resumidas))

    resultado: list[dict[str, Any]] = []

    for op in ops_resumidas:
        n_cod_op: int | None = op.get("identificacao", {}).get("nCodOP")
        detalhe = detalhes_por_cod.get(int(n_cod_op)) if n_cod_op else None

        registro = enriquecer_op(
            op_resumida=op,
            detalhe_op=detalhe,
            lookup_clientes=lookup_clientes,
            lookup_produtos=lookup_produtos,
            lookup_pedido_para_cliente=lookup_pedido_para_cliente,
            lookup_enderecos=lookup_enderecos,
            lookup_pedido_valor=lookup_pedido_valor,
            lookup_pedido_peso=lookup_pedido_peso,
        )
        resultado.append(registro)

    logger.info("Transformação concluída: %d registros prontos.", len(resultado))
    return resultado
