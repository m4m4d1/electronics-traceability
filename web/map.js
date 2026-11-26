// Process flow map and alerts panel. Listens to the dashboard's events from app.js.
(function () {
  "use strict";
  var BANDS = {
    ok: ["On target", "Sesuai target"], below: ["Below target", "Di bawah target"],
    hold: ["Below hold limit", "Di bawah batas tahan"], none: ["No output yet", "Belum ada output"]
  };
  var flow = document.getElementById("flow");
  var lot = null;
  var selectedStep = null;

  function esc(s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }
  function t(en, id) { return '<span class="t-en">' + esc(en) + '</span><span class="t-id">' + esc(id) + "</span>"; }
  function pct(v) { return v == null ? "–" : Number(v).toFixed(2) + "%"; }

  function drawFlow(steps) {
    flow.innerHTML = steps.map(function (s) {
      var machines = s.machines.map(function (m) {
        return '<span class="b-' + m.band + '" title="' + esc(m.id + " · " + pct(m.yield) + " · " + m.lots + " lot") + '">' + esc(m.id) + "</span>";
      }).join("");
      return '<div class="step b-' + s.band + '" role="listitem" tabindex="0" data-step="' + esc(s.id) + '">' +
        '<span class="no">' + s.order + " · " + esc(s.short) + "</span><h4>" + t(s.en, s.label_id) + "</h4>" +
        '<span class="y">' + pct(s.yield) + "</span>" +
        '<span class="meta">' + t("target ", "target ") + pct(s.target) + " · " + s.lots + " lot · " +
        t("waiting ", "antre ") + s.wip + (s.hold ? ' · <b class="bad">' + s.hold + t(" on hold", " ditahan") + "</b>" : "") + "</span>" +
        '<div class="machines">' + machines + "</div></div>";
    }).join("");
    if (!document.getElementById("legend").innerHTML) {
      document.getElementById("legend").innerHTML = Object.keys(BANDS).map(function (k) {
        return '<span class="status b-' + k + '">' + t(BANDS[k][0], BANDS[k][1]) + "</span>";
      }).join("") + '<span class="muted">' + t("outline = route of the selected lot", "garis tepi = rute lot terpilih") + "</span>";
    }
    mark();
  }

  function mark() {
    var passed = lot ? lot.route.map(function (r) { return r.step; }) : [];
    flow.querySelectorAll(".step").forEach(function (el) {
      var id = el.dataset.step;
      el.classList.toggle("on-route", passed.indexOf(id) !== -1);
      el.classList.toggle("current", !!lot && lot.status !== "done" && lot.current_step === id);
      el.classList.toggle("selected", id === selectedStep);
    });
  }

  function drawAlerts(alerts) {
    var active = alerts.filter(function (a) { return a.active; }).length;
    document.getElementById("alert-count").innerHTML = active + t(" active · ", " aktif · ") + alerts.length + t(" total", " total");
    var list = document.getElementById("alerts");
    if (!alerts.length) {
      list.innerHTML = '<li class="empty">' + t("Every step is on target and no lot was held in the last 24 hours.",
        "Semua tahap sesuai target dan tidak ada lot yang ditahan dalam 24 jam terakhir.") + "</li>";
      return;
    }
    list.innerHTML = alerts.slice(0, 80).map(function (a) {
      var step = a.step_label ? t(a.step_label.en, a.step_label.id) : esc(a.step);
      if (a.kind === "yield") {
        return '<li data-step="' + esc(a.step) + '"><span class="when">' + t("Step yield, last 24 h", "Yield tahap, 24 jam terakhir") + "</span>" +
          '<span><b>' + step + '</b> <span class="yield b-' + (a.severity === "high" ? "hold" : "below") + '">' + pct(a.yield) + "</span> &lt; " +
          t("target ", "target ") + pct(a.target) + "</span>" +
          '<span class="what">' + t("Worst machine ", "Mesin terburuk ") + '<b class="mono">' + esc(a.machine) + "</b> " + pct(a.machine_yield) +
          (a.top_defect ? " · " + t("top defect ", "cacat utama ") + '<b class="mono">' + esc(a.top_defect.code) + "</b> " + t(a.top_defect.en, a.top_defect.id) : "") +
          "</span></li>";
      }
      return '<li data-lot="' + esc(a.lot_id) + '"' + (a.active ? "" : ' class="closed"') + '><span class="when">' + esc(new Date(a.timestamp).toLocaleString()) + "</span>" +
        '<span><b class="mono">' + esc(a.lot_id) + "</b> " + (a.active ? '<span class="status st-hold">' + t("on hold", "ditahan") + "</span>"
          : '<span class="status st-done">' + t("released", "dilepas") + "</span>") + "</span>" +
        '<span class="what">' + step + ": yield " + pct(a.yield) + " &lt; " + t("hold limit ", "batas tahan ") + pct(a.hold_limit) + "</span></li>";
    }).join("");
  }

  function pickStep(e) {
    var el = e.target.closest(".step[data-step]");
    if (el) document.dispatchEvent(new CustomEvent("tr:step", { detail: el.dataset.step }));
  }
  flow.addEventListener("click", pickStep);
  flow.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pickStep(e); } });

  document.getElementById("alerts").addEventListener("click", function (e) {
    var li = e.target.closest("li[data-lot], li[data-step]");
    if (!li) return;
    if (li.dataset.lot) document.dispatchEvent(new CustomEvent("tr:select", { detail: li.dataset.lot }));
    else document.dispatchEvent(new CustomEvent("tr:step", { detail: li.dataset.step }));
  });

  document.addEventListener("tr:data", async function (e) {
    drawFlow(e.detail.steps);
    drawAlerts(await e.detail.api("alerts?hours=24") || []);
  });
  document.addEventListener("tr:selected", function (e) { lot = e.detail; mark(); });
  document.addEventListener("tr:stepSelected", function (e) { selectedStep = e.detail; mark(); });
})();
