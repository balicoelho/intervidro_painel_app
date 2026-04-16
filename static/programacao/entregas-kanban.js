const REFRESH_INTERVAL_MS = 60 * 60 * 1000;
const REFRESH_TRACK_KEY = "iv_programacao_refresh_pending";
const REFRESH_TRACK_TTL_MS = 15 * 60 * 1000;
const CARGA_COMPLETA_KG = 3500;
const WEEK_DAYS = [
  { name: "Segunda", idx: 1 },
  { name: "Terca", idx: 2 },
  { name: "Quarta", idx: 3 },
  { name: "Quinta", idx: 4 },
  { name: "Sexta", idx: 5 },
];

const state = {
  raw: [],
  weeks: [],
  activeWeek: 0,
  status: null,
};
let _refreshWatchTimer = null;
let _refreshBtnTimer = null;

const dom = {
  weekTabs: document.getElementById("week-tabs"),
  board: document.getElementById("board"),
  lastUpdate: document.getElementById("last-update"),
  errorBox: document.getElementById("error-box"),
  refreshBadge: document.getElementById("refresh-badge"),
  btnRefresh: document.getElementById("btn-refresh"),
  btnExport: document.getElementById("btn-export"),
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

function formatBrDate(isoStr) {
  if (!isoStr) return "";
  const [y, m, d] = isoStr.split("-");
  return `${d}/${m}/${y}`;
}

function dateFromIso(isoStr) {
  const [y, m, d] = String(isoStr || "").split("-").map(Number);
  if (!y || !m || !d) return null;
  return new Date(y, m - 1, d);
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
    const end = addDays(start, 6);
    const label =
      i === 0
        ? `Semana atual (${formatBrDate(dateToIso(start))} - ${formatBrDate(dateToIso(end))})`
        : `Semana seguinte (${formatBrDate(dateToIso(start))} - ${formatBrDate(dateToIso(end))})`;
    weeks.push({ label, start: dateToIso(start), end: dateToIso(end) });
  }
  return weeks;
}

function asNumber(value) {
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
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

function setLoading(isLoading) {
  if (dom.refreshBadge) {
    dom.refreshBadge.classList.toggle("hidden", !isLoading);
  }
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

function zoneColor(zone) {
  const text = String(zone || "Sem zona");
  let hash = 0;
  for (let i = 0; i < text.length; i++) {
    hash = (hash << 5) - hash + text.charCodeAt(i);
    hash |= 0;
  }
  const hue = Math.abs(hash) % 360;
  return `hsl(${hue} 65% 42%)`;
}

function weekRows() {
  const week = state.weeks[state.activeWeek];
  if (!week) return [];
  return state.raw.filter((row) => {
    const d = parseDateBr(row.dt_conclusao);
    if (!d) return false;
    const day = d.getDay();
    if (day < 1 || day > 5) return false;
    const iso = dateToIso(d);
    return iso >= week.start && iso <= week.end;
  });
}

function groupByDayAndZone(rows) {
  const grouped = new Map();
  rows.forEach((row) => {
    const d = parseDateBr(row.dt_conclusao);
    if (!d) return;
    const dayIdx = d.getDay();
    if (dayIdx < 1 || dayIdx > 5) return;

    const zone = String(row.zona || "Sem zona").trim() || "Sem zona";
    const dayKey = String(dayIdx);
    if (!grouped.has(dayKey)) grouped.set(dayKey, new Map());
    const zoneMap = grouped.get(dayKey);

    if (!zoneMap.has(zone)) {
      zoneMap.set(zone, { zone, clients: [], totalPeso: 0 });
    }
    const card = zoneMap.get(zone);
    card.clients.push({
      nome: row.nome_cliente || "-",
      op: row.num_op || "-",
    });
    card.totalPeso += asNumber(row.peso);
  });
  return grouped;
}

function renderWeekTabs() {
  dom.weekTabs.innerHTML = "";
  state.weeks.forEach((week, idx) => {
    const btn = document.createElement("button");
    btn.className = "week-tab" + (idx === state.activeWeek ? " active" : "");
    btn.textContent = week.label;
    btn.addEventListener("click", () => {
      state.activeWeek = idx;
      renderWeekTabs();
      renderBoard();
    });
    dom.weekTabs.appendChild(btn);
  });
}

function renderBoard() {
  const grouped = groupByDayAndZone(weekRows());
  const week = state.weeks[state.activeWeek];
  const weekStartDate = week ? dateFromIso(week.start) : null;
  dom.board.innerHTML = "";

  WEEK_DAYS.forEach((day) => {
    const dayCol = document.createElement("article");
    dayCol.className = "day-col";

    const zoneMap = grouped.get(String(day.idx)) || new Map();
    const cards = [...zoneMap.values()].sort((a, b) =>
      a.zone.localeCompare(b.zone, "pt-BR")
    );
    const dayDate = weekStartDate ? addDays(weekStartDate, day.idx - 1) : null;
    const dayDateLabel = dayDate ? formatBrDate(dateToIso(dayDate)) : "";

    const head = document.createElement("header");
    head.className = "day-head";
    head.textContent = dayDateLabel ? `${day.name} · ${dayDateLabel}` : day.name;
    dayCol.appendChild(head);

    const cardsWrap = document.createElement("div");
    cardsWrap.className = "day-cards";

    if (!cards.length) {
      const empty = document.createElement("div");
      empty.className = "empty-col";
      empty.textContent = "Sem entregas";
      cardsWrap.appendChild(empty);
    }

    cards.forEach((card) => {
      const cardEl = document.createElement("section");
      cardEl.className = "zone-card";

      const cardHead = document.createElement("div");
      cardHead.className = "zone-head";
      cardHead.style.background = zoneColor(card.zone);
      cardHead.textContent = card.zone;
      cardEl.appendChild(cardHead);

      const body = document.createElement("div");
      body.className = "zone-body";
      const subtitle = document.createElement("div");
      subtitle.className = "zone-subtitle";
      subtitle.textContent = "Clientes confirmados";
      body.appendChild(subtitle);

      const list = document.createElement("div");
      list.className = "client-list";
      card.clients.forEach((c) => {
        const row = document.createElement("div");
        row.className = "client-row";
        const name = document.createElement("div");
        name.className = "client-name";
        name.textContent = c.nome;
        const op = document.createElement("div");
        op.className = "client-op";
        op.textContent = String(c.op || "-");
        row.appendChild(name);
        row.appendChild(op);
        list.appendChild(row);
      });
      body.appendChild(list);
      cardEl.appendChild(body);

      const foot = document.createElement("div");
      foot.className = "zone-foot";
      const peso = document.createElement("div");
      peso.className = "peso-total";
      peso.textContent = `${card.totalPeso.toLocaleString("pt-BR", {
        minimumFractionDigits: 0,
        maximumFractionDigits: 3,
      })} kg`;
      foot.appendChild(peso);

      if (card.totalPeso >= CARGA_COMPLETA_KG) {
        const badge = document.createElement("span");
        badge.className = "badge-ok";
        badge.textContent = "Carga completa";
        foot.appendChild(badge);
      }
      cardEl.appendChild(foot);
      cardsWrap.appendChild(cardEl);
    });

    dayCol.appendChild(cardsWrap);
    dom.board.appendChild(dayCol);
  });
}

function toCsv(rows) {
  const header = ["Data de Entrega", "Cliente", "OP", "Zona", "Peso (KG)"];
  const lines = [header];
  rows.forEach((row) => {
    lines.push([
      row.dt_conclusao || "",
      row.nome_cliente || "",
      row.num_op || "",
      row.zona || "",
      row.peso || "",
    ]);
  });
  return lines
    .map((cols) => cols.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(";"))
    .join("\n");
}

function exportCsv() {
  const rows = weekRows();
  const csv = toCsv(rows);
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  const now = new Date();
  const stamp = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, "0")}${String(now.getDate()).padStart(2, "0")}_${String(now.getHours()).padStart(2, "0")}${String(now.getMinutes()).padStart(2, "0")}`;
  a.href = url;
  a.download = `entregas_kanban_${stamp}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

async function fetchStatus() {
  const res = await fetch("/api/programacao/status");
  if (!res.ok) throw new Error("Falha ao buscar status");
  state.status = await res.json();
  if (state.status?.is_updating) setRefreshTrack(true);
  dom.lastUpdate.textContent = state.status.last_update || "-";
  dom.errorBox.classList.toggle("hidden", !state.status.last_error);
  dom.errorBox.textContent = state.status.last_error
    ? `Ultima atualizacao falhou: ${formatStatusError(state.status.last_error)}`
    : "";
  applyRefreshUiFromState();
}

async function fetchData() {
  const res = await fetch("/api/entregas-semana");
  if (!res.ok) throw new Error("Falha ao buscar dados de entregas");
  const payload = await res.json();
  state.raw = Array.isArray(payload.data) ? payload.data : [];
}

async function loadAll() {
  try {
    await Promise.all([fetchData(), fetchStatus()]);
    state.weeks = buildWeeks();
    renderWeekTabs();
    renderBoard();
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

function init() {
  if (hasActiveRefreshTrack()) {
    setRefreshButtonState("loading");
    setLoading(true);
    startRefreshWatcher();
  } else {
    setRefreshButtonState("idle");
  }
  dom.btnRefresh.addEventListener("click", refreshNow);
  dom.btnExport.addEventListener("click", exportCsv);
  loadAll();
  setInterval(loadAll, REFRESH_INTERVAL_MS);
}

init();
