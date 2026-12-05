// Paylaşma, emoji tepkisi ve günün anketi. Olay devri: sonradan yüklenen kartlarda da çalışır.
(() => {
  "use strict";

  const { showToast } = window.Kararsizim;

  async function post(url, body) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "İşlem başarısız.");
    return result;
  }

  async function share(button) {
    const url = new URL(button.dataset.share, window.location.origin).href;
    try {
      if (navigator.share) await navigator.share({ title: button.dataset.title, url });
      else {
        await navigator.clipboard.writeText(url);
        showToast("Bağlantı kopyalandı.", "success");
      }
    } catch (error) {
      if (error.name !== "AbortError") window.prompt("Bağlantıyı kopyala:", url);
    }
  }

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-share], [data-reaction], [data-feature]");
    if (!button || button.disabled) return;
    if (button.dataset.share) return share(button);

    const card = button.closest(".poll");
    const base = `/api/polls/${encodeURIComponent(card.dataset.pollId)}`;
    button.disabled = true;
    try {
      if (button.dataset.reaction) {
        const result = await post(`${base}/reaction`, { emoji: button.dataset.reaction });
        card.querySelectorAll("[data-reaction]").forEach((item) => {
          item.setAttribute("aria-pressed", String(item.dataset.reaction === result.mine));
          item.querySelector("span").textContent = result.counts[item.dataset.reaction] || "";
        });
      } else {
        await post(`${base}/feature`);
        window.location.reload();
      }
    } catch (error) {
      showToast(error.message, "error");
    }
    button.disabled = false;
  });
})();
