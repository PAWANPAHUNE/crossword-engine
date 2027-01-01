// Shared pieces. All text from data files goes through h() or s(), which only ever set text, never HTML.
export const READERS = {
  sports_fan: { name: "Sports fan", short: "Sports", ink: "c", limit: 3, reads: "sports", topic: "sports" },
  entertainment_fan: { name: "Entertainment fan", short: "Entertainment", ink: "m", limit: 4, reads: "films, music and celebrities", topic: "entertainment" },
  current_affairs_fan: { name: "Current affairs fan", short: "Current affairs", ink: "y", limit: 6, reads: "politics, business and tech", topic: "current_affairs" },
};
export const IDS = Object.keys(READERS);
export const TOPICS = { sports: "Sports", entertainment: "Entertainment", current_affairs: "Current affairs", other: "Other" };
export const inBand = n => n === 5 || n === 6;
export const distance = n => Math.max(5 - n, n - 6, 0);

function make(el, attrs, children) {
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value == null || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key.startsWith("--")) el.style.setProperty(key, value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat(Infinity).filter(x => x != null && x !== false));
  return el;
}
export const h = (tag, attrs, ...children) => make(document.createElement(tag), attrs, children);
export const s = (tag, attrs, ...children) => make(document.createElementNS("http://www.w3.org/2000/svg", tag), attrs, children);

export const icon = name => s("svg", { class: "icon", viewBox: "0 0 24 24", "aria-hidden": "true" }, s("path", { d: {
  yes: "M5 13l4.5 4.5L19 7", no: "M6 6l12 12M18 6L6 18", play: "M8 5l11 7-11 7z", pause: "M8 5v14M16 5v14",
  back: "M15 5l-7 7 7 7", next: "M9 5l7 7-7 7", erase: "M21 5H9l-6 7 6 7h12zM12 9.5l5 5M17 9.5l-5 5", out: "M8 16L18 6M10 6h8v8",
  sun: "M12 8a4 4 0 100 8 4 4 0 000-8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6L19 19M5 19l1.4-1.4M17.6 6.4L19 5",
  moon: "M20 14.5A8.5 8.5 0 019.5 4a8.5 8.5 0 1010.5 10.5z",
}[name] }));

// Article addresses come from data; only web links become links.
export const source = ({ title, url }) => /^https?:\/\//i.test(url)
  ? h("a", { class: "source", href: url, target: "_blank", rel: "noopener noreferrer" }, title, icon("out"))
  : h("span", { class: "source" }, title);

export const day = iso => new Date(iso + "T00:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
export const label = id => id.replace(/^final-/, "Final ").replace(/^round-/, "Round ").replace(/^practice-.*/, "Practice puzzle");
export const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
export const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

const files = new Map();
export function load(name) {
  if (!files.has(name)) files.set(name, fetch(`data/${name}.json`, { cache: "no-cache" }).then(r => {
    if (!r.ok) throw new Error(`data/${name}.json could not be loaded (${r.status})`);
    return r.json();
  }).catch(error => { files.delete(name); throw error; }));
  return files.get(name);
}

// A puzzle as squares: which squares exist, their numbers, and the squares of each word.
export function squares(puzzle) {
  const cells = new Map(), words = new Map();
  for (const w of puzzle.words) {
    const keys = Array.from({ length: w.answer?.length ?? w.length }, (_, i) =>
      w.direction === "down" ? `${w.row + i},${w.col}` : `${w.row},${w.col + i}`);
    words.set(w.id, { ...w, keys });
    keys.forEach((key, i) => {
      const cell = cells.get(key) || { key, row: +key.split(",")[0], col: +key.split(",")[1], words: [] };
      if (w.answer) cell.letter = w.answer[i];
      if (i === 0) cell.number = parseInt(w.id, 10);
      cell.words.push(w.id);
      cells.set(key, cell);
    });
  }
  return { cells: new Map([...cells].sort(([, a], [, b]) => a.row - b.row || a.col - b.col)), words };
}

// What a reader saw and did, turn by turn, rebuilt from the attempts in the checked puzzle file.
export function replay(grid, play) {
  const letters = new Map(), solved = [];
  let streak = 0;
  return play.attempts.map(({ word, guess }) => {
    const w = grid.words.get(word), before = w.keys.map(k => letters.get(k) || "");
    const correct = guess === w.answer;
    streak = correct ? 0 : streak + 1;
    if (correct) { solved.push(word); w.keys.forEach((k, i) => letters.set(k, w.answer[i])); }
    return { word, guess, before, correct, streak, solved: [...solved], letters: new Map(letters) };
  });
}
export const solvedBy = (grid, play) => replay(grid, play).at(-1)?.solved || [];

// The printed grid. Each reader's solved words are one ink; the inks mix where readers agree.
// layers: [{ink, words, off}], off = words away from the target, drawn as a plate out of register.
const PULL = { c: [-1, -.55], m: [1, -.35], y: [-.1, 1] };
export function plate(grid, { layers = [], letters, mark, title, motion = false }) {
  const inked = layers.map(l => ({ ...l, keys: new Set(l.words.flatMap(id => grid.words.get(id)?.keys || [])) }));
  const at = ({ row, col }) => ({ x: (col - 1) * 10, y: (row - 1) * 10 });
  const marked = new Set(mark ? grid.words.get(mark)?.keys : []);
  return s("svg", { class: "plate" + (motion ? " printing" : ""), viewBox: "-3.5 -3.5 97 97", role: "img", "aria-label": title },
    s("g", { class: "blank" }, [...grid.cells.values()].map(c => s("rect", { ...at(c), width: 10, height: 10 }))),
    inked.map(({ ink, keys, off = 0 }, i) => s("g", {
      class: `ink ${ink}`, "--dx": `${PULL[ink][0] * Math.min(off, 3)}px`, "--dy": `${PULL[ink][1] * Math.min(off, 3)}px`,
      "--fx": `${PULL[ink][0] * 9}px`, "--fy": `${PULL[ink][1] * 9}px`, "--wait": `${i * 260}ms`,
    }, [...keys].map(k => s("rect", { ...at(grid.cells.get(k)), width: 10, height: 10 })))),
    s("g", { class: "lines" }, [...grid.cells.values()].map(c => s("rect", { ...at(c), width: 10, height: 10 }))),
    [...grid.cells.values()].map(c => {
      const { x, y } = at(c), n = Math.min(inked.filter(l => l.keys.has(c.key)).length, 2);
      const letter = letters ? letters.get(c.key) : c.letter;
      return s("g", { class: `n${n}` },
        c.number && s("text", { class: "num", x: x + .8, y: y + 2.9 }, c.number),
        letter && s("text", { class: "let", x: x + 5.2, y: y + 8 }, letter));
    }),
    marked.size > 0 && s("g", { class: "mark" }, (() => {
      const all = [...marked].map(k => at(grid.cells.get(k)));
      const x = Math.min(...all.map(a => a.x)), y = Math.min(...all.map(a => a.y));
      return s("rect", { x, y, width: Math.max(...all.map(a => a.x)) - x + 10, height: Math.max(...all.map(a => a.y)) - y + 10 });
    })()));
}

// Eight patches, one per word, with the 5 to 6 target bracketed: the strip a printer uses to check ink.
export function strip(ink, count, { name, note } = {}) {
  return h("div", { class: `strip ${ink}` },
    h("div", { class: "strip-top" }, h("span", {}, name), h("span", { class: "strip-count" }, `${count} of 8`, note && h("small", {}, note))),
    h("div", { class: "patches", "aria-hidden": "true" }, Array.from({ length: 8 }, (_, i) => h("i", { class: i < count ? "on" : null }))),
    h("div", { class: "target", "aria-hidden": "true" }));
}

// The four blocks across the top of a page: three inks and the visitor's black.
export const inkbar = blocks => h("div", { class: `inkbar n${blocks.length}` }, blocks.map(({ ink, name, short, text, href, current }) =>
  h(href ? "a" : "div", { class: ink, href, "aria-current": current ? "true" : null },
    h("b", {}, h("span", { class: "long" }, name), h("span", { class: "brief" }, short || name)), h("span", { class: "say" }, text))));

export const picker = (name, options, current, pick) => h("div", { class: "picker", role: "group", "aria-label": name },
  options.map(([value, main, sub]) => h("button", { type: "button", "aria-pressed": String(value === current), onclick: () => pick(value) },
    main, sub && h("small", {}, sub))));

const tip = document.getElementById("tip");
export function tipped(el, lines) {
  const show = () => {
    const box = el.getBoundingClientRect();
    tip.replaceChildren(...lines.map((line, i) => h(i ? "span" : "b", {}, line)));
    tip.hidden = false;
    const half = tip.offsetWidth / 2;
    tip.style.left = `${Math.min(Math.max(box.left + box.width / 2, half + 8), innerWidth - half - 8)}px`;
    tip.style.top = `${box.top > tip.offsetHeight + 12 ? box.top - tip.offsetHeight - 8 : box.bottom + 8}px`;
  };
  const hide = () => { tip.hidden = true; };
  for (const [type, run] of [["pointerenter", show], ["focus", show], ["pointerleave", hide], ["blur", hide]]) el.addEventListener(type, run);
  el.addEventListener("keydown", e => { if (e.key === "Escape") hide(); });
  return el;
}
export const hideTip = () => { tip.hidden = true; };

export const empty = (title, text, command) => h("div", { class: "empty" }, h("h2", {}, title), h("p", {}, text), command && h("pre", {}, command));
