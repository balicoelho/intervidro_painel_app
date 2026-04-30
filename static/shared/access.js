(async () => {
  const nav = document.querySelector(".app-nav");
  try {
    const res = await fetch("/api/me", { cache: "no-store" });
    if (!res.ok) {
      nav?.classList.remove("access-pending");
      return;
    }
    const user = await res.json();

    const allowedPathsByRole = {
      pcp: new Set([
        "/home",
        "/estoque",
        "/pcp",
        "/programacao",
        "/entregas",
        "/entregas-kanban",
        "/comercial",
      ]),
      comercial: new Set([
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
      ]),
    };
    const allowedPaths = allowedPathsByRole[user.role];

    if (!allowedPaths) {
      nav?.classList.remove("access-pending");
      return;
    }

    document.querySelectorAll(".nav-links a.nav-item").forEach((link) => {
      const href = link.getAttribute("href") || "";
      if (!allowedPaths.has(href)) link.remove();
    });
    document.querySelectorAll("a.view-link").forEach((link) => {
      const href = link.getAttribute("href") || "";
      if (!allowedPaths.has(href)) link.remove();
    });
    document.querySelectorAll("a.hub-card").forEach((link) => {
      const href = link.getAttribute("href") || "";
      if (!allowedPaths.has(href)) link.remove();
    });
  } catch {
    // Menu visibility is only cosmetic; server-side route checks enforce access.
  } finally {
    nav?.classList.remove("access-pending");
  }
})();
