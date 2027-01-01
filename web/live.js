import { READERS, IDS, h, icon, squares, plate, strip, source, distance, day, plural, replay } from "./lib.js";

const STAGES = [["news", "Reading the news"], ["candidates", "Suggesting words and clues"], ["checks", "Throwing out the bad ones"], ["layout", "Choosing the grid"], ["turn", "Three readers play"], ["result", "Counting the result"]];

// The engine's events carry more or less detail; show what is there.
function detail(e) {
  const count = v => Array.isArray(v) ? v.length : typeof v === "number" ? v : null;
  const topics = e.topics || e.counts || e.proposed;
  const rejected = e.rejected_by_code != null ? e.rejected_by_code + e.rejected_by_model : count(e.rejected), kept = count(e.kept ?? e.usable), considered = count(e.candidates_considered ?? e.candidates ?? e.count);
  return e.message || [count(e.articles) != null && plural(count(e.articles), "article"),
    topics && typeof topics === "object" && !Array.isArray(topics) && Object.entries(topics).map(([k, v]) => `${v} ${k.replaceAll("_", " ")}`).join(", "),
    considered != null && plural(considered, "idea"), kept != null && `${kept} usable`, rejected != null && `${rejected} clues or ideas dropped`].filter(Boolean).join(", ");
}

async function* events(response) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    const parts = (rest + value).split("\n\n");
    rest = parts.pop();
    for (const part of parts) yield JSON.parse(part.replace(/^data: /, ""));
  }
}

export default async function live({ onleave }) {
  let status = null;
  try {
    const r = await fetch("api/status");
    if (r.ok) status = await r.json();
  } catch { /* the published site has no server */ }
  if (!status?.live) return h("div", { class: "page live" }, h("h1", {}, "Live mode runs on your own computer"),
    h("p", { class: "lead" }, "Pick a day and watch the maker read the news, build a puzzle and hand it to the three readers. This needs the engine and a Claude login, so the published page cannot do it."),
    h("pre", {}, "python3 -m engine serve"), h("p", {}, "Then open the address it prints and come back to this page."),
    h("a", { class: "button", href: "#/watch" }, "Watch a finished game instead"));

  const abort = new AbortController();
  onleave(() => abort.abort());
  const today = new Date(Date.now() - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
  const pick = h("input", { type: "date", id: "day", max: today, value: new Date(Date.parse(today) - 864e5).toISOString().slice(0, 10), required: true });
  const button = h("button", { class: "main", type: "submit" }, "Make a puzzle");
  const error = h("p", { class: "error", role: "alert" }), stages = h("ol", { class: "stages" }), feed = h("ol", { class: "feed", "aria-label": "Guesses, newest first" }), sheet = h("div", { class: "sheet" }), scores = h("div", { class: "strips" }), clock = h("p", { class: "clock" }), answers = h("ul", { class: "answers" });
  const run = h("div", { class: "run", hidden: true }, h("div", {}, stages, clock), h("div", {}, sheet, answers), h("div", {}, scores, feed));

  async function go(e) {
    e.preventDefault();
    let grid = null, notes = {}, reached = -1, ended = false;
    const letters = new Map(), solved = Object.fromEntries(IDS.map(p => [p, []])), gaveUp = {}, began = Date.now();
    const draw = (motion = false) => {
      stages.replaceChildren(...STAGES.map(([type, name], i) => h("li", { class: ended || i < reached ? "past" : i === reached ? "now" : null, "aria-current": i === reached && !ended ? "step" : null }, h("b", {}, name), notes[type] && h("span", {}, notes[type]))));
      sheet.replaceChildren(grid ? plate(grid, { motion, letters, title: "The grid, filling as the readers solve words", layers: IDS.map(p => ({ ink: READERS[p].ink, words: solved[p], off: ended ? distance(solved[p].length) : 0 })) })
        : h("p", { class: "waiting" }, "The grid appears here once the maker has chosen it."));
      scores.replaceChildren(...IDS.map(p => strip(READERS[p].ink, solved[p].length, { name: READERS[p].name, note: gaveUp[p] && "gave up" })));
    };
    const fill = id => { const w = grid?.words.get(id); return w && ((answer) => w.keys.forEach((k, i) => letters.set(k, answer[i]))); };
    error.textContent = ""; feed.replaceChildren(); answers.replaceChildren(); run.hidden = false; button.disabled = true; button.textContent = "Working";
    draw();
    const tick = setInterval(() => { const sec = Math.round((Date.now() - began) / 1000); clock.textContent = `${Math.floor(sec / 60)} min ${sec % 60} s. Model calls can take a while.`; }, 1000);
    onleave(() => clearInterval(tick));
    try {
      const response = await fetch("api/run", { method: "POST", headers: { "X-Live": "1", "Content-Type": "application/json" }, body: JSON.stringify({ day: pick.value }), signal: abort.signal });
      if (!response.ok) throw new Error((await response.json()).error);
      for await (const e of events(response)) {
        if (e.type === "error") throw new Error(e.message);
        if (e.type === "done") {
          ended = true;
          grid = squares(e.puzzle);
          for (const c of grid.cells.values()) letters.set(c.key, c.letter);
          for (const p of e.puzzle.plays) { solved[p.persona] = replay(grid, p).at(-1)?.solved || []; gaveUp[p.persona] = p.gave_up; }
          draw(true);
          answers.replaceChildren(...e.puzzle.words.map(w => h("li", {}, h("b", {}, w.answer), " ", w.clue, source(w.source))));
          continue;
        }
        const i = STAGES.findIndex(([type]) => type === e.type);
        if (i > reached) reached = i;
        if (detail(e)) notes[e.type] = detail(e);
        if (e.type === "layout" && (e.words || e.slots)?.every(w => w.row && w.col && (w.answer || w.length))) grid = squares({ words: e.words || e.slots });
        if (e.type === "turn" && READERS[e.persona]) {
          if (e.correct) { solved[e.persona].push(e.word); fill(e.word)?.(e.guess); }
          feed.prepend(h("li", {}, h("i", { class: `dot ${READERS[e.persona].ink}` }), h("span", { class: "sr" }, READERS[e.persona].name), h("b", {}, e.word), h("span", {}, e.guess || "no idea"), icon(e.correct ? "yes" : "no"), h("span", { class: "sr" }, e.correct ? "right" : "miss")));
        }
        if (e.type === "result" && e.persona) gaveUp[e.persona] = e.gave_up;
        draw();
      }
      if (!ended) throw new Error("The run stopped before it finished. Look at the terminal for the reason.");
    } catch (problem) {
      if (abort.signal.aborted) return;
      error.textContent = `The run did not finish. ${problem.message}`;
    } finally { clearInterval(tick); button.disabled = false; button.textContent = "Make a puzzle"; }
  }

  return h("div", { class: "page live" }, h("h1", {}, "Pick a day. Watch a puzzle being made."),
    h("p", { class: "lead" }, "This is a practice run. It starts from what the maker has learned so far and changes nothing in the official results.",
      status.fake ? " The engine was started with a stand-in model, so the clues are not real." : " It makes real model calls on your Claude account."),
    h("form", { class: "pickday", onsubmit: go }, h("label", { for: "day" }, "News day"), pick, button), error, run);
}
