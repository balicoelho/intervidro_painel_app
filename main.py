"""
Aplicação unificada dos dashboards Intervidro.

Ponto de entrada único para:
  - Dashboard de Estoque (FastAPI, async)
  - Dashboard de Programação de Corte (migrado de Flask)
  - Autenticação com sessões persistentes
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Thread

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()


def configurar_logging() -> None:
    nivel_str = os.getenv("LOG_LEVEL", "INFO").upper()
    nivel = getattr(logging, nivel_str, logging.INFO)
    logging.basicConfig(
        level=nivel,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


configurar_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ciclo de vida da aplicação: startup e shutdown."""
    from auth.service import ensure_hardcoded_access_users, ensure_hardcoded_admin
    from db.engine import AsyncSessionLocal, create_tables
    from dashboards.estoque.state import EstadoDashboard
    from dashboards.estoque.pipeline import atualizar_cache, loop_atualizacao
    from dashboards.programacao.state import DashboardState
    from dashboards.programacao.pipeline import criar_refresh_func, _env_bool
    from dashboards.programacao.scheduler import RefreshScheduler
    from dashboards.comercial.state import EstadoComercial
    from dashboards.comercial.pipeline import criar_refresh_func as criar_refresh_func_comercial
    from dashboards.comercial.scheduler import RefreshSchedulerComercial

    logger.info("Iniciando aplicação unificada Intervidro...")

    # ── Banco de dados ────────────────────────────────────────────────────────
    await create_tables()
    logger.info("Tabelas do banco verificadas/criadas.")
    async with AsyncSessionLocal() as db:
        await ensure_hardcoded_admin(db)
        await ensure_hardcoded_access_users(db)
    logger.info("Usuário admin fixo garantido.")

    # ── Estoque ───────────────────────────────────────────────────────────────
    skip_initial_load = _env_bool("DASHBOARD_SKIP_INITIAL_LOAD", False)

    app.state.estoque = EstadoDashboard()
    if not skip_initial_load:
        logger.info("Iniciando carga inicial do estoque...")
        await atualizar_cache(app.state.estoque)
    else:
        logger.info("Carga inicial do estoque desabilitada por ambiente.")
    app.state.estoque_loop = asyncio.create_task(
        loop_atualizacao(app.state.estoque)
    )
    logger.info("Loop de atualização do estoque iniciado.")

    # ── Programação de Corte ──────────────────────────────────────────────────
    app.state.programacao = DashboardState()
    enable_auto_refresh = _env_bool("DASHBOARD_ENABLE_AUTO_REFRESH", True)
    skip_initial_load_comercial = _env_bool("CRM_SKIP_INITIAL_LOAD", True)
    app.state.programacao_auto_refresh = enable_auto_refresh

    try:
        refresh_func = criar_refresh_func(app.state.programacao)
        app.state.programacao_refresh_func = refresh_func

        scheduler = RefreshScheduler(refresh_func)
        app.state.programacao_scheduler = scheduler

        if enable_auto_refresh:
            scheduler.start()
            logger.info(
                "Scheduler de programação iniciado (hora em hora, das 06:00 às 19:00, Recife)."
            )

        if not skip_initial_load:
            if enable_auto_refresh:
                scheduler.run_now()
            else:
                Thread(target=refresh_func, daemon=True).start()
            logger.info("Carga inicial da programação disparada em background.")
        else:
            logger.info("Carga inicial da programação desabilitada por ambiente.")

    except RuntimeError as exc:
        logger.error("Credenciais de programação ausentes: %s", exc)
        app.state.programacao_scheduler = None
        app.state.programacao_refresh_func = lambda: None

    # ── Comercial (CRM) ───────────────────────────────────────────────────────
    app.state.comercial = EstadoComercial()

    try:
        refresh_func_comercial = criar_refresh_func_comercial(app.state.comercial)
        app.state.comercial_refresh_func = refresh_func_comercial

        comercial_scheduler = RefreshSchedulerComercial(refresh_func_comercial)
        app.state.comercial_scheduler = comercial_scheduler

        if enable_auto_refresh:
            comercial_scheduler.start()
            logger.info("Scheduler comercial iniciado (05:00 e 12:00, Recife).")

        if not skip_initial_load_comercial:
            if enable_auto_refresh:
                comercial_scheduler.run_now()
            else:
                Thread(target=refresh_func_comercial, daemon=True).start()
            logger.info("Carga inicial dos dashboards comerciais disparada em background.")
        else:
            logger.info("Carga inicial comercial desabilitada por ambiente.")

    except RuntimeError as exc:
        logger.error("Credenciais comerciais ausentes: %s", exc)
        app.state.comercial_scheduler = None
        app.state.comercial_refresh_func = lambda: None

    yield  # ── Aplicação em execução ──────────────────────────────────────────

    # ── Shutdown ──────────────────────────────────────────────────────────────
    logger.info("Encerrando aplicação...")

    app.state.estoque_loop.cancel()
    try:
        await app.state.estoque_loop
    except asyncio.CancelledError:
        pass

    scheduler_obj = getattr(app.state, "programacao_scheduler", None)
    if scheduler_obj:
        scheduler_obj.shutdown()

    comercial_sched = getattr(app.state, "comercial_scheduler", None)
    if comercial_sched:
        comercial_sched.shutdown()

    logger.info("Aplicação encerrada.")


# ── Criação da app ────────────────────────────────────────────────────────────

app = FastAPI(
    title="Painel Intervidro",
    version="2.0.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
)

# ── Middleware: no-cache em todas as respostas de API ─────────────────────────

@app.middleware("http")
async def no_cache_api(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response

# ── Arquivos estáticos ────────────────────────────────────────────────────────

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ── Routers ───────────────────────────────────────────────────────────────────

from auth.router import router as auth_router
from dashboards.estoque.router import router as estoque_router
from dashboards.programacao.router import router as programacao_router
from dashboards.producao_webhook.router import router as producao_webhook_router
from dashboards.comercial.router import router as comercial_router
from dashboards.satisfacao.router import router as satisfacao_router

app.include_router(auth_router)
app.include_router(estoque_router)
app.include_router(programacao_router)
app.include_router(producao_webhook_router)
app.include_router(comercial_router)
app.include_router(satisfacao_router)


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=False,
    )
