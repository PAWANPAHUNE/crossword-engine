import { h, load, icon, empty, hideTip } from "./lib.js";
import play from "./play.js";
import watch from "./watch.js";
import learning from "./learning.js";
import how from "./how.js";
import live from "./live.js";

const PAGES = { play: ["Play", play], watch: ["Watch", watch], learning: ["Learning", learning], how: ["How it works", how], live: ["Live", live] };
const main = document.getElementById("main");
let leave = () => {}, turn = 0, first = true;

async function show() {
  const [name, ...rest] = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  const [title, page] = PAGES[name] || PAGES.play, mine = ++turn;
  for (const a of document.querySelectorAll(".top nav a")) {
    if (a.hash === `#/${PAGES[name] ? name : "play"}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  document.title = `${title}: Overprint`;
  hideTip();
  const cleanups = [];
  let view;
  try {
    const index = await load("index").catch(() => null);
    document.querySelector(".sample").hidden = !index?.sample;
    view = await page({ index: index || { finals: [], rounds: [], traces: [], log: false, compare: false }, rest, onleave: f => cleanups.push(f) });
  } catch (error) {
    console.error(error);
    view = h("div", { class: "page" }, h("h1", {}, "This page could not be shown"), empty("A data file is missing or broken", error.message, "python3 -m engine site"));
  }
  if (mine !== turn) return cleanups.forEach(f => f());
  leave();
  leave = () => cleanups.forEach(f => f());
  const samePage = main.dataset.page === title;
  main.dataset.page = title;
  main.replaceChildren(view);
  if (!first && !samePage) { scrollTo(0, 0); main.focus({ preventScroll: true }); }
  first = false;
}

const button = document.querySelector(".theme"), root = document.documentElement;
function theme(next) {
  root.dataset.theme = next;
  button.replaceChildren(icon(next === "dark" ? "sun" : "moon"));
  button.setAttribute("aria-label", next === "dark" ? "Use the light theme" : "Use the dark theme");
}
theme(root.dataset.theme);
button.addEventListener("click", () => {
  theme(root.dataset.theme === "dark" ? "light" : "dark");
  try { localStorage.setItem("overprint:theme", root.dataset.theme); } catch { /* storage can be blocked */ }
});
// "#main" is the skip link, not a page.
addEventListener("hashchange", () => { if (location.hash !== "#main") show(); });
show();
