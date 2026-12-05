// Tema, sayfa çizilmeden uygulanır (açık temada parlama olmasın). Varsayılan: açık.
(() => {
  "use strict";

  const root = document.documentElement;
  try {
    if (localStorage.getItem("tema") === "koyu") root.dataset.theme = "dark";
  } catch {}

  document.addEventListener("click", (event) => {
    if (!event.target.closest("#theme-toggle")) return;
    const dark = root.dataset.theme !== "dark";
    if (dark) root.dataset.theme = "dark";
    else delete root.dataset.theme;
    try {
      localStorage.setItem("tema", dark ? "koyu" : "acik");
    } catch {}
  });
})();
