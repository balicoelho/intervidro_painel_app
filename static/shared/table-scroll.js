function setupTableTopScrollers() {
  document.querySelectorAll(".table-wrap").forEach((tableWrap) => {
    if (tableWrap.dataset.topScrollReady === "true") return;

    const table = tableWrap.querySelector("table");
    if (!table) return;

    const topScroll = document.createElement("div");
    topScroll.className = "table-scroll-top";
    topScroll.setAttribute("aria-hidden", "true");

    const spacer = document.createElement("div");
    spacer.className = "table-scroll-spacer";
    topScroll.appendChild(spacer);

    tableWrap.parentNode.insertBefore(topScroll, tableWrap);
    tableWrap.dataset.topScrollReady = "true";

    let syncing = false;

    function syncWidth() {
      spacer.style.width = `${tableWrap.scrollWidth}px`;
      topScroll.scrollLeft = tableWrap.scrollLeft;
    }

    topScroll.addEventListener("scroll", () => {
      if (syncing) return;
      syncing = true;
      tableWrap.scrollLeft = topScroll.scrollLeft;
      syncing = false;
    });

    tableWrap.addEventListener("scroll", () => {
      if (syncing) return;
      syncing = true;
      topScroll.scrollLeft = tableWrap.scrollLeft;
      syncing = false;
    });

    syncWidth();
    if ("ResizeObserver" in window) {
      const observer = new ResizeObserver(syncWidth);
      observer.observe(tableWrap);
      observer.observe(table);
    } else {
      window.addEventListener("resize", syncWidth);
    }
  });
}

document.addEventListener("DOMContentLoaded", setupTableTopScrollers);
window.addEventListener("load", setupTableTopScrollers);
