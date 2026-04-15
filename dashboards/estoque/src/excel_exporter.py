"""Geração da planilha Excel com openpyxl para o relatório de estoque."""

import logging
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

logger = logging.getLogger(__name__)

# Paleta de cores
COR_CABECALHO_FUNDO = "1F3864"
COR_LINHA_ALTERNADA = "F2F2F2"
COR_LINHA_BRANCA = "FFFFFF"

# Colunas na ordem exata do relatório
COLUNAS = [
    "Código",
    "Descrição do Produto",
    "Saldo",
    "Reservado",
    "Disponível",
    "Medida",
    "Qtd. Chapas — Saldo",
    "Qtd. Chapas — Reservado",
    "Previsão de Saída",
    "Qtd. Chapas — Previsão Saída",
    "Disponível Chapas",
]

# Colunas numéricas com 2 casas decimais
COLUNAS_NUMERO_2 = {"Saldo", "Reservado", "Disponível", "Previsão de Saída"}

# Colunas de chapas com 4 casas decimais
COLUNAS_CHAPAS_4 = {
    "Qtd. Chapas — Saldo",
    "Qtd. Chapas — Reservado",
    "Qtd. Chapas — Previsão Saída",
    "Disponível Chapas",
}


def _largura_otima(ws, col_idx: int, nome_coluna: str) -> float:
    """Calcula a largura ideal de uma coluna com base no conteúdo das células.

    Args:
        ws: Worksheet do openpyxl.
        col_idx: Índice da coluna (1-based).
        nome_coluna: Nome da coluna para uso como comprimento mínimo.

    Returns:
        Largura recomendada em unidades de caractere.
    """
    max_len = len(nome_coluna)
    col_letter = get_column_letter(col_idx)

    for cell in ws[col_letter]:
        if cell.value is not None:
            tamanho = len(str(cell.value))
            if tamanho > max_len:
                max_len = tamanho

    return min(max_len + 4, 60)


def exportar_excel(linhas: list[dict[str, Any]], caminho_arquivo: str) -> None:
    """Gera a planilha Excel com os dados de estoque de matéria prima.

    Aplica cabeçalho estilizado, alternância de cores nas linhas, formatação
    numérica nas colunas correspondentes, filtro automático e ajuste de largura
    de colunas.

    Args:
        linhas: Lista de dicionários com os dados de cada produto.
        caminho_arquivo: Caminho completo (incluindo nome) do arquivo .xlsx a gerar.
    """
    logger.info("Iniciando geração da planilha Excel: %s", caminho_arquivo)

    wb = Workbook()
    ws = wb.active
    ws.title = "Estoque Matéria Prima"

    # --- Estilo do cabeçalho ---
    fill_cabecalho = PatternFill("solid", fgColor=COR_CABECALHO_FUNDO)
    fonte_cabecalho = Font(color="FFFFFF", bold=True)

    for col_idx, nome in enumerate(COLUNAS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=nome)
        cell.fill = fill_cabecalho
        cell.font = fonte_cabecalho
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    # --- Linhas de dados ---
    fill_branco = PatternFill("solid", fgColor=COR_LINHA_BRANCA)
    fill_cinza = PatternFill("solid", fgColor=COR_LINHA_ALTERNADA)

    for row_idx, linha in enumerate(linhas, start=2):
        fill_linha = fill_branco if row_idx % 2 == 0 else fill_cinza

        for col_idx, nome_col in enumerate(COLUNAS, start=1):
            valor = linha.get(nome_col, "")
            cell = ws.cell(row=row_idx, column=col_idx, value=valor if valor != "" else None)
            cell.fill = fill_linha
            cell.alignment = Alignment(vertical="center")

            if nome_col in COLUNAS_NUMERO_2 and isinstance(valor, (int, float)):
                cell.number_format = "#,##0.00"
            elif nome_col in COLUNAS_CHAPAS_4 and isinstance(valor, (int, float)):
                cell.number_format = "#,##0.0000"

    # --- Auto filtro ---
    ultima_col = get_column_letter(len(COLUNAS))
    ws.auto_filter.ref = f"A1:{ultima_col}1"

    # --- Ajuste de largura das colunas ---
    ws.row_dimensions[1].height = 30
    for col_idx, nome_col in enumerate(COLUNAS, start=1):
        largura = _largura_otima(ws, col_idx, nome_col)
        ws.column_dimensions[get_column_letter(col_idx)].width = largura

    wb.save(caminho_arquivo)
    logger.info(
        "Planilha gerada com sucesso: %s (%d linhas de dados).",
        caminho_arquivo,
        len(linhas),
    )
