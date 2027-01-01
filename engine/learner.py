"""What the creator learns, from play outcomes only.

Numbers: a logistic regression of P(this persona solves this word), used to choose the words and clue styles that
should bring every persona to 5 or 6 solves. Words: short clue-writing lessons, rewritten by a model after each round.
"""
import json
import math
from collections import Counter
from collections.abc import Iterable

from check_puzzle import LIMIT, WORDS
from engine.checks import STYLES, answer_in_text
from engine.grid import Layout, crossings, number
from engine.llm import CREATOR_MODEL, Model, ask_list
from engine.news import TOPICS

BAND = (5, 6)
MOST_LESSONS = 8
# Every number the model has, in plain words for the log.
LABELS = {
    "bias": "Every word, whoever plays",
    **{f"is_{who}": f"The {who.replace('_', ' ')} plays" for who in LIMIT},
    "own_topic": "The word is from the persona's own topic",
    "in_headline": "The answer stands in its headline",
    "own_topic_in_headline": "Own topic and in the headline, on top of both",
    "style_direct": "Direct clue: a definition or a known fact",
    "style_headline": "Headline clue: leans on what the headline says",
    "style_body": "Body clue: needs a detail from the article text",
    "length": "The answer is two letters longer",
    "crossings": "One more letter is shared with another word",
}
PRIOR = {name: 0.0 for name in LABELS} | {"bias": math.log(0.7 / 0.3)}  # mean; the standard deviation is 1 for all
EXTRAS = 0.15  # how much variety, crossings and fun may count next to the three chances of 5 or 6 solves


def new_state(days: list[str], fake: bool = False, player_fingerprint: str = "") -> dict:
    """The creator before round 1. `days` are the days it will learn from."""
    return {"version": 0, "days": list(days), "fake": fake, "player_fingerprint": player_fingerprint,
            "weights": dict(PRIOR), "lessons": [], "observations": []}


def _features(persona: str, word: dict) -> list[float]:
    own, headline = persona == word["topic"] + "_fan", word["in_headline"]
    return [1.0, *(float(persona == who) for who in LIMIT), float(own), float(headline), float(own and headline),
            *(float(word["style"] == style) for style in STYLES), (word["length"] - 6) / 2, word["crossings"] - 2.0]


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x)) if x >= 0 else math.exp(x) / (1 + math.exp(x))


def chance(weights: dict[str, float], persona: str, word: dict) -> float:
    """P(the persona solves the word). `word` has topic, in_headline, style, length and crossings."""
    return _sigmoid(sum(weights[name] * x for name, x in zip(LABELS, _features(persona, word))))


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination. `a` is symmetric with at least 1 on top of its diagonal, so no pivoting is needed."""
    n = len(b)
    rows = [row + [value] for row, value in zip(a, b)]
    for i in range(n):
        for j in range(i + 1, n):
            factor = rows[j][i] / rows[i][i]
            rows[j] = [x - factor * y for x, y in zip(rows[j], rows[i])]
    found = [0.0] * n
    for i in reversed(range(n)):
        found[i] = (rows[i][n] - sum(rows[i][j] * found[j] for j in range(i + 1, n))) / rows[i][i]
    return found


def fit(observations: Iterable[dict]) -> dict[str, float]:
    """The most likely weights given the prior and every observation so far (Newton's method)."""
    data = [(_features(o["persona"], o), o["solved"]) for o in observations]
    prior = list(PRIOR.values())
    weights, n = prior[:], len(prior)
    for _ in range(50):
        slope = [p - w for p, w in zip(prior, weights)]
        curve = [[float(i == j) for j in range(n)] for i in range(n)]
        for x, solved in data:
            p = _sigmoid(sum(w * v for w, v in zip(weights, x)))
            used = [i for i in range(n) if x[i]]
            for i in used:
                slope[i] += (solved - p) * x[i]
                for j in used:
                    curve[i][j] += p * (1 - p) * x[i] * x[j]
        step = _solve(curve, slope)
        weights = [w + s for w, s in zip(weights, step)]
        if max(map(abs, step)) < 1e-9:
            break
    return {name: round(w, 4) for name, w in zip(LABELS, weights)} if data else dict(PRIOR)


def band_chance(chances: Iterable[float]) -> float:
    """P(5 or 6 solved), when each word is solved or not on its own."""
    counts = [1.0]
    for p in chances:
        counts = [(counts[k] if k < len(counts) else 0) * (1 - p) + (counts[k - 1] * p if k else 0)
                  for k in range(len(counts) + 1)]
    return sum(counts[BAND[0]:BAND[1] + 1])


def expected(weights: dict[str, float], layout: Layout, candidates: dict[str, dict],
             clues: dict[str, dict]) -> dict[str, dict[str, float]]:
    """For each persona, the chance of solving each answer of the layout with its chosen clue."""
    crossed = crossings(layout)
    return {who: {a: chance(weights, who, _word(candidates[a], clue["style"], crossed[a])) for a, clue in clues.items()}
            for who in LIMIT}


def _word(candidate: dict, style: str, crossed: int) -> dict:
    return {"topic": candidate["topic"], "in_headline": candidate["answer_in_headline"], "style": style,
            "length": candidate["length"], "crossings": crossed}


def choose(layouts: Iterable[Layout], candidates: Iterable[dict],
           weights: dict[str, float]) -> tuple[Layout, dict[str, dict]] | None:
    """The layout, and a clue for each answer, with the best chance that every persona solves 5 or 6.

    Clues are improved one word at a time. A clue that names another answer of the same grid is not used.
    None when no layout can have two clue styles.
    """
    by_answer = {c["answer"]: c for c in candidates}
    names = {clue["text"]: {a for a in by_answer if answer_in_text(a, clue["text"])} for c in by_answer.values() for clue in c["clues"]}
    best, best_score = None, 0.0
    for layout in layouts:
        crossed = crossings(layout)
        options = {a: [(clue, [chance(weights, who, _word(by_answer[a], clue["style"], crossed[a])) for who in LIMIT])
                       for clue in by_answer[a]["clues"] if not names[clue["text"]] & crossed.keys()] for a in crossed}
        if not all(options.values()):
            continue
        topics = Counter(by_answer[a]["topic"] for a in crossed)
        layout_extra = min(1.0, min(topics[t] for t in TOPICS) / 2) + min(1.0, (sum(crossed.values()) / 2 - WORDS + 1) / 4)

        def score(picked: dict[str, int]) -> float:
            chosen = [options[a][i] for a, i in picked.items()]
            styles = Counter(clue["style"] for clue, _ in chosen)
            extra = layout_extra + 1 - max(styles.values()) / WORDS + sum(c["fun"] - 1 for c, _ in chosen) / (2 * WORDS)
            return (sum(map(band_chance, zip(*(chances for _, chances in chosen)))) + EXTRAS * extra / 4
                    - 10 * (len(styles) < 2))

        picked = dict.fromkeys(options, 0)
        value, better = score(picked), True
        while better:
            better = False
            for answer in options:
                for i in range(len(options[answer])):
                    trial = picked | {answer: i}
                    if (found := score(trial)) > value + 1e-9:
                        picked, value, better = trial, found, True
        if value > best_score:
            best, best_score = (layout, {a: options[a][i][0] for a, i in picked.items()}), value
    return best


def observations(puzzle: dict, trace: dict) -> list[dict]:
    """One line per persona and word: solved, or tried and never solved. A word nobody got to says nothing."""
    crossed = crossings(number((w["answer"], w["direction"], w["row"] - 1, w["col"] - 1) for w in puzzle["words"]))
    found = []
    for persona, turns in trace["turns"].items():
        for w in trace["words"]:
            if tries := [t["correct"] for t in turns if t["word"] == w["id"]]:
                found.append({"puzzle": trace["id"], "persona": persona, "answer": w["answer"], "topic": w["topic"],
                              "in_headline": w["in_headline"], "style": w["style"], "length": len(w["answer"]),
                              "crossings": crossed[w["answer"]], "solved": int(any(tries))})
    return found


COACH = """You coach the setter of a small daily news crossword. All you ever see is how three kinds of solver did. \
From that you write the setter's working rules for clue writing. You are careful: you say what the results show, and \
you do not build a rule on something they do not show."""
REFLECT = """Every solver should get 5 or 6 of the 8 words. Fewer means the puzzle was too hard for them, more means too easy.
- sports_fan reads sports stories in full and only the headlines of everything else. Gives up after 3 misses in a row.
- entertainment_fan reads stories on films, music and celebrities in full, other headlines only. Gives up after 4.
- current_affairs_fan reads politics, business and technology in full, other headlines only. Gives up after 6.

Each clue has one of three styles. "direct": a definition or known fact, can be solved without today's news. \
"headline": leans on what the headline says. "body": needs a detail that only the article text has. \
"in_headline" says whether the answer itself stands in its headline.

<results>
{results}
</results>

<current_lessons>
{lessons}
</current_lessons>

Write the full new list of lessons for the next puzzle, which will be about another day's news.
- At most {most} lessons, and fewer is better. Keep a current lesson word for word if it still holds. Sharpen or drop \
one that these results speak against.
- Each lesson tells the setter what to do when writing clues or proposing answers, in one or two sentences. It must be \
useful for news you have not seen: never about one of these answers.
- Another part of the system already chooses which style each word gets and how many words each topic gets. So do not \
ask for more or fewer of a style. Say how to write a style, or which kinds of answer to look for, so that clues become \
fairer, clearer, a little easier or a little harder where the results call for it.
- Look at wrong guesses: they show what a clue seemed to say. A good guess that was wrong means the clue was ambiguous.
- "evidence" is one sentence with the words and solvers in these results that the lesson rests on. For a lesson you \
keep, you may keep its evidence.
- If all three were in the band, change little.

Reply with only this JSON: {{"lessons": [{{"text": "...", "evidence": "..."}}]}}"""


def _results(puzzle: dict, trace: dict) -> dict:
    solvers = {}
    for play in puzzle["plays"]:
        n = play["words_solved"]
        solvers[play["persona"]] = {"solved": n, "gave_up": play["gave_up"],
                                    "verdict": "too hard" if n < BAND[0] else "too easy" if n > BAND[1] else "in the band"}
    words = []
    for w in trace["words"]:
        line = {key: w[key] for key in ("answer", "clue", "style", "topic", "in_headline")}
        for persona, turns in trace["turns"].items():
            mine = [t for t in turns if t["word"] == w["id"]]
            wrong = ", ".join(t["guess"] or "(no idea)" for t in mine if not t["correct"])
            line[persona] = (("solved" if any(t["correct"] for t in mine) else "missed") + (f", guessed {wrong}" if wrong else "")
                             if mine else "never tried")
        words.append(line)
    return {"solvers": solvers, "words": words}


def learn(state: dict, round_: int, puzzle: dict, trace: dict, llm: Model, player_fingerprint: str) -> tuple[dict, dict]:
    """The next version of the creator, and this round's entry for the improvement log."""
    seen = state["observations"] + observations(puzzle, trace)
    weights = fit(seen)
    old = state["lessons"]
    prompt = REFLECT.format(results=json.dumps(_results(puzzle, trace), ensure_ascii=False, indent=1), most=MOST_LESSONS,
                            lessons=json.dumps(old, ensure_ascii=False, indent=1))
    lessons = [{"text": x["text"].strip(), "evidence": str(x.get("evidence", "")).strip()}
               for x in ask_list(llm, CREATOR_MODEL, COACH, prompt, "lessons")
               if isinstance(x, dict) and isinstance(x.get("text"), str) and x["text"].strip()][:MOST_LESSONS]
    before, after = {x["text"] for x in old}, {x["text"] for x in lessons}
    changes = [{"feature": f, "label": LABELS[f], "old": state["weights"][f], "new": weights[f]}
               for f in LABELS if abs(weights[f] - state["weights"][f]) >= 0.05]
    entry = {
        "round": round_, "news_date": puzzle["news_date"], "creator_version": trace["creator_version"],
        "player_fingerprint": player_fingerprint,
        "personas": {p["persona"]: {"solved": p["words_solved"], "gave_up": p["gave_up"],
                                    "in_band": BAND[0] <= p["words_solved"] <= BAND[1],
                                    "predicted": trace["predicted_solves"][p["persona"]]} for p in puzzle["plays"]},
        "weight_changes": sorted(changes, key=lambda c: -abs(c["new"] - c["old"])),
        "lessons_added": [x for x in lessons if x["text"] not in before],
        "lessons_removed": [x["text"] for x in old if x["text"] not in after],
    }
    return state | {"version": state["version"] + 1, "weights": weights, "lessons": lessons, "observations": seen}, entry
