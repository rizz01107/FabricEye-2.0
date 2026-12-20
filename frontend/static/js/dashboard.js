/* FabricEye 2.0 - dashboard, history and settings interactions */
(function () {
  "use strict";
  document.addEventListener("DOMContentLoaded", function () {
    // live search inside the loaded history page (server-side filters still apply)
    const search = document.getElementById("liveSearch");
    if (search) {
      const rows = () => document.querySelectorAll("[data-search]");
      const count = document.getElementById("liveCount");
      search.addEventListener("input", () => {
        const q = search.value.trim().toLowerCase();
        let n = 0;
        rows().forEach(r => { const hit = !q || r.getAttribute("data-search").includes(q); r.classList.toggle("d-none", !hit); if (hit) n++; });
        if (count) count.textContent = q ? `${n} shown on this page` : "";
      });
    }
    // cards / table view toggle for history
    document.querySelectorAll("[data-view-mode]").forEach(btn => btn.addEventListener("click", () => {
      const mode = btn.getAttribute("data-view-mode");
      document.querySelectorAll("[data-view-mode]").forEach(b => { b.classList.toggle("active", b === btn); b.setAttribute("aria-pressed", b === btn ? "true" : "false"); });
      document.getElementById("historyTable")?.classList.toggle("d-none", mode !== "table");
      document.getElementById("historyCards")?.classList.toggle("d-none", mode !== "cards");
      try { localStorage.setItem("fe-history-view", mode); } catch (e) { /* ignore */ }
    }));
    try {
      const saved = localStorage.getItem("fe-history-view");
      if (saved) document.querySelector(`[data-view-mode="${saved}"]`)?.click();
    } catch (e) { /* ignore */ }
    // filter chips submit the filter form immediately
    document.querySelectorAll("[data-autosubmit]").forEach(sel => sel.addEventListener("change", () => sel.form.requestSubmit ? sel.form.requestSubmit() : sel.form.submit()));
    // detection table filter on the compare page
    document.querySelectorAll("[data-filter]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        document.querySelectorAll("[data-filter]").forEach(b => { b.classList.remove("active"); b.setAttribute("aria-pressed", "false"); });
        btn.classList.add("active"); btn.setAttribute("aria-pressed", "true");
        const k = btn.getAttribute("data-filter");
        document.querySelectorAll("#detTable tbody tr").forEach(tr => tr.classList.toggle("d-none", k !== "all" && tr.getAttribute("data-kind") !== k));
      });
    });
  });
})();
