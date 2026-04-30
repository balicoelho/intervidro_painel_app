"""Rotas publicas e administrativas da pesquisa de satisfacao."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.dependencies import require_roles, require_roles_api
from auth.html_access import render_static_page_for_user
from db.engine import get_db
from db.models import PesquisaSatisfacao

router = APIRouter(tags=["satisfacao"])
STATIC_DIR = Path(__file__).parent.parent.parent / "static" / "satisfacao"


class RespostaPesquisa(BaseModel):
    nota: int = Field(ge=1, le=10)
    comentario: str | None = Field(default=None, max_length=2000)


@router.get("/pesquisa/{token}")
async def pesquisa_publica(
    token: str,
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    pesquisa = await _get_pesquisa(db, token)
    html = (STATIC_DIR / "pesquisa.html").read_text(encoding="utf-8")
    html = html.replace("__TOKEN__", token)
    html = html.replace("__NOME_CLIENTE__", _js_string(pesquisa.nome_cliente or ""))
    html = html.replace("__PEDIDO_VENDA__", _js_string(pesquisa.pedido_venda or ""))
    html = html.replace("__STATUS__", _js_string(pesquisa.status))
    html = html.replace("__NOTA__", str(pesquisa.nota or "null"))
    return HTMLResponse(html)


@router.post("/api/pesquisa/{token}")
async def responder_pesquisa(
    token: str,
    payload: RespostaPesquisa,
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    pesquisa = await _get_pesquisa(db, token)
    if pesquisa.status == "respondido":
        return JSONResponse({"ok": False, "reason": "already_answered"}, status_code=409)

    pesquisa.nota = payload.nota
    pesquisa.comentario = (payload.comentario or "").strip() or None
    pesquisa.respondido_em = datetime.utcnow()
    pesquisa.status = "respondido"
    await db.commit()
    return JSONResponse({"ok": True})


@router.get("/satisfacao")
async def dashboard_satisfacao(
    request: Request,
    _user=Depends(require_roles("admin")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "dashboard.html", _user)


@router.get("/crm/satisfacao")
async def dashboard_satisfacao_alias(
    request: Request,
    _user=Depends(require_roles("admin")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "dashboard.html", _user)


@router.get("/api/satisfacao/dados")
async def api_satisfacao_dados(
    periodo: str = "30",
    _user=Depends(require_roles_api("admin")),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    stmt = select(PesquisaSatisfacao).order_by(PesquisaSatisfacao.enviado_em.desc())
    pesquisas = list((await db.execute(stmt)).scalars().all())

    limite = _periodo_limite(periodo)
    filtradas = [
        p for p in pesquisas
        if limite is None or (p.enviado_em and p.enviado_em >= limite)
    ]
    respondidas = [p for p in filtradas if p.status == "respondido" and p.nota is not None]

    total_enviadas = len(filtradas)
    total_respondidas = len(respondidas)
    taxa_resposta = round(total_respondidas / total_enviadas * 100, 1) if total_enviadas else 0
    media_nota = round(sum(p.nota or 0 for p in respondidas) / total_respondidas, 1) if respondidas else 0
    promotores = len([p for p in respondidas if (p.nota or 0) >= 9])
    detratores = len([p for p in respondidas if (p.nota or 0) <= 6])
    nps = round(((promotores - detratores) / total_respondidas) * 100) if total_respondidas else 0

    distribuicao = [
        {"nota": nota, "qtd": len([p for p in respondidas if p.nota == nota])}
        for nota in range(1, 11)
    ]

    evolucao = _evolucao_media_diaria(respondidas)

    respostas = [
        {
            "nome_cliente": p.nome_cliente,
            "pedido_venda": p.pedido_venda,
            "c_num_op": p.c_num_op,
            "nota": p.nota,
            "comentario": p.comentario,
            "respondido_em": _fmt_dt(p.respondido_em),
            "enviado_em": _fmt_dt(p.enviado_em),
            "status": p.status,
        }
        for p in filtradas
    ]

    return JSONResponse({
        "total_enviadas": total_enviadas,
        "total_respondidas": total_respondidas,
        "taxa_resposta": taxa_resposta,
        "media_nota": media_nota,
        "nps": nps,
        "distribuicao": distribuicao,
        "evolucao": evolucao,
        "respostas": respostas,
    })


async def _get_pesquisa(db: AsyncSession, token: str) -> PesquisaSatisfacao:
    result = await db.execute(
        select(PesquisaSatisfacao).where(PesquisaSatisfacao.token == token)
    )
    pesquisa = result.scalar_one_or_none()
    if not pesquisa:
        raise HTTPException(status_code=404, detail="Pesquisa nao encontrada.")
    return pesquisa


def _periodo_limite(periodo: str) -> datetime | None:
    if periodo == "todos":
        return None
    try:
        dias = int(periodo)
    except ValueError:
        dias = 30
    return datetime.utcnow() - timedelta(days=dias)


def _evolucao_media_diaria(respondidas: list[PesquisaSatisfacao]) -> list[dict[str, Any]]:
    hoje = datetime.utcnow().date()
    dias = [hoje - timedelta(days=i) for i in range(29, -1, -1)]
    pontos = []
    for dia in dias:
        notas = [
            p.nota or 0 for p in respondidas
            if p.respondido_em and p.respondido_em.date() == dia
        ]
        media = round(sum(notas) / len(notas), 1) if notas else None
        pontos.append({"data": dia.strftime("%d/%m"), "media": media})
    return pontos


def _fmt_dt(value: datetime | None) -> str:
    return value.strftime("%d/%m/%Y %H:%M") if value else ""


def _js_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")
