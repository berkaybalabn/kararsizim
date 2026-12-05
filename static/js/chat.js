// Genel sohbet: görünürken 4 saniyede bir yenilenir; metinler yalnızca textContent ile yazılır.
(() => {
  "use strict";

  const { showToast } = window.Kararsizim;
  const list = document.getElementById("chat-list");
  const state = document.getElementById("chat-status");
  const form = document.getElementById("chat-form");
  let timer = null;
  let loading = false;
  let again = false;

  function element(tag, className, text) {
    const node = document.createElement(tag);
    node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function row(message) {
    const item = element("li", "message" + (message.mine ? " message--mine" : ""));
    item.dataset.id = message.id;
    let picture;
    if (message.avatar_url) {
      picture = element("img", "avatar");
      picture.src = message.avatar_url;
      picture.alt = "";
    } else {
      picture = element("span", "avatar avatar--letter", message.username[0].toUpperCase());
    }
    const head = element("p", "message__head");
    const name = element("a", "poll__author", `@${message.username}`);
    name.href = `/u/${encodeURIComponent(message.username)}`;
    head.append(name, element("span", "message__time", message.time));
    if (message.can_delete) {
      const remove = element("button", "comment__delete", "Sil");
      remove.type = "button";
      remove.dataset.delete = message.id;
      head.append(remove);
    }
    const bubble = element("div", "message__bubble");
    bubble.append(head, element("p", "", message.body));
    item.append(picture, bubble);
    return item;
  }

  function render(messages) {
    const atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 60;
    const existing = new Map([...list.children].map((node) => [node.dataset.id, node]));
    messages.forEach((message) => {
      const node = existing.get(String(message.id));
      if (node) {
        node.querySelector(".message__time").textContent = message.time;
        existing.delete(String(message.id));
      } else {
        list.append(row(message));
      }
    });
    existing.forEach((node) => node.remove()); // silinen veya sayfadan düşen
    state.textContent = messages.length ? "" : "Henüz mesaj yok. İlk sen yaz.";
    if (atBottom) list.scrollTop = list.scrollHeight;
  }

  async function refresh() {
    if (loading) {
      again = true;
      return;
    }
    loading = true;
    clearTimeout(timer);
    let stop = false;
    try {
      const response = await fetch("/api/chat", { cache: "no-store" });
      if (response.status === 401) {
        stop = true;
        window.location.assign("/login?next=/sohbet");
      } else if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      } else {
        render((await response.json()).messages);
      }
    } catch {
      state.textContent = "Bağlantı sorunu, yeniden deneniyor…";
    }
    loading = false;
    if (again) {
      again = false;
      refresh();
    } else if (!stop && !document.hidden) {
      timer = setTimeout(refresh, 4000);
    }
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector("button");
    if (button.disabled) return;
    button.disabled = true;
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ body: form.elements.body.value }),
      });
      if (!response.ok) {
        const result = await response.json();
        showToast(typeof result.detail === "string" ? result.detail : "Mesaj gönderilemedi.", "error");
      } else {
        form.reset();
        list.scrollTop = list.scrollHeight;
        refresh();
      }
    } catch {
      showToast("Mesaj gönderilemedi. Tekrar dene.", "error");
    }
    button.disabled = false;
  });

  list.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-delete]");
    if (!button || !window.confirm("Mesaj silinsin mi?")) return;
    button.disabled = true;
    try {
      const response = await fetch(`/api/chat/${encodeURIComponent(button.dataset.delete)}`, { method: "DELETE" });
      if (!response.ok && response.status !== 404) throw new Error();
      refresh();
    } catch {
      button.disabled = false;
      showToast("Mesaj silinemedi.", "error");
    }
  });

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) clearTimeout(timer);
    else refresh();
  });

  refresh();
})();
