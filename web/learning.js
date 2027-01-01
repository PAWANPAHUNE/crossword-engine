import { READERS, IDS, h, s, load, squares, solvedBy, distance, inBand, plate, strip, picker, day, plural, tipped, empty } from "./lib.js";

const num = (n, digits = 1) => Number(n).toFixed(digits).replace("-", "\u2212");
const table = (caption, head, rows) => h("details", { class: "data" }, h("summary", {}, "Show the numbers"),
  h("div", { class: "scroll" }, h("table", {}, h("caption", {}, caption), h("thead", {}, h("tr", {}, head.map(x => h("th", { scope: "col" }, x)))),
    h("tbody", {}, rows.map(([first, ...others]) => h("tr", {}, h("th", { scope: "row" }, first), others.map(x => h("td", {}, x))))))));

function roundsChart(log) {
  const W = 330, H = 236, left = 26, right = 12, top = 12, bottom = 30;
  const x = i => left + 22 + i * (W - left - right - 44) / Math.max(log.length - 1, 1), y = v => top + (8 - v) * (H - top - bottom) / 8;
  return h("div", { class: "panels" }, IDS.map(p => {
    const { name, ink } = READERS[p], points = log.map((r, i) => ({ r, i, ...r.personas[p] }));
    const step = (W - left - right) / log.length;
    return h("figure", {}, h("figcaption", {}, h("i", { class: `dot ${ink}` }), name),
      s("svg", { class: `chart ${ink}`, viewBox: `0 0 ${W} ${H}`, role: "group", "aria-label": `${name}: words solved in each round` },
        s("rect", { class: "band", x: left, y: y(6), width: W - left - right, height: y(5) - y(6) }),
        [0, 2, 4, 6, 8].map(v => [s("line", { class: "grid", x1: left, x2: W - right, y1: y(v), y2: y(v) }), s("text", { x: left - 8, y: y(v) + 4, "text-anchor": "end" }, v)]),
        points.map(({ i, predicted, solved }) => s("line", { class: "gap", x1: x(i), x2: x(i), y1: y(predicted), y2: y(solved) })),
        s("polyline", { class: "line", points: points.map(({ i, solved }) => `${x(i)},${y(solved)}`).join(" ") }),
        points.map(({ r, i, predicted, solved, gave_up }) => {
          const text = [`Round ${r.round}`, `Solved ${solved} of 8${gave_up ? ", gave up" : ""}`, `Expected ${num(predicted)}`, inBand(solved) ? "On target" : `${plural(distance(solved), "word")} off target`];
          return tipped(s("g", { class: "hit", tabindex: "0", role: "img", "aria-label": text.join(". ") },
            s("rect", { x: x(i) - step / 2, y: top, width: step, height: H - top - bottom }),
            s("circle", { class: "expected", cx: x(i), cy: y(predicted), r: 5 }), s("circle", { class: "actual", cx: x(i), cy: y(solved), r: 5.5 }),
            s("text", { x: x(i), y: H - 9, "text-anchor": "middle" }, r.round)), text);
        })));
  }));
}

function changes(log) {
  const box = h("div", { class: "changes" });
  const most = Math.max(1, ...log.flatMap(r => r.weight_changes.flatMap(c => [Math.abs(c.old), Math.abs(c.new)])));
  function draw(n) {
    const r = log.find(x => x.round === n), at = v => `${50 + v / most * 48}%`;
    const inUse = new Set();
    for (const x of log.filter(x => x.round <= n)) {
      if (x.round < n) x.lessons_added.forEach(l => inUse.add(l.text));
      x.lessons_removed.forEach(t => inUse.delete(t));
    }
    const kept = [...inUse];
    box.replaceChildren(picker("Round", log.map(x => [x.round, `Round ${x.round}`, day(x.news_date)]), n, draw),
      h("div", { class: "two" },
        h("div", {}, h("h3", {}, "What it now believes makes a word easier"),
          r.weight_changes.length ? [h("div", { class: "ends", "aria-hidden": "true" }, h("span", {}, "harder"), h("span", {}, "easier")),
            h("ul", { class: "weights" }, r.weight_changes.map(c => h("li", {}, h("span", {}, c.label),
              tipped(h("div", { class: "track", tabindex: "0", role: "img", "aria-label": `From ${num(c.old, 2)} to ${num(c.new, 2)}`, "--a": at(c.old), "--b": at(c.new), "--l": at(Math.min(c.old, c.new)), "--w": `${Math.abs(c.new - c.old) / most * 48}%` },
                h("i", { class: "move" }), h("i", { class: "old" }), h("i", { class: "new" })), [c.label, `Before: ${num(c.old, 2)}`, `After: ${num(c.new, 2)}`]),
              h("span", { class: "value" }, num(c.new, 2))))),
            h("p", { class: "note" }, "Open circle: before this round. Filled: after. To the right, readers solve such words more often.")]
            : h("p", {}, "No number moved enough to report in this round.")),
        h("div", {}, h("h3", {}, "What it told itself about writing clues"),
          r.lessons_added.length + r.lessons_removed.length === 0 && h("p", {}, "No lesson was added or dropped."),
          h("ul", { class: "lessons" },
            r.lessons_added.map(l => h("li", {}, h("p", {}, h("b", {}, "New. "), l.text), h("p", { class: "why" }, `Because: ${l.evidence}`))),
            r.lessons_removed.map(t => h("li", { class: "gone" }, h("p", {}, h("b", {}, "Dropped. "), h("s", {}, t))))),
          kept.length > 0 && h("details", {}, h("summary", {}, `${plural(kept.length, "earlier lesson")} still in use`), h("ul", { class: "lessons" }, kept.map(t => h("li", {}, t)))))));
  }
  draw(log.at(-1).round);
  return box;
}

function compared({ days, replicates, versions }) {
  const names = { v0: "First maker, before any round", v5: "Trained maker, after five rounds" }, shown = Object.keys(names).filter(v => versions[v]);
  const counts = Object.fromEntries(shown.map(v => [v, Array.from({ length: 9 }, (_, n) => IDS.flatMap(p => versions[v].plays.filter(x => x.solved === n && x.persona === p)))]));
  const tall = Math.max(4, ...Object.values(counts).flat().map(c => c.length)), G = 15, W = 330, H = tall * G + 30, x = n => 18 + n * (W - 36) / 8;
  const [a, b] = [versions.v0, versions.v5], percent = v => `${Math.round(v.in_band_share * 100)}%`;
  const line = a && b ? (b.in_band_share > a.in_band_share ? `On unseen days the trained maker hit the target in ${percent(b)} of plays. The first maker: ${percent(a)}.`
    : b.in_band_share < a.in_band_share ? `On unseen days the trained maker did worse: ${percent(b)} of plays on target, against ${percent(a)} before training.`
    : `On unseen days training changed nothing: ${percent(b)} of plays on target, before and after.`) : "Only one maker has been tested so far.";
  return [h("h2", {}, line),
    h("p", {}, `Each maker made one puzzle a day for ${plural(days.length, "day")} that no round had used (${days.map(day).join(", ")}). Each reader played each puzzle ${plural(replicates, "time")}. One dot is one play.`),
    h("div", { class: "panels pair" }, shown.map(v => h("figure", {}, h("figcaption", {}, names[v]),
      s("svg", { class: "chart dots", viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${names[v]}. Plays by words solved: ${counts[v].map((c, n) => `${n}: ${c.length}`).join(", ")}` },
        s("rect", { class: "band", x: x(4.5), y: 0, width: x(6.5) - x(4.5), height: H - 24 }), s("line", { class: "grid", x1: 4, x2: W - 4, y1: H - 24, y2: H - 24 }),
        counts[v].map((column, n) => [s("text", { x: x(n), y: H - 7, "text-anchor": "middle" }, n),
          column.map((play, i) => tipped(s("circle", { class: `mark-${READERS[play.persona].ink}`, cx: x(n), cy: H - 33 - i * G, r: 6 }), [READERS[play.persona].name, `${day(play.day)}, play ${play.replicate + 1}`, `Solved ${play.solved} of 8`]))])),
      h("p", {}, h("b", {}, `${percent(versions[v])} on target`), `, on average ${num(versions[v].mean_distance, 2)} words away from it, over ${plural(versions[v].plays.length, "play")}.`)))),
    h("p", { class: "note" }, `Read this with care. ${plural(days.length, "day")} and ${plural(days.length, "puzzle")} per maker is a small test, and repeat plays of one puzzle are not independent. A gap this size could still be luck.`),
    table("Plays by words solved", ["Words solved", ...shown.map(v => names[v])], Array.from({ length: 9 }, (_, n) => [n, ...shown.map(v => counts[v][n].length)]))];
}

export default async function learning({ index }) {
  if (!index.log && !index.compare) return h("div", { class: "page" }, h("h1", {}, "The maker has not learned anything yet"),
    empty("No rounds so far", "After the five training rounds this page shows how the readers did and what the maker changed.", "python3 -m engine rounds\npython3 -m engine site"));
  const [log, comparison] = await Promise.all([index.log ? load("improvement_log") : [], index.compare ? load("comparison") : null]);
  const rounds = await Promise.all(log.map(async r => index.rounds.includes(`round-${r.round}`) ? load(`round-${r.round}`) : null));
  const hits = r => IDS.filter(p => r.personas[p].in_band).length, first = log[0], last = log.at(-1);
  const legend = h("ul", { class: "legend" }, h("li", {}, h("i", { class: "key-actual" }), "Words solved"), h("li", {}, h("i", { class: "key-expected" }), "What the maker expected"), h("li", {}, h("i", { class: "key-band" }), "Target, 5 or 6"));
  return h("div", { class: "page learning" },
    h("h1", {}, !log.length ? "No training rounds to show" : log.length === 1 ? `Round 1: ${hits(first)} of 3 readers on target` : `Round ${first.round}: ${hits(first)} of 3 readers on target. Round ${last.round}: ${hits(last)} of 3.`),
    log.length > 0 && [
      h("p", { class: "lead" }, "The maker wants every reader to solve 5 or 6 of the 8 words. After each round it looks only at how they played, changes itself, and makes the next puzzle from another day."),
      h("section", {}, h("h2", {}, "One proof per round"),
        h("p", {}, "Printers pull test sheets until the inks line up. Here each reader is an ink, and a plate slips out of line by as many words as that reader missed the target."),
        h("ol", { class: "proofs" }, log.map((r, i) => {
          const grid = rounds[i] && squares(rounds[i]);
          return h("li", {}, h("h3", {}, `Round ${r.round}`, h("small", {}, day(r.news_date))),
            grid && h("a", { class: "sheet", href: `#/watch/round-${r.round}`, "aria-label": `Watch round ${r.round}` }, plate(grid, { title: `Round ${r.round} grid in three inks`,
              layers: rounds[i].plays.map(x => ({ ink: READERS[x.persona].ink, words: solvedBy(grid, x), off: distance(x.words_solved) })) })),
            h("div", { class: "strips" }, IDS.map(p => strip(READERS[p].ink, r.personas[p].solved, { name: READERS[p].short, note: r.personas[p].gave_up && "gave up" }))));
        }))),
      h("section", {}, h("h2", {}, "Expected against solved"), h("p", {}, "A short gap between the two marks means the maker understood its readers."), legend, roundsChart(log),
        table("Words solved and expected, by round", ["Round", ...IDS.flatMap(p => [`${READERS[p].short}: solved`, "expected"])],
          log.map(r => [r.round, ...IDS.flatMap(p => [`${r.personas[p].solved}${r.personas[p].gave_up ? " (gave up)" : ""}`, num(r.personas[p].predicted)])]))),
      h("section", {}, h("h2", {}, "What the maker changed"), changes(log))],
    h("section", {}, comparison ? compared(comparison) : empty("Not tested on unseen days yet", "This part compares the first maker with the trained one on days that no round used.", "python3 -m engine compare\npython3 -m engine site")));
}
