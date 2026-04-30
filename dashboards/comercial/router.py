"""Rotas dos dashboards comerciais (CRM)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from threading import Thread

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse

from auth.dependencies import require_roles, require_roles_api
from auth.html_access import render_static_page_for_user
from dashboards.time_utils import format_datetime_recife, now_recife

from .state import EstadoComercial

router = APIRouter()

STATIC_DIR = Path(__file__).parent.parent.parent / "static" / "crm"
MANUAL_REFRESH_COOLDOWN = timedelta(minutes=5)


def _estado(request: Request) -> EstadoComercial:
    return request.app.state.comercial


def _scheduler(request: Request):
    return getattr(request.app.state, "comercial_scheduler", None)


@router.get("/crm")
async def pagina_crm_hub(
    request: Request,
    _user=Depends(require_roles("comercial", "admin")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "index.html", _user)


@router.get("/crm/funil")
async def pagina_funil(
    request: Request,
    _user=Depends(require_roles("comercial", "admin")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "funil.html", _user)


@router.get("/crm/resultado")
async def pagina_resultado(
    request: Request,
    _user=Depends(require_roles("comercial", "admin")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "resultado.html", _user)


@router.get("/crm/qualidade")
async def pagina_qualidade(
    request: Request,
    _user=Depends(require_roles("comercial", "admin")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "qualidade.html", _user)


@router.get("/crm/clientes")
async def pagina_clientes(
    request: Request,
    _user=Depends(require_roles("comercial", "admin")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "clientes.html", _user)


@router.get("/financeiro")
async def pagina_financeiro(
    request: Request,
    _user=Depends(require_roles("admin")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "financeiro.html", _user)


@router.get("/crm/tarefas")
async def pagina_tarefas(
    request: Request,
    _user=Depends(require_roles("comercial", "admin")),
) -> HTMLResponse:
    return render_static_page_for_user(STATIC_DIR / "tarefas.html", _user)


@router.get("/api/crm/data")
async def api_crm_data(
    request: Request,
    _user=Depends(require_roles_api("comercial", "admin")),
) -> JSONResponse:
    estado: EstadoComercial = _estado(request)
    with estado.lock:
        return JSONResponse({
            "oportunidades": estado.oportunidades,
            "etapas_funil": estado.etapas_funil,
            "clientes": estado.clientes,
            "contas_receber": estado.contas_receber,
            "aging": estado.aging,
            "tarefas_hoje": estado.tarefas_hoje,
            "tarefas_atrasadas": estado.tarefas_atrasadas,
            "tarefas_semana": estado.tarefas_semana,
        })


@router.get("/api/crm/status")
async def api_crm_status(
    request: Request,
    _user=Depends(require_roles_api("comercial", "admin")),
) -> JSONResponse:
    estado: EstadoComercial = _estado(request)
    scheduler = _scheduler(request)

    with estado.lock:
        next_run = scheduler.get_next_run_time() if scheduler else None
        return JSONResponse({
            "ultima_atualizacao": format_datetime_recife(estado.ultima_atualizacao),
            "proxima_atualizacao": format_datetime_recife(next_run),
            "atualizando": estado.atualizando,
            "cargas_pendentes": estado.cargas_pendentes,
            "erro": estado.erro,
            "totais": {
                "oportunidades": len(estado.oportunidades),
                "clientes": len(estado.clientes),
                "titulos_receber": len(estado.contas_receber),
                "tarefas_hoje": len(estado.tarefas_hoje),
                "tarefas_atrasadas": len(estado.tarefas_atrasadas),
            },
        })


@router.post("/api/crm/refresh")
async def api_crm_refresh(
    request: Request,
    _user=Depends(require_roles_api("comercial", "admin")),
) -> JSONResponse:
    estado: EstadoComercial = _estado(request)
    scheduler = _scheduler(request)
    refresh_func = getattr(request.app.state, "comercial_refresh_func", None)

    with estado.lock:
        agora = now_recife()
        ultima_solicitacao = estado.ultima_solicitacao_manual
        if ultima_solicitacao and agora - ultima_solicitacao < MANUAL_REFRESH_COOLDOWN:
            aguardar = MANUAL_REFRESH_COOLDOWN - (agora - ultima_solicitacao)
            return JSONResponse(
                {
                    "ok": False,
                    "message": (
                        "Atualizacao solicitada recentemente. "
                        f"Tente novamente em {int(aguardar.total_seconds())} segundos."
                    ),
                },
                status_code=429,
            )

        estado.ultima_solicitacao_manual = agora
        estava_atualizando = estado.atualizando

    if scheduler:
        scheduler.run_now()
    elif refresh_func:
        Thread(target=refresh_func, daemon=True).start()

    message = "Atualizacao enfileirada." if estava_atualizando else "Atualizacao solicitada."
    return JSONResponse({"ok": True, "message": message}, status_code=202)
