import { READERS, IDS, h, s, load, squares, solvedBy, distance, inBand, plate, strip, picker, day, label, plural, tipped, empty } from "./lib.js";

// Solves per round of the official run. The sentence about what went wrong was written for these and is shown only with them.
const OFFICIAL = "787 787 463 888 888";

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

// How one maker's plays went for one reader; also tells which colour is which reader.
const byReader = plays => h("ul", { class: "by-reader" }, IDS.map(p => {
  const mine = plays.filter(x => x.persona === p).map(x => x.solved), easy = mine.filter(n => n > 6).length, hard = mine.filter(n => n < 5).length;
  return h("li", {}, h("i", { class: `dot ${READERS[p].ink}` }), h("span", {}, READERS[p].name), h("b", {}, `${mine.filter(inBand).length} of ${mine.length}`),
    h("small", {}, [easy && `${easy} too easy`, hard && `${hard} too hard`].filter(Boolean).join(", ")));
}));

function compared({ days, replicates, versions }) {
  const names = { v0: "First maker, before any round", v5: "Trained maker, after five rounds" }, shown = Object.keys(names).filter(v => versions[v]);
  const counts = Object.fromEntries(shown.map(v => [v, Array.from({ length: 9 }, (_, n) => IDS.flatMap(p => versions[v].plays.filter(x => x.solved === n && x.persona === p)))]));
  const tall = Math.max(4, ...Object.values(counts).flat().map(c => c.length)), G = 15, W = 330, H = tall * G + 30, x = n => 18 + n * (W - 36) / 8;
  const [a, b] = [versions.v0, versions.v5], percent = v => `${Math.round(v.in_band_share * 100)}%`;
  const line = a && b ? (b.in_band_share > a.in_band_share ? `On unseen days the trained maker hit the target in ${percent(b)} of plays. The first maker: ${percent(a)}.`
    : b.in_band_share < a.in_band_share ? `On unseen days the trained maker did worse: ${percent(b)} of plays on target, against ${percent(a)} before training.`
    : `On unseen days training changed nothing: ${percent(b)} of plays on target, before and after.`) : "Only one maker has been tested so far.";
  return [h("h1", {}, line),
    h("p", { class: "lead" }, "The goal is that every reader solves 5 or 6 of the 8 words. This test shows whether the maker learned to do that. The training rounds cannot show it, because each used different news."),
    h("p", {}, `Each maker made one puzzle a day for ${plural(days.length, "day")} that no round had used (${days.map(day).join(", ")}). Each reader played each puzzle ${plural(replicates, "time")}. One dot is one play.`),
    h("div", { class: "panels pair" }, shown.map(v => h("figure", {}, h("figcaption", {}, names[v]),
      s("svg", { class: "chart dots", viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${names[v]}. Plays by words solved: ${counts[v].map((c, n) => `${n}: ${c.length}`).join(", ")}` },
        s("rect", { class: "band", x: x(4.5), y: 0, width: x(6.5) - x(4.5), height: H - 24 }), s("line", { class: "grid", x1: 4, x2: W - 4, y1: H - 24, y2: H - 24 }),
        counts[v].map((column, n) => [s("text", { x: x(n), y: H - 7, "text-anchor": "middle" }, n),
          column.map((play, i) => tipped(s("circle", { class: `mark-${READERS[play.persona].ink}`, cx: x(n), cy: H - 33 - i * G, r: 6 }), [READERS[play.persona].name, `${day(play.day)}, play ${play.replicate + 1}`, `Solved ${play.solved} of 8`]))])),
      h("p", {}, h("b", {}, `${percent(versions[v])} on target`), `, on average ${num(versions[v].mean_distance, 2)} words away from it, over ${plural(versions[v].plays.length, "play")}.`), byReader(versions[v].plays)))),
    h("p", { class: "note" }, `Read this with care. ${plural(days.length, "day")} and ${plural(days.length, "puzzle")} per maker is a small test, and repeat plays of one puzzle are not independent. A gap this size could still be luck.`),
    table("Plays by words solved", ["Words solved", ...shown.map(v => names[v])], Array.from({ length: 9 }, (_, n) => [n, ...shown.map(v => counts[v][n].length)]))];
}

export default async function learning({ index }) {
  if (!index.log && !index.compare) return h("div", { class: "page" }, h("h1", {}, "The maker has not learned anything yet"),
    empty("No rounds so far", "After the five training rounds this page shows how the readers did and what the maker changed.", "python3 -m engine rounds\npython3 -m engine site"));
  const [log, comparison] = await Promise.all([index.log ? load("improvement_log") : [], index.compare ? load("comparison") : null]);
  const rounds = await Promise.all(log.map(async r => index.rounds.includes(`round-${r.round}`) ? load(`round-${r.round}`) : null));
  const finals = await Promise.all(index.finals.map(load)), played = finals.flatMap(f => f.plays.map(x => x.words_solved));
  const hits = r => IDS.filter(p => r.personas[p].in_band).length, first = log[0], last = log.at(-1);
  const legend = h("ul", { class: "legend" }, h("li", {}, h("i", { class: "key-actual" }), "Words solved"), h("li", {}, h("i", { class: "key-expected" }), "What the maker expected"), h("li", {}, h("i", { class: "key-band" }), "Target, 5 or 6"));
  const scores = log.map(hits).join(", ").replace(/, (\d+)$/, " and $1"), up = log.length > 1 && hits(last) > hits(first);
  const official = log.map(r => IDS.map(p => r.personas[p].solved).join("")).join(" ") === OFFICIAL;
  const inks = h("p", {}, "Printers pull test sheets until the inks line up. Here each reader is an ink, and a plate slips out of line by as many words as that reader missed the target.");
  const proof = (name, date, puzzle, id, plays) => {
    const grid = puzzle && squares(puzzle);
    return h("li", {}, h("h3", {}, name, h("small", {}, day(date))),
      grid && h("a", { class: "sheet", href: `#/watch/${id}`, "aria-label": `Watch ${name}` }, plate(grid, { title: `${name} grid in three inks`,
        layers: puzzle.plays.map(x => ({ ink: READERS[x.persona].ink, words: solvedBy(grid, x), off: distance(x.words_solved) })) })),
      h("div", { class: "strips" }, IDS.map(p => strip(READERS[p].ink, plays[p].solved, { name: READERS[p].short, note: plays[p].gave_up && "gave up" }))));
  };
  return h("div", { class: "page learning" },
    comparison ? compared(comparison) : h("h1", {}, !log.length ? "No training rounds to show" : `Readers on target, round by round: ${scores} of 3`),
    finals.length > 0 && h("section", { class: "finals" }, h("h2", {}, `Final puzzles: ${played.filter(inBand).length} of ${played.length} plays on target`),
      h("p", {}, `The trained maker made these from ${plural(finals.length, "more unseen day")}. Each reader played once, and landed ${num(played.reduce((sum, n) => sum + distance(n), 0) / played.length, 2)} words from the target on average.`), inks,
      h("ol", { class: "proofs" }, finals.map(f => proof(label(f.puzzle_id), f.news_date, f, f.puzzle_id, Object.fromEntries(f.plays.map(x => [x.persona, { solved: x.words_solved, gave_up: x.gave_up }])))))),
    log.length > 0 && [
      h("section", {}, h("h2", {}, log.length === 1 || up ? "The training rounds" : "The training rounds alone show no improvement"),
        h("p", {}, `Readers on target, round by round: ${scores} of 3. After each round the maker looks only at how they played, changes itself, and makes the next puzzle from another day.`),
        official && h("p", {}, "Rounds 1 and 2 were too easy. Round 3 went too far the other way: 6 of its 8 clues needed a detail from the article. The maker then added hints, and rounds 4 and 5 were too easy for everybody. After both it wrote stricter notes about hints."),
        comparison && h("p", {}, `Round ${last.round} was still made by version ${last.creator_version} of the maker. What it learned from that round was first put to the test on the unseen days above.`),
        !finals.length && inks,
        h("ol", { class: "proofs" }, log.map((r, i) => proof(`Round ${r.round}`, r.news_date, rounds[i], `round-${r.round}`, r.personas)))),
      h("section", {}, h("h2", {}, "Expected against solved"), h("p", {}, `A short gap between the two marks means the maker understood its readers. Round by round it was off by ${log.map(r => num(IDS.reduce((sum, p) => sum + Math.abs(r.personas[p].solved - r.personas[p].predicted), 0) / IDS.length)).join(", ")} words on average.`), legend, roundsChart(log),
        table("Words solved and expected, by round", ["Round", ...IDS.flatMap(p => [`${READERS[p].short}: solved`, "expected"])],
          log.map(r => [r.round, ...IDS.flatMap(p => [`${r.personas[p].solved}${r.personas[p].gave_up ? " (gave up)" : ""}`, num(r.personas[p].predicted)])]))),
      h("section", {}, h("h2", {}, "What the maker changed"), changes(log))],
    !comparison && h("section", {}, empty("Not tested on unseen days yet", "This part compares the first maker with the trained one on days that no round used.", "python3 -m engine compare\npython3 -m engine site")));
}
