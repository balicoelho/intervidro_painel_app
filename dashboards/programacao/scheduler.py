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


class RefreshScheduler:
    """Encapsula o APScheduler para controlar o ciclo de atualização."""

    def __init__(self, job_func: Callable[[], None], interval_minutes: int = 60) -> None:
        self._job_func = job_func
        self._interval_minutes = interval_minutes
        self._scheduler = BackgroundScheduler()
        self._started = False
        self._lock = Lock()

    def start(self) -> None:
        """Inicia o agendador com um job recorrente por intervalo."""
        with self._lock:
            if self._started:
                return

            self._scheduler.add_job(
                self._job_func,
                trigger="interval",
                minutes=self._interval_minutes,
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
                run_date=datetime.now(),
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
