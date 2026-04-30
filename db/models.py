"""Modelos SQLAlchemy para autenticação e webhooks."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.engine import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="pcp", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    sessions: Mapped[list["Session"]] = relationship(
        "Session", back_populates="user", cascade="all, delete-orphan"
    )
    reset_tokens: Mapped[list["PasswordResetToken"]] = relationship(
        "PasswordResetToken", back_populates="user", cascade="all, delete-orphan"
    )


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    user_agent: Mapped[str] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="sessions")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False)

    user: Mapped["User"] = relationship("User", back_populates="reset_tokens")


class ProducaoWebhookLog(Base):
    __tablename__ = "producao_webhook_logs"
    __table_args__ = (UniqueConstraint("n_cod_op", "c_etapa", name="uq_op_etapa"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    n_cod_op: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    c_etapa: Mapped[str] = mapped_column(String(8), nullable=False)
    c_num_op: Mapped[str] = mapped_column(String(64), nullable=False)
    n_cod_prod: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pedido_venda: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class PesquisaSatisfacao(Base):
    __tablename__ = "pesquisa_satisfacao"
    __table_args__ = (UniqueConstraint("n_cod_op", name="uq_pesquisa_n_cod_op"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    n_cod_op: Mapped[str] = mapped_column(String(32), nullable=False)
    c_num_op: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pedido_venda: Mapped[str | None] = mapped_column(String(32), nullable=True)
    nome_cliente: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_cliente: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_enviado_para: Mapped[str] = mapped_column(String(255), nullable=False)
    enviado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    nota: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comentario: Mapped[str | None] = mapped_column(Text, nullable=True)
    respondido_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pendente")
