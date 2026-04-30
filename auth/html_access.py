"""Helpers to render static HTML with role-aware navigation."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.responses import HTMLResponse

from db.models import User

COMMERCIAL_PATHS = {
    "/home",
    "/estoque",
    "/pcp",
    "/entregas-kanban",
    "/comercial",
    "/crm",
    "/crm/funil",
    "/crm/resultado",
    "/crm/qualidade",
    "/crm/clientes",
    "/crm/tarefas",
}

PCP_PATHS = {
    "/home",
    "/estoque",
    "/pcp",
    "/programacao",
    "/entregas",
    "/entregas-kanban",
    "/comercial",
}


def render_static_page_for_user(path: Path, user: User) -> HTMLResponse:
    html = path.read_text(encoding="utf-8")
    role = getattr(user, "role", "pcp") or "pcp"

    if role == "comercial":
        html = _filter_links(html, COMMERCIAL_PATHS)
    elif role == "pcp":
        html = _filter_links(html, PCP_PATHS)

    html = html.replace("app-nav access-pending", "app-nav")
    return HTMLResponse(html)


def _filter_links(html: str, allowed_paths: set[str]) -> str:
    def keep_allowed(match: re.Match[str]) -> str:
        href = match.group("href")
        return match.group(0) if href in allowed_paths else ""

    html = re.sub(
        r'\s*<a\s+class="nav-item(?:\s+active)?"\s+href="(?P<href>[^"]+)">[^<]+</a>',
        keep_allowed,
        html,
    )
    html = re.sub(
        r'\s*<a\s+class="view-link"\s+href="(?P<href>[^"]+)">[^<]+</a>',
        keep_allowed,
        html,
    )
    html = re.sub(
        r'\s*<a\s+class="hub-card"\s+href="(?P<href>[^"]+)">.*?</a>',
        keep_allowed,
        html,
        flags=re.DOTALL,
    )
    return html
