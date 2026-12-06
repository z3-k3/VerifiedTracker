(() => {
  "use strict";

  const API = "";
  const PAGE_SIZE = 80;
  const MORE_STEP = 200;
  const POLL_MS = 60_000;
  const AVATAR_BATCH = 100;

  const BADGE_HTML = '<img class="verified-badge" src="badge.png" alt="">';
  const AVATAR_PLACEHOLDER =
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 42 42'%3E%3Crect width='42' height='42' rx='3' fill='%232d2d2d'/%3E%3Ccircle cx='21' cy='17' r='7' fill='%236a6a6a'/%3E%3Cellipse cx='21' cy='33' rx='11' ry='7' fill='%236a6a6a'/%3E%3C/svg%3E";

  const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };

  const el = {
    rows: document.getElementById("rows"),
    empty: document.getElementById("empty"),
    search: document.getElementById("search"),
    more: document.getElementById("more"),
    count: document.getElementById("stat-tracked"),
  };

  const state = {
    users: [],
    query: "",
    shown: PAGE_SIZE,
    updated: null,
  };

  const avatars = new Map();
  const pendingAvatars = new Set();

  function escapeHtml(value) {
    return String(value).replace(/[&<>"]/g, (ch) => ESC[ch]);
  }

  function formatAdded(date) {
    const days = Math.floor(
      (Date.now() - new Date(date + "T00:00:00Z")) / 86_400_000
    );
    if (days <= 0) return "today";
    if (days === 1) return "yesterday";
    if (days < 30) return `${days}d ago`;
    if (days < 365) return `${Math.floor(days / 30)}mo ago`;
    return `${Math.floor(days / 365)}y ago`;
  }

  function userRow(user) {
    const avatar = avatars.get(user.id) || AVATAR_PLACEHOLDER;
    const added = user.added ? formatAdded(user.added) : "";
    return (
      `<li data-profile="${user.id}" tabindex="0">` +
      `<div class="person">` +
      `<img class="avatar" src="${avatar}" data-id="${user.id}" alt="" loading="lazy">` +
      `<div class="names">` +
      `<div class="display"><span>${escapeHtml(user.displayName)}</span>${BADGE_HTML}</div>` +
      `<span class="handle">@${escapeHtml(user.username)}</span>` +
      `</div></div>` +
      `<div class="added">${added}</div>` +
      `</li>`
    );
  }

  function filteredUsers() {
    const q = state.query.toLowerCase().trim();
    if (!q) return state.users;
    return state.users.filter((user) =>
      `${user.username} ${user.displayName}`.toLowerCase().includes(q)
    );
  }

  function applyAvatars() {
    document.querySelectorAll("img[data-id]").forEach((img) => {
      const url = avatars.get(Number(img.dataset.id));
      if (url && img.src !== url) img.src = url;
    });
  }

  async function loadAvatars(ids) {
    const missing = [...new Set(ids)].filter(
      (id) => !avatars.has(id) && !pendingAvatars.has(id)
    );
    if (!missing.length) return;

    missing.forEach((id) => pendingAvatars.add(id));

    for (let i = 0; i < missing.length; i += AVATAR_BATCH) {
      const chunk = missing.slice(i, i + AVATAR_BATCH);
      try {
        const res = await fetch(`${API}/api/thumbs?ids=${chunk.join(",")}`);
        if (res.ok) {
          const payload = await res.json();
          for (const thumb of payload.data || []) {
            if (thumb.targetId && thumb.imageUrl) {
              avatars.set(thumb.targetId, thumb.imageUrl);
            }
          }
        }
      } catch {}
      chunk.forEach((id) => pendingAvatars.delete(id));
      applyAvatars();
    }
  }

  function render() {
    const list = filteredUsers();
    const slice = list.slice(0, state.shown);
    const remaining = list.length - slice.length;

    el.rows.innerHTML = slice.map(userRow).join("");
    el.empty.hidden = list.length > 0;
    el.more.hidden = remaining <= 0;
    el.more.textContent =
      remaining > 0
        ? `Show ${Math.min(remaining, MORE_STEP).toLocaleString()} more (${remaining.toLocaleString()} left)`
        : "";

    loadAvatars(slice.map((user) => user.id));
  }

  function renderCount() {
    el.count.textContent = state.users.length.toLocaleString();
  }

  function sortUsers(users) {
    return users.slice().sort(
      (a, b) =>
        (b.added || "").localeCompare(a.added || "") ||
        a.username.localeCompare(b.username)
    );
  }

  async function loadData() {
    try {
      const res = await fetch(`${API}/api/data`, { cache: "no-store" });
      const data = await res.json();
      if (data.updated === state.updated) return;
      state.updated = data.updated;
      state.users = sortUsers(data.users || []);
      renderCount();
      render();
    } catch {}
  }

  async function poll() {
    if (document.hidden) return;
    try {
      const res = await fetch(`${API}/api/meta`, { cache: "no-store" });
      const { updated } = await res.json();
      if (updated !== state.updated) await loadData();
    } catch {}
  }

  function openProfile(event) {
    const row = event.target.closest("li[data-profile]");
    if (!row) return;
    window.open(
      `https://www.roblox.com/users/${row.dataset.profile}/profile`,
      "_blank",
      "noopener"
    );
  }

  el.rows.addEventListener("click", openProfile);
  el.rows.addEventListener("keydown", (event) => {
    if (event.key === "Enter") openProfile(event);
  });

  el.search.addEventListener("input", (event) => {
    state.query = event.target.value;
    state.shown = PAGE_SIZE;
    render();
  });

  el.more.addEventListener("click", () => {
    state.shown += MORE_STEP;
    render();
  });

  setInterval(poll, POLL_MS);
  loadData();
})();
