// Sayfa yenilemeden oylama ve pastel sonuç barları.
// Sonuç modu işaretlemesi templates/_poll_card.html ile aynı tutulmalıdır.
(() => {
  "use strict";

  const { showToast } = window.Kararsizim;
  const NETWORK_ERROR = "Oyun gönderilemedi. Tekrar dene.";

  function element(tag, className, text) {
    const node = document.createElement(tag);
    node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function resultOption(choice, selected) {
    const option = element("div", "option option--result" + (selected ? " option--selected" : ""));
    const bar = element("span", "option__bar");
    bar.dataset.width = `${choice.percentage}%`;
    const value = element("span", "option__value");
    if (selected) {
      const check = element("span", "option__check", "✓");
      check.setAttribute("aria-hidden", "true");
      value.append(check, element("span", "visually-hidden", "Senin oyun"));
    }
    value.append(element("span", "option__percent", `%${Math.round(choice.percentage)}`));
    option.append(bar, element("span", "option__text", choice.text), value);
    return option;
  }

  function showResults(card, result) {
    const list = card.querySelector(".poll__options");
    list.replaceChildren(
      ...result.choices.map((choice) => {
        const item = document.createElement("li");
        item.append(resultOption(choice, choice.id === result.selected_choice_id));
        return item;
      })
    );
    card.classList.add("poll--voted");
    card.querySelector(".poll__total").textContent = `${result.total_votes} oy`;

    // Barlar önce 0 genişlikte çizilsin ki CSS geçişi animasyonla dolsun.
    void list.offsetWidth;
    list.querySelectorAll(".option__bar").forEach((bar) => {
      bar.style.width = bar.dataset.width;
    });
    list.focus({ preventScroll: true }); // Tıklanan buton kaldırıldı; odak kartta kalsın.
  }

  async function vote(card, button) {
    const buttons = [...card.querySelectorAll("button.option")];
    const setBusy = (busy) => {
      buttons.forEach((b) => (b.disabled = busy));
      button.classList.toggle("option--loading", busy);
    };
    setBusy(true);

    let response;
    let body;
    try {
      response = await fetch(`/api/polls/${encodeURIComponent(card.dataset.pollId)}/vote`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ choice_id: button.dataset.choiceId }),
      });
      body = await response.json();
    } catch {
      setBusy(false);
      showToast(NETWORK_ERROR, "error");
      return;
    }

    if (response.ok) {
      showResults(card, body);
      return;
    }

    showToast(typeof body.detail === "string" ? body.detail : NETWORK_ERROR, "error");
    if (response.status === 409) {
      // Başka sekmede oy verilmiş: güncel sonuçları göstermek için sayfayı yenile.
      setTimeout(() => window.location.reload(), 1500);
    } else if (response.status === 410) {
      setTimeout(() => window.location.reload(), 1500);
    } else if (response.status === 404) {
      card.remove();
    } else {
      setBusy(false);
    }
  }

  // Olay devri: "Daha fazla göster" ile eklenen kartlar için de çalışır.
  document.addEventListener("click", (event) => {
    const button = event.target.closest("button.option");
    if (!button || button.disabled) return;
    vote(button.closest(".poll"), button);
  });
})();
