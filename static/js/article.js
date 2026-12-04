// Karakter sayacı ve büyük görsel uyarısı (asıl denetim sunucudadır).
(() => {
  "use strict";

  const body = document.querySelector("textarea[name=body]");
  const count = document.getElementById("body-count");
  const update = () => (count.textContent = `${body.value.length} / 5000`);
  body.addEventListener("input", update);
  update();

  document.querySelector("input[name=image]").addEventListener("change", (event) => {
    const [file] = event.target.files;
    if (file && file.size > 4 * 1024 * 1024) {
      event.target.value = "";
      window.Kararsizim.showToast("Görsel en fazla 4 MB olabilir.", "error");
    }
  });
})();
