/* FabricEye 2.0 - shell interactions and restrained motion */
(function () {
  "use strict";
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } },
  };
  window.FE = window.FE || {};
  FE.reduced = reduced;

  FE.readJSON = function (id) {
    const el = document.getElementById(id);
    if (!el) return null;
    try { return JSON.parse(el.textContent); } catch (e) { return null; }
  };

  /* ---------- toasts ---------- */
  FE.toast = function (message, kind) {
    const wrap = document.getElementById("toastWrap");
    if (!wrap || !window.bootstrap) return;
    const colors = { success: "#22c55e", danger: "#ef4444", warning: "#f59e0b", info: "#22d3ee" };
    const icons = { success: "check-circle", danger: "x-octagon", warning: "exclamation-triangle", info: "info-circle" };
    const k = colors[kind] ? kind : "info";
    const t = document.createElement("div");
    t.className = "toast align-items-stretch";
    t.setAttribute("role", k === "danger" ? "alert" : "status");
    t.setAttribute("aria-live", k === "danger" ? "assertive" : "polite");
    t.setAttribute("aria-atomic", "true");
    const row = document.createElement("div"); row.className = "d-flex gap-2 p-2";
    const bar = document.createElement("div"); bar.className = "toast-accent"; bar.style.background = colors[k];
    const ico = document.createElement("i"); ico.className = "bi bi-" + icons[k] + " mt-1"; ico.style.color = colors[k];
    const body = document.createElement("div"); body.className = "toast-body p-1 flex-grow-1"; body.textContent = message;
    const close = document.createElement("button"); close.type = "button"; close.className = "btn-close btn-close-sm m-1";
    close.setAttribute("data-bs-dismiss", "toast"); close.setAttribute("aria-label", "Close");
    row.append(bar, ico, body, close); t.append(row); wrap.append(t);
    const inst = new bootstrap.Toast(t, { delay: k === "danger" ? 9000 : 5000 });
    t.addEventListener("hidden.bs.toast", () => t.remove());
    inst.show();
  };

  /* ---------- counters ---------- */
  function animateCount(el) {
    const target = parseFloat(el.getAttribute("data-count"));
    if (isNaN(target)) return;
    const dec = parseInt(el.getAttribute("data-decimals") || "0", 10);
    const fmt = v => v.toLocaleString(undefined, { minimumFractionDigits: dec, maximumFractionDigits: dec });
    if (reduced || target === 0) { el.textContent = fmt(target); return; }
    const dur = 1100, t0 = performance.now();
    function step(now) {
      const p = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - p, 3);
      el.textContent = fmt(target * e);
      if (p < 1) requestAnimationFrame(step); else el.textContent = fmt(target);
    }
    requestAnimationFrame(step);
  }

  function initReveal() {
    const items = document.querySelectorAll(".fe-reveal");
    items.forEach((el, i) => el.style.setProperty("--d", (parseFloat(el.getAttribute("data-d")) || Math.min(i, 10) * 0.05) + "s"));
    const counters = document.querySelectorAll("[data-count]");
    if (!("IntersectionObserver" in window) || reduced) {
      items.forEach(el => el.classList.add("in"));
      counters.forEach(animateCount);
      return;
    }
    const io = new IntersectionObserver(entries => {
      entries.forEach(en => {
        if (!en.isIntersecting) return;
        en.target.classList.add("in");
        en.target.querySelectorAll("[data-count]").forEach(animateCount);
        if (en.target.hasAttribute("data-count")) animateCount(en.target);
        io.unobserve(en.target);
      });
    }, { threshold: 0.08 });
    items.forEach(el => io.observe(el));
    counters.forEach(c => { if (!c.closest(".fe-reveal")) io.observe(c); });
    // safety net: content must never stay hidden (print, capture, observer quirks)
    setTimeout(() => {
      items.forEach(el => { if (!el.classList.contains("in")) { el.classList.add("in"); el.querySelectorAll("[data-count]").forEach(animateCount); io.unobserve(el); } });
    }, 1200);
  }

  function initGauges() {
    document.querySelectorAll(".fe-gauge[data-v]").forEach(g => {
      const v = Math.max(0, Math.min(100, parseFloat(g.getAttribute("data-v")) || 0));
      if (reduced) { g.style.setProperty("--v", v); return; }
      const t0 = performance.now();
      (function step(now) {
        const p = Math.min(1, (now - t0) / 1000), e = 1 - Math.pow(1 - p, 3);
        g.style.setProperty("--v", (v * e).toFixed(1));
        if (p < 1) requestAnimationFrame(step);
      })(t0);
    });
  }

  /* ---------- sidebar ---------- */
  function initSidebar() {
    const html = document.documentElement;
    if (html.classList.contains("fe-pre-collapsed")) document.body.classList.add("fe-collapsed");
    document.querySelectorAll("[data-fe-sidebar]").forEach(btn => btn.addEventListener("click", () => {
      if (window.innerWidth < 992) {
        const open = document.body.classList.toggle("fe-nav-open");
        btn.setAttribute("aria-expanded", open ? "true" : "false");
      } else {
        const c = document.body.classList.toggle("fe-collapsed");
        store.set("fe-collapsed", c ? "1" : "0");
        btn.setAttribute("aria-expanded", c ? "false" : "true");
      }
    }));
    const bd = document.querySelector(".fe-backdrop");
    if (bd) bd.addEventListener("click", () => document.body.classList.remove("fe-nav-open"));
    document.addEventListener("keydown", e => { if (e.key === "Escape") document.body.classList.remove("fe-nav-open"); });
  }

  /* ---------- theme toggle ---------- */
  function initTheme() {
    const btn = document.getElementById("themeToggle");
    if (!btn) return;
    const sync = () => {
      const dark = document.documentElement.getAttribute("data-bs-theme") !== "light";
      btn.querySelector("i").className = dark ? "bi bi-sun" : "bi bi-moon-stars";
      btn.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
      btn.setAttribute("data-bs-title", btn.getAttribute("aria-label"));
    };
    sync();
    btn.addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-bs-theme") === "light" ? "dark" : "light";
      document.documentElement.setAttribute("data-bs-theme", next);
      store.set("fe-theme", next);
      sync();
      document.dispatchEvent(new CustomEvent("fe:theme", { detail: next }));
    });
  }

  /* ---------- confirm dialogs (modal) ---------- */
  function initConfirm() {
    const modalEl = document.getElementById("confirmModal");
    if (!modalEl || !window.bootstrap) return;
    const modal = new bootstrap.Modal(modalEl);
    let pending = null;
    document.addEventListener("submit", e => {
      const f = e.target;
      if (!f.matches("form[data-confirm]") || f.dataset.confirmed) return;
      e.preventDefault();
      pending = f;
      modalEl.querySelector(".modal-title").textContent = f.getAttribute("data-confirm-title") || "Please confirm";
      modalEl.querySelector(".modal-body p").textContent = f.getAttribute("data-confirm");
      modal.show();
    });
    modalEl.querySelector("[data-confirm-ok]").addEventListener("click", () => {
      if (!pending) return;
      pending.dataset.confirmed = "1";
      modal.hide();
      if (pending.requestSubmit) pending.requestSubmit(); else pending.submit();
    });
  }

  /* ---------- loading state for any form with data-loading ---------- */
  function initLoadingForms() {
    document.querySelectorAll("form[data-loading]").forEach(f => f.addEventListener("submit", () => {
      const b = f.querySelector("[type=submit]");
      if (!b || b.disabled) return;
      b.disabled = true;
      b.dataset.label = b.innerHTML;
      b.innerHTML = '<span class="fe-loader me-2" aria-hidden="true"></span>' + (f.getAttribute("data-loading") || "Working…");
      setTimeout(() => { b.disabled = false; if (b.dataset.label) b.innerHTML = b.dataset.label; }, 15000);
    }));
  }

  document.addEventListener("DOMContentLoaded", function () {
    initSidebar();
    initTheme();
    initReveal();
    initGauges();
    initConfirm();
    initLoadingForms();
    if (window.bootstrap) {
      document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(el => new bootstrap.Tooltip(el));
    }
    (FE.readJSON("flash-data") || []).forEach(m => FE.toast(m[1], m[0]));
  });
})();
