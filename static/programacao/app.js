const PAGE_SIZE = 10;
const REFRESH_INTERVAL_MS = 60 * 60 * 1000;

const COLUMNS = [
  { key: "num_op", label: "Número da OP" },
  { key: "numero_pedido", label: "Número do Pedido" },
  { key: "percentual", label: "%" },
  { key: "aproveitamento", label: "Aproveitamento" },
  { key: "etapa", label: "Etapa" },
  { key: "nome_cliente", label: "Nome do Cliente" },
  { key: "nome_produto", label: "Nome do Produto" },
  { key: "nome_produto_malha", label: "Nome do Produto Malha" },
  { key: "qtde_produto", label: "Quantidade do Produto" },
  { key: "qtde_malha", label: "Quantidade do Produto Malha" },
  { key: "dt_previsao", label: "Data de Previsão de Corte" },
  { key: "dt_conclusao", label: "Data de Entrega" },
  { key: "dt_inicio", label: "Data de Início" },
  { key: "qtde_chapas", label: "Quantidade em Chapas" },
];

const state = {
  raw: [],
  filtered: [],
  page: 1,
  sortKey: "num_op",
  sortDir: "asc",
  status: null,
};

const dom = {
  filterMes: document.getElementById("filter-mes"),
  filterEtapa: document.getElementById("filter-etapa"),
  filterTexto: document.getElementById("filter-texto"),
  filterEntrega: document.getElementById("filter-entrega"),
  filterPrevisao: document.getElementById("filter-previsao"),
  btnRefresh: document.getElementById("btn-refresh"),
  btnExport: document.getElementById("btn-export"),
  tableHead: document.getElementById("table-head"),
  tableBody: document.getElementById("table-body"),
  footerTotal: document.getElementById("footer-total"),
  pageInfo: document.getElementById("page-info"),
  btnPrev: document.getElementById("btn-prev"),
  btnNext: document.getElementById("btn-next"),
  cardTotalOps: document.getElementById("card-total-ops"),
  cardTotalClientes: document.getElementById("card-total-clientes"),
  cardEntregaHoje: document.getElementById("card-entrega-hoje"),
  cardProxima: document.getElementById("card-proxima"),
  lastUpdate: document.getElementById("last-update"),
  refreshBadge: document.getElementById("refresh-badge"),
  errorBox: document.getElementById("error-box"),
};

function parseDateBr(value) {
  if (!value || typeof value !== "string") return null;
  const [datePart, timePart = "00:00"] = value.trim().split(" ");
  const [day, month, year] = datePart.split("/").map(Number);
  const [hour, minute] = timePart.split(":").map(Number);
  if (!day || !month || !year) return null;
  return new Date(year, month - 1, day, hour || 0, minute || 0);
}

function formatMonthKey(key) {
  const [year, month] = key.split("-");
  return `${month}/${year}`;
}

function monthKeyFromRow(row) {
  const date = parseDateBr(row.dt_conclusao) || parseDateBr(row.dt_previsao);
  if (!date) return "";
  const month = `${date.getMonth() + 1}`.padStart(2, "0");
  return `${date.getFullYear()}-${month}`;
}

function isoFromBrDate(value) {
  const date = parseDateBr(value);
  if (!date) return "";
  const mm = `${date.getMonth() + 1}`.padStart(2, "0");
  const dd = `${date.getDate()}`.padStart(2, "0");
  return `${date.getFullYear()}-${mm}-${dd}`;
}

function asNumber(value) {
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

function getQuantidadeCaixas(row) {
  const val = asNumber(row.qtde_chapas);
  return val === null ? 0 : val;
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

function repopulateFilters() {
  const currentMes = dom.filterMes.value || "__ALL__";
  const currentEtapa = dom.filterEtapa.value || "__ALL__";

  const meses = uniqueSorted(state.raw.map(monthKeyFromRow));
  const etapas = uniqueSorted(state.raw.map((r) => r.etapa));

  dom.filterMes.innerHTML = "";
  const allMesOption = new Option("Todos os meses", "__ALL__");
  dom.filterMes.add(allMesOption);
  meses.forEach((mes) => dom.filterMes.add(new Option(formatMonthKey(mes), mes)));

  dom.filterEtapa.innerHTML = "";
  const allEtapaOption = new Option("Todas as etapas", "__ALL__");
  dom.filterEtapa.add(allEtapaOption);
  etapas.forEach((etapa) => dom.filterEtapa.add(new Option(etapa, etapa)));

  dom.filterMes.value = meses.includes(currentMes) ? currentMes : "__ALL__";
  dom.filterEtapa.value = etapas.includes(currentEtapa) ? currentEtapa : "__ALL__";
}

function matchesSearch(row, searchText) {
  if (!searchText) return true;
  const target = `${row.nome_cliente || ""} ${row.num_op || ""} ${row.numero_pedido || ""}`;
  return target.toLowerCase().includes(searchText.toLowerCase());
}

function compareRows(a, b) {
  const ka = a[state.sortKey] ?? "";
  const kb = b[state.sortKey] ?? "";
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

  const hoje = new Date();
  const hojeStr = `${String(hoje.getDate()).padStart(2, "0")}/${String(
    hoje.getMonth() + 1
  ).padStart(2, "0")}/${hoje.getFullYear()}`;
  const entregaHoje = filtered.filter((r) => (r.dt_conclusao || "").trim() === hojeStr);
  dom.cardEntregaHoje.textContent = `${entregaHoje.length}`;

  dom.lastUpdate.textContent = state.status?.last_update || "-";
  dom.cardProxima.textContent = buildNextUpdateText();
}

function buildNextUpdateText() {
  if (!state.status?.next_update) return "-";
  const next = parseDateBr(state.status.next_update);
  if (!next) return state.status.next_update;
  const diff = Math.round((next.getTime() - Date.now()) / 60000);
  if (diff <= 0) return "a qualquer momento";
  return `${diff} min`;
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
    if (getQuantidadeCaixas(row) === 0) {
      tr.classList.add("row-zero");
    }

    COLUMNS.forEach((col) => {
      const td = document.createElement("td");
      const value = row[col.key];
      td.textContent = value ?? "";
      tr.appendChild(td);
    });
    dom.tableBody.appendChild(tr);
  });

  const totalCaixas = filtered.reduce((acc, row) => acc + getQuantidadeCaixas(row), 0);
  dom.footerTotal.textContent =
    `Quantidade em Chapas (filtrado): ${totalCaixas.toFixed(4)}`;

  dom.pageInfo.textContent = `Página ${state.page} de ${totalPages}`;
  dom.btnPrev.disabled = state.page <= 1;
  dom.btnNext.disabled = state.page >= totalPages;
}

function applyFiltersAndRender() {
  const mes = dom.filterMes.value || "__ALL__";
  const etapa = dom.filterEtapa.value || "__ALL__";
  const texto = dom.filterTexto.value.trim();
  const dtEntrega = dom.filterEntrega.value || "";
  const dtPrevisao = dom.filterPrevisao.value || "";

  state.filtered = state.raw
    .filter((row) => (mes === "__ALL__" ? true : monthKeyFromRow(row) === mes))
    .filter((row) => (etapa === "__ALL__" ? true : (row.etapa || "") === etapa))
    .filter((row) => (dtEntrega ? isoFromBrDate(row.dt_conclusao) === dtEntrega : true))
    .filter((row) => (dtPrevisao ? isoFromBrDate(row.dt_previsao) === dtPrevisao : true))
    .filter((row) => matchesSearch(row, texto))
    .sort(compareRows);

  renderHeader();
  renderCards(state.filtered);
  renderTable(state.filtered);
}

function toCsv(rows) {
  const header = COLUMNS.map((c) => c.label);
  const lines = [header];
  rows.forEach((row) => {
    lines.push(COLUMNS.map((c) => row[c.key] ?? ""));
  });

  return lines
    .map((cols) =>
      cols
        .map((v) => `"${String(v).replace(/"/g, '""')}"`)
        .join(";")
    )
    .join("\n");
}

function exportCsv() {
  const csv = toCsv(state.filtered);
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  const now = new Date();
  const stamp = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(
    2,
    "0"
  )}${String(now.getDate()).padStart(2, "0")}_${String(now.getHours()).padStart(
    2,
    "0"
  )}${String(now.getMinutes()).padStart(2, "0")}`;
  a.href = url;
  a.download = `dashboard_filtrado_${stamp}.csv`;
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
  const res = await fetch("/api/programacao/data");
  if (!res.ok) throw new Error("Falha ao buscar dados");
  const payload = await res.json();
  state.raw = Array.isArray(payload.data) ? payload.data : [];
}

async function loadAll() {
  setLoading(true);
  try {
    await Promise.all([fetchData(), fetchStatus()]);
    repopulateFilters();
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
  dom.filterMes.addEventListener("change", () => {
    state.page = 1;
    applyFiltersAndRender();
  });
  dom.filterEtapa.addEventListener("change", () => {
    state.page = 1;
    applyFiltersAndRender();
  });
  dom.filterTexto.addEventListener("input", () => {
    state.page = 1;
    applyFiltersAndRender();
  });
  dom.filterEntrega.addEventListener("change", () => {
    state.page = 1;
    applyFiltersAndRender();
  });
  dom.filterPrevisao.addEventListener("change", () => {
    state.page = 1;
    applyFiltersAndRender();
  });
  dom.btnPrev.addEventListener("click", () => {
    state.page -= 1;
    renderTable(state.filtered);
  });
  dom.btnNext.addEventListener("click", () => {
    state.page += 1;
    renderTable(state.filtered);
  });
  dom.btnExport.addEventListener("click", exportCsv);
  dom.btnRefresh.addEventListener("click", refreshNow);
}

function init() {
  bindEvents();
  loadAll();
  setInterval(loadAll, REFRESH_INTERVAL_MS);
  setInterval(() => {
    dom.cardProxima.textContent = buildNextUpdateText();
  }, 60000);
}

init();
