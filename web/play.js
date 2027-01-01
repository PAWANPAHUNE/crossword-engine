import { READERS, IDS, TOPICS, h, icon, load, squares, solvedBy, distance, plate, strip, inkbar, picker, source, day, label, plural, calm, empty } from "./lib.js";

const STEP = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] };
const KEYS = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"];

export default async function play({ index, rest }) {
  if (!index.finals.length) return h("div", { class: "page" }, h("h1", {}, "The puzzles are not printed yet"),
    empty("Nothing to play", "The three final puzzles appear here after the final run.", "python3 -m engine finals\npython3 -m engine site"));
  const puzzles = await Promise.all(index.finals.map(load));
  const puzzle = puzzles[Math.max(0, index.finals.indexOf(rest[0]))];
  const grid = squares(puzzle), key = `overprint:${puzzle.puzzle_id}:${puzzle.grid.join("")}`;
  const order = [...puzzle.words].sort((a, b) => a.direction.localeCompare(b.direction) || parseInt(a.id) - parseInt(b.id)).map(w => w.id);

  const fresh = () => ({ letters: {}, solved: [], revealed: [], done: false });
  let game = fresh(), wrong = new Set(), word = order[0], cell = grid.words.get(word).keys[0], sure = false;
  try { game = { ...game, ...JSON.parse(localStorage.getItem(key)) }; } catch { /* no saved game */ }
  const save = () => { try { localStorage.setItem(key, JSON.stringify(game)); } catch { /* storage can be blocked */ } };
  const settled = id => game.solved.includes(id) || game.revealed.includes(id);
  const locked = k => grid.cells.get(k).words.some(settled);

  const bar = h("div"), board = h("div", { class: "board", role: "group", "aria-label": "Crossword grid. Type letters; arrow keys move; Space turns; Enter goes to the next clue." });
  const clue = h("div", { class: "clue-now" }), say = h("p", { class: "say-now", role: "status" }), lists = h("div", { class: "clues" });
  const actions = h("div", { class: "actions" }), result = h("section", { class: "result", tabindex: "-1" });

  const tiles = new Map([...grid.cells.values()].map(c => {
    const el = h("button", { type: "button", class: "tile", "--r": c.row, "--c": c.col, onclick: () => tap(c.key) },
      c.number && h("sup", {}, c.number), h("span"));
    return [c.key, el];
  }));
  board.append(...tiles.values());
  board.addEventListener("keydown", press);

  function go(id, k, focus = true) {
    word = id; cell = k; sure = false;
    draw();
    if (!focus) return;
    tiles.get(k).focus({ preventScroll: true });
    // On a phone, bring clue, grid and letter keys into view together.
    if (keyboard.offsetHeight && keyboard.getBoundingClientRect().bottom > innerHeight) clue.scrollIntoView({ behavior: calm() ? "auto" : "smooth" });
  }
  const begin = id => { const keys = grid.words.get(id).keys; go(id, keys.find(k => !game.letters[k]) || keys[0]); };
  function tap(k) {
    const ids = grid.cells.get(k).words;
    go(k === cell && ids.length > 1 ? ids.find(id => id !== word) : ids.includes(word) ? word : ids[0], k);
  }
  function nextWord(back) {
    const open = order.filter(id => !settled(id) || id === word), i = open.indexOf(word);
    begin(open[(i + (back ? -1 : 1) + open.length) % open.length]);
  }
  function type(letter) {
    if (game.done) return;
    const keys = grid.words.get(word).keys, i = keys.indexOf(cell);
    if (!locked(cell)) { game.letters[cell] = letter; wrong.delete(cell); }
    save();
    go(word, keys.slice(i + 1).find(k => !locked(k)) || cell);
    const all = [...grid.cells.values()];
    if (all.every(c => game.letters[c.key] === c.letter)) check();
    else if (all.every(c => game.letters[c.key])) say.textContent = "Every square is full. Check to see what is right.";
  }
  function erase() {
    if (game.done) return;
    const keys = grid.words.get(word).keys;
    if (!game.letters[cell] || locked(cell)) cell = keys[Math.max(0, keys.indexOf(cell) - 1)];
    if (!locked(cell)) { delete game.letters[cell]; wrong.delete(cell); }
    save(); go(word, cell);
  }
  function press(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (/^[a-z]$/i.test(e.key)) type(e.key.toUpperCase());
    else if (e.key === "Backspace" || e.key === "Delete") erase();
    else if (e.key === "Enter") nextWord(e.shiftKey);
    else if (e.key === " ") { const ids = grid.cells.get(cell).words; go(ids.find(id => id !== word) || word, cell); }
    else if (STEP[e.key]) {
      const [dr, dc] = STEP[e.key];
      let { row, col } = grid.cells.get(cell);
      do { row += dr; col += dc; } while (row > 0 && row < 10 && col > 0 && col < 10 && !grid.cells.has(`${row},${col}`));
      const to = grid.cells.get(`${row},${col}`);
      if (to) go(to.words.find(id => grid.words.get(id).direction === (dr ? "down" : "across")) || to.words[0], to.key);
    } else return;
    e.preventDefault();
  }

  function check() {
    const before = game.solved.length;
    wrong = new Set([...grid.cells.values()].filter(c => game.letters[c.key] && game.letters[c.key] !== c.letter).map(c => c.key));
    for (const w of grid.words.values()) if (!settled(w.id) && w.keys.every((k, i) => game.letters[k] === w.answer[i])) game.solved.push(w.id);
    const found = game.solved.length - before;
    say.textContent = [found ? `${plural(found, "word")} right.` : "", wrong.size ? `${plural(wrong.size, "letter")} wrong.` : "",
      !found && !wrong.size ? "No mistakes so far, and no new finished word." : ""].filter(Boolean).join(" ");
    settle();
  }
  function reveal() {
    const w = grid.words.get(word);
    w.keys.forEach((k, i) => { game.letters[k] = w.answer[i]; wrong.delete(k); });
    game.revealed.push(word);
    // Filling this word can finish a word that crosses it; the other letters were the visitor's own.
    for (const o of grid.words.values()) if (!settled(o.id) && o.keys.every((k, i) => game.letters[k] === o.answer[i])) game.solved.push(o.id);
    say.textContent = `${w.id} is ${w.answer}. A revealed word does not count as solved.`;
    settle();
  }
  function settle() {
    if (order.every(settled)) return finish();
    save(); draw();
  }
  function finish() {
    game.done = true; wrong.clear(); save(); draw(true);
    result.focus({ preventScroll: true });
    result.scrollIntoView({ behavior: calm() ? "auto" : "smooth" });
  }
  function restart() {
    game = fresh(); wrong.clear(); say.textContent = ""; save(); begin(order[0]); scrollTo(0, 0);
  }

  function draw(motion = false) {
    const active = new Set(grid.words.get(word).keys);
    for (const [k, el] of tiles) {
      const c = grid.cells.get(k), letter = game.letters[k] || "", mine = c.words.some(id => game.solved.includes(id));
      el.className = ["tile", active.has(k) && "in-word", k === cell && "here", mine ? "solved" : locked(k) && "shown", wrong.has(k) && "wrong"].filter(Boolean).join(" ");
      el.lastChild.textContent = letter;
      el.tabIndex = k === cell ? 0 : -1;
      el.setAttribute("aria-label", `${letter || "Empty"}${wrong.has(k) ? ", wrong" : ""}. ${word === c.words[0] || c.words.length < 2 ? c.words.join(" and ") : [...c.words].reverse().join(" and ")}, row ${c.row}, column ${c.col}`);
    }
    const w = grid.words.get(word);
    clue.replaceChildren(h("button", { type: "button", "aria-label": "Previous clue", onclick: () => nextWord(true) }, icon("back")),
      h("p", {}, h("b", {}, w.id), " ", w.clue, h("span", { class: "len" }, ` (${w.answer.length})`)),
      h("button", { type: "button", "aria-label": "Next clue", onclick: () => nextWord() }, icon("next")));
    lists.replaceChildren(...["across", "down"].map(d => h("div", {}, h("h2", {}, d === "across" ? "Across" : "Down"),
      h("ul", {}, order.filter(id => grid.words.get(id).direction === d).map(id => {
        const o = grid.words.get(id), open = settled(id);
        return h("li", { class: id === word && !game.done ? "now" : null },
          h("button", { type: "button", "aria-current": id === word ? "true" : null, onclick: () => begin(id) },
            h("b", {}, parseInt(id)), h("span", {}, o.clue, h("span", { class: "len" }, ` (${o.answer.length})`))),
          open && h("p", { class: "found" }, h("b", {}, o.answer), source(o.source)));
      })))));
    const held = [...actions.children].indexOf(document.activeElement);
    actions.replaceChildren(...game.done ? [h("button", { type: "button", class: "main", onclick: restart }, "Start again")] : [
      h("button", { type: "button", class: "main", onclick: check, disabled: !Object.keys(game.letters).length }, "Check"),
      h("button", { type: "button", onclick: reveal, disabled: settled(word) }, `Reveal ${word}`),
      h("button", { type: "button", class: "plain", onclick: () => { if (sure) finish(); else { sure = true; draw(); } } },
        sure ? "Yes, show every answer" : "Stop and compare")]);
    // The buttons are new: a keyboard user stays on the same one, or goes to the grid when it can no longer be used.
    const same = actions.children[held];
    if (held >= 0) (same && !same.disabled ? same : tiles.get(cell)).focus({ preventScroll: true });
    bar.replaceChildren(inkbar([...IDS.map(p => ({ ...READERS[p], text: game.done ? `${of(p).words_solved} of 8${of(p).gave_up ? ", gave up" : ""}` : h("span", {}, "Sealed", h("span", { class: "wide" }, " until you finish")) })),
      { ink: "k", name: "You", text: `${game.solved.length} of 8` }]));
    result.hidden = !game.done;
    if (game.done) compare(motion);
  }
  const of = p => puzzle.plays.find(x => x.persona === p);

  function compare(motion) {
    const by = Object.fromEntries(IDS.map(p => [p, solvedBy(grid, of(p))]));
    const mine = game.solved.length, beaten = IDS.filter(p => by[p].length < mine).length, level = IDS.filter(p => by[p].length === mine).length;
    const line = beaten === 3 ? "You beat all three readers." : beaten ? `You beat ${beaten} of the three readers.` : level ? `You finished level with ${plural(level, "reader")}.` : "All three readers solved more than you.";
    const tick = yes => yes ? h("span", { class: "got" }, icon("yes"), h("span", { class: "sr" }, "solved")) : h("span", { class: "missed" }, h("span", { class: "sr" }, "not solved"));
    result.replaceChildren(h("h2", { class: "big" }, line),
      h("div", { class: "overprint" },
        h("figure", { class: "sheet" }, plate(grid, { motion, title: `Grid printed in three inks. ${IDS.map(p => `${READERS[p].name}: ${by[p].join(", ") || "nothing"}`).join(". ")}.`,
          layers: IDS.map(p => ({ ink: READERS[p].ink, words: by[p], off: distance(by[p].length) })) }),
          h("figcaption", {}, "Each reader prints the words they solved in their own ink. Where inks overlap, more than one reader got the word. A plate that sits out of line belongs to a reader who landed outside the target.")),
        h("div", { class: "strips" }, IDS.map(p => strip(READERS[p].ink, by[p].length, { name: READERS[p].name, note: of(p).gave_up && "gave up" })),
          strip("k", mine, { name: "You", note: game.revealed.length > 0 && `${game.revealed.length} revealed` }),
          h("p", { class: "note" }, "The bracket marks the target: the maker wants each reader to solve 5 or 6 words."),
          h("a", { class: "button", href: `#/watch/${puzzle.puzzle_id}` }, "Watch how they played"))),
      h("div", { class: "scroll" }, h("table", { class: "words" }, h("caption", { class: "sr" }, "Who solved which word"),
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Word and article"), IDS.map(p => h("th", { scope: "col", class: "who" }, h("i", { class: `dot ${READERS[p].ink}` }), h("span", {}, READERS[p].short))),
          h("th", { scope: "col", class: "who" }, h("i", { class: "dot k" }), h("span", {}, "You")))),
        h("tbody", {}, order.map(id => { const w = grid.words.get(id); return h("tr", {},
          h("th", { scope: "row" }, h("b", {}, w.answer), h("span", {}, w.clue), source(w.source)),
          IDS.map(p => h("td", {}, tick(by[p].includes(id)))), h("td", {}, tick(game.solved.includes(id)))); })))));
  }

  const keyboard = h("div", { class: "keys" }, KEYS.map((row, i) => h("div", {},
    [...row].map(letter => h("button", { type: "button", onclick: () => type(letter) }, letter)),
    i === 2 && h("button", { type: "button", class: "erase", "aria-label": "Erase", onclick: erase }, icon("erase")))));

  draw();
  return h("div", {}, bar, h("div", { class: "page play" },
    h("div", { class: "intro" }, h("h1", {}, "Three readers tried this puzzle. You are the fourth ink."),
      h("p", {}, "Every word comes from one day of news. Each reader knows one part of the paper well and only the headlines of the rest."),
      picker("Puzzle", puzzles.map(p => [p.puzzle_id, label(p.puzzle_id), day(p.news_date)]), puzzle.puzzle_id, id => { location.hash = `#/play/${id}`; })),
    h("div", { class: "desk" }, clue, h("div", { class: "sheet" }, board), keyboard, actions, say),
    lists), h("div", { class: "page" }, result));
}
