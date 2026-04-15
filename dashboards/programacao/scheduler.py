"""
Agendador de atualização em background para o dashboard de programação de corte.

Mantém um job recorrente (intervalo fixo) e permite disparar atualização
manual sob demanda.
"""

from __future__ import annotations

from datetime import datetime
from threading import Lock
from typing import Callable

from apscheduler.schedulers.background import BackgroundScheduler
from dashboards.time_utils import RECIFE_TZ


class RefreshScheduler:
    """Encapsula o APScheduler para controlar o ciclo de atualização."""

    def __init__(self, job_func: Callable[[], None]) -> None:
        self._job_func = job_func
        self._scheduler = BackgroundScheduler(timezone=RECIFE_TZ)
        self._started = False
        self._lock = Lock()

    def start(self) -> None:
        """Inicia o agendador com um job recorrente por intervalo."""
        with self._lock:
            if self._started:
                return

            self._scheduler.add_job(
                self._job_func,
                trigger="cron",
                hour="6-19",
                minute=0,
                id="refresh_job",
                replace_existing=True,
                max_instances=1,
                coalesce=True,
            )
            self._scheduler.start()
            self._started = True

    def run_now(self) -> None:
        """Agenda uma execução imediata sem afetar o job recorrente."""
        with self._lock:
            if not self._started:
                return
            self._scheduler.add_job(
                self._job_func,
                trigger="date",
                run_date=datetime.now(RECIFE_TZ),
                id=f"refresh_now_{datetime.now().timestamp()}",
            )

    def get_next_run_time(self) -> datetime | None:
        """Retorna a próxima execução do job recorrente."""
        job = self._scheduler.get_job("refresh_job")
        return job.next_run_time if job else None

    def shutdown(self) -> None:
        """Encerra o agendador."""
        with self._lock:
            if not self._started:
                return
            self._scheduler.shutdown(wait=False)
            self._started = False
