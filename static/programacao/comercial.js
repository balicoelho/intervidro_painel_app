const PAGE_SIZE = 20;
const REFRESH_INTERVAL_MS = 60 * 60 * 1000;
const REFRESH_TRACK_KEY = "iv_programacao_refresh_pending";
const REFRESH_TRACK_TTL_MS = 15 * 60 * 1000;

const COLUMNS = [
  { key: "nome_cliente", label: "Cliente" },
  { key: "numero_pedido", label: "Pedido" },
  { key: "etapa", label: "Etapa" },
  { key: "dt_previsao", label: "Data corte" },
  { key: "dt_conclusao", label: "Data entrega" },
];

const state = {
  raw: [],
  filtered: [],
  page: 1,
  sortKey: "dt_conclusao",
  sortDir: "asc",
  status: null,
};
let _refreshWatchTimer = null;
let _refreshBtnTimer = null;

const dom = {
  filterMes: document.getElementById("filter-mes"),
  filterEtapa: document.getElementById("filter-etapa"),
  filterCliente: document.getElementById("filter-cliente"),
  filterPedido: document.getElementById("filter-pedido"),
  filterCorte: document.getElementById("filter-corte"),
  filterEntrega: document.getElementById("filter-entrega"),
  btnRefresh: document.getElementById("btn-refresh"),
  btnExport: document.getElementById("btn-export"),
  tableHead: document.getElementById("table-head"),
  tableBody: document.getElementById("table-body"),
  footerTotal: document.getElementById("footer-total"),
  pageInfo: document.getElementById("page-info"),
  btnPrev: document.getElementById("btn-prev"),
  btnNext: document.getElementById("btn-next"),
  cardTotalRegistros: document.getElementById("card-total-registros"),
  cardTotalClientes: document.getElementById("card-total-clientes"),
  cardTotalPedidos: document.getElementById("card-total-pedidos"),
  lastUpdate: document.getElementById("last-update"),
  refreshBadge: document.getElementById("refresh-badge"),
  errorBox: document.getElementById("error-box"),
};

function parseDateBr(value) {
  if (!value || typeof value !== "string") return null;
  const [datePart] = value.trim().split(" ");
  const [day, month, year] = datePart.split("/").map(Number);
  if (!day || !month || !year) return null;
  return new Date(year, month - 1, day);
}

function isoFromBrDate(value) {
  const d = parseDateBr(value);
  if (!d) return "";
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

function monthKeyFromRow(row) {
  const date = parseDateBr(row.dt_conclusao) || parseDateBr(row.dt_previsao);
  if (!date) return "";
  const month = String(date.getMonth() + 1).padStart(2, "0");
  return `${date.getFullYear()}-${month}`;
}

function formatMonthKey(key) {
  const [year, month] = key.split("-");
  return `${month}/${year}`;
}

function setLoading(isLoading) {
  dom.refreshBadge.classList.toggle("hidden", !isLoading);
}

function formatStatusError(rawMessage) {
  const msg = String(rawMessage || "").trim();
  if (!msg) return "";

  if (msg.includes("REDUNDANT")) {
    const wait = msg.match(/Aguarde\s+(\d+)\s+segundos/i);
    if (wait?.[1]) {
      return `Atualizacao bloqueada temporariamente pela API. Tente novamente em ${wait[1]} segundos.`;
    }
    return "Atualizacao bloqueada temporariamente pela API. Aguarde alguns segundos e tente novamente.";
  }

  return msg;
}

function readRefreshTrack() {
  try {
    const raw = localStorage.getItem(REFRESH_TRACK_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function hasActiveRefreshTrack() {
  const track = readRefreshTrack();
  if (!track?.started_at) return false;
  return Date.now() - Number(track.started_at) <= REFRESH_TRACK_TTL_MS;
}

function setRefreshTrack(active) {
  if (active) {
    localStorage.setItem(
      REFRESH_TRACK_KEY,
      JSON.stringify({ started_at: Date.now() })
    );
    return;
  }
  localStorage.removeItem(REFRESH_TRACK_KEY);
}

function setRefreshButtonState(mode) {
  if (_refreshBtnTimer) {
    clearTimeout(_refreshBtnTimer);
    _refreshBtnTimer = null;
  }

  if (mode === "loading") {
    dom.btnRefresh.disabled = true;
    dom.btnRefresh.classList.add("is-loading");
    dom.btnRefresh.textContent = "Atualizando...";
    return;
  }

  dom.btnRefresh.disabled = false;
  dom.btnRefresh.classList.remove("is-loading");

  if (mode === "success") {
    dom.btnRefresh.textContent = "Atualizado";
    _refreshBtnTimer = setTimeout(() => setRefreshButtonState("idle"), 2200);
    return;
  }

  if (mode === "error") {
    dom.btnRefresh.textContent = "Tentar novamente";
    _refreshBtnTimer = setTimeout(() => setRefreshButtonState("idle"), 2800);
    return;
  }

  dom.btnRefresh.textContent = "Atualizar agora";
}

function isRefreshRunning() {
  return Boolean(state.status?.is_updating) || hasActiveRefreshTrack();
}

function applyRefreshUiFromState() {
  const running = isRefreshRunning();
  setLoading(running);
  setRefreshButtonState(running ? "loading" : "idle");
}

function stopRefreshWatcher() {
  if (_refreshWatchTimer) {
    clearInterval(_refreshWatchTimer);
    _refreshWatchTimer = null;
  }
}

function startRefreshWatcher() {
  if (_refreshWatchTimer) return;

  _refreshWatchTimer = setInterval(async () => {
    try {
      await fetchStatus();
      if (state.status?.is_updating) {
        applyRefreshUiFromState();
        return;
      }
      if (hasActiveRefreshTrack()) {
        setRefreshTrack(false);
        stopRefreshWatcher();
        await loadAll();
        setRefreshButtonState("success");
      } else {
        stopRefreshWatcher();
        applyRefreshUiFromState();
      }
    } catch {
      // Mantem o watcher ativo e tenta novamente no proximo ciclo.
    }
  }, 2000);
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
  dom.filterMes.add(new Option("Todos os meses", "__ALL__"));
  meses.forEach((mes) => dom.filterMes.add(new Option(formatMonthKey(mes), mes)));
  dom.filterMes.value = meses.includes(currentMes) ? currentMes : "__ALL__";

  dom.filterEtapa.innerHTML = "";
  dom.filterEtapa.add(new Option("Todas as etapas", "__ALL__"));
  etapas.forEach((etapa) => dom.filterEtapa.add(new Option(etapa, etapa)));
  dom.filterEtapa.value = etapas.includes(currentEtapa) ? currentEtapa : "__ALL__";
}

function compareRows(a, b) {
  const ka = a[state.sortKey] ?? "";
  const kb = b[state.sortKey] ?? "";

  if (state.sortKey === "dt_conclusao" || state.sortKey === "dt_previsao") {
    const da = isoFromBrDate(ka) || ka;
    const db = isoFromBrDate(kb) || kb;
    const cmp = da.localeCompare(db);
    return state.sortDir === "asc" ? cmp : -cmp;
  }

  const cmp = String(ka).localeCompare(String(kb), "pt-BR");
  return state.sortDir === "asc" ? cmp : -cmp;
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

function renderCards(rows) {
  dom.cardTotalRegistros.textContent = String(rows.length);
  const clientes = new Set(rows.map((r) => (r.nome_cliente || "").trim()).filter(Boolean));
  dom.cardTotalClientes.textContent = String(clientes.size);
  const pedidos = new Set(rows.map((r) => String(r.numero_pedido || "").trim()).filter(Boolean));
  dom.cardTotalPedidos.textContent = String(pedidos.size);
  dom.lastUpdate.textContent = state.status?.last_update || "-";
}

function renderTable(rows) {
  const totalPages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  if (state.page > totalPages) state.page = totalPages;
  if (state.page < 1) state.page = 1;

  const start = (state.page - 1) * PAGE_SIZE;
  const pageRows = rows.slice(start, start + PAGE_SIZE);

  dom.tableBody.innerHTML = "";
  pageRows.forEach((row) => {
    const tr = document.createElement("tr");
    COLUMNS.forEach((col) => {
      const td = document.createElement("td");
      td.textContent = row[col.key] ?? "";
      tr.appendChild(td);
    });
    dom.tableBody.appendChild(tr);
  });

  dom.footerTotal.textContent = `Registros filtrados: ${rows.length}`;
  dom.pageInfo.textContent = `Pagina ${state.page} de ${totalPages}`;
  dom.btnPrev.disabled = state.page <= 1;
  dom.btnNext.disabled = state.page >= totalPages;
}

function applyFiltersAndRender() {
  const mes = dom.filterMes.value || "__ALL__";
  const etapa = dom.filterEtapa.value || "__ALL__";
  const cliente = (dom.filterCliente.value || "").trim().toLowerCase();
  const pedido = (dom.filterPedido.value || "").trim().toLowerCase();
  const dtCorte = dom.filterCorte.value || "";
  const dtEntrega = dom.filterEntrega.value || "";

  state.filtered = state.raw
    .filter((row) => (mes === "__ALL__" ? true : monthKeyFromRow(row) === mes))
    .filter((row) => (etapa === "__ALL__" ? true : (row.etapa || "") === etapa))
    .filter((row) => (dtCorte ? isoFromBrDate(row.dt_previsao) === dtCorte : true))
    .filter((row) => (dtEntrega ? isoFromBrDate(row.dt_conclusao) === dtEntrega : true))
    .filter((row) => {
      if (!cliente) return true;
      return String(row.nome_cliente || "").toLowerCase().includes(cliente);
    })
    .filter((row) => {
      if (!pedido) return true;
      return String(row.numero_pedido || "").toLowerCase().includes(pedido);
    })
    .sort(compareRows);

  renderHeader();
  renderCards(state.filtered);
  renderTable(state.filtered);
}

function toCsv(rows) {
  const header = COLUMNS.map((c) => c.label);
  const lines = [header];
  rows.forEach((row) => lines.push(COLUMNS.map((c) => row[c.key] ?? "")));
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
  a.download = `comercial_${stamp}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

async function fetchStatus() {
  const res = await fetch("/api/programacao/status");
  if (!res.ok) throw new Error("Falha ao buscar status");
  state.status = await res.json();
  if (state.status?.is_updating) setRefreshTrack(true);
  dom.errorBox.classList.toggle("hidden", !state.status.last_error);
  dom.errorBox.textContent = state.status.last_error
    ? `Ultima atualizacao falhou: ${formatStatusError(state.status.last_error)}`
    : "";
  applyRefreshUiFromState();
}

async function fetchData() {
  const res = await fetch("/api/programacao/data");
  if (!res.ok) throw new Error("Falha ao buscar dados");
  const payload = await res.json();
  state.raw = Array.isArray(payload.data) ? payload.data : [];
}

async function loadAll() {
  try {
    await Promise.all([fetchData(), fetchStatus()]);
    repopulateFilters();
    applyFiltersAndRender();
  } catch (err) {
    dom.errorBox.classList.remove("hidden");
    dom.errorBox.textContent = `Erro no carregamento: ${err.message}`;
  } finally {
    if (isRefreshRunning()) startRefreshWatcher();
  }
}

async function refreshNow() {
  if (isRefreshRunning()) return;
  setRefreshTrack(true);
  applyRefreshUiFromState();
  startRefreshWatcher();
  try {
    const res = await fetch("/api/programacao/refresh", {
      method: "POST",
      keepalive: true,
    });
    if (!res.ok) throw new Error("Falha ao solicitar atualização");
  } catch {
    setRefreshTrack(false);
    setRefreshButtonState("error");
    stopRefreshWatcher();
    dom.errorBox.classList.remove("hidden");
    dom.errorBox.textContent = "Erro ao solicitar atualizacao manual.";
  } finally {
    await loadAll();
  }
}

function bindEvents() {
  dom.filterMes.addEventListener("change", () => { state.page = 1; applyFiltersAndRender(); });
  dom.filterEtapa.addEventListener("change", () => { state.page = 1; applyFiltersAndRender(); });
  dom.filterCliente.addEventListener("input", () => { state.page = 1; applyFiltersAndRender(); });
  dom.filterPedido.addEventListener("input", () => { state.page = 1; applyFiltersAndRender(); });
  dom.filterCorte.addEventListener("change", () => { state.page = 1; applyFiltersAndRender(); });
  dom.filterEntrega.addEventListener("change", () => { state.page = 1; applyFiltersAndRender(); });
  dom.btnPrev.addEventListener("click", () => { state.page -= 1; renderTable(state.filtered); });
  dom.btnNext.addEventListener("click", () => { state.page += 1; renderTable(state.filtered); });
  dom.btnExport.addEventListener("click", exportCsv);
  dom.btnRefresh.addEventListener("click", refreshNow);
}

function init() {
  if (hasActiveRefreshTrack()) {
    setRefreshButtonState("loading");
    setLoading(true);
    startRefreshWatcher();
  } else {
    setRefreshButtonState("idle");
  }
  bindEvents();
  loadAll();
  setInterval(loadAll, REFRESH_INTERVAL_MS);
}

init();
