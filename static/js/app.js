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

  // Okunmamış bildirim sayısı yalnızca sayfa açılışında sorulur (sürekli yoklama yok).
  const badge = document.getElementById("notification-count");
  if (badge && window.location.pathname !== "/bildirimler") {
    fetch("/api/notifications/count", { cache: "no-store" })
      .then((response) => (response.ok ? response.json() : { unread: 0 }))
      .then(({ unread }) => {
        if (!unread) return;
        badge.textContent = unread > 9 ? "9+" : unread;
        badge.hidden = false;
      })
      .catch(() => {});
  }

  // ---------------------------------------------------------- Türkçe form uyarıları
  function warningFor(field) {
    const label = field.closest(".field")?.querySelector(".field__label")?.textContent.trim();
    const name = field.name === "choices" ? field.getAttribute("aria-label") : label || "Bu alan";
    const { validity } = field;
    if (validity.valueMissing) return `${name} boş bırakılamaz.`;
    if (validity.typeMismatch) return "Geçerli bir e-posta adresi girin.";
    if (validity.tooShort) return `${name} en az ${field.minLength} karakter olmalı.`;
    if (validity.patternMismatch) return field.title;
    return `${name} geçerli değil.`;
  }

  // Tarayıcının kendi (dili değişken) balonu yerine ilk hatalı alan için toast gösterilir.
  let warned = false;
  document.addEventListener(
    "invalid",
    (event) => {
      event.preventDefault();
      if (warned) return;
      warned = true;
      setTimeout(() => (warned = false), 0);
      event.target.focus();
      showToast(warningFor(event.target), "error");
    },
    true // "invalid" olayı yukarı kabarmaz.
  );

  // ---------------------------------------------------------- Çift gönderimi önleme
  document.addEventListener("submit", (event) => {
    const form = event.target.closest("form[data-loading]");
    if (!form) return;
    const button = form.querySelector("button[type=submit]");
    if (button.disabled) {
      event.preventDefault();
      return;
    }
    button.dataset.label = button.textContent;
    button.textContent = form.dataset.loading;
    button.disabled = true;
  });

  // Geri tuşuyla önbellekten dönülen sayfada buton kilitli kalmasın.
  window.addEventListener("pageshow", () => {
    document.querySelectorAll("button[data-label]").forEach((button) => {
      button.textContent = button.dataset.label;
      button.disabled = false;
    });
  });

  // ---------------------------------------------------------- Anket silme
  const dialog = document.getElementById("delete-dialog");
  let pendingDelete = null;

  async function deletePoll(card) {
    const button = card.querySelector("[data-delete-poll]");
    button.disabled = true;
    button.textContent = "Siliniyor…";
    try {
      const response = await fetch(`/api/polls/${encodeURIComponent(card.dataset.pollId)}`, {
        method: "DELETE",
      });
      if (!response.ok && response.status !== 404) {
        const body = await response.json();
        throw new Error(body.detail);
      }
      card.remove();
      showToast("Anket silindi.", "success");
      // Ekranda anket kalmadıysa boş durumu veya sonraki sayfayı sunucudan al.
      if (!document.querySelector(".poll")) setTimeout(() => window.location.reload(), 800);
    } catch (error) {
      button.disabled = false;
      button.textContent = "Sil";
      showToast(error.message || "Anket silinemedi. Tekrar dene.", "error");
    }
  }

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-delete-poll]");
    if (!button || !dialog) return;
    pendingDelete = button.closest(".poll");
    dialog.returnValue = "";
    dialog.showModal();
  });

  dialog?.addEventListener("close", () => {
    if (dialog.returnValue === "confirm" && pendingDelete) deletePoll(pendingDelete);
    pendingDelete = null;
  });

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
