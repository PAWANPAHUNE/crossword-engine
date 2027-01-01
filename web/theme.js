// Runs before the page is drawn, so the wrong theme never flashes.
let saved = null;
try { saved = localStorage.getItem("overprint:theme"); } catch { /* storage can be blocked */ }
document.documentElement.dataset.theme = saved || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
