// Electronics Assembly Traceability dashboard. Talks to the API; when there is no API
// (the GitHub Pages demo) it reads the same responses from data/demo.json.
(function () {
  "use strict";
  var root = document.documentElement;
  var demo = null;
  var selected = null;      // lot id
  var selectedStep = null;  // step id
  var paretoScope = "step";
  var lotChart = null, trendChart = null, paretoChart = null;
  var lotsCache = [];
  var stepsCache = [];

  // ---- language ---------------------------------------------------------
  try {
    var saved = localStorage.getItem("lang") || ((navigator.language || "").slice(0, 2) === "id" ? "id" : "en");
    root.dataset.lang = saved;
  } catch (e) {}
  document.querySelector(".lang").addEventListener("click", function () {
    root.dataset.lang = root.dataset.lang === "en" ? "id" : "en";
    try { localStorage.setItem("lang", root.dataset.lang); } catch (e) {}
    if (selected) renderDetail(selected);  // chart labels follow the language
    if (selectedStep) { renderTrend(); renderPareto(); }
  });

  function esc(s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }
  function t(en, id) { return '<span class="t-en">' + esc(en) + '</span><span class="t-id">' + esc(id) + "</span>"; }
  function lbl(o) { return o ? t(o.en, o.id) : "–"; }
  function pct(v) { return v == null ? "–" : Number(v).toFixed(2) + "%"; }
  function num(v) { return v == null ? "–" : Number(v).toLocaleString("en-US"); }
  function when(s) {
    return s ? new Date(s).toLocaleString(root.dataset.lang === "id" ? "id-ID" : "en-GB",
      { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "–";
  }
  function css(name) { return getComputedStyle(root).getPropertyValue(name).trim(); }

  // ---- data -------------------------------------------------------------
  async function api(path) {
    if (!demo) {
      try {
        var res = await fetch("api/" + path);
        if (res.ok && (res.headers.get("content-type") || "").indexOf("json") !== -1) return res.json();
      } catch (e) {}
      var file = await fetch("data/demo.json");
      demo = await file.json();
      document.body.classList.add("is-demo");
    }
    return demo.api[path];
  }

  // ---- rendering --------------------------------------------------------
  function statusTag(lot) {
    return '<span class="status st-' + lot.status + '">' + lbl(lot.status_label) + "</span>";
  }
  function yieldTag(v, band) {
    return '<span class="yield b-' + (band || "none") + '">' + pct(v) + "</span>";
  }
  function lotBand(lot) {
    if (lot.yield == null) return "none";
    return lot.yield >= 95 ? "ok" : lot.yield >= 90 ? "below" : "hold";
  }

  function renderKpis(s) {
    var items = [
      ["var(--accent)", s.lots_wip, "Lots in process", "Lot dalam proses"],
      ["var(--hold)", s.lots_hold, "Lots on hold", "Lot ditahan"],
      ["var(--good)", s.lots_packed_24h, "Lots packed (24 h)", "Lot dikemas (24 jam)"],
      ["var(--good)", num(s.units_packed_24h), "Units packed (24 h)", "Unit dikemas (24 jam)"],
      [s.steps_below_target ? "var(--below)" : "var(--good)", pct(s.rty_24h), "Rolled yield (24 h)", "Yield gabungan (24 jam)"],
      ["var(--muted)", s.alerts_24h, "Alerts (24 h)", "Peringatan (24 jam)"]
    ];
    document.getElementById("kpis").innerHTML = items.map(function (k) {
      return '<div class="kpi" style="--c:' + k[0] + '"><b>' + esc(k[1]) + "</b><span>" + t(k[2], k[3]) + "</span></div>";
    }).join("");
  }

  function renderLots() {
    var q = document.getElementById("lot-search").value.trim().toUpperCase();
    var st = document.getElementById("lot-status").value;
    var rows = lotsCache.filter(function (l) {
      return (!st || l.status === st) && (!q || l.id.toUpperCase().indexOf(q) !== -1 ||
        (l.parent_id || "").toUpperCase().indexOf(q) !== -1);
    });
    document.getElementById("lot-count").textContent = rows.length + " / " + lotsCache.length;
    document.getElementById("lot-rows").innerHTML = rows.map(function (l) {
      var step = l.status === "done" ? t("Packed", "Dikemas") : l.current_step ?
        '<span title="' + esc(l.step_label.en) + '">' + esc(stepShort(l.current_step)) + "</span>" : "–";
      return '<tr data-id="' + esc(l.id) + '"' + (l.id === selected ? ' class="selected"' : "") + ">" +
        '<td class="mono"><b>' + esc(l.id) + "</b></td><td>" + esc(l.product) + "</td><td>" + step + "</td>" +
        "<td>" + statusTag(l) + '</td><td class="num">' + num(l.qty) + '</td><td class="num">' +
        yieldTag(l.yield, lotBand(l)) + "</td></tr>";
    }).join("") || '<tr><td colspan="6" class="empty">' + t("No lot matches.", "Tidak ada lot yang cocok.") + "</td></tr>";
  }

  async function renderDetail(id) {
    var lot = await api("lots/" + encodeURIComponent(id));
    if (!lot) return null;
    document.getElementById("d-name").textContent = lot.id;
    document.getElementById("d-where").innerHTML = esc(lot.product) + " · " + t("released ", "dirilis ") + esc(when(lot.started_at)) +
      " · " + num(lot.qty_start) + " → " + num(lot.qty) + t(" units", " unit");
    document.getElementById("d-status").innerHTML = statusTag(lot) +
      (lot.step_label ? ' <span class="muted">· ' + lbl(lot.step_label) + "</span>" : "");
    var fam = "";
    if (lot.ancestors.length) fam += '<span class="muted">' + t("Split from", "Dipecah dari") + "</span>" +
      lot.ancestors.map(function (a) { return '<button type="button" data-lot="' + esc(a) + '">' + esc(a) + "</button>"; }).join("");
    if (lot.children.length) fam += '<span class="muted">' + t("Child lots", "Lot turunan") + "</span>" +
      lot.children.map(function (c) { return '<button type="button" data-lot="' + esc(c.id) + '">' + esc(c.id) + "</button>"; }).join("");
    document.getElementById("d-family").innerHTML = fam;
    document.getElementById("d-yield").textContent = pct(lot.yield);

    document.getElementById("d-hold").innerHTML = lot.holds.map(function (h) {
      return '<div class="banner' + (h.open ? "" : " released") + '">' +
        (h.open ? "<b>" + t("On hold", "Ditahan") + "</b> " : t("Was held ", "Pernah ditahan ")) +
        t("at ", "di ") + lbl(h.step_label) + ": yield " + pct(h.yield_pct) + " &lt; " + pct(h.hold_limit) +
        " · " + esc(when(h.opened_at)) + (h.open ? "" : " → " + esc(when(h.released_at))) + "</div>";
    }).join("");

    document.getElementById("d-route").innerHTML = lot.route.map(function (r) {
      var codes = Object.keys(r.rejects).sort(function (a, b) { return r.rejects[b] - r.rejects[a]; })
        .map(function (c) { return c + " " + r.rejects[c]; }).join(", ");
      return "<tr" + (r.inherited ? ' class="inherited" title="' + esc(r.lot_id) + '"' : "") + "><td>" + lbl(r.step_label) + "</td>" +
        '<td class="mono">' + esc(r.machine) + "</td><td>" + esc(r.shift) + (r.operator ? ' <span class="muted mono">' + esc(r.operator) + "</span>" : "") +
        "</td><td>" + esc(when(r.track_out)) + '</td><td class="num">' + num(r.qty_in) + " → " + num(r.qty_out) +
        '</td><td class="num">' + yieldTag(r.yield, r.band) + '</td><td class="codes mono">' + esc(codes || "–") + "</td></tr>";
    }).join("") || '<tr><td colspan="7" class="empty">' + t("Waiting for the first step.", "Menunggu tahap pertama.") + "</td></tr>";

    var colors = { ok: css("--good"), below: css("--below"), hold: css("--hold"), none: css("--none") };
    var low = Math.min.apply(null, lot.route.map(function (r) { return Math.min(r.yield, stepTarget(r.step) || 100); }).concat([99]));
    var labels = lot.route.map(function (r) { return r.step_label[root.dataset.lang] || r.step; });
    if (lotChart) lotChart.destroy();
    lotChart = new window.Chart(document.getElementById("d-chart"), {
      data: {
        labels: labels,
        datasets: [
          { type: "bar", label: "Yield %", data: lot.route.map(function (r) { return r.yield; }),
            backgroundColor: lot.route.map(function (r) { return colors[r.band]; }), borderRadius: 4 },
          { type: "line", label: "Target %", data: lot.route.map(function (r) { return stepTarget(r.step); }),
            borderColor: css("--muted"), borderDash: [4, 4], pointRadius: 0, borderWidth: 1.5, stepped: "middle" }
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { labels: { boxWidth: 12, color: css("--muted") } } },
        scales: {
          x: { ticks: { color: css("--muted"), autoSkip: false, maxRotation: 50, font: { size: 10 } }, grid: { display: false } },
          y: { min: Math.max(0, Math.floor(low - 1)), max: 100, ticks: { color: css("--muted") }, grid: { color: css("--line") } }
        }
      }
    });
    return lot;
  }

  function stepShort(step) {
    var s = stepsCache.find(function (x) { return x.id === step; });
    return s ? s.order + " · " + s.short : step;
  }

  function stepTarget(step) {
    var s = stepsCache.find(function (x) { return x.id === step; });
    return s ? s.target : null;
  }

  function renderSteps() {
    document.getElementById("step-rows").innerHTML = stepsCache.map(function (s) {
      return '<tr data-step="' + s.id + '"' + (s.id === selectedStep ? ' class="selected"' : "") + "><td>" +
        '<span class="muted mono">' + s.order + "</span> " + t(s.en, s.label_id) + '</td><td class="num">' + s.lots +
        '</td><td class="num">' + num(s.rejects) + '</td><td class="num">' + yieldTag(s.yield, s.band) +
        '</td><td class="num muted">' + pct(s.target) + '</td><td class="num">' + s.wip +
        (s.hold ? ' <span class="bad">+' + s.hold + "</span>" : "") + "</td></tr>";
    }).join("");
  }

  async function renderTrend() {
    var s = stepsCache.find(function (x) { return x.id === selectedStep; });
    if (!s) return;
    var hist = await api("steps/" + s.id + "/history?hours=72") || [];
    var labels = hist.map(function (h) { return when(h.start); });
    if (trendChart) trendChart.destroy();
    trendChart = new window.Chart(document.getElementById("t-chart"), {
      type: "line",
      data: {
        labels: labels,
        datasets: [
          { label: (root.dataset.lang === "id" ? s.label_id : s.en) + " · yield %", data: hist.map(function (h) { return h.yield; }),
            borderColor: css("--accent"), backgroundColor: css("--accent"), borderWidth: 2, pointRadius: 2, tension: 0.25, spanGaps: true },
          { label: "Target", data: hist.map(function () { return s.target; }), borderColor: css("--below"), borderDash: [4, 4], borderWidth: 1.5, pointRadius: 0 },
          { label: root.dataset.lang === "id" ? "Batas tahan" : "Hold limit", data: hist.map(function () { return s.hold_limit; }),
            borderColor: css("--hold"), borderDash: [2, 3], borderWidth: 1, pointRadius: 0 }
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: { legend: { labels: { boxWidth: 12, color: css("--muted") } } },
        scales: {
          x: { ticks: { maxTicksLimit: 6, color: css("--muted") }, grid: { display: false } },
          y: { ticks: { color: css("--muted") }, grid: { color: css("--line") } }
        }
      }
    });
  }

  async function renderPareto() {
    var all = paretoScope === "all";
    var s = stepsCache.find(function (x) { return x.id === selectedStep; });
    var rows = await api(all || !s ? "defects?hours=24" : "defects?hours=24&step=" + s.id) || [];
    document.getElementById("pareto-title").innerHTML = all || !s ? t("All steps", "Semua tahap") : t(s.en, s.label_id);
    var lang = root.dataset.lang;
    var top = rows.slice(0, 10);
    if (paretoChart) paretoChart.destroy();
    paretoChart = new window.Chart(document.getElementById("p-chart"), {
      data: {
        labels: top.map(function (r) { return r.code; }),
        datasets: [
          { type: "bar", label: lang === "id" ? "Unit reject" : "Rejected units", data: top.map(function (r) { return r.count; }),
            backgroundColor: css("--accent"), borderRadius: 4, yAxisID: "y" },
          { type: "line", label: lang === "id" ? "Kumulatif %" : "Cumulative %", data: top.map(function (r) { return r.cumulative; }),
            borderColor: css("--hold"), backgroundColor: css("--hold"), pointRadius: 3, borderWidth: 2, yAxisID: "y1" }
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        plugins: {
          legend: { labels: { boxWidth: 12, color: css("--muted") } },
          tooltip: { callbacks: { title: function (items) { var r = top[items[0].dataIndex]; return r.code + " · " + r[lang === "id" ? "id" : "en"]; } } }
        },
        scales: {
          x: { ticks: { color: css("--muted") }, grid: { display: false } },
          y: { position: "left", beginAtZero: true, ticks: { color: css("--muted") }, grid: { color: css("--line") } },
          y1: { position: "right", min: 0, max: 100, ticks: { color: css("--muted") }, grid: { display: false } }
        }
      }
    });
    document.getElementById("pareto-list").innerHTML = top.slice(0, 5).map(function (r) {
      return '<div><span><b class="mono">' + esc(r.code) + "</b> " + t(r.en, r.id) + "</span><span>" + num(r.count) +
        ' <span class="muted">(' + r.share + "%)</span></span></div>";
    }).join("") || '<div class="empty">' + t("No rejects in this window.", "Tidak ada reject pada periode ini.") + "</div>";
  }

  // ---- wiring -----------------------------------------------------------
  async function select(id) {
    if (!id) return;
    selected = id;
    document.querySelectorAll("#lot-rows tr").forEach(function (tr) { tr.classList.toggle("selected", tr.dataset.id === id); });
    var lot = await renderDetail(id);
    if (lot) document.dispatchEvent(new CustomEvent("tr:selected", { detail: lot }));
  }

  function selectStep(id) {
    if (!id) return;
    selectedStep = id;
    document.querySelectorAll("#step-rows tr").forEach(function (tr) { tr.classList.toggle("selected", tr.dataset.step === id); });
    renderTrend();
    renderPareto();
    document.dispatchEvent(new CustomEvent("tr:stepSelected", { detail: id }));
  }

  document.getElementById("lot-rows").addEventListener("click", function (e) {
    var tr = e.target.closest("tr[data-id]");
    if (tr) select(tr.dataset.id);
  });
  document.getElementById("d-family").addEventListener("click", function (e) {
    var b = e.target.closest("button[data-lot]");
    if (b) select(b.dataset.lot);
  });
  document.getElementById("step-rows").addEventListener("click", function (e) {
    var tr = e.target.closest("tr[data-step]");
    if (tr) selectStep(tr.dataset.step);
  });
  document.getElementById("pareto-scope").addEventListener("click", function (e) {
    var b = e.target.closest("button[data-scope]");
    if (!b) return;
    paretoScope = b.dataset.scope;
    this.querySelectorAll("button").forEach(function (x) { x.classList.toggle("on", x === b); });
    renderPareto();
  });
  document.getElementById("lot-search").addEventListener("input", renderLots);
  document.getElementById("lot-status").addEventListener("change", renderLots);
  document.addEventListener("tr:select", function (e) { select(e.detail); });
  document.addEventListener("tr:step", function (e) { selectStep(e.detail); });

  async function refresh() {
    var results = await Promise.all([api("lots"), api("summary"), api("steps?hours=24")]);
    lotsCache = results[0] || [];
    stepsCache = results[2] || [];
    renderKpis(results[1]);
    renderLots();
    renderSteps();
    var latest = lotsCache.map(function (l) { return l.updated_at; }).filter(Boolean).sort().pop();
    document.getElementById("updated").textContent = latest ? new Date(latest).toLocaleString() : "–";
    if (!selected) {
      var pick = lotsCache.find(function (l) { return l.status === "hold"; }) ||
        lotsCache.find(function (l) { return l.status === "done"; }) || lotsCache[0];
      selected = pick && pick.id;
    }
    if (!selectedStep) selectedStep = results[1].worst_step ? results[1].worst_step.step : "wire_bond";
    select(selected);
    selectStep(selectedStep);
    document.dispatchEvent(new CustomEvent("tr:data", { detail: { lots: lotsCache, steps: stepsCache, summary: results[1], api: api } }));
  }

  refresh();
  setInterval(function () { if (!demo) refresh(); }, 60000);
})();
