"""
Geração da planilha Excel com as Ordens de Produção enriquecidas.

Utiliza openpyxl para criar o arquivo .xlsx com:
  - Cabeçalho com fundo azul escuro e texto branco em negrito.
  - Linhas de dados com alternância de cores (branco / cinza claro).
  - Colunas de data formatadas como DD/MM/AAAA.
  - Coluna "Quantidade em Chapas" formatada com 4 casas decimais.
  - Filtro automático no cabeçalho.
  - Largura de colunas ajustada automaticamente ao conteúdo.
"""

import logging
from datetime import datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constantes de estilo
# ---------------------------------------------------------------------------

COR_CABECALHO_FUNDO = "1F3864"   # Azul escuro
COR_CABECALHO_FONTE = "FFFFFF"   # Branco
COR_LINHA_PAR = "F2F2F2"         # Cinza claro
COR_LINHA_IMPAR = "FFFFFF"       # Branco

FORMATO_DATA = "DD/MM/AAAA"
FORMATO_DECIMAL_4 = "#,##0.0000"

# ---------------------------------------------------------------------------
# Definição das colunas
# ---------------------------------------------------------------------------

# Cada tupla: (cabeçalho exibido, chave no dicionário da OP, tipo)
# tipo pode ser: "texto", "data", "numero", "decimal4"
COLUNAS: list[tuple[str, str, str]] = [
    ("Número da OP",               "num_op",             "texto"),
    ("Número do Pedido",           "numero_pedido",      "texto"),
    ("%",                          "percentual",         "texto"),
    ("Aproveitamento",             "aproveitamento",     "texto"),
    ("Etapa",                      "etapa",              "texto"),
    ("Nome do Cliente",            "nome_cliente",        "texto"),
    ("Nome do Produto",            "nome_produto",        "texto"),
    ("Nome MP",                    "nome_produto_malha",  "texto"),
    ("Quantidade do Produto",      "qtde_produto",        "numero"),
    ("Quantidade MP",              "qtde_malha",          "numero"),
    ("Data de Previsão de Corte",  "dt_previsao",         "data"),
    ("Data de Entrega",            "dt_conclusao",        "data"),
    ("Data de Início",             "dt_inicio",           "data"),
    ("Quantidade em Chapas",       "qtde_chapas",         "decimal4"),
]

# Largura mínima e máxima de colunas (em unidades de caractere)
COL_MIN_WIDTH = 12
COL_MAX_WIDTH = 60


def _parse_data_omie(valor: str | None) -> datetime | None:
    """
    Converte uma string de data no formato Omie (DD/MM/AAAA) para datetime.

    Args:
        valor: String de data ou None.

    Returns:
        Objeto datetime ou None se o valor for vazio ou inválido.
    """
    if not valor or valor.strip() in ("", "00/00/0000"):
        return None
    try:
        return datetime.strptime(valor.strip(), "%d/%m/%Y")
    except ValueError:
        logger.debug("Data inválida ignorada: '%s'", valor)
        return None


def _ajustar_largura_colunas(ws: Any) -> None:
    """
    Ajusta a largura de cada coluna com base no conteúdo de todas as células.

    Args:
        ws: Worksheet do openpyxl.
    """
    for col_cells in ws.columns:
        max_length = 0
        col_letter = get_column_letter(col_cells[0].column)

        for cell in col_cells:
            if cell.value is not None:
                try:
                    cell_len = len(str(cell.value))
                    if cell_len > max_length:
                        max_length = cell_len
                except Exception:
                    pass

        adjusted = min(max(max_length + 2, COL_MIN_WIDTH), COL_MAX_WIDTH)
        ws.column_dimensions[col_letter].width = adjusted


def exportar_excel(
    dados: list[dict[str, Any]],
    caminho_saida: str,
) -> None:
    """
    Gera o arquivo Excel com as Ordens de Produção enriquecidas.

    Args:
        dados: Lista de dicionários com os campos das OPs prontos para exportação.
        caminho_saida: Caminho completo do arquivo .xlsx a ser criado.
    """
    logger.info("Gerando planilha Excel: %s", caminho_saida)

    wb = Workbook()
    ws = wb.active
    ws.title = "Ordens de Produção"

    # --- Estilos do cabeçalho ---
    fill_cabecalho = PatternFill(
        fill_type="solid", fgColor=COR_CABECALHO_FUNDO
    )
    font_cabecalho = Font(
        bold=True, color=COR_CABECALHO_FONTE, name="Calibri", size=11
    )
    alinhamento_centro = Alignment(horizontal="center", vertical="center")

    # --- Estilos de linhas ---
    fill_par = PatternFill(fill_type="solid", fgColor=COR_LINHA_PAR)
    fill_impar = PatternFill(fill_type="solid", fgColor=COR_LINHA_IMPAR)
    font_dados = Font(name="Calibri", size=10)

    # --- Escrever cabeçalho ---
    for col_idx, (titulo, _, _) in enumerate(COLUNAS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=titulo)
        cell.fill = fill_cabecalho
        cell.font = font_cabecalho
        cell.alignment = alinhamento_centro

    # --- Escrever linhas de dados ---
    for row_idx, registro in enumerate(dados, start=2):
        fill_linha = fill_par if row_idx % 2 == 0 else fill_impar

        for col_idx, (_, chave, tipo) in enumerate(COLUNAS, start=1):
            valor_bruto = registro.get(chave)
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.fill = fill_linha
            cell.font = font_dados

            if tipo == "data":
                dt = _parse_data_omie(valor_bruto)
                if dt is not None:
                    cell.value = dt
                    cell.number_format = "DD/MM/YYYY"
                else:
                    cell.value = None

            elif tipo == "decimal4":
                if valor_bruto is not None:
                    cell.value = float(valor_bruto)
                    cell.number_format = FORMATO_DECIMAL_4
                else:
                    cell.value = None

            elif tipo == "numero":
                if valor_bruto is not None:
                    try:
                        cell.value = float(valor_bruto)
                    except (ValueError, TypeError):
                        cell.value = valor_bruto
                else:
                    cell.value = None

            else:  # texto
                cell.value = valor_bruto if valor_bruto is not None else ""

    # --- Filtro automático no cabeçalho ---
    ultima_coluna = get_column_letter(len(COLUNAS))
    ws.auto_filter.ref = f"A1:{ultima_coluna}1"

    # --- Congelar linha de cabeçalho ---
    ws.freeze_panes = "A2"

    # --- Ajustar largura das colunas ---
    _ajustar_largura_colunas(ws)

    wb.save(caminho_saida)
    logger.info(
        "Planilha salva com sucesso: %s (%d registros).",
        caminho_saida,
        len(dados),
    )
