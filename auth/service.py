"""Serviços de autenticação: senhas, sessões e tokens de reset."""

import logging
import secrets
from datetime import datetime, timedelta
from typing import Optional

from passlib.context import CryptContext
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import PasswordResetToken, Session, User

logger = logging.getLogger(__name__)

HARDCODED_ADMIN_USERNAME = "admin"
HARDCODED_ADMIN_EMAIL = "admin@intervidro.local"
HARDCODED_ADMIN_PASSWORD = "Intervidro123"
HARDCODED_ACCESS_USERS = [
    {
        "username": "comercial",
        "email": "comercial@intervidro.local",
        "password": "Intervidro123",
        "role": "comercial",
    },
    {
        "username": "pcp",
        "email": "pcp@intervidro.local",
        "password": "Intervidro123",
        "role": "pcp",
    },
]
PWD_CONTEXT = CryptContext(
    schemes=["pbkdf2_sha256", "bcrypt"],
    deprecated="auto",
)


# ── Senha ────────────────────────────────────────────────────────────────────

def hash_password(plain: str) -> str:
    return PWD_CONTEXT.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return PWD_CONTEXT.verify(plain, hashed)
    except Exception:
        return False


# ── Sessões ───────────────────────────────────────────────────────────────────

async def create_session(
    db: AsyncSession,
    user_id: int,
    user_agent: str = "",
) -> str:
    """Cria uma nova sessão e retorna o token."""
    token = secrets.token_hex(32)
    now = datetime.utcnow()
    session = Session(
        user_id=user_id,
        token=token,
        created_at=now,
        last_seen=now,
        user_agent=user_agent,
    )
    db.add(session)
    await db.commit()
    return token


async def get_user_by_session_token(
    db: AsyncSession,
    token: str,
) -> Optional[User]:
    """Busca o usuário associado a um token de sessão ativo."""
    result = await db.execute(
        select(Session).where(Session.token == token)
    )
    session_obj = result.scalar_one_or_none()
    if session_obj is None:
        return None

    # Atualiza last_seen
    await db.execute(
        update(Session)
        .where(Session.id == session_obj.id)
        .values(last_seen=datetime.utcnow())
    )
    await db.commit()

    user_result = await db.execute(
        select(User).where(User.id == session_obj.user_id, User.is_active == True)  # noqa: E712
    )
    return user_result.scalar_one_or_none()


async def revoke_session(db: AsyncSession, token: str) -> None:
    """Remove a sessão do banco (logout)."""
    await db.execute(delete(Session).where(Session.token == token))
    await db.commit()


# ── Usuário ───────────────────────────────────────────────────────────────────

async def get_user_by_username(db: AsyncSession, username: str) -> Optional[User]:
    result = await db.execute(
        select(User).where(User.username == username, User.is_active == True)  # noqa: E712
    )
    return result.scalar_one_or_none()


async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
    result = await db.execute(
        select(User).where(User.email == email, User.is_active == True)  # noqa: E712
    )
    return result.scalar_one_or_none()


async def update_password(db: AsyncSession, user_id: int, new_hash: str) -> None:
    await db.execute(
        update(User).where(User.id == user_id).values(password_hash=new_hash)
    )
    await db.commit()


async def ensure_hardcoded_admin(db: AsyncSession) -> None:
    """Garante um admin fixo para acesso ao sistema."""
    result = await db.execute(select(User).where(User.username == HARDCODED_ADMIN_USERNAME))
    admin = result.scalar_one_or_none()
    new_hash = hash_password(HARDCODED_ADMIN_PASSWORD)

    if admin:
        admin.email = HARDCODED_ADMIN_EMAIL
        admin.password_hash = new_hash
        admin.role = "admin"
        admin.is_active = True
        await db.commit()
        logger.info("Admin fixo '%s' atualizado.", HARDCODED_ADMIN_USERNAME)
        return

    db.add(
        User(
            username=HARDCODED_ADMIN_USERNAME,
            email=HARDCODED_ADMIN_EMAIL,
            password_hash=new_hash,
            role="admin",
            is_active=True,
        )
    )
    await db.commit()
    logger.info("Admin fixo '%s' criado.", HARDCODED_ADMIN_USERNAME)


async def ensure_hardcoded_access_users(db: AsyncSession) -> None:
    """Garante os acessos fixos por perfil."""
    for access_user in HARDCODED_ACCESS_USERS:
        result = await db.execute(
            select(User).where(User.username == access_user["username"])
        )
        user = result.scalar_one_or_none()
        new_hash = hash_password(access_user["password"])

        if user:
            user.email = access_user["email"]
            user.password_hash = new_hash
            user.role = access_user["role"]
            user.is_active = True
            logger.info(
                "Acesso fixo '%s' atualizado com perfil '%s'.",
                access_user["username"],
                access_user["role"],
            )
            continue

        db.add(
            User(
                username=access_user["username"],
                email=access_user["email"],
                password_hash=new_hash,
                role=access_user["role"],
                is_active=True,
            )
        )
        logger.info(
            "Acesso fixo '%s' criado com perfil '%s'.",
            access_user["username"],
            access_user["role"],
        )

    await db.commit()


# ── Tokens de reset de senha ──────────────────────────────────────────────────

async def create_password_reset_token(db: AsyncSession, user_id: int) -> str:
    """Invalida tokens anteriores e cria um novo token válido por 1 hora."""
    # Invalida tokens anteriores deste usuário
    await db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user_id, PasswordResetToken.used == False)  # noqa: E712
        .values(used=True)
    )

    token = secrets.token_hex(32)
    now = datetime.utcnow()
    reset_token = PasswordResetToken(
        user_id=user_id,
        token=token,
        created_at=now,
        expires_at=now + timedelta(hours=1),
        used=False,
    )
    db.add(reset_token)
    await db.commit()
    return token


async def consume_reset_token(
    db: AsyncSession,
    token: str,
) -> Optional[User]:
    """
    Valida o token, marca como usado e retorna o usuário.
    Retorna None se o token for inválido, expirado ou já usado.
    """
    result = await db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token == token,
            PasswordResetToken.used == False,  # noqa: E712
        )
    )
    reset_token = result.scalar_one_or_none()

    if reset_token is None:
        return None

    if reset_token.expires_at < datetime.utcnow():
        return None

    # Marca como usado
    await db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.id == reset_token.id)
        .values(used=True)
    )
    await db.commit()

    user_result = await db.execute(
        select(User).where(User.id == reset_token.user_id)
    )
    return user_result.scalar_one_or_none()
