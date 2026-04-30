"""Rotas do dashboard de programação de corte (migrado de Flask → FastAPI)."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from threading import Thread
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from auth.dependencies import require_roles, require_roles_api
from auth.html_access import render_static_page_for_user
from .state import DashboardState
from dashboards.time_utils import format_datetime_recife, now_recife

router = APIRouter()

STATIC_DIR = Path(__file__).parent.parent.parent / "static" / "programacao"


def _get_state(request: Request) -> DashboardState:
    return request.app.state.programacao


def _get_scheduler(request: Request):
    return request.app.state.programacao_scheduler


def _get_enable_auto_refresh(request: Request) -> bool:
    return getattr(request.app.state, "programacao_auto_refresh", True)


@router.get("/programacao")
async def pagina_programacao(
    request: Request,
    _user=Depends(require_roles("pcp")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "index.html", _user)


@router.get("/pcp")
async def pagina_pcp(
    request: Request,
    _user=Depends(require_roles("pcp", "comercial")),
) -> RedirectResponse:
    role = getattr(_user, "role", "pcp") or "pcp"
    destino = "/comercial" if role == "comercial" else "/programacao"
    return RedirectResponse(destino, status_code=302)


@router.get("/entregas")
async def pagina_entregas(
    request: Request,
    _user=Depends(require_roles("pcp")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "entregas.html", _user)


@router.get("/entregas-kanban")
async def pagina_entregas_kanban(
    request: Request,
    _user=Depends(require_roles("pcp", "comercial")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "entregas-kanban.html", _user)


@router.get("/kanban-entregas")
async def pagina_kanban_entregas_alias(
    request: Request,
    _user=Depends(require_roles("pcp", "comercial")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "entregas-kanban.html", _user)


@router.get("/entregas/kanban")
async def pagina_entregas_kanban_alias(
    request: Request,
    _user=Depends(require_roles("pcp", "comercial")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "entregas-kanban.html", _user)


@router.get("/comercial")
async def pagina_comercial(
    request: Request,
    _user=Depends(require_roles("pcp", "comercial")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "comercial.html", _user)


@router.get("/api/programacao/data")
async def api_programacao_data(
    request: Request,
    _user=Depends(require_roles_api("pcp", "comercial")),
) -> JSONResponse:
    state: DashboardState = _get_state(request)
    with state.lock:
        return JSONResponse({"data": state.data})


@router.get("/api/programacao/status")
async def api_programacao_status(
    request: Request,
    _user=Depends(require_roles_api("pcp", "comercial")),
) -> JSONResponse:
    state: DashboardState = _get_state(request)
    enable_auto_refresh = _get_enable_auto_refresh(request)
    scheduler = _get_scheduler(request)

    with state.lock:
        if enable_auto_refresh and scheduler:
            state.next_update = scheduler.get_next_run_time()
        payload = {
            "last_update": format_datetime_recife(state.last_update),
            "next_update": format_datetime_recife(state.next_update),
            "total_records": len(state.data),
            "is_updating": state.is_updating,
            "last_error": state.last_error,
        }
    return JSONResponse(payload)


@router.post("/api/programacao/refresh")
async def api_programacao_refresh(
    request: Request,
    _user=Depends(require_roles_api("pcp", "comercial")),
) -> JSONResponse:
    enable_auto_refresh = _get_enable_auto_refresh(request)
    scheduler = _get_scheduler(request)
    state: DashboardState = _get_state(request)
    refresh_func = request.app.state.programacao_refresh_func

    if enable_auto_refresh and scheduler:
        scheduler.run_now()
    else:
        Thread(target=refresh_func, daemon=True).start()

    return JSONResponse({"ok": True, "message": "Atualização solicitada."}, status_code=202)


@router.get("/api/entregas-semana")
async def api_entregas_semana(
    request: Request,
    _user=Depends(require_roles_api("pcp", "comercial")),
) -> JSONResponse:
    today = now_recife().date()
    start = today - timedelta(days=today.weekday())
    end = start + timedelta(weeks=5) - timedelta(days=1)

    def parse_dt(dt_str: str | None) -> date | None:
        if not dt_str:
            return None
        try:
            parts = dt_str.strip().split(" ")[0].split("/")
            return date(int(parts[2]), int(parts[1]), int(parts[0]))
        except (ValueError, IndexError):
            return None

    state: DashboardState = _get_state(request)
    with state.lock:
        data = list(state.data)

    filtrado = [
        r for r in data
        if (d := parse_dt(r.get("dt_conclusao"))) and start <= d <= end
    ]
    filtrado.sort(key=lambda r: parse_dt(r.get("dt_conclusao")) or date.max)

    return JSONResponse({
        "data": filtrado,
        "periodo": {
            "inicio": start.strftime("%d/%m/%Y"),
            "fim": end.strftime("%d/%m/%Y"),
        },
    })
