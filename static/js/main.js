(function () {
  "use strict";
  const csrf = () => (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || document.querySelector("[name=csrfmiddlewaretoken]")?.value;

  // Favourite toggle (AJAX, progressive enhancement: falls back to a normal POST)
  document.addEventListener("submit", async (e) => {
    const form = e.target.closest("form.fav-form");
    if (!form) return;
    e.preventDefault();
    const btn = form.querySelector(".fav-btn");
    btn.disabled = true;
    try {
      const res = await fetch(form.action, { method: "POST", headers: { "X-CSRFToken": csrf(), "X-Requested-With": "XMLHttpRequest" }, credentials: "same-origin" });
      if (!res.ok) throw new Error();
      const data = await res.json();
      document.querySelectorAll(`form.fav-form[action="${form.getAttribute("action")}"] .fav-btn`).forEach((b) => {
        b.classList.toggle("active", data.saved);
        b.setAttribute("aria-pressed", data.saved);
        b.title = data.saved ? "Remove from favorites" : "Save to favorites";
      });
      toast(data.saved ? "Saved to your favorites" : "Removed from favorites", data.saved ? "success" : "secondary");
    } catch (err) { form.submit(); }
    btn.disabled = false;
  });

  // Disable submit buttons after click to prevent double submissions + show spinner
  document.addEventListener("submit", (e) => {
    if (e.defaultPrevented) return;
    const form = e.target;
    if (form.classList.contains("fav-form") || form.dataset.noLoading !== undefined) return;
    const btn = form.querySelector("button[type=submit]:not([data-no-loading])");
    if (btn && !btn.classList.contains("loading")) {
      btn.classList.add("loading");
      btn.insertAdjacentHTML("afterbegin", '<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>');
    }
  });
  window.addEventListener("pageshow", () => document.querySelectorAll("button.loading").forEach((b) => { b.classList.remove("loading"); b.querySelector(".spinner-border")?.remove(); }));

  // Confirm dialogs for destructive actions
  document.addEventListener("submit", (e) => {
    const msg = e.target.dataset.confirm;
    if (msg && !window.confirm(msg)) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);

  // Toasts
  function toast(message, kind = "success") {
    let zone = document.querySelector(".toast-zone");
    if (!zone) { zone = document.createElement("div"); zone.className = "toast-zone"; document.body.appendChild(zone); }
    const el = document.createElement("div");
    el.className = `alert alert-${kind} alert-dismissible fade show`;
    el.setAttribute("role", "status");
    el.innerHTML = `<span></span><button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>`;
    el.firstChild.textContent = message;
    zone.appendChild(el);
    setTimeout(() => bootstrap.Alert.getOrCreateInstance(el).close(), 4000);
  }
  window.ehToast = toast;
  document.querySelectorAll(".toast-zone .alert").forEach((el) => setTimeout(() => bootstrap.Alert.getOrCreateInstance(el).close(), 6000));

  // Sharing
  document.querySelectorAll("[data-copy]").forEach((btn) => btn.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(btn.dataset.copy); toast("Link copied to clipboard"); } catch (e) { toast("Copy failed - select the link manually", "warning"); }
  }));
  document.querySelectorAll("[data-native-share]").forEach((btn) => {
    if (!navigator.share) { btn.classList.add("d-none"); return; }
    btn.addEventListener("click", () => navigator.share({ title: btn.dataset.title, text: btn.dataset.text, url: btn.dataset.url }).catch(() => {}));
  });

  // Image loading placeholder
  document.querySelectorAll(".poster img").forEach((img) => { if (!img.complete) { img.parentElement.classList.add("skeleton"); img.addEventListener("load", () => img.parentElement.classList.remove("skeleton")); } });

  // Notification badge polling (every 60s while the tab is visible)
  const badge = document.getElementById("notif-badge");
  if (badge) setInterval(async () => {
    if (document.hidden) return;
    try { const r = await fetch(badge.dataset.url, { credentials: "same-origin" }); if (r.ok) { const { count } = await r.json(); badge.textContent = count > 99 ? "99+" : count; badge.classList.toggle("d-none", count === 0); } } catch (e) {}
  }, 60000);

  // Charts (Chart.js) - config is passed in through <script type="application/json" id="chart-data">
  const dataEl = document.getElementById("chart-data");
  if (dataEl && window.Chart) {
    const d = JSON.parse(dataEl.textContent);
    const palette = ["#5b4bdb", "#ff6b57", "#22b07d", "#f5a623", "#3aa0ff", "#b04bdb", "#8a8fb0"];
    Chart.defaults.font.family = "'Plus Jakarta Sans', sans-serif";
    const mk = (id, cfg) => { const c = document.getElementById(id); if (c) new Chart(c, cfg); };
    const opts = { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: true, position: "bottom" } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "#eef" } }, x: { grid: { display: false } } } };
    const noScale = { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } };
    if (d.daily) mk("chart-daily", { type: "line", data: { labels: d.daily.labels, datasets: [
      { label: d.daily.registrations ? "Registrations" : "Registrations", data: d.daily.registrations || d.daily.values, borderColor: palette[0], backgroundColor: "rgba(91,75,219,.12)", fill: true, tension: .35 },
      ...(d.daily.users ? [{ label: "New users", data: d.daily.users, borderColor: palette[1], tension: .35 }] : []) ] }, options: opts });
    if (d.per_event) mk("chart-events", { type: "bar", data: { labels: d.per_event.labels, datasets: [{ label: "Registered", data: d.per_event.registered, backgroundColor: palette[0], borderRadius: 8 }, { label: "Capacity", data: d.per_event.capacity, backgroundColor: "#dcd9ff", borderRadius: 8 }] }, options: opts });
    if (d.categories) mk("chart-categories", { type: "doughnut", data: { labels: d.categories.labels, datasets: [{ data: d.categories.values, backgroundColor: palette, borderWidth: 0 }] }, options: noScale });
    if (d.status) mk("chart-status", { type: "bar", data: { labels: d.status.labels, datasets: [{ label: "Events", data: d.status.values, backgroundColor: [palette[3], palette[2], palette[1], palette[6]], borderRadius: 8 }] }, options: { ...opts, plugins: { legend: { display: false } } } });
  }

  // PWA service worker
  if ("serviceWorker" in navigator) window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
})();
