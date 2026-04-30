"""Rotas de autenticação: login, logout, forgot/reset password."""

from __future__ import annotations

import asyncio
import os
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from db.engine import get_db
from auth.service import (
    create_password_reset_token,
    create_session,
    consume_reset_token,
    get_user_by_email,
    get_user_by_session_token,
    get_user_by_username,
    hash_password,
    revoke_session,
    update_password,
    verify_password,
)
from auth.dependencies import role_home_path
from auth.email_service import send_password_reset_email

router = APIRouter()
templates = Jinja2Templates(directory="templates")

COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() in {"1", "true", "yes"}
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")

# 1 ano em segundos — a sessão "não expira" no browser
COOKIE_MAX_AGE = 60 * 60 * 24 * 365


# ── Raiz ──────────────────────────────────────────────────────────────────────

@router.get("/")
async def raiz(request: Request, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get("session_token")
    if token:
        user = await get_user_by_session_token(db, token)
        if user:
            return RedirectResponse(role_home_path(user), status_code=302)
    return RedirectResponse("/login", status_code=302)


# ── Login ─────────────────────────────────────────────────────────────────────

@router.get("/login", response_class=HTMLResponse)
async def login_get(request: Request, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get("session_token")
    if token:
        user = await get_user_by_session_token(db, token)
        if user:
            return RedirectResponse(role_home_path(user), status_code=302)
    error = request.query_params.get("error", "")
    return templates.TemplateResponse(request, "login.html", {"error": error})


@router.post("/login")
async def login_post(
    request: Request,
    username: Annotated[str, Form()],
    password: Annotated[str, Form()],
    db: AsyncSession = Depends(get_db),
):
    user = await get_user_by_username(db, username.strip())
    if not user or not verify_password(password, user.password_hash):
        return RedirectResponse("/login?error=Usuário+ou+senha+incorretos.", status_code=303)

    user_agent = request.headers.get("user-agent", "")
    token = await create_session(db, user.id, user_agent)

    response = RedirectResponse(role_home_path(user), status_code=303)
    response.set_cookie(
        key="session_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=COOKIE_MAX_AGE,
    )
    return response


# ── Logout ────────────────────────────────────────────────────────────────────

@router.post("/logout")
async def logout(request: Request, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get("session_token")
    if token:
        await revoke_session(db, token)
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie("session_token")
    return response


# ── Home ──────────────────────────────────────────────────────────────────────

@router.get("/home", response_class=HTMLResponse)
async def home(request: Request, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get("session_token")
    if not token:
        return RedirectResponse("/login", status_code=302)
    user = await get_user_by_session_token(db, token)
    if not user:
        return RedirectResponse("/login", status_code=302)
    dashboards = [
        {
            "key": "estoque",
            "href": "/estoque",
            "icon": "&#128230;",
            "title": "Estoque — Matéria Prima",
            "description": "Saldo de chapas, previsão de saída e disponibilidade de produtos por medida.",
            "roles": {"admin", "pcp", "comercial"},
        },
        {
            "key": "programacao",
            "href": "/programacao",
            "icon": "&#127981;",
            "title": "Programação de Corte",
            "description": "Ordens de produção em aberto, etapas, clientes e datas de entrega previstas.",
            "roles": {"admin", "pcp"},
        },
        {
            "key": "entregas",
            "href": "/entregas",
            "icon": "&#128666;",
            "title": "Entregas por Semana",
            "description": "Visão semanal das entregas: clientes, zonas, valores e pesos por período.",
            "roles": {"admin", "pcp"},
        },
        {
            "key": "entregas-kanban",
            "href": "/entregas-kanban",
            "icon": "&#128203;",
            "title": "Entregas Kanban",
            "description": "Visão por dia útil e zona com cards de clientes e status de carga completa.",
            "roles": {"admin", "pcp", "comercial"},
        },
        {
            "key": "comercial",
            "href": "/comercial",
            "icon": "&#128188;",
            "title": "Comercial",
            "description": "Visão comercial com foco em cliente, pedido, etapa, corte e entrega.",
            "roles": {"admin", "pcp", "comercial"},
        },
        {
            "key": "crm",
            "href": "/crm",
            "icon": "&#127942;",
            "title": "CRM — Gestão Comercial",
            "description": "Funil de vendas, clientes, resultado comercial e tarefas do time comercial.",
            "roles": {"admin", "comercial"},
        },
        {
            "key": "financeiro",
            "href": "/financeiro",
            "icon": "&#128176;",
            "title": "Financeiro",
            "description": "Contas a receber, aging de recebiveis, vencidos e previsao de entradas.",
            "roles": {"admin"},
        },
    ]
    role = getattr(user, "role", "pcp") or "pcp"
    dashboards = [
        {
            "key": "estoque",
            "href": "/estoque",
            "icon": "&#128230;",
            "title": "Estoque",
            "description": "Saldo de chapas, bloqueados, previsao de saida e disponibilidade por medida.",
            "roles": {"admin", "pcp", "comercial"},
        },
        {
            "key": "pcp",
            "href": "/pcp",
            "icon": "&#127981;",
            "title": "PCP",
            "description": "Programacao de corte, entregas, kanban e visao comercial da producao.",
            "roles": {"admin", "pcp", "comercial"},
        },
        {
            "key": "crm",
            "href": "/crm",
            "icon": "&#127942;",
            "title": "CRM",
            "description": "Funil de vendas, clientes, resultado comercial e tarefas do time comercial.",
            "roles": {"admin", "comercial"},
        },
        {
            "key": "financeiro",
            "href": "/financeiro",
            "icon": "&#128176;",
            "title": "Financeiro",
            "description": "Contas a receber, aging de recebiveis, vencidos e previsao de entradas.",
            "roles": {"admin"},
        },
    ]
    visible_dashboards = [item for item in dashboards if role in item["roles"]]
    return templates.TemplateResponse(
        request,
        "home.html",
        {"user": user, "dashboards": visible_dashboards},
    )


@router.get("/api/me")
async def api_me(request: Request, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get("session_token")
    if not token:
        return JSONResponse({"detail": "Não autenticado."}, status_code=401)
    user = await get_user_by_session_token(db, token)
    if not user:
        return JSONResponse({"detail": "Sessão inválida ou expirada."}, status_code=401)
    return JSONResponse({
        "username": user.username,
        "role": getattr(user, "role", "pcp") or "pcp",
    })


# ── Esqueci a senha ───────────────────────────────────────────────────────────

@router.get("/forgot-password", response_class=HTMLResponse)
async def forgot_password_get(request: Request):
    return templates.TemplateResponse(request, "forgot_password.html", {"sent": False, "error": ""})


@router.post("/forgot-password", response_class=HTMLResponse)
async def forgot_password_post(
    request: Request,
    email: Annotated[str, Form()],
    db: AsyncSession = Depends(get_db),
):
    user = await get_user_by_email(db, email.strip().lower())
    if user:
        token = await create_password_reset_token(db, user.id)
        reset_url = f"{BASE_URL}/reset-password/{token}"
        try:
            await asyncio.to_thread(send_password_reset_email, user.email, reset_url)
        except Exception:
            pass  # Não revela se o e-mail existe ou não

    # Sempre mostra mensagem de sucesso (evita enumeração de e-mails)
    return templates.TemplateResponse(
        request, "forgot_password.html", {"sent": True, "error": ""}
    )


# ── Redefinir senha ───────────────────────────────────────────────────────────

@router.get("/reset-password/{token}", response_class=HTMLResponse)
async def reset_password_get(
    request: Request,
    token: str,
    db: AsyncSession = Depends(get_db),
):
    from auth.service import consume_reset_token as _validate
    from sqlalchemy import select
    from db.models import PasswordResetToken
    from datetime import datetime

    result = await db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token == token,
            PasswordResetToken.used == False,  # noqa: E712
        )
    )
    reset_token = result.scalar_one_or_none()
    valid = reset_token is not None and reset_token.expires_at > datetime.utcnow()

    return templates.TemplateResponse(
        request, "reset_password.html", {"token": token, "valid": valid, "error": ""}
    )


@router.post("/reset-password/{token}", response_class=HTMLResponse)
async def reset_password_post(
    request: Request,
    token: str,
    password: Annotated[str, Form()],
    password_confirm: Annotated[str, Form()],
    db: AsyncSession = Depends(get_db),
):
    if password != password_confirm:
        return templates.TemplateResponse(
            request, "reset_password.html",
            {"token": token, "valid": True, "error": "As senhas não coincidem."},
        )

    if len(password) < 8:
        return templates.TemplateResponse(
            request, "reset_password.html",
            {"token": token, "valid": True, "error": "A senha deve ter pelo menos 8 caracteres."},
        )

    user = await consume_reset_token(db, token)
    if not user:
        return templates.TemplateResponse(
            request, "reset_password.html",
            {"token": token, "valid": False, "error": "Link inválido ou expirado."},
        )

    await update_password(db, user.id, hash_password(password))
    return RedirectResponse("/login?error=Senha+redefinida+com+sucesso.+Faça+login.", status_code=303)
