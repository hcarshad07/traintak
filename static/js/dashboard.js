(function () {
    const root = document.getElementById("dashboard-root");
    if (!root) return;

    const fmt = window.TrainTakFormat;
    const esc = fmt.escapeHtml;
    const apiReady = document.body.dataset.apiConfigured === "true";
    const windowHours = Number(root.dataset.windowHours || "4");
    const $ = (id) => document.getElementById(id);
    
    const searchInput = $("station-search-input");
    const dropdown = $("station-search-results");
    const feedback = $("board-feedback")
    const tableWrap = $("timetable-wrap");
    const tableBody = $("timetable-body");
    const summaryCode = $("summary-station-code");
    const summaryName = $("summary-station-name");
    const summaryNote = $("summary-window-note");
    const refreshBtn = $("refresh-board-btn");
    const tabButtons = document.querySelectorAll(".tab-btn");
    const filterButtons = document.querySelectorAll(".filter-btn");

    let currentCode = "";
    let currentTrains = [];
    let activeTab = "arrivals";
    let activeFilter = "all";
    let searchTimer = null;
    const searchReq = { ctrl: null, seq: 0 };
    const boardReq = { ctrl: null, seq: 0 };

    function getTiming(train, direction) {
        const k = activeTab === "arrivals" ? "arrival" : "departure";
        return [
            train["scheduled_" + k],
            train["estimated_" + k],
            train[k + "_delay_minutes"]
        ];
    }

    function updateBoardControls(canFilter, canRefresh) {
        [...tabButtons, ...filterButtons].forEach((button) => {
            button.disabled = !canFilter;
        });
        refreshBtn.disabled = !canRefresh;
    }

    function updateSummaryCounts() {
        const arrivals = currentTrains.filter((train) => {
            const stop = String(train.stop_type || "").toUpperCase();
            return stop !== "ORIGIN" &&
                Boolean(train.scheduled_arrival || train.estimated_arrival);
        });
        const departures = currentTrains.filter((train) => {
            const stop = String(train.stop_type || "").toUpperCase();
            return !["DESTINATION", "TERMINATING"].includes(stop) &&
                Boolean(train.scheduled_departure || train.estimated_departure);
        });
        const cancelled = currentTrains.filter((train) => 
            (train.cancellation && train.cancellation.fully_cancelled) ||
            String(train.status || "").toUpperCase().includes("CANCEL")
        );
        const delayed = currentTrains.filter((train) => 
            !cancelled.includes(train) &&
            (
                (train.arrival_delay_minutes || 0) > 0 ||
                (train.departure_delay_minutes || 0) > 0
            )
        );
        document.getElementById("count-total").textContent = currentTrains.length;
        document.getElementById("count-arrivals").textContent = arrivals.length;
        document.getElementById("count-departures").textContent = departures.length;
        document.getElementById("count-delayed").textContent = delayed.length;
        document.getElementById("count-cancelled").textContent = cancelled.length;
    }

    function setBoardState(message, isError) {
        if (message) {
            feedback.innerHTML = `<p class="panel-state-text">${esc(message)}</p>`;
        }
        feedback.classList.toggle("is-error", Boolean(isError));
        feedback.classList.toggle("is-hidden", !message);
        tableWrap.classList.toggle("is-hidden", Boolean(message));
    }

    function showDropdownMsg(message) {
        dropdown.innerHTML = `<div class="search-message">${esc(message)}</div>`;
        dropdown.classList.remove("is-hidden");
    }

    async function fetchApi(url, req, fallbackError) {
        if (req.ctrl) req.ctrl.abort();
        req.ctrl = new AbortController();
        const requestId = ++req.seq;

        try {
            const response = await fetch(url, {
                signal: req.ctrl.signal
            });
            const payload = await response.json();
            if (requestId !== req.seq) {
                return { stale: true };
            }
            if (!response.ok || !payload.success) {
                return {
                    error: (payload.error && payload.error.message) || fallbackError
                };
            }
            return {
                data: payload.data || {},
                meta: payload.meta || {}
            };
        } catch (err) {
            return (err && err.name === "AbortError") || requestId !== req.seq
                ? { stale: true }
                : { error: fallbackError };
        }
    }

    async function runStationSearch(query) {
        if (!apiReady) {
            return showDropdownMsg(
                "Add RAILCORE_KEY to .env to search stations."
            );
        }
        showDropdownMsg("Searching stations...");
        const res = await fetchApi(
            "/api/stations/search?q=" + encodeURIComponent(query),
            searchReq,
            "Could not search stations right now."
        );

        if (res.stale) return;
        if (res.error) {
            return showDropdownMsg(res.error);
        }
        const stations = res.data.stations || [];
        if (!stations.length) {
            return showDropdownMsg("No matching stations found.");
        }

        dropdown.innerHTML = stations.map((st) => {
            const label = st.station_name || st.station_code;
            return `<button type="button" class="search-option" role="option"
                data-code="${esc(st.station_code)}"
                data-name="${esc(label)}">
                <span>${esc(label)}</span>
                <span class="search-option-code mono">${esc(st.station_code)}</span>
            </button>`;
        }).join("");
        dropdown.classList.remove("is-hidden");
    }

    function renderBoardRows() {
        if (
            !currentCode ||
            refreshBtn.disabled ||
            feedback.classList.contains("is-error")
        ) {
            return;
        }
        const trains = currentTrains.filter((train) => {
            const stop = String(train.stop_type || "").toUpperCase();
            const wrongDir = activeTab === "arrivals"
                ? stop === "ORIGIN"
                : stop === "DESTINATION" || stop === "TERMINATING";
            const [sched, est, delay] = getTiming(train);
            if (wrongDir || (!sched && !est)) return false;
            const cancelled = Boolean(
                (train.cancellation && train.cancellation.fully_cancelled) ||
                String(train.status || "").toUpperCase().includes("CANCEL")
            );
            if (activeFilter === "cancelled") return cancelled;
            if (activeFilter === "delayed") {
                return !cancelled && typeof delay === "number" && delay > 0;
            }
            if (activeFilter === "ontime") {
                return !cancelled && delay === 0;
            }
            return true;
        }).sort((a, b) => {
            const [sa, ea] = getTiming(a);
            const [sb, eb] = getTiming(b);
            return (sa || ea || "").localeCompare(sb || eb || "");
        });

        if (!trains.length) {
            return setBoardState(
                activeFilter === "all"
                    ? `No ${activeTab} reported in this ${windowHours}-hours window.`
                    : `No ${activeFilter} trains in ${activeTab} for this window.`,
                false
            );
        }

        setBoardState("", false);
        tableBody.innerHTML = trains.map((train) => {
            const [sched, est, delayVal] = getTiming(train);
            const delay = fmt.formatDelay(delayVal);
            const badge = fmt.formatStatusBadge(
                train.status,
                train.cancellation,
                delayVal
            );
            const route = `${esc(train.source_station_code || train.source_station_name || "-")} &rarr; ${esc(train.destination_station_code || train.destination_station_name || "-")}`;
            const platform = train.platform_number
                ? "PF " + esc(train.platform_number)
                : "-";
            const estHtml = est && est !== sched
                ? `<div class="time-est${delayVal === 0 ? " is-ontime" : ""}">Est ${esc(fmt.formatTimeIST(est))}</div>`
                : "";
            return `<tr>
                <td class="mono">
                    <div><strong class="time-sched">${esc(fmt.formatTimeIST(sched))}</strong></div>
                    ${estHtml}
                </td>
                <td>
                    <div>
                        <strong class="train-num mono">${esc(train.train_number || "-")}</strong>
                        ${esc(train.train_name || "Unnamed train")}
                    </div>
                    <div class="train-route">${route}</div>
                </td>
                <td class="mono">
                    <span class="${delay.cls}">${esc(delay.text)}</span>
                </td>
                <td class="mono">${platform}</td>
                <td>
                    <span class="status-badge ${badge.cls}">${esc(badge.label)}</span>
                </td>
            </tr>`;
        }).join("");
    }

    async function loadStationBoard(code, name) {
        if (!code || !apiReady) return;
        if (code !== currentCode) {
            currentTrains = [];
            tableBody.innerHTML = "";
            fmt.setFooterFreshness(null);
        }
        currentCode = code;
        updateBoardControls(false, false);
        summaryCode.textContent = code;
        summaryCode.classList.remove("is-hidden");
        summaryName.textContent = name || code;
        summaryNote.classList.remove("is-hidden");
        summaryNote.textContent = 
            `Loading live station board (-2h to +${windowHours}h IST)...`;
        setBoardState(`Loading station board for ${code}...`, false);
        const res = await fetchApi(
            `/api/stations/${encodeURIComponent(code)}/live?window_hours=${windowHours}`,
            boardReq,
            "Failed to load the station board. Please try again."
        );
        if (res.stale) return;
        if (res.error) {
            updateBoardControls(false, true);
            summaryNote.textContent = "Station board unavailable.";
            return setBoardState(res.error, true);
        }
        currentTrains = res.data.trains || [];
        updateSummaryCounts();
        if (res.data.station_name) {
            summaryName.textContent = res.data.station_name;
        }
        summaryNote.textContent = 
            res.data.window && res.data.window.from && res.data.window.to
                ? `Window: ${fmt.formatTimeIST(res.data.window.from)} to ${fmt.formatTimeIST(res.data.window.to)} IST`
                : `Showing trains from 2 hours back to ${windowHours} hours ahead.`;
        updateBoardControls(true, true);
        fmt.setFooterFreshness(res.meta, res.data.freshness);
        renderBoardRows();
    }
    searchInput.addEventListener("input", () => {
        const query = searchInput.value.trim();
        clearTimeout(searchTimer);
        if (searchReq.ctrl) searchReq.ctrl.abort();
        searchReq.seq += 1;
        if (query.length < 2) {
            return dropdown.classList.add("is-hidden");
        }
        searchTimer = setTimeout(() => {
            runStationSearch(query);
        }, 300);
    });
    dropdown.addEventListener("click", (event) => {
        const option = event.target.closest(".search-option");
        if (!option) return;
        searchInput.value = 
            `${option.dataset.name} (${option.dataset.code})`;
        dropdown.classList.add("is-hidden");
        loadStationBoard(option.dataset.code, option.dataset.name);
    });
    document.addEventListener("click", (event) => {
        if (!event.target.closest("#station-search-box")) {
            dropdown.classList.add("is-hidden");
        }
    });
    document.querySelector(".board-toolbar").addEventListener("click", (event) => {
        const button = event.target.closest(".tab-btn, .filter-btn");
        if (!button || button.disabled) return;
        const isTab = button.classList.contains("tab-btn");
        (isTab ? tabButtons : filterButtons).forEach((other) => {
            other.classList.toggle("is-active", other === button);
            if (other.hasAttribute("aria-selected")) {
                other.setAttribute(
                    "aria-selected",
                    String(other === button)
                );
            }
        });
        if (isTab) {
            activeTab = button.dataset.tab;
        } else {
            activeFilter = button.dataset.filter;
        }
        renderBoardRows();
    });
    refreshBtn.addEventListener("click", () => {
        if (currentCode) {
            loadStationBoard(currentCode, summaryName.textContent);
        }
    });
    updateBoardControls(false, false);
    const initial = (root.dataset.initialStation || "").trim();
    if (initial && apiReady) {
        loadStationBoard(initial, initial);
    }
})();
