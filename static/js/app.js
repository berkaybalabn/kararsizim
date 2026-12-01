// Genel arayüz etkileşimleri: toast bildirimleri ve "Daha fazla göster".
(() => {
  "use strict";

  const toastArea = document.getElementById("toast-area");

  function showToast(message, type = "info") {
    const toast = document.createElement("div");
    toast.className = `toast toast--${type}`;
    toast.textContent = message;
    toastArea.append(toast);
    setTimeout(() => toast.remove(), 4000);
  }

  window.Kararsizim = { showToast };

  // Olay devri: sonradan eklenen butonlar için de çalışır.
  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-load-more]");
    if (!button || button.disabled) return;

    const label = button.textContent;
    button.disabled = true;
    button.textContent = "Yükleniyor…";
    try {
      const response = await fetch(button.dataset.loadMore);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      // Sunucunun Jinja2 ile (auto-escape açık) ürettiği HTML parçası.
      const fragment = document.createRange().createContextualFragment(await response.text());
      button.replaceWith(fragment);
    } catch {
      button.disabled = false;
      button.textContent = label;
      showToast("Anketler yüklenemedi. Tekrar dene.", "error");
    }
  });
})();
