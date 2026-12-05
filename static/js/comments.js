// Yorum bölümü: açılınca yüklenir, gönderim sonrası yenilenir.
(() => {
  "use strict";

  const { showToast } = window.Kararsizim;
  const url = (id) => encodeURIComponent(id);

  async function load(section) {
    const body = section.querySelector(".comments__body");
    try {
      const response = await fetch(`/polls/${url(section.dataset.comments)}/comments`);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      // Sunucunun Jinja2 ile (auto-escape açık) ürettiği HTML parçası.
      body.replaceChildren(document.createRange().createContextualFragment(await response.text()));
      const items = body.querySelectorAll(".comment").length;
      const count = section.querySelector("[data-comment-count]");
      // Liste en fazla 100 yorum içerir; daha büyük sayaç korunur.
      count.textContent = items < 100 ? items : Math.max(items, Number(count.textContent));
    } catch {
      showToast("Yorumlar yüklenemedi. Tekrar dene.", "error");
    }
  }

  // "toggle" olayı yukarı kabarmaz; yakalama aşamasında dinlenir.
  document.addEventListener(
    "toggle",
    (event) => {
      const section = event.target.closest?.("[data-comments]");
      if (section?.open) load(section);
    },
    true
  );

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-delete-comment]");
    if (!button || button.disabled || !window.confirm("Yorum silinsin mi?")) return;
    const section = button.closest("[data-comments]");
    button.disabled = true;
    try {
      const response = await fetch(`/api/comments/${url(button.dataset.deleteComment)}`, { method: "DELETE" });
      if (!response.ok && response.status !== 404) throw new Error(`HTTP ${response.status}`);
      await load(section);
      // 100'den az yorumda sayaç yeniden yüklenen listeden gelir.
    } catch {
      button.disabled = false;
      showToast("Yorum silinemedi. Tekrar dene.", "error");
    }
  });

  document.addEventListener("submit", async (event) => {
    const form = event.target.closest("[data-comment-form]");
    if (!form) return;
    event.preventDefault();
    const button = form.querySelector("button");
    if (button.disabled) return;
    button.disabled = true;
    try {
      const response = await fetch(`/api/polls/${url(form.dataset.commentForm)}/comments`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ body: form.elements.body.value }),
      });
      const result = await response.json();
      if (!response.ok) {
        showToast(typeof result.detail === "string" ? result.detail : "Yorum gönderilemedi.", "error");
        if (response.status !== 409) {
          button.disabled = false;
          return;
        }
      }
      await load(form.closest("[data-comments]"));
    } catch {
      button.disabled = false;
      showToast("Yorum gönderilemedi. Tekrar dene.", "error");
    }
  });
})();
