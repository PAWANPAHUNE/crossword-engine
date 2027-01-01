import { READERS, IDS, TOPICS, h, load, icon, picker, label, day, plural, squares, solvedBy, empty } from "./lib.js";

const STEPS = [
  ["Read one day of news", "Up to 12 articles each for sports, entertainment and current affairs, all published on that day."],
  ["Suggest words and clues", "Claude Opus 5.6 suggests answers from each topic. Every answer comes with an exact quote from its article and up to three clues: a plain definition, one that leans on the headline, one that needs a detail from the text."],
  ["Throw out the bad ones", "Code checks that the quote is real, the answer is in it and the clue does not give it away. Then a second model call checks that each clue is true, fair and has one answer."],
  ["Lay out many grids and choose", "Code builds many valid 9 by 9 grids. For each it predicts every reader's chance on every word, and keeps the grid most likely to put all three on 5 or 6."],
  ["Three readers play", "Claude Haiku 5.5 plays once as each reader, one guess at a time. It gets no tools, no memory and no answers. A missed word can be tried again only after a crossing word adds a letter."],
  ["Learn from the play", "The maker refits its predictions on every result so far, and rewrites its notes on clue writing. Then the next round starts."],
];
const CHOICES = [
  ["Predict each reader's score with a small statistical model", "Ask the language model how hard a word is", "A forecast built from a handful of numbers can be checked against what happened, and it learns from few games."],
  ["Lay out the grid with code", "Ask the language model to draw the grid", "Code can guarantee that all words connect and every crossing is a real word."],
  ["Never test a draft on the readers", "Try many drafts and keep the one that scores best", "That would hide whether the maker learned anything."],
  ["Compare the first and the trained maker on new days", "Point at the five rounds alone", "News differs from day to day, so a better round may only be an easier day."],
  ["Seal the reader off from the maker", "Let the two share notes or code", "The maker may learn only from how the readers play."],
];
const UNLIKE = [
  "It has every article it read open in front of it while it plays. People forget most of a paper by lunch.",
  "It already knows a great deal from its training, so a plain definition is easy for it even outside its topic. It is told to hold back what an ordinary reader would not know, but nobody can prove that it does.",
  "It sees letters as a written pattern, not a grid at a glance, and can slip when counting letters.",
  "It never gets bored, rushed or proud. It gives up only because a rule says so.",
  "One fan stands for all fans. Real readers of one section differ a lot from each other.",
];

export default async function how({ index, rest }) {
  const all = index.traces, id = all.includes(rest[0]) ? rest[0] : all[0];
  const inspect = id ? await inside(id, all) : empty("No puzzle to look inside yet", "After a run this part shows which words were thrown out, and why.", "python3 -m engine finals\npython3 -m engine site");
  return h("div", { class: "page how" }, h("h1", {}, "From one day of news to eight crossing words"),
    h("ol", { class: "steps" }, STEPS.map(([title, text]) => h("li", {}, h("h2", {}, title), h("p", {}, text)))),
    h("section", {}, inspect),
    h("section", {}, h("h2", {}, "Choices, and what was turned down"), h("div", { class: "choices" }, CHOICES.map(([yes, no, why]) =>
      h("div", {}, h("h3", {}, yes), h("p", {}, h("span", { class: "sr" }, "Turned down: "), h("s", {}, no)), h("p", {}, why)))),
      h("p", { class: "note" }, "One known shortcut: the forecast treats the eight words as independent. In a real crossword, solving one word helps with the next.")),
    h("section", {}, h("h2", {}, "Where these readers are not like you"), h("ul", { class: "unlike" }, UNLIKE.map(t => h("li", {}, t)))));
}

async function inside(id, all) {
  const [trace, puzzle] = await Promise.all([load(`${id}.trace`), load(id)]);
  const grid = squares(puzzle), by = Object.fromEntries(puzzle.plays.map(p => [p.persona, solvedBy(grid, p)]));
  const MODEL = /^clue check: /, byModel = trace.rejected.filter(r => MODEL.test(r.reason)), byCode = trace.rejected.filter(r => !MODEL.test(r.reason));
  const groups = [...Map.groupBy(byCode, r => r.reason)].sort((a, b) => b[1].length - a[1].length);
  return [h("h2", {}, `Inside one puzzle: ${trace.candidates_considered} ideas, 8 printed`),
    picker("Puzzle", all.map(p => [p, label(p)]), id, p => { location.hash = `#/how/${p}`; }),
    h("p", {}, `News of ${day(trace.news_date)}, made after ${plural(trace.creator_version, "round")} of learning. Each idea can carry up to three clues, and a check can drop one clue or the whole idea. The checks dropped something ${plural(trace.rejected.length, "time")}.`),
    groups.length > 0 && [h("h3", {}, `Dropped by code: ${byCode.length}`), h("dl", { class: "rejected" }, groups.map(([reason, list]) =>
      h("div", {}, h("dt", {}, reason), h("dd", {}, list.map(r => h("span", {}, r.answer || "unreadable"))))))],
    byModel.length > 0 && [h("h3", {}, `Dropped by the second model check: ${byModel.length}`), h("dl", { class: "rejected by-model" }, byModel.map(r =>
      h("div", {}, h("dt", {}, r.answer), h("dd", {}, r.reason.replace(MODEL, "")))))],
    h("h3", {}, "The eight printed words, and the maker's forecast"),
    h("p", {}, "The number is the chance the maker gave each reader. The tick shows who really solved it."),
    h("div", { class: "scroll" }, h("table", { class: "words" }, h("caption", { class: "sr" }, "Forecast and result for each word"),
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Word"), IDS.map(p => h("th", { scope: "col", class: "who" }, h("i", { class: `dot ${READERS[p].ink}` }), h("span", {}, READERS[p].short))))),
      h("tbody", {}, trace.words.map(w => h("tr", {}, h("th", { scope: "row" }, h("b", {}, w.answer), h("span", {}, w.clue),
        h("small", {}, `${TOPICS[w.topic] || w.topic}. ${{ direct: "Plain definition", headline: "Leans on the headline", body: "Needs a detail from the text" }[w.style] || w.style}. ${w.in_headline ? "Answer is in the headline" : "Answer is not in the headline"}.`)),
        IDS.map(p => h("td", {}, w.predicted?.[p] != null && h("span", { class: "chance" }, `${Math.round(w.predicted[p] * 100)}%`),
          by[p]?.includes(w.id) ? h("span", { class: "got" }, icon("yes"), h("span", { class: "sr" }, "solved")) : h("span", { class: "missed" }, h("span", { class: "sr" }, "not solved")))))))))];
}
