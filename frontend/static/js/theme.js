/* Loaded in <head> before paint to avoid a theme flash. Storage may be unavailable. */
(function () {
  var t = "dark";
  try { t = localStorage.getItem("fe-theme") || "dark"; } catch (e) { /* storage blocked */ }
  document.documentElement.setAttribute("data-bs-theme", t === "light" ? "light" : "dark");
  document.documentElement.classList.add("fe-js");
  try { if (localStorage.getItem("fe-collapsed") === "1") document.documentElement.classList.add("fe-pre-collapsed"); } catch (e) { /* ignore */ }
})();
