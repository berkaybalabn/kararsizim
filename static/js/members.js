// Üyeler paneli. Sayfa görünürken dakikada bir yoklar; bu yoklama aynı zamanda "çevrimiçiyim" sinyalidir.
(() => {
  "use strict";

  const panel = document.getElementById("members");
  const toggle = document.getElementById("members-toggle");
  const body = document.getElementById("members-body");
  const count = document.getElementById("members-count");
  let timer = null;

  function item(member, online) {
    const link = document.createElement("a");
    link.className = "online-panel__item" + (online ? "" : " online-panel__item--offline");
    link.href = `/u/${encodeURIComponent(member.username)}`;
    const picture = document.createElement(member.avatar_url ? "img" : "span");
    picture.className = "avatar" + (member.avatar_url ? "" : " avatar--letter");
    if (member.avatar_url) {
      picture.src = member.avatar_url;
      picture.alt = "";
      picture.loading = "lazy";
    } else {
      picture.textContent = member.username[0].toUpperCase();
    }
    link.append(picture, `@${member.username}`);
    return link;
  }

  function group(title, members, online) {
    const heading = document.createElement("h3");
    heading.className = "online-panel__title";
    heading.textContent = `${title} (${members.length})`;
    return [heading, ...members.map((member) => item(member, online))];
  }

  async function refresh() {
    clearTimeout(timer);
    try {
      const response = await fetch("/api/members", { cache: "no-store" });
      if (!response.ok) throw new Error();
      const { online, offline } = await response.json();
      count.textContent = online.length;
      body.replaceChildren(...group("Çevrimiçi", online, true), ...group("Çevrimdışı", offline, false));
    } catch {
      if (!body.childElementCount) body.textContent = "Liste alınamadı.";
    }
    clearTimeout(timer);
    if (!document.hidden) timer = setTimeout(refresh, 60000);
  }

  function setOpen(open) {
    body.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
  }

  toggle.addEventListener("click", () => {
    setOpen(body.hidden);
    if (!body.hidden) refresh();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") setOpen(false);
  });
  document.addEventListener("click", (event) => {
    if (!panel.contains(event.target)) setOpen(false);
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) clearTimeout(timer);
    else refresh();
  });

  refresh();
})();
