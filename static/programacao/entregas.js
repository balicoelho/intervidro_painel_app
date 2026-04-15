const PAGE_SIZE = 20;
const REFRESH_INTERVAL_MS = 60 * 60 * 1000;

const COLUMNS = [
  { key: "dt_conclusao",  label: "Data de Entrega" },
  { key: "num_op",        label: "Nº OP" },
  { key: "numero_pedido", label: "Nº Pedido" },
  { key: "nome_cliente",  label: "Cliente" },
  { key: "bairro",        label: "Bairro" },
  { key: "cidade",        label: "Cidade" },
  { key: "uf",            label: "UF" },
  { key: "zona",          label: "Zona" },
  { key: "valor_brl",     label: "Valor BRL", align: "right" },
  { key: "peso",          label: "Peso (KG)", align: "right" },
  { key: "etapa",         label: "Status (Etapa)" },
];

const state = {
  raw: [],
  weeks: [],
  activeWeek: 0,
  filtered: [],
  page: 1,
  sortKey: "dt_conclusao",
  sortDir: "asc",
  status: null,
  periodo: null,
};

const dom = {
  weekTabs:        document.getElementById("week-tabs"),
  filterZona:      document.getElementById("filter-zona"),
  filterBairro:    document.getElementById("filter-bairro"),
  filterUf:        document.getElementById("filter-uf"),
  filterEntrega:   document.getElementById("filter-entrega"),
  filterEtapa:     document.getElementById("filter-etapa"),
  filterTexto:     document.getElementById("filter-texto"),
  btnClearFilters: document.getElementById("btn-clear-filters"),
  btnRefresh:      document.getElementById("btn-refresh"),
  btnExport:       document.getElementById("btn-export"),
  tableHead:       document.getElementById("table-head"),
  tableBody:       document.getElementById("table-body"),
  footerValor:     document.getElementById("footer-valor"),
  pageInfo:        document.getElementById("page-info"),
  btnPrev:         document.getElementById("btn-prev"),
  btnNext:         document.getElementById("btn-next"),
  cardTotalOps:    document.getElementById("card-total-ops"),
  cardTotalClientes: document.getElementById("card-total-clientes"),
  cardValorTotal:  document.getElementById("card-valor-total"),
  cardPesoTotal:   document.getElementById("card-peso-total"),
  lastUpdate:      document.getElementById("last-update"),
  refreshBadge:    document.getElementById("refresh-badge"),
  errorBox:        document.getElementById("error-box"),
  periodLabel:     document.getElementById("period-label"),
};

function parseDateBr(value) {
  if (!value || typeof value !== "string") return null;
  const [datePart] = value.trim().split(" ");
  const [day, month, year] = datePart.split("/").map(Number);
  if (!day || !month || !year) return null;
  return new Date(year, month - 1, day);
}

function dateToIso(d) {
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

function isoFromBrDate(value) {
  const d = parseDateBr(value);
  return d ? dateToIso(d) : "";
}

function formatBrDate(isoStr) {
  if (!isoStr) return "";
  const [y, m, d] = isoStr.split("-");
  return `${d}/${m}/${y}`;
}

function mondayOf(d) {
  const result = new Date(d);
  const day = result.getDay();
  const diff = day === 0 ? -6 : 1 - day;
  result.setDate(result.getDate() + diff);
  return result;
}

function addDays(d, n) {
  const result = new Date(d);
  result.setDate(result.getDate() + n);
  return result;
}

function buildWeeks() {
  const today = new Date();
  const monday = mondayOf(today);
  const weeks = [];

  for (let i = 0; i < 2; i++) {
    const start = addDays(monday, i * 7);
    const end   = addDays(start, 6);
    const label = i === 0
      ? `Semana atual (${formatBrDate(dateToIso(start))} – ${formatBrDate(dateToIso(end))})`
      : `Semana +${i} (${formatBrDate(dateToIso(start))} – ${formatBrDate(dateToIso(end))})`;
    weeks.push({ label, start: dateToIso(start), end: dateToIso(end) });
  }
  return weeks;
}

function renderWeekTabs() {
  dom.weekTabs.innerHTML = "";
  state.weeks.forEach((week, idx) => {
    const btn = document.createElement("button");
    btn.className = "week-tab" + (idx === state.activeWeek ? " active" : "");
    btn.textContent = week.label;
    btn.addEventListener("click", () => {
      state.activeWeek = idx;
      state.page = 1;
      renderWeekTabs();
      applyFiltersAndRender();
    });
    dom.weekTabs.appendChild(btn);
  });

  const w = state.weeks[state.activeWeek];
  dom.periodLabel.textContent =
    `Exibindo entregas de ${formatBrDate(w.start)} a ${formatBrDate(w.end)}`;
}

function asNumber(value) {
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

function fmtBrl(value) {
  const n = asNumber(value);
  if (n === null) return "";
  return n.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function fmtKg(value) {
  const n = asNumber(value);
  if (n === null) return "";
  return n.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 3 });
}

function setLoading(isLoading) {
  dom.refreshBadge.classList.toggle("hidden", !isLoading);
}

function renderHeader() {
  const tr = document.createElement("tr");
  COLUMNS.forEach((col) => {
    const th = document.createElement("th");
    const isActive = state.sortKey === col.key;
    const arrow = isActive ? (state.sortDir === "asc" ? " ▲" : " ▼") : "";
    th.textContent = `${col.label}${arrow}`;
    if (col.align === "right") th.style.textAlign = "right";
    th.style.cursor = "pointer";
    th.addEventListener("click", () => {
      if (state.sortKey === col.key) {
        state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
      } else {
        state.sortKey = col.key;
        state.sortDir = "asc";
      }
      applyFiltersAndRender();
    });
    tr.appendChild(th);
  });
  dom.tableHead.innerHTML = "";
  dom.tableHead.appendChild(tr);
}

function uniqueSorted(values) {
  return [...new Set(values.filter(Boolean))].sort((a, b) =>
    String(a).localeCompare(String(b), "pt-BR")
  );
}

function normalizeText(value) {
  return String(value || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function repopulateEtapa() {
  const current = dom.filterEtapa.value || "__ALL__";
  const etapas = uniqueSorted(state.raw.map((r) => r.etapa));
  dom.filterEtapa.innerHTML = "";
  dom.filterEtapa.add(new Option("Todas as etapas", "__ALL__"));
  etapas.forEach((e) => dom.filterEtapa.add(new Option(e, e)));
  dom.filterEtapa.value = etapas.includes(current) ? current : "__ALL__";
}

function repopulateZona() {
  const current = dom.filterZona.value || "__ALL__";
  const zonas = uniqueSorted(state.raw.map((r) => r.zona));
  dom.filterZona.innerHTML = "";
  dom.filterZona.add(new Option("Todas as zonas", "__ALL__"));
  zonas.forEach((z) => dom.filterZona.add(new Option(z, z)));
  dom.filterZona.value = zonas.includes(current) ? current : "__ALL__";
}

function repopulateUf() {
  const current = dom.filterUf.value || "__ALL__";
  const ufs = uniqueSorted(state.raw.map((r) => r.uf));
  dom.filterUf.innerHTML = "";
  dom.filterUf.add(new Option("Todas as UFs", "__ALL__"));
  ufs.forEach((uf) => dom.filterUf.add(new Option(uf, uf)));
  dom.filterUf.value = ufs.includes(current) ? current : "__ALL__";
}

function compareRows(a, b) {
  const ka = a[state.sortKey] ?? "";
  const kb = b[state.sortKey] ?? "";

  if (state.sortKey === "dt_conclusao") {
    const da = isoFromBrDate(ka) || ka;
    const db = isoFromBrDate(kb) || kb;
    const cmp = da.localeCompare(db);
    return state.sortDir === "asc" ? cmp : -cmp;
  }

  const na = asNumber(ka);
  const nb = asNumber(kb);
  let cmp = 0;
  if (na !== null && nb !== null) {
    cmp = na - nb;
  } else {
    cmp = String(ka).localeCompare(String(kb), "pt-BR");
  }
  return state.sortDir === "asc" ? cmp : -cmp;
}

function renderCards(filtered) {
  dom.cardTotalOps.textContent = `${filtered.length}`;

  const clientes = new Set(
    filtered
      .map((r) => (r.nome_cliente || "").trim())
      .filter((v) => v && v !== "[NÃO ENCONTRADO]")
  );
  dom.cardTotalClientes.textContent = `${clientes.size}`;

  const totalValor = filtered.reduce((acc, r) => acc + (asNumber(r.valor_brl) ?? 0), 0);
  dom.cardValorTotal.textContent = totalValor.toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });

  const totalPeso = filtered.reduce((acc, r) => acc + (asNumber(r.peso) ?? 0), 0);
  dom.cardPesoTotal.textContent =
    totalPeso.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 3 }) + " KG";

  dom.lastUpdate.textContent = state.status?.last_update || "-";
}

function renderTable(filtered) {
  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  if (state.page > totalPages) state.page = totalPages;
  if (state.page < 1) state.page = 1;

  const start = (state.page - 1) * PAGE_SIZE;
  const pageRows = filtered.slice(start, start + PAGE_SIZE);

  dom.tableBody.innerHTML = "";
  pageRows.forEach((row) => {
    const tr = document.createElement("tr");
    COLUMNS.forEach((col) => {
      const td = document.createElement("td");
      if (col.align === "right") td.style.textAlign = "right";

      if (col.key === "valor_brl") {
        td.textContent = fmtBrl(row[col.key]);
      } else if (col.key === "peso") {
        const v = asNumber(row[col.key]);
        td.textContent = v !== null ? fmtKg(v) : "";
      } else {
        td.textContent = row[col.key] ?? "";
      }
      tr.appendChild(td);
    });
    dom.tableBody.appendChild(tr);
  });

  const totalValor = filtered.reduce((acc, r) => acc + (asNumber(r.valor_brl) ?? 0), 0);
  dom.footerValor.textContent =
    `Valor Total (filtrado): ${totalValor.toLocaleString("pt-BR", { style: "currency", currency: "BRL" })}`;

  dom.pageInfo.textContent = `Página ${state.page} de ${totalPages}`;
  dom.btnPrev.disabled = state.page <= 1;
  dom.btnNext.disabled = state.page >= totalPages;
}

function applyFiltersAndRender() {
  const zona   = dom.filterZona.value || "__ALL__";
  const bairro = normalizeText(dom.filterBairro.value || "");
  const uf     = dom.filterUf.value || "__ALL__";
  const dtEntrega = dom.filterEntrega.value || "";
  const etapa  = dom.filterEtapa.value || "__ALL__";
  const texto  = dom.filterTexto.value.trim().toLowerCase();
  const week   = state.weeks[state.activeWeek];

  state.filtered = state.raw
    .filter((row) => {
      const iso = isoFromBrDate(row.dt_conclusao);
      return iso >= week.start && iso <= week.end;
    })
    .filter((row) => zona === "__ALL__" || (row.zona || "") === zona)
    .filter((row) => {
      if (!bairro) return true;
      return normalizeText(row.bairro || "").includes(bairro);
    })
    .filter((row) => uf === "__ALL__" || (row.uf || "") === uf)
    .filter((row) => (dtEntrega ? isoFromBrDate(row.dt_conclusao) === dtEntrega : true))
    .filter((row) => etapa === "__ALL__" || (row.etapa || "") === etapa)
    .filter((row) => {
      if (!texto) return true;
      const target = `${row.nome_cliente || ""} ${row.num_op || ""} ${row.numero_pedido || ""}`;
      return target.toLowerCase().includes(texto);
    })
    .sort(compareRows);

  renderHeader();
  renderCards(state.filtered);
  renderTable(state.filtered);
}

function toCsv(rows) {
  const header = COLUMNS.map((c) => c.label);
  const lines = [header];
  rows.forEach((row) => {
    lines.push(
      COLUMNS.map((col) => {
        if (col.key === "valor_brl") return fmtBrl(row[col.key]);
        if (col.key === "peso") {
          const v = asNumber(row[col.key]);
          return v !== null ? fmtKg(v) : "";
        }
        return row[col.key] ?? "";
      })
    );
  });
  return lines
    .map((cols) => cols.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(";"))
    .join("\n");
}

function exportCsv() {
  const csv = toCsv(state.filtered);
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  const now = new Date();
  const stamp = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, "0")}${String(now.getDate()).padStart(2, "0")}_${String(now.getHours()).padStart(2, "0")}${String(now.getMinutes()).padStart(2, "0")}`;
  a.href = url;
  a.download = `entregas_semana_${stamp}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

async function fetchStatus() {
  const res = await fetch("/api/programacao/status");
  if (!res.ok) throw new Error("Falha ao buscar status");
  state.status = await res.json();
  dom.errorBox.classList.toggle("hidden", !state.status.last_error);
  dom.errorBox.textContent = state.status.last_error
    ? `Última atualização falhou: ${state.status.last_error}`
    : "";
}

async function fetchData() {
  const res = await fetch("/api/entregas-semana");
  if (!res.ok) throw new Error("Falha ao buscar dados de entregas");
  const payload = await res.json();
  state.raw = Array.isArray(payload.data) ? payload.data : [];
  state.periodo = payload.periodo || null;
}

async function loadAll() {
  setLoading(true);
  try {
    await Promise.all([fetchData(), fetchStatus()]);
    state.weeks = buildWeeks();
    repopulateZona();
    repopulateUf();
    repopulateEtapa();
    renderWeekTabs();
    applyFiltersAndRender();
  } catch (err) {
    dom.errorBox.classList.remove("hidden");
    dom.errorBox.textContent = `Erro no carregamento: ${err.message}`;
  } finally {
    setLoading(false);
  }
}

async function refreshNow() {
  setLoading(true);
  try {
    await fetch("/api/programacao/refresh", { method: "POST" });
    setTimeout(loadAll, 3000);
  } finally {
    setLoading(false);
  }
}

function bindEvents() {
  dom.filterZona.addEventListener("change",  () => { state.page = 1; applyFiltersAndRender(); });
  dom.filterBairro.addEventListener("input", () => { state.page = 1; applyFiltersAndRender(); });
  dom.filterUf.addEventListener("change",    () => { state.page = 1; applyFiltersAndRender(); });
  dom.filterEntrega.addEventListener("change",() => { state.page = 1; applyFiltersAndRender(); });
  dom.filterEtapa.addEventListener("change", () => { state.page = 1; applyFiltersAndRender(); });
  dom.filterTexto.addEventListener("input",  () => { state.page = 1; applyFiltersAndRender(); });
  dom.btnClearFilters.addEventListener("click", () => {
    dom.filterZona.value = "__ALL__";
    dom.filterBairro.value = "";
    dom.filterUf.value = "__ALL__";
    dom.filterEtapa.value = "__ALL__";
    dom.filterTexto.value = "";
    state.page = 1;
    applyFiltersAndRender();
  });
  dom.btnPrev.addEventListener("click", () => { state.page -= 1; renderTable(state.filtered); });
  dom.btnNext.addEventListener("click", () => { state.page += 1; renderTable(state.filtered); });
  dom.btnExport.addEventListener("click", exportCsv);
  dom.btnRefresh.addEventListener("click", refreshNow);
}

function init() {
  state.weeks = buildWeeks();
  bindEvents();
  loadAll();
  setInterval(loadAll, REFRESH_INTERVAL_MS);
}

init();
