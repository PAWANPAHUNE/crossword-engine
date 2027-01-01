import { READERS, IDS, h, icon, load, squares, replay, plate, strip, inkbar, picker, day, label, plural, inBand, empty, TOPICS } from "./lib.js";

export default async function watch({ index, rest, onleave }) {
  const all = [...index.finals, ...index.rounds];
  if (!all.length) return h("div", { class: "page" }, h("h1", {}, "No games to watch yet"),
    empty("Nothing played", "Each game appears here after the rounds or the final run.", "python3 -m engine rounds\npython3 -m engine site"));
  const id = all.includes(rest[0]) ? rest[0] : all[0], who = READERS[rest[1]] ? rest[1] : IDS[0], reader = READERS[who];
  const [puzzle, trace] = await Promise.all([load(id), index.traces.includes(id) ? load(`${id}.trace`) : null]);
  const grid = squares(puzzle), one = puzzle.plays.find(p => p.persona === who), turns = replay(grid, one);
  let now = 0, timer = null;

  const sheet = h("div", { class: "sheet" }), slip = h("div", { class: "slip" }), toggle = h("button", { type: "button", class: "main", onclick: () => timer ? stop() : start() });
  const range = h("input", { type: "range", min: 0, max: turns.length, value: 0, "aria-label": "Turn", oninput: () => { stop(); show(+range.value); } });
  const said = h("p", { class: "sr", role: "status" });
  const rows = turns.map((t, i) => h("li", {}, h("button", { type: "button", onclick: () => { stop(); show(i + 1); } },
    h("b", {}, t.word), h("span", {}, t.guess || "no idea"), t.correct ? icon("yes") : icon("no"), h("span", { class: "sr" }, t.correct ? "right" : "miss"))));

  const misses = n => h("div", { class: "misses" },
    h("span", {}, `Misses in a row: ${n} of ${reader.limit}`),
    h("div", { "aria-hidden": "true" }, Array.from({ length: reader.limit }, (_, i) => h("i", { class: i < n ? "on" : null }, i < n && icon("no")))));

  function show(n) {
    now = n;
    const t = turns[n - 1], end = n === turns.length;
    sheet.replaceChildren(plate(grid, { layers: [{ ink: reader.ink, words: t?.solved || [] }], letters: t?.letters || new Map(), mark: t?.word,
      title: `${reader.name} after turn ${n}: ${t?.solved.join(", ") || "nothing"} solved` }));
    if (!t) slip.replaceChildren(h("h1", {}, `${reader.name}, before the first guess`),
      h("p", { class: "clue" }, `Reads every article on ${reader.reads}. For all other news it sees only the headlines. It stops after ${reader.limit} misses in a row.`), misses(0));
    else {
      const w = grid.words.get(t.word), shown = t.guess ? [...t.guess] : w.keys.map(() => "");
      slip.replaceChildren(h("h1", {}, `${t.word}: ${t.correct ? "right" : t.guess ? "wrong" : "no idea"}`),
        h("p", { class: "clue" }, w.clue, h("span", { class: "len" }, ` (${w.answer.length})`)),
        h("dl", { class: "guess" },
          h("div", {}, h("dt", {}, "It saw"), h("dd", { class: "boxes", "aria-label": t.before.map(c => c || "blank").join(" ") }, t.before.map(c => h("i", {}, c)))),
          h("div", {}, h("dt", {}, "It wrote"), h("dd", { class: `boxes ${t.correct ? "right" : "miss"}`, "aria-label": t.guess || "nothing" }, shown.map(c => h("i", {}, c))))),
        misses(t.streak),
        end ? h("p", { class: "verdict" }, one.gave_up ? `Gave up with ${plural(one.words_solved, "word")} solved. ` : `No word left to try. ${plural(one.words_solved, "word")} solved. `,
          inBand(one.words_solved) ? "That is on target." : one.words_solved < 5 ? "Too hard: the target is 5 or 6." : "Too easy: the target is 5 or 6.") : "");
      said.textContent = `Turn ${n}. ${t.word}, ${t.guess || "no idea"}, ${t.correct ? "right" : "miss"}.`;
    }
    range.value = n;
    range.setAttribute("aria-valuetext", n ? `Turn ${n} of ${turns.length}` : "Before the first guess");
    rows.forEach((li, i) => { li.className = i + 1 === n ? "now" : i < n ? "past" : ""; });
    if (end) stop();
  }
  function stop() { clearInterval(timer); timer = null; toggle.replaceChildren(icon("play"), now === turns.length ? "Play again" : "Play"); }
  function start() {
    show(now === turns.length ? 0 : now + 1);
    if (now < turns.length) timer = setInterval(() => show(now + 1), 1500);
    toggle.replaceChildren(icon("pause"), "Pause");
  }
  onleave(() => clearInterval(timer));
  stop(); show(0);

  const guess = trace?.predicted_solves?.[who];
  const own = puzzle.words.filter(w => w.topic === reader.topic).length;
  return h("div", { class: `flood ${reader.ink}` },
    inkbar(IDS.map(p => ({ ...READERS[p], current: p === who, href: `#/watch/${id}/${p}`, text: `Stops after ${READERS[p].limit} misses` }))),
    h("div", { class: "page watch" },
      h("div", { class: "stage" }, sheet,
        h("div", { class: "controls" }, toggle,
          h("button", { type: "button", "aria-label": "Back one turn", onclick: () => { stop(); show(Math.max(0, now - 1)); } }, icon("back")),
          h("button", { type: "button", "aria-label": "Forward one turn", onclick: () => { stop(); show(Math.min(turns.length, now + 1)); } }, icon("next")), range)),
      h("div", { class: "side" }, slip, said, h("ol", { class: "turns", "aria-label": "All turns" }, rows)),
      h("div", { class: "facts" },
        h("div", {}, h("h2", {}, "What it read"), h("p", {}, `Full articles on ${reader.reads}. Headlines only for the rest. ${own} of the 8 words in this puzzle ${own === 1 ? "comes" : "come"} from ${TOPICS[reader.topic].toLowerCase()} news.`),
          h("p", {}, "It is not told which articles the puzzle used, and it never sees the answers.")),
        h("div", {}, h("h2", {}, "Result"), strip(reader.ink, one.words_solved, { name: "Solved", note: one.gave_up && "gave up" }),
          guess != null && h("p", {}, `The maker expected ${guess.toFixed(1)}.`)),
        h("div", {}, h("h2", {}, "Another game"), picker("Game", all.map(p => [p, label(p)]), id, p => { location.hash = `#/watch/${p}/${who}`; }),
          h("p", {}, `News of ${day(puzzle.news_date)}.`)))));
}
