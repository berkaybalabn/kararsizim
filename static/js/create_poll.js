// Dinamik seçenek ekleme/çıkarma (min 2, max 5) ve soru karakter sayacı.
(() => {
  "use strict";

  const MIN = 2;
  const MAX = 5;

  const list = document.getElementById("choice-list");
  const addButton = document.getElementById("add-choice");
  const template = document.getElementById("choice-template");
  const question = document.querySelector("#poll-form textarea[name=question]");
  const counter = document.getElementById("question-count");

  // Numaraları, zorunlulukları ve buton durumlarını satır sayısına göre günceller.
  function refresh() {
    const rows = [...list.children];
    rows.forEach((row, index) => {
      const number = index + 1;
      const input = row.querySelector("input");
      const remove = row.querySelector("button");
      input.placeholder = `${number}. seçenek`;
      input.setAttribute("aria-label", `${number}. seçenek`);
      input.required = number <= MIN;
      remove.setAttribute("aria-label", `${number}. seçeneği sil`);
      remove.disabled = rows.length <= MIN;
    });
    addButton.disabled = rows.length >= MAX;
  }

  addButton.addEventListener("click", () => {
    if (list.children.length >= MAX) return;
    list.append(template.content.cloneNode(true));
    refresh();
    list.lastElementChild.querySelector("input").focus();
  });

  list.addEventListener("click", (event) => {
    const remove = event.target.closest(".choice-row__remove");
    if (!remove || list.children.length <= MIN) return;
    const row = remove.closest("li");
    const neighbour = row.nextElementSibling || row.previousElementSibling;
    row.remove();
    refresh();
    neighbour.querySelector("input").focus();
  });

  function updateCounter() {
    counter.textContent = `${question.value.length}/${question.maxLength}`;
  }

  question.addEventListener("input", updateCounter);
  updateCounter();
  refresh();
})();
