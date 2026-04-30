"""
Transformações e agregações dos dados comerciais.

Nomenclatura esperada dos campos Omie:
  Oportunidades: nCodOportunidade, cNome, nCodCliente, cNomeCliente,
                 nCodVendedor, cNomeVendedor, nValor, nCodEtapa, cDescEtapa,
                 dDataPrevFechamento, dDataInclusao, cStatus
  Tarefas:       nCodTarefa, cNomTarefa, dDataVencimento, cStatus,
                 nCodCliente, cNomeCliente, nCodVendedor, cNomeVendedor,
                 cTipoTarefa, nCodOportunidade
  Clientes:      nCodClie, cNomClie, cEstado, cCidClie, dDtInclusao
  Contas Recv:   nCodTitulo, nCodCliente, cNomCliente, dDtVencimento,
                 dDtPagamento, nValor, nValorPago, cStatus,
                 cNumTitulo, nCodPedido
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)

_DATE_FMTS = ("%d/%m/%Y", "%Y-%m-%d")
_TIPOS_TAREFA = {
    1: "Ligar",
    2: "Reuniao",
    3: "Tarefa",
    4: "E-mail",
    5: "Almoco",
    6: "Prazo Final",
    7: "Nota",
}
_STATUS_FUNIL_LABELS = {
    "A": "Ativo",
    "V": "Conquistado",
    "P": "Perdido",
    "C": "Cancelado",
    "S": "Suspenso",
}


def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    for fmt in _DATE_FMTS:
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except (ValueError, AttributeError):
            continue
    return None


def _fmt_brl(value: float) -> str:
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _dias_corridos(ref: date | None) -> int | None:
    if ref is None:
        return None
    return (date.today() - ref).days


def _lookup_descricao(
    registros: list[dict[str, Any]],
    cod_keys: tuple[str, ...],
    desc_keys: tuple[str, ...],
) -> dict[Any, str]:
    lookup: dict[Any, str] = {}
    for item in registros:
        cod = next((item.get(k) for k in cod_keys if item.get(k) is not None), None)
        desc = next((item.get(k) for k in desc_keys if item.get(k)), "")
        if cod is not None and desc:
            lookup[cod] = str(desc)
    return lookup


def _previsao_fechamento(op: dict[str, Any], previsao: dict[str, Any]) -> str:
    data = (
        op.get("dDataPrevFechamento")
        or previsao.get("dDtPrevisao")
        or previsao.get("dDataPrevFechamento")
    )
    if data:
        return str(data)

    ano = previsao.get("nAnoPrev")
    mes = previsao.get("nMesPrev")
    if ano and mes:
        return f"01/{int(mes):02d}/{int(ano)}"

    return ""


def _data_status_atual(fases_status: dict[str, Any], n_cod_fase: Any) -> date | None:
    datas_por_nome = [
        fases_status.get("dConclusao"),
        fases_status.get("dProjeto"),
        fases_status.get("dShowRoom"),
        fases_status.get("dTreinamento"),
        fases_status.get("dQualificacao"),
        fases_status.get("dNovoLead"),
    ]
    datas = [_parse_date(d) for d in datas_por_nome]
    datas_validas = [d for d in datas if d is not None]
    return max(datas_validas) if datas_validas else None


# ── Funil ────────────────────────────────────────────────────────────────────

def transformar_funil(
    oportunidades: list[dict[str, Any]],
    fases_raw: list[dict[str, Any]] | None = None,
    status_raw: list[dict[str, Any]] | None = None,
    motivos_raw: list[dict[str, Any]] | None = None,
    vendedores_raw: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Retorna (oportunidades_enriquecidas, etapas_agregadas).
    """
    hoje = date.today()
    enriquecidas: list[dict[str, Any]] = []
    fases_lookup = _lookup_descricao(fases_raw or [], ("nCodFase", "nCodigo"), ("cDescricao", "cDescFase", "cNome", "cDescrUsuario", "cDescrPadrao"))
    status_lookup = _lookup_descricao(status_raw or [], ("nCodStatus", "nCodigo"), ("cDescricao", "cDescStatus", "cNome"))
    motivos_lookup = _lookup_descricao(motivos_raw or [], ("nCodMotivo", "nCodigo"), ("cDescricao", "cDescMotivo", "cNome"))
    vendedores_lookup = _lookup_descricao(vendedores_raw or [], ("codigo", "nCodVendedor", "nCodigo"), ("nome", "cNome", "cApelido", "cNomeUsuario"))

    for op in oportunidades:
        identificacao = op.get("identificacao") or {}
        fases_status = op.get("fasesStatus") or {}
        ticket = op.get("ticket") or {}
        previsao = op.get("previsaoTemp") or {}
        envolvidos = op.get("envolvidos") or {}
        outras = op.get("outrasInf") or {}
        status_funil = str(op.get("_status_filtro") or "").upper()

        n_cod_op = (
            op.get("nCodOportunidade")
            or op.get("nCodOp")
            or identificacao.get("nCodOp")
            or identificacao.get("cCodIntOp")
        )
        n_cod_cliente = (
            op.get("nCodCliente")
            or identificacao.get("nCodConta")
            or envolvidos.get("nCodConta")
        )
        n_cod_vendedor = (
            op.get("nCodVendedor")
            or identificacao.get("nCodVendedor")
            or envolvidos.get("nCodVend")
            or envolvidos.get("nCodVendedor")
        )
        n_cod_etapa = (
            op.get("nCodEtapa")
            or op.get("nCodFase")
            or fases_status.get("nCodFase")
        )
        n_cod_status = (
            op.get("nCodStatus")
            or fases_status.get("nCodStatus")
        )
        n_cod_motivo = op.get("nCodMotivo") or fases_status.get("nCodMotivo")

        valor = (
            op.get("nValor")
            or ticket.get("nTicket")
            or ticket.get("nTotal")
            or ticket.get("nValor")
            or 0
        )
        data_prev_raw = _previsao_fechamento(op, previsao)
        data_inc_raw = (
            op.get("dDataInclusao")
            or op.get("dInclusao")
            or outras.get("dDtInc")
            or outras.get("dInclusao")
            or outras.get("dDataInclusao")
        )

        data_prev = _parse_date(data_prev_raw)
        data_inc = _parse_date(data_inc_raw)
        dias_aberto = _dias_corridos(data_inc)
        vencida = data_prev is not None and data_prev < hoje
        etapa = (
            op.get("cDescEtapa")
            or op.get("cEtapa")
            or fases_status.get("cDescFase")
            or fases_status.get("cDescricaoFase")
            or fases_lookup.get(n_cod_etapa)
            or (f"Fase {n_cod_etapa}" if n_cod_etapa else "Sem etapa")
        )
        status_desc = (
            op.get("cStatus")
            or fases_status.get("cDescStatus")
            or status_lookup.get(n_cod_status)
            or (f"Status {n_cod_status}" if n_cod_status else "")
        )
        motivo_desc = (
            op.get("cMotivo")
            or fases_status.get("cDescMotivo")
            or motivos_lookup.get(n_cod_motivo)
            or (f"Motivo {n_cod_motivo}" if n_cod_motivo else "")
        )
        vendedor = (
            op.get("cNomeVendedor")
            or envolvidos.get("cApelido")
            or envolvidos.get("cNomeVendedor")
            or vendedores_lookup.get(n_cod_vendedor)
            or ""
        )
        data_status = _data_status_atual(fases_status, n_cod_etapa)
        dias_no_status = _dias_corridos(data_status)

        enriquecidas.append({
            "nCodOportunidade": n_cod_op,
            "cNumOp": identificacao.get("cNumOp") or op.get("cNumOp") or "",
            "cNome": op.get("cNome") or op.get("cDescricao") or identificacao.get("cDesOp") or "",
            "nCodCliente": n_cod_cliente,
            "cNomeCliente": op.get("cNomeCliente") or identificacao.get("cDesConta") or envolvidos.get("cDesConta") or identificacao.get("cDesOp") or "",
            "nCodVendedor": n_cod_vendedor,
            "cNomeVendedor": vendedor,
            "nValor": float(valor or 0),
            "nCodEtapa": n_cod_etapa,
            "nCodStatus": n_cod_status,
            "nCodMotivo": n_cod_motivo,
            "status_funil": status_funil,
            "status_funil_label": _STATUS_FUNIL_LABELS.get(status_funil, status_funil),
            "cDescEtapa": etapa,
            "dDataPrevFechamento": data_prev_raw or "",
            "dDataInclusao": data_inc_raw or "",
            "dias_aberto": dias_aberto,
            "dias_no_status": dias_no_status,
            "vencida": vencida,
            "cStatus": status_desc,
            "cMotivo": motivo_desc,
            # Identificador de rastreabilidade: pedido ou oportunidade
            "ref_display": identificacao.get("cNumOp") or f"OP #{n_cod_op or ''}",
        })

    # Agrega por etapa
    por_etapa: dict[str, dict[str, Any]] = {}
    for op in enriquecidas:
        etapa = op["cDescEtapa"]
        if etapa not in por_etapa:
            por_etapa[etapa] = {
                "cDescEtapa": etapa,
                "nCodEtapa": op["nCodEtapa"],
                "quantidade": 0,
                "valor_total": 0.0,
            }
        por_etapa[etapa]["quantidade"] += 1
        por_etapa[etapa]["valor_total"] += op["nValor"]

    etapas = sorted(por_etapa.values(), key=lambda e: (e["nCodEtapa"] or 0))

    # Calcula valor médio por etapa
    for e in etapas:
        e["valor_medio"] = e["valor_total"] / e["quantidade"] if e["quantidade"] else 0
        e["valor_total_fmt"] = _fmt_brl(e["valor_total"])
        e["valor_medio_fmt"] = _fmt_brl(e["valor_medio"])

    logger.info(
        "Funil: %d oportunidades em %d etapas. Pipeline total: R$ %.2f",
        len(enriquecidas),
        len(etapas),
        sum(op["nValor"] for op in enriquecidas),
    )

    return enriquecidas, etapas


# ── Contas a receber / Aging ─────────────────────────────────────────────────

_AGING_BUCKETS = [
    ("vencido_90plus", lambda d: d <= -91),
    ("vencido_61_90", lambda d: -90 <= d <= -61),
    ("vencido_31_60", lambda d: -60 <= d <= -31),
    ("vencido_0_30", lambda d: -30 <= d <= -1),
    ("a_vencer_0_30", lambda d: 0 <= d <= 30),
    ("a_vencer_31_60", lambda d: 31 <= d <= 60),
    ("a_vencer_60plus", lambda d: d >= 61),
]

_AGING_LABELS = {
    "vencido_90plus": "Vencido >90d",
    "vencido_61_90": "Vencido 61-90d",
    "vencido_31_60": "Vencido 31-60d",
    "vencido_0_30": "Vencido 0-30d",
    "a_vencer_0_30": "A vencer 0-30d",
    "a_vencer_31_60": "A vencer 31-60d",
    "a_vencer_60plus": "A vencer >60d",
}


def transformar_contas_receber(
    titulos: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Retorna (titulos_enriquecidos, aging_agregado).
    """
    hoje = date.today()
    enriquecidos: list[dict[str, Any]] = []

    for t in titulos:
        dt_venc = _parse_date(t.get("dDtVencimento") or t.get("data_vencimento"))
        dias = (dt_venc - hoje).days if dt_venc else None
        valor = float(t.get("nValor") or t.get("valor_documento") or 0)
        valor_pago = float(t.get("nValorPago") or t.get("valor_pago") or 0)
        saldo = valor - valor_pago

        if saldo <= 0:
            continue  # já liquidado

        n_cod_pedido = t.get("nCodPedido") or t.get("nCodOrigemPedido") or t.get("numero_pedido")
        ref_display = (
            f"Ped #{n_cod_pedido}" if n_cod_pedido
            else f"Tít #{t.get('nCodTitulo', '')}"
        )

        enriquecidos.append({
            "nCodTitulo": t.get("nCodTitulo") or t.get("codigo_lancamento_omie"),
            "cNumTitulo": t.get("cNumTitulo") or t.get("numero_documento") or t.get("codigo_lancamento_omie") or "",
            "nCodPedido": n_cod_pedido,
            "nCodCliente": t.get("nCodCliente") or t.get("codigo_cliente_fornecedor"),
            "cNomeCliente": t.get("cNomCliente") or t.get("cNomeCliente") or "",
            "dDtVencimento": t.get("dDtVencimento") or t.get("data_vencimento") or "",
            "nValor": valor,
            "nValorPago": valor_pago,
            "saldo": saldo,
            "saldo_fmt": _fmt_brl(saldo),
            "dias": dias,
            "vencido": dias is not None and dias < 0,
            "cStatus": t.get("cStatus") or t.get("status_titulo") or "",
            "ref_display": ref_display,
        })

    # Aging
    buckets: dict[str, dict[str, Any]] = {
        key: {"label": _AGING_LABELS[key], "quantidade": 0, "valor": 0.0}
        for key in _AGING_LABELS
    }

    for t in enriquecidos:
        d = t["dias"]
        if d is None:
            continue
        for key, pred in _AGING_BUCKETS:
            if pred(d):
                buckets[key]["quantidade"] += 1
                buckets[key]["valor"] += t["saldo"]
                break

    total_vencido = sum(
        v["valor"] for k, v in buckets.items() if k.startswith("vencido")
    )
    total_a_vencer = sum(
        v["valor"] for k, v in buckets.items() if k.startswith("a_vencer")
    )
    total_carteira = total_vencido + total_a_vencer

    for b in buckets.values():
        b["valor_fmt"] = _fmt_brl(b["valor"])

    aging = {
        "buckets": list(buckets.values()),
        "total_vencido": total_vencido,
        "total_a_vencer": total_a_vencer,
        "total_carteira": total_carteira,
        "total_vencido_fmt": _fmt_brl(total_vencido),
        "total_a_vencer_fmt": _fmt_brl(total_a_vencer),
        "total_carteira_fmt": _fmt_brl(total_carteira),
        "pct_inadimplencia": (
            round(total_vencido / total_carteira * 100, 1) if total_carteira else 0
        ),
    }

    logger.info(
        "Contas a receber: %d títulos | vencido R$ %.2f | a vencer R$ %.2f",
        len(enriquecidos), total_vencido, total_a_vencer,
    )
    return enriquecidos, aging


# ── Clientes ─────────────────────────────────────────────────────────────────

def transformar_clientes(
    clientes: list[dict[str, Any]],
    contas_receber: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Enriquece clientes com dados de inadimplência extraídos de contas_receber.
    """
    hoje = date.today()

    # Monta lookup: nCodCliente → saldo_vencido
    saldo_por_cliente: dict[int, float] = defaultdict(float)
    codigos_inadimplentes: set[int] = set()

    for t in contas_receber:
        cod = t.get("nCodCliente")
        if cod is None:
            continue
        cod = int(cod)
        if t.get("vencido"):
            saldo_por_cliente[cod] += t.get("saldo", 0.0)
            codigos_inadimplentes.add(cod)

    enriquecidos: list[dict[str, Any]] = []
    for c in clientes:
        cod = int(c.get("nCodClie") or c.get("codigo_cliente_omie") or 0)
        saldo_vencido = saldo_por_cliente.get(cod, 0.0)
        inadimplente = cod in codigos_inadimplentes

        info = c.get("info") or {}
        data_cad = _parse_date(c.get("dDtInclusao") or info.get("dInc"))
        dias_cadastro = (hoje - data_cad).days if data_cad else None
        novo = dias_cadastro is not None and dias_cadastro <= 30

        enriquecidos.append({
            "nCodClie": cod,
            "cNomClie": c.get("cNomClie") or c.get("razao_social") or c.get("nome_fantasia") or "",
            "cEstado": c.get("cEstado") or c.get("estado") or "",
            "cCidClie": c.get("cCidClie") or c.get("cidade") or "",
            "dDtInclusao": c.get("dDtInclusao") or info.get("dInc") or "",
            "inadimplente": inadimplente,
            "saldo_vencido": saldo_vencido,
            "saldo_vencido_fmt": _fmt_brl(saldo_vencido) if saldo_vencido else "",
            "novo": novo,
        })

    logger.info(
        "Clientes: %d total | %d inadimplentes | %d novos (30d)",
        len(enriquecidos),
        len(codigos_inadimplentes),
        sum(1 for c in enriquecidos if c["novo"]),
    )
    return enriquecidos


# ── Tarefas ──────────────────────────────────────────────────────────────────

def classificar_tarefas(
    tarefas: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Retorna (tarefas_hoje, tarefas_atrasadas, tarefas_semana).
    """
    hoje = date.today()
    inicio_semana = hoje - timedelta(days=hoje.weekday())
    fim_semana = inicio_semana + timedelta(days=6)

    enriquecidas: list[dict[str, Any]] = []
    for t in tarefas:
        dt_venc = _parse_date(t.get("dDataVencimento") or t.get("dData"))
        dias_atraso = None
        if dt_venc and dt_venc < hoje:
            dias_atraso = (hoje - dt_venc).days

        detalhes = t.get("detalhesOportunidade") or {}
        n_cod_op = t.get("nCodOportunidade") or t.get("nCodOp")
        ref_display = f"OP #{n_cod_op}" if n_cod_op else ""
        atividade = t.get("nCodAtividade")

        enriquecidas.append({
            "nCodTarefa": t.get("nCodTarefa"),
            "cNomTarefa": t.get("cNomTarefa") or t.get("cNome") or t.get("cDescricao") or "",
            "nCodCliente": t.get("nCodCliente"),
            "cNomeCliente": t.get("cNomeCliente") or detalhes.get("cDesConta") or "",
            "nCodVendedor": t.get("nCodVendedor") or t.get("nCodUsuario") or detalhes.get("nCodUsuario"),
            "cNomeVendedor": t.get("cNomeVendedor") or detalhes.get("cNomUsuario") or "",
            "cTipoTarefa": t.get("cTipoTarefa") or t.get("cTipo") or _TIPOS_TAREFA.get(atividade, ""),
            "nCodOportunidade": n_cod_op,
            "dDataVencimento": t.get("dDataVencimento") or t.get("dData") or "",
            "cStatus": t.get("cStatus") or "",
            "dias_atraso": dias_atraso,
            "ref_display": ref_display,
            "_dt": dt_venc,
        })

    hoje_lista = [t for t in enriquecidas if t["_dt"] == hoje]
    atrasadas = sorted(
        [t for t in enriquecidas if t["_dt"] is not None and t["_dt"] < hoje],
        key=lambda t: t["dias_atraso"] or 0,
        reverse=True,
    )
    semana = [
        t for t in enriquecidas
        if t["_dt"] is not None and inicio_semana <= t["_dt"] <= fim_semana
    ]

    # Remove chave interna de ordenação
    for t in enriquecidas:
        t.pop("_dt", None)

    logger.info(
        "Tarefas: %d hoje | %d atrasadas | %d esta semana",
        len(hoje_lista), len(atrasadas), len(semana),
    )
    return hoje_lista, atrasadas, semana
