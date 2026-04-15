"""Rotas do dashboard de estoque."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from auth.dependencies import get_current_user
from .pipeline import atualizar_cache
from .state import EstadoDashboard

router = APIRouter()

DASHBOARD_HTML = Path(__file__).parent.parent.parent / "static" / "estoque" / "dashboard.html"


def _get_estado(request: Request) -> EstadoDashboard:
    return request.app.state.estoque


@router.get("/estoque")
async def pagina_estoque(
    request: Request,
    _user=Depends(get_current_user),
) -> FileResponse:
    if not DASHBOARD_HTML.exists():
        raise HTTPException(status_code=404, detail="Arquivo do dashboard não encontrado.")
    return FileResponse(str(DASHBOARD_HTML))


@router.get("/api/estoque")
async def api_estoque(
    request: Request,
    _user=Depends(get_current_user),
) -> JSONResponse:
    estado: EstadoDashboard = _get_estado(request)
    return JSONResponse(estado.snapshot())


@router.post("/api/estoque/refresh")
async def api_estoque_refresh(
    request: Request,
    _user=Depends(get_current_user),
) -> JSONResponse:
    estado: EstadoDashboard = _get_estado(request)
    snapshot = await atualizar_cache(estado)
    return JSONResponse(snapshot)
