"""
Agendador de atualizacao em background para os dashboards comerciais.

Refresh duas vezes ao dia, as 05:00 e 12:00 (horario de Recife).
"""

from __future__ import annotations

from datetime import datetime
from threading import Lock
from typing import Callable

from apscheduler.schedulers.background import BackgroundScheduler
from dashboards.time_utils import RECIFE_TZ


class RefreshSchedulerComercial:
    """Encapsula o APScheduler para os dashboards comerciais."""

    def __init__(self, job_func: Callable[[], None]) -> None:
        self._job_func = job_func
        self._scheduler = BackgroundScheduler(timezone=RECIFE_TZ)
        self._started = False
        self._lock = Lock()

    def start(self) -> None:
        with self._lock:
            if self._started:
                return

            self._scheduler.add_job(
                self._job_func,
                trigger="cron",
                hour="5,12",
                minute="0",
                id="comercial_refresh_job",
                replace_existing=True,
                max_instances=1,
                coalesce=True,
            )
            self._scheduler.start()
            self._started = True

    def run_now(self) -> None:
        with self._lock:
            if not self._started:
                return
            self._scheduler.add_job(
                self._job_func,
                trigger="date",
                run_date=datetime.now(RECIFE_TZ),
                id=f"comercial_refresh_now_{datetime.now().timestamp()}",
            )

    def get_next_run_time(self) -> datetime | None:
        job = self._scheduler.get_job("comercial_refresh_job")
        return job.next_run_time if job else None

    def shutdown(self) -> None:
        with self._lock:
            if not self._started:
                return
            self._scheduler.shutdown(wait=False)
            self._started = False
