/* FabricEye 2.0 - charts. Every dataset comes from a JSON block rendered from the
   database or from evaluation artefacts; nothing here generates numbers. */
(function () {
  "use strict";
  if (!window.Chart) return;
  const charts = [];
  const SEV = { minor: "#22c55e", moderate: "#22d3ee", major: "#f59e0b", critical: "#ef4444" };
  const PAL = ["#3b82f6", "#22d3ee", "#a78bfa", "#f59e0b", "#34d399", "#f472b6", "#60a5fa"];

  function theme() {
    const dark = document.documentElement.getAttribute("data-bs-theme") !== "light";
    return { text: dark ? "#a9b8cf" : "#475569", grid: dark ? "rgba(148,163,184,.12)" : "rgba(15,27,45,.08)" };
  }
  function applyDefaults() {
    const t = theme();
    Chart.defaults.font.family = "Inter, system-ui, sans-serif";
    Chart.defaults.color = t.text;
    Chart.defaults.borderColor = t.grid;
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 8;
    Chart.defaults.plugins.tooltip.backgroundColor = "#0f1b2d";
    Chart.defaults.plugins.tooltip.borderColor = "rgba(96,165,250,.35)";
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 8;
    Chart.defaults.maintainAspectRatio = false;
    Chart.defaults.animation = FE.reduced ? false : { duration: 900, easing: "easeOutQuart" };
  }
  function make(id, cfg) {
    const el = document.getElementById(id);
    if (!el) return null;
    const c = new Chart(el, cfg);
    charts.push({ c, cfg, id });
    return c;
  }
  function grad(ctx, a, b) {
    const g = ctx.createLinearGradient(0, 0, 0, ctx.canvas.height || 300);
    g.addColorStop(0, a); g.addColorStop(1, b); return g;
  }

  function trend(data) {
    if (!data || !data.length) return;
    make("trendChart", {
      data: {
        labels: data.map(d => d.day),
        datasets: [
          { type: "bar", order: 1, label: "Pass", data: data.map(d => d.pass), backgroundColor: "#22c55e", borderRadius: 6, stack: "s" },
          { type: "bar", order: 1, label: "Review", data: data.map(d => d.review), backgroundColor: "#f59e0b", borderRadius: 6, stack: "s" },
          { type: "bar", order: 1, label: "Reject", data: data.map(d => d.reject), backgroundColor: "#ef4444", borderRadius: 6, stack: "s" },
          { type: "line", label: "Avg Quality Index", data: data.map(d => d.avg_qi), borderColor: "#22d3ee", backgroundColor: "#22d3ee",
            yAxisID: "qi", tension: .35, pointRadius: 5, pointHoverRadius: 7, borderWidth: 2.5, order: 0 },
        ],
      },
      options: { interaction: { mode: "index", intersect: false },
        scales: { x: { grid: { display: false } }, y: { stacked: true, beginAtZero: true, ticks: { precision: 0 }, title: { display: true, text: "inspections" } },
                  qi: { position: "right", min: 0, max: 100, grid: { drawOnChartArea: false }, title: { display: true, text: "QI" } } } },
    });
  }
  function defects(obj) {
    if (!obj || !Object.keys(obj).length) return;
    make("defectChart", { type: "bar",
      data: { labels: Object.keys(obj), datasets: [{ label: "fused detections", data: Object.values(obj), backgroundColor: PAL, borderRadius: 8, barThickness: 18 }] },
      options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, ticks: { precision: 0 } }, y: { grid: { display: false } } } } });
  }
  function severity(dist, id) {
    if (!dist) return;
    const keys = ["minor", "moderate", "major", "critical"];
    if (!keys.some(k => dist[k])) return;
    make(id || "sevChart", { type: "doughnut",
      data: { labels: keys, datasets: [{ data: keys.map(k => dist[k] || 0), backgroundColor: keys.map(k => SEV[k]), borderWidth: 0, hoverOffset: 6 }] },
      options: { cutout: "68%", plugins: { legend: { position: "bottom" } } } });
  }
  function modelRuntime(rows) {
    if (!rows || !rows.length) return;
    make("modelRuntimeChart", { type: "bar",
      data: { labels: rows.map(r => r.model_source), datasets: [
        { label: "successful runs", data: rows.map(r => r.ok), backgroundColor: "#22c55e", borderRadius: 6 },
        { label: "unsuccessful", data: rows.map(r => r.runs - r.ok), backgroundColor: "#64748b", borderRadius: 6 } ] },
      options: { scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, beginAtZero: true, ticks: { precision: 0 } } } } });
  }
  function modelClasses(cmp) {
    if (!cmp || !cmp.labels || !cmp.labels.length) return;
    make("modelClassChart", { type: "bar",
      data: { labels: cmp.labels, datasets: [
        { label: "Roboflow (raw)", data: cmp.roboflow, backgroundColor: "#3b82f6", borderRadius: 6 },
        { label: "Custom YOLO (raw)", data: cmp.yolo, backgroundColor: "#22d3ee", borderRadius: 6 },
        { label: "Fused", data: cmp.fused, backgroundColor: "#a78bfa", borderRadius: 6 } ] },
      options: { scales: { x: { grid: { display: false } }, y: { beginAtZero: true, ticks: { precision: 0 } } } } });
  }
  function perClass(ev) {
    if (!ev || !ev.per_class) return;
    const pc = ev.per_class;
    make("perClassChart", { type: "bar",
      data: { labels: pc.map(c => c.name), datasets: [
        { label: "AP@50", data: pc.map(c => c.ap50), backgroundColor: "#3b82f6", borderRadius: 6 },
        { label: "Precision", data: pc.map(c => c.precision), backgroundColor: "#22d3ee", borderRadius: 6 },
        { label: "Recall", data: pc.map(c => c.recall), backgroundColor: "#a78bfa", borderRadius: 6 } ] },
      options: { scales: { y: { min: 0, max: 1 }, x: { grid: { display: false } } } } });
    make("radarChart", { type: "radar",
      data: { labels: pc.map(c => c.name), datasets: [{ label: "F1 (test)", data: pc.map(c => c.f1), borderColor: "#22d3ee",
        backgroundColor: "rgba(34,211,238,.18)", pointBackgroundColor: "#22d3ee" }] },
      options: { scales: { r: { min: 0, max: 1, angleLines: { color: theme().grid }, grid: { color: theme().grid }, pointLabels: { font: { size: 11 } }, ticks: { display: false } } } } });
  }
  function training(rows) {
    if (!rows || !rows.length) return;
    const ep = rows.map(r => r.epoch);
    make("trainMetricChart", { type: "line",
      data: { labels: ep, datasets: [
        { label: "val mAP@50", data: rows.map(r => r.map50), borderColor: "#3b82f6", backgroundColor: "#3b82f6", tension: .3 },
        { label: "val mAP@50:95", data: rows.map(r => r.map), borderColor: "#22d3ee", backgroundColor: "#22d3ee", tension: .3 },
        { label: "precision", data: rows.map(r => r.p), borderColor: "#a78bfa", backgroundColor: "#a78bfa", tension: .3, borderDash: [4, 4] },
        { label: "recall", data: rows.map(r => r.r), borderColor: "#f59e0b", backgroundColor: "#f59e0b", tension: .3, borderDash: [4, 4] } ] },
      options: { interaction: { mode: "index", intersect: false }, scales: { y: { min: 0, max: 1 }, x: { title: { display: true, text: "epoch" } } } } });
    make("trainLossChart", { type: "line",
      data: { labels: ep, datasets: [
        { label: "train box", data: rows.map(r => r.tbox), borderColor: "#3b82f6", tension: .3 },
        { label: "val box", data: rows.map(r => r.vbox), borderColor: "#3b82f6", borderDash: [5, 4], tension: .3 },
        { label: "train cls", data: rows.map(r => r.tcls), borderColor: "#22d3ee", tension: .3 },
        { label: "val cls", data: rows.map(r => r.vcls), borderColor: "#22d3ee", borderDash: [5, 4], tension: .3 } ] },
      options: { interaction: { mode: "index", intersect: false }, scales: { x: { title: { display: true, text: "epoch" } } } } });
  }
  function fusionExp(fx) {
    if (!fx || !fx.results) return;
    const keys = Object.keys(fx.results);
    make("fusionChart", { type: "bar",
      data: { labels: keys.map(k => k.replace(/_/g, " ")), datasets: [{ label: "class-mean AP@50 (val)", data: keys.map(k => fx.results[k]),
        backgroundColor: keys.map(k => k === "fused_" + fx.selected_method ? "#22d3ee" : "#3b82f6"), borderRadius: 6 }] },
      options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, max: 1 }, x: { grid: { display: false } } } } });
  }

  /* density heatmap: aggregated fused-box centres from the database */
  function density(d) {
    const box = document.getElementById("densityGrid");
    if (!box || !d || !d.total) return;
    const n = d.n, max = Math.max(1, ...d.grid.flat());
    box.style.gridTemplateColumns = `repeat(${n}, 1fr)`;
    d.grid.forEach((row, i) => row.forEach((v, j) => {
      const c = document.createElement("div");
      const t = v / max;
      c.style.background = v ? `rgba(${Math.round(59 + t * 194)}, ${Math.round(130 + t * 94)}, ${Math.round(246 - t * 175)}, ${0.18 + t * 0.82})` : "rgba(148,163,184,.08)";
      c.textContent = v || "";
      c.title = `row ${i + 1}, column ${j + 1}: ${v} defect centre(s)`;
      c.setAttribute("aria-label", c.title);
      box.append(c);
    }));
  }

  function rebuild() {
    applyDefaults();
    charts.splice(0).forEach(({ c, cfg, id }) => { c.destroy(); make(id, cfg); });
  }

  document.addEventListener("DOMContentLoaded", function () {
    applyDefaults();
    const d = FE.readJSON("chart-data") || {};
    trend(d.trends); defects(d.defects); severity(d.severity); modelRuntime(d.models); modelClasses(d.model_classes);
    perClass(d.evaluation); training(d.training); fusionExp(d.fusion); density(d.density);
    if (d.result_severity) severity(d.result_severity, "sevChart");
  });
  document.addEventListener("fe:theme", rebuild);
})();
