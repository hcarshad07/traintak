(function () {
    const fmt = window.TrainTakFormat;
    const apiConfigured = document.body.dataset.apiConfigured === "true";

    const rootEl = document.getElementById("dashboard-root");
    if (!rootEl) return;
    
    const initialStation = (rootEl.dataset.initialStation || "").trim();
    const windowHours = Number(rootEl.dataset.windowHours || "4");

    const searchInput = document.getElementById("station-search-input");
    const searchClearBtn = document.getElementById("station-search-clear");
    const searchDropdown = document.getElementById("station-search-results");

    const headerStationBadge = document.getElementById("header-station-badge");
    const summaryCodeEl = document.getElementById("summary-station-code");
    const summaryNameEl = document.get
})