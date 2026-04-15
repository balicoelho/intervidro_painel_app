"""Estado em memória do dashboard de programação de corte."""

from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
from typing import Any


@dataclass
class DashboardState:
    """Estado em memória do dashboard."""

    data: list[dict[str, Any]] = field(default_factory=list)
    last_update: datetime | None = None
    next_update: datetime | None = None
    last_error: str | None = None
    is_updating: bool = False
    lock: Lock = field(default_factory=Lock)
