"""Dependências FastAPI para autenticação."""

from fastapi import Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from db.engine import get_db
from db.models import User
from auth.service import get_user_by_session_token


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Dependency que valida a sessão via cookie.
    Redireciona para /login se não autenticado (para rotas HTML).
    """
    token = request.cookies.get("session_token")
    if not token:
        raise HTTPException(
            status_code=302,
            headers={"Location": "/login"},
        )

    user = await get_user_by_session_token(db, token)
    if not user:
        raise HTTPException(
            status_code=302,
            headers={"Location": "/login"},
        )

    return user


async def get_current_user_api(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Dependency para rotas de API (/api/*).
    Retorna 401 JSON em vez de redirect.
    """
    token = request.cookies.get("session_token")
    if not token:
        raise HTTPException(status_code=401, detail="Não autenticado.")

    user = await get_user_by_session_token(db, token)
    if not user:
        raise HTTPException(status_code=401, detail="Sessão inválida ou expirada.")

    return user
