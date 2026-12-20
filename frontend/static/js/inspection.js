/* FabricEye 2.0 - inspection upload, live progress and detection viewer.
   Integrity rules: the progress bar, stage states and timings come only from
   /api/jobs/<id> (written by the server at real pipeline boundaries); boxes are
   drawn only from saved model predictions. The scan line is shown only while a
   real job is running and carries no detection meaning. */
(function () {
  "use strict";
  const SEV = { minor: "#22c55e", moderate: "#22d3ee", major: "#f59e0b", critical: "#ef4444" };
  const SRC = { roboflow: "#3b82f6", yolo: "#22d3ee", fused: "#a78bfa" };
  const ICON = { pending: "circle", running: "arrow-repeat", done: "check-lg", skipped: "dash-lg", failed: "x-lg" };
  const SVGNS = "http://www.w3.org/2000/svg";

  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }

  /* ---------- SVG boxes from real detections ---------- */
  function drawBoxes(svg, w, h, dets, colorBy, animate) {
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
    const fs = Math.max(12, Math.round(Math.max(w, h) / 45));
    dets.forEach((d, i) => {
      const color = colorBy === "severity" && d.severity ? SEV[d.severity] : (SRC[d.source] || "#22d3ee");
      const g = document.createElementNS(SVGNS, "g");
      const r = document.createElementNS(SVGNS, "rect");
      r.setAttribute("x", d.x1); r.setAttribute("y", d.y1);
      r.setAttribute("width", Math.max(1, d.x2 - d.x1)); r.setAttribute("height", Math.max(1, d.y2 - d.y1));
      r.setAttribute("rx", 3); r.setAttribute("stroke", color); r.setAttribute("class", "fe-box" + (animate ? " fe-box-in" : ""));
      r.setAttribute("tabindex", "0");
      const desc = `${d.class_name} · confidence ${d.confidence.toFixed(2)}${d.severity ? " · severity " + d.severity : ""}${d.match ? " · " + d.match.replace(/_/g, " ") : ""}`;
      r.setAttribute("aria-label", desc);
      if (animate) { r.style.setProperty("--len", 2 * ((d.x2 - d.x1) + (d.y2 - d.y1))); r.style.setProperty("--d", (i * 0.12) + "s"); }
      const t = document.createElementNS(SVGNS, "title"); t.textContent = desc; r.append(t);
      const lbl = document.createElementNS(SVGNS, "text");
      lbl.setAttribute("x", d.x1 + 2); lbl.setAttribute("y", Math.max(fs, d.y1 - 5));
      lbl.setAttribute("fill", color); lbl.setAttribute("class", "fe-box-label"); lbl.setAttribute("font-size", fs);
      lbl.textContent = `${d.class_name} ${d.confidence.toFixed(2)}`;
      g.append(r, lbl); svg.append(g);
    });
  }

  /* ---------- new inspection: upload + live job ---------- */
  function initUpload() {
    const form = document.getElementById("inspectionForm");
    if (!form) return;
    const drop = document.getElementById("dropZone"), input = document.getElementById("fabric_image");
    const thumb = document.getElementById("dropThumb"), name = document.getElementById("dropName");
    let objectUrl = null;

    function showFile(f) {
      if (!f) return;
      if (f.size > 15 * 1024 * 1024) { FE.toast("File exceeds the 15 MB limit.", "danger"); input.value = ""; return; }
      name.textContent = `${f.name} · ${(f.size / 1024 / 1024).toFixed(2)} MB`;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      objectUrl = URL.createObjectURL(f);
      if (/^image\/(jpeg|png|bmp|webp)$/.test(f.type)) { thumb.src = objectUrl; thumb.classList.remove("d-none"); } else { thumb.classList.add("d-none"); }
      drop.classList.remove("is-invalid");
    }
    input.addEventListener("change", () => showFile(input.files[0]));
    ["dragenter", "dragover"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("drag"); }));
    ["dragleave", "drop"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove("drag"); }));
    drop.addEventListener("drop", e => {
      if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; showFile(input.files[0]); }
    });
    drop.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); } });

    if (!window.fetch || !window.FormData) return; // plain POST fallback keeps working

    form.addEventListener("submit", async e => {
      e.preventDefault();
      form.querySelectorAll(".is-invalid").forEach(x => x.classList.remove("is-invalid"));
      form.querySelectorAll(".fe-js-error").forEach(x => x.remove());
      if (!input.files.length) { drop.classList.add("is-invalid"); FE.toast("Choose a fabric image.", "warning"); return; }
      const btn = document.getElementById("submitBtn");
      btn.disabled = true;
      btn.innerHTML = '<span class="fe-loader me-2" aria-hidden="true"></span>Submitting…';
      let resp, body;
      try {
        resp = await fetch(form.getAttribute("data-api"), { method: "POST", body: new FormData(form), credentials: "same-origin",
          headers: { "X-CSRFToken": form.querySelector("[name=csrf_token]").value, "Accept": "application/json" } });
        body = await resp.json();
      } catch (err) {
        btn.disabled = false; btn.innerHTML = '<i class="bi bi-cpu me-1"></i>Run inspection';
        FE.toast("Could not reach the server. Check your connection and try again.", "danger");
        return;
      }
      if (resp.status === 400 && body.errors) {
        Object.entries(body.errors).forEach(([k, msg]) => {
          const f = document.getElementById(k);
          const target = k === "fabric_image" ? drop : f;
          if (target) { target.classList.add("is-invalid"); const m = el("div", "invalid-feedback d-block fe-js-error", msg); (k === "fabric_image" ? drop.parentNode : f.parentNode).append(m); }
        });
        btn.disabled = false; btn.innerHTML = '<i class="bi bi-cpu me-1"></i>Run inspection';
        FE.toast("Please correct the highlighted fields.", "warning");
        return;
      }
      if (resp.status !== 202) {
        btn.disabled = false; btn.innerHTML = '<i class="bi bi-cpu me-1"></i>Run inspection';
        FE.toast(body.error || `Request failed (HTTP ${resp.status}).`, "danger");
        return;
      }
      runLive(body.status_url, objectUrl);
    });
  }

  function renderStages(list, stages) {
    while (list.firstChild) list.removeChild(list.firstChild);
    stages.forEach(s => {
      const row = el("div", "fe-stage " + s.state);
      const ico = el("div", "fe-stage-ico"); const i = el("i", "bi bi-" + ICON[s.state]); i.setAttribute("aria-hidden", "true"); ico.append(i);
      const txt = el("div");
      txt.append(el("div", "fe-stage-name", s.label));
      const stateWord = { pending: "Waiting", running: "In progress", done: "Completed", skipped: "Skipped", failed: "Failed" }[s.state];
      txt.append(el("div", "fe-stage-detail", s.detail ? `${stateWord} · ${s.detail}` : stateWord));
      const time = el("div", "fe-stage-time");
      if (s.started_at && s.ended_at) time.textContent = ((s.ended_at - s.started_at) * 1000).toFixed(0) + " ms";
      row.append(ico, txt, time);
      list.append(row);
    });
  }

  function runLive(statusUrl, localUrl) {
    const live = document.getElementById("livePanel");
    document.getElementById("formPanel").classList.add("d-none");
    live.classList.remove("d-none");
    live.classList.add("fe-pop");
    const wrap = document.getElementById("scanWrap"), img = document.getElementById("scanImg"), svg = document.getElementById("scanBoxes");
    const bar = document.getElementById("liveBar"), pct = document.getElementById("livePct"), list = document.getElementById("stageList");
    const status = document.getElementById("liveStatus"), result = document.getElementById("liveResult");
    if (localUrl) img.src = localUrl; // the user's own uploaded image
    wrap.classList.add("scanning");
    live.scrollIntoView({ behavior: FE.reduced ? "auto" : "smooth", block: "start" });
    const t0 = performance.now();
    let failures = 0;

    async function poll() {
      let j;
      try {
        const r = await fetch(statusUrl, { credentials: "same-origin", headers: { "Accept": "application/json" } });
        if (!r.ok) throw new Error("HTTP " + r.status);
        j = await r.json();
        failures = 0;
      } catch (err) {
        if (++failures > 5) { wrap.classList.remove("scanning"); status.textContent = "Lost contact with the server; the inspection may still finish - check History."; FE.toast("Lost contact with the server.", "danger"); return; }
        return setTimeout(poll, 1200);
      }
      renderStages(list, j.stages);
      const p = Math.round(100 * j.completed_stages / j.total_stages);
      bar.style.width = p + "%"; bar.parentNode.setAttribute("aria-valuenow", p); pct.textContent = `${j.completed_stages} of ${j.total_stages} stages · ${p}%`;
      const elapsed = ((performance.now() - t0) / 1000).toFixed(1);
      if (j.status === "failed") {
        wrap.classList.remove("scanning");
        status.textContent = `Inspection failed after ${elapsed}s: ${j.error || "unknown error"}`;
        status.className = "text-danger fw-semibold";
        FE.toast(j.error || "Inspection failed.", "danger");
        document.getElementById("retryBtn").classList.remove("d-none");
        return;
      }
      if (j.status === "completed") {
        wrap.classList.remove("scanning");
        status.textContent = j.duplicate ? "This image was already inspected for this roll - showing the saved result." : `Completed in ${elapsed}s.`;
        await showResult(j, svg, img, result);
        return;
      }
      status.textContent = `Processing… ${elapsed}s`;
      setTimeout(poll, 600);
    }
    poll();
  }

  async function showResult(job, svg, img, result) {
    let d;
    try {
      const r = await fetch(`/api/inspections/${job.inspection_id}`, { credentials: "same-origin" });
      d = await r.json();
    } catch (e) { window.location.href = job.results_url; return; }
    if (job.duplicate) img.src = `/media/${d.original_path}`;
    const fused = d.detections.filter(x => x.kind === "fused").map(x => ({ ...x, source: "fused", match: x.match_status }));
    const draw = () => drawBoxes(svg, d.image_width, d.image_height, fused, "severity", !FE.reduced);
    if (img.complete) draw(); else img.addEventListener("load", draw, { once: true });
    const q = d.quality || {};
    const dec = (d.decision || "").toLowerCase();
    result.classList.remove("d-none");
    result.querySelector("[data-r=decision]").textContent = d.decision;
    result.querySelector("[data-r=decision]").className = "fe-verdict-word";
    result.querySelector(".fe-verdict").className = "fe-verdict mb-3 " + dec;
    result.querySelector("[data-r=qi]").textContent = q.quality_index != null ? Number(q.quality_index).toFixed(1) : "-";
    result.querySelector("[data-r=defects]").textContent = fused.length;
    result.querySelector("[data-r=models]").textContent = `Roboflow: ${d.roboflow_status} · Custom YOLO: ${d.yolo_status}`;
    const ul = result.querySelector("[data-r=explain]");
    (q.explanation || []).forEach(x => ul.append(el("li", null, x)));
    result.querySelector("[data-r=link]").href = job.results_url;
    result.querySelector("[data-r=compare]").href = job.results_url + "/inspect";
    FE.toast(`Inspection complete: ${d.decision}.`, d.decision === "PASS" ? "success" : d.decision === "REJECT" ? "danger" : "warning");
  }

  /* ---------- detection viewer (results / compare pages) ---------- */
  function initViewer(root) {
    const data = FE.readJSON(root.getAttribute("data-source"));
    if (!data) return;
    const stage = root.querySelector(".fe-viewer-stage"), base = root.querySelector("[data-layer=base] img");
    const overlay = root.querySelector("[data-layer=base] svg"), top = root.querySelector("[data-layer=top]");
    const topImg = top.querySelector("img"), handle = root.querySelector(".fe-compare-handle"), range = root.querySelector(".fe-compare-range");
    const zoomLbl = root.querySelector(".fe-zoom-label"), caption = document.getElementById(root.id + "-caption");
    let scale = 1, tx = 0, ty = 0;

    function apply() {
      stage.style.transform = `translate(${tx}px, ${ty}px) scale(${scale})`;
      zoomLbl.textContent = Math.round(scale * 100) + "%";
    }
    function zoomAt(f, cx, cy) {
      const ns = Math.min(8, Math.max(1, scale * f));
      const rect = root.getBoundingClientRect();
      const px = (cx ?? rect.width / 2), py = (cy ?? rect.height / 2);
      tx = px - (px - tx) * (ns / scale); ty = py - (py - ty) * (ns / scale); scale = ns;
      if (scale === 1) { tx = 0; ty = 0; }
      apply();
    }
    root.querySelector("[data-zoom=in]").addEventListener("click", () => zoomAt(1.4));
    root.querySelector("[data-zoom=out]").addEventListener("click", () => zoomAt(1 / 1.4));
    root.querySelector("[data-zoom=reset]").addEventListener("click", () => { scale = 1; tx = 0; ty = 0; apply(); });
    root.addEventListener("wheel", e => { e.preventDefault(); const r = root.getBoundingClientRect(); zoomAt(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - r.left, e.clientY - r.top); }, { passive: false });
    let drag = null;
    stage.addEventListener("pointerdown", e => { if (scale === 1) return; drag = { x: e.clientX - tx, y: e.clientY - ty }; stage.setPointerCapture(e.pointerId); stage.classList.add("panning"); });
    stage.addEventListener("pointermove", e => { if (!drag) return; tx = e.clientX - drag.x; ty = e.clientY - drag.y; apply(); });
    stage.addEventListener("pointerup", () => { drag = null; stage.classList.remove("panning"); });
    root.addEventListener("keydown", e => {
      if (e.target.closest("input")) return;
      if (e.key === "+" || e.key === "=") zoomAt(1.25); else if (e.key === "-") zoomAt(0.8);
      else if (e.key === "0") { scale = 1; tx = 0; ty = 0; apply(); }
      else if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key) && scale > 1) {
        e.preventDefault(); const s = 40; if (e.key === "ArrowLeft") tx += s; if (e.key === "ArrowRight") tx -= s; if (e.key === "ArrowUp") ty += s; if (e.key === "ArrowDown") ty -= s; apply();
      }
    });

    function setClip(v) {
      topImg.parentNode.style.clipPath = `inset(0 0 0 ${v}%)`;
      // place the handle on the clip edge of the (possibly letterboxed) image, in un-zoomed viewer coordinates
      const fr = topImg.parentNode.getBoundingClientRect(), vr = root.getBoundingClientRect();
      const left = (fr.left - vr.left - tx) / scale + (fr.width / scale) * v / 100;
      handle.style.left = left + "px";
    }
    topImg.addEventListener("load", () => setClip(range.value));
    range.addEventListener("input", () => setClip(range.value));

    const views = {
      original: { img: data.images.original, dets: [], cap: "Original uploaded image." },
      fused: { img: data.images.original, dets: data.detections.fused, color: "severity", cap: "Fused detections coloured by severity (green minor, cyan moderate, amber major, red critical)." },
      roboflow: { img: data.images.original, dets: data.detections.roboflow, cap: "Raw Roboflow predictions.", status: data.status.roboflow },
      yolo: { img: data.images.original, dets: data.detections.yolo, cap: "Raw custom YOLO predictions.", status: data.status.yolo },
      heatmap: { img: data.images.heatmap, dets: [], cap: "Confidence-weighted defect heatmap." },
    };
    function show(name) {
      const v = views[name];
      root.querySelectorAll(".fe-viewer-layer").forEach(l => l.classList.add("hidden"));
      const compare = name === "compare";
      range.classList.toggle("d-none", !compare); handle.classList.toggle("d-none", !compare);
      setTimeout(() => {
        if (compare) {
          base.src = data.images.original; drawBoxes(overlay, data.width, data.height, [], null, false);
          topImg.src = data.images.annotated_fused; top.classList.remove("hidden"); setClip(range.value);
          caption.textContent = "Drag the slider to compare the original image with the fused, severity-annotated result.";
        } else {
          top.classList.add("hidden");
          base.src = v.img;
          drawBoxes(overlay, data.width, data.height, v.dets, v.color, !FE.reduced);
          let cap = v.cap + (v.dets.length ? ` ${v.dets.length} box(es).` : (name in { roboflow: 1, yolo: 1, fused: 1 } ? " No boxes." : ""));
          if (v.status && v.status !== "ok") cap += ` Model status: ${v.status}.`;
          caption.textContent = cap;
        }
        root.querySelector("[data-layer=base]").classList.remove("hidden");
      }, 160);
    }
    document.querySelectorAll(`[data-viewer="${root.id}"] [data-view]`).forEach(b => b.addEventListener("click", () => {
      document.querySelectorAll(`[data-viewer="${root.id}"] [data-view]`).forEach(x => { x.classList.remove("active"); x.setAttribute("aria-selected", "false"); });
      b.classList.add("active"); b.setAttribute("aria-selected", "true");
      show(b.getAttribute("data-view"));
    }));
    apply();
    show(root.getAttribute("data-initial") || "fused");
  }

  document.addEventListener("DOMContentLoaded", function () {
    initUpload();
    document.querySelectorAll(".fe-viewer[data-source]").forEach(initViewer);
    const retry = document.getElementById("retryBtn");
    if (retry) retry.addEventListener("click", () => window.location.reload());
  });
})();
