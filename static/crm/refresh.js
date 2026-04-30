(function () {
  const TRACK_KEY = "iv_crm_refresh_pending";
  const TRACK_TTL_MS = 15 * 60 * 1000;
  const WATCH_INTERVAL_MS = 2000;

  function readTrack() {
    try {
      const raw = localStorage.getItem(TRACK_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function hasActiveTrack() {
    const track = readTrack();
    return Boolean(track?.started_at && Date.now() - Number(track.started_at) <= TRACK_TTL_MS);
  }

  function setTrack(active) {
    if (active) {
      localStorage.setItem(TRACK_KEY, JSON.stringify({ started_at: Date.now() }));
      return;
    }
    localStorage.removeItem(TRACK_KEY);
  }

  function formatError(message) {
    const msg = String(message || "").trim();
    if (!msg) return "";

    const wait = msg.match(/(?:Tente novamente em|Aguarde)\s+(\d+)\s+segundos/i);
    if (wait?.[1]) {
      return `Atualização temporariamente bloqueada. Tente novamente em ${wait[1]} segundos.`;
    }
    return msg;
  }

  async function fetchStatus() {
    const res = await fetch("/api/crm/status", { cache: "no-store" });
    if (!res.ok) return {};
    return res.json();
  }

  window.createCrmRefreshController = function createCrmRefreshController(options) {
    const btn = document.getElementById("btn-refresh");
    const statusEl = document.getElementById("status-txt");
    const errorEl = document.getElementById("error-banner");
    const reload = options?.reload;
    let watchTimer = null;
    let labelTimer = null;

    function showError(message) {
      if (!errorEl) return;
      const text = formatError(message);
      if (!text) return;
      errorEl.textContent = text;
      errorEl.classList.remove("hidden");
    }

    function setButtonState(mode) {
      if (!btn) return;
      if (labelTimer) {
        clearTimeout(labelTimer);
        labelTimer = null;
      }

      if (mode === "loading") {
        btn.disabled = true;
        btn.classList.add("is-loading");
        btn.textContent = "Atualizando...";
        return;
      }

      btn.disabled = false;
      btn.classList.remove("is-loading");

      if (mode === "success") {
        btn.textContent = "Atualizado";
        labelTimer = setTimeout(() => setButtonState("idle"), 2200);
        return;
      }

      if (mode === "error") {
        btn.textContent = "Tentar novamente";
        labelTimer = setTimeout(() => setButtonState("idle"), 2800);
        return;
      }

      btn.textContent = "Atualizar";
    }

    function applyStatus(status) {
      if (!statusEl) return;
      const next = status.proxima_atualizacao ? ` · Próximo: ${status.proxima_atualizacao}` : "";
      statusEl.textContent = status.ultima_atualizacao
        ? `Atualizado em ${status.ultima_atualizacao}${next}`
        : "Aguardando primeira carga...";
    }

    function stopWatcher() {
      if (watchTimer) {
        clearInterval(watchTimer);
        watchTimer = null;
      }
    }

    function startWatcher() {
      if (watchTimer) return;
      watchTimer = setInterval(async () => {
        try {
          const status = await fetchStatus();
          applyStatus(status);
          if (status.erro) showError(status.erro);

          if (status.atualizando) {
            setButtonState("loading");
            return;
          }

          if (hasActiveTrack()) {
            setTrack(false);
            stopWatcher();
            if (typeof reload === "function") await reload();
            setButtonState(status.erro ? "error" : "success");
            return;
          }

          stopWatcher();
          setButtonState("idle");
        } catch {
          // Mantem o watcher vivo para tentar novamente no proximo ciclo.
        }
      }, WATCH_INTERVAL_MS);
    }

    async function init() {
      try {
        const status = await fetchStatus();
        applyStatus(status);
        if (status.erro) showError(status.erro);
        if (status.atualizando || hasActiveTrack()) {
          setButtonState("loading");
          startWatcher();
        } else {
          setButtonState("idle");
        }
      } catch {
        setButtonState("idle");
      }
    }

    async function requestRefresh() {
      setButtonState("loading");
      try {
        const res = await fetch("/api/crm/refresh", { method: "POST" });
        const payload = await res.json().catch(() => ({}));

        if (!res.ok || payload.ok === false) {
          showError(payload.message || "Não foi possível solicitar a atualização.");
          setButtonState("error");
          return;
        }

        setTrack(true);
        startWatcher();
      } catch (err) {
        showError(err?.message || "Não foi possível solicitar a atualização.");
        setButtonState("error");
      }
    }

    btn?.addEventListener("click", requestRefresh);
    init();

    return { init, requestRefresh };
  };
})();
