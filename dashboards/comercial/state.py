"""Estado em memória dos dashboards comerciais."""

from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
from typing import Any


@dataclass
class EstadoComercial:
    lock: Lock = field(default_factory=Lock)

    # Funil de vendas (CRM oportunidades)
    oportunidades: list[dict[str, Any]] = field(default_factory=list)
    etapas_funil: list[dict[str, Any]] = field(default_factory=list)

    # Clientes
    clientes: list[dict[str, Any]] = field(default_factory=list)

    # Contas a receber
    contas_receber: list[dict[str, Any]] = field(default_factory=list)
    aging: dict[str, Any] = field(default_factory=dict)

    # Tarefas CRM
    tarefas_hoje: list[dict[str, Any]] = field(default_factory=list)
    tarefas_atrasadas: list[dict[str, Any]] = field(default_factory=list)
    tarefas_semana: list[dict[str, Any]] = field(default_factory=list)

    # Meta
    ultima_atualizacao: datetime | None = None
    ultima_solicitacao_manual: datetime | None = None
    atualizando: bool = False
    cargas_pendentes: int = 0
    erro: str | None = None
