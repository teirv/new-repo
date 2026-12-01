// Polls for new notifications and shows them as browser notifications.
(function () {
  const badge = document.getElementById("unread");
  const btn = document.getElementById("enable-browser");
  if (btn && "Notification" in window) {
    btn.addEventListener("click", () => Notification.requestPermission().then((p) => {
      btn.textContent = p === "granted" ? "Allowed ✓" : "Blocked by browser";
    }));
    if (Notification.permission === "granted") btn.textContent = "Allowed ✓";
  }
  let wasRunning = false;
  async function poll() {
    try {
      const r = await fetch("/api/notifications/pending", { credentials: "same-origin" });
      if (!r.ok) return;
      const data = await r.json();
      if (badge) {
        badge.textContent = data.unread || "";
        badge.classList.toggle("hidden", !data.unread);
      }
      for (const n of data.notifications) {
        if (window.JOBSCOUT_BROWSER_NOTIFY && "Notification" in window && Notification.permission === "granted") {
          const note = new Notification(n.title, { body: n.body, tag: "jobscout-" + n.id });
          note.onclick = () => { window.focus(); if (n.link) location.href = n.link; };
        }
      }
      if (wasRunning && !data.running && location.pathname === "/") location.reload();
      wasRunning = data.running;
    } catch (e) { /* offline; try again later */ }
  }
  poll();
  setInterval(poll, 60000);
  setInterval(() => { if (wasRunning) poll(); }, 5000);
})();
