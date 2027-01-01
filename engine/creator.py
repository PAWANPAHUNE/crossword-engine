"""The creator: one day's news -> candidate words and clues -> checks by code and by a model -> the best layout."""
import json
from collections import Counter
from collections.abc import Callable, Iterable

from check_puzzle import LIMIT, WORDS
from engine.checks import usable_candidates
from engine.grid import find_layouts, make_puzzle
from engine.learner import choose, expected
from engine.llm import CREATOR_MODEL, Model, ask_list
from engine.news import TOPICS, Article

LAYOUTS = 200  # how many different grids are compared
PER_TOPIC, IN_HEADLINE = 14, 6  # answers asked for in each topic, and how many of them must stand in a headline
LEAST_IN, LEAST_OUT, LEAST_STYLES = 2, 2, 2  # hard rules for the 8 words: contrasts to learn from

SETTER = """You set a small daily news crossword for readers in India. They follow the news a little and solve for \
fun over tea; they are not crossword experts. They love a clue that is fair, clear and has a small smile in it. You \
know your facts, you never cheat the solver, and you never bore them."""

PROPOSE = """<articles topic="{topic}" date="{day}">
{articles}
</articles>

Choose {count} answers from these stories for today's 9x9 crossword, and write clues for each.

ANSWERS
- 3 to 9 letters, A to Z only, in capitals. One word. Two words that are both written with a capital may be joined \
(New Delhi: NEWDELHI), but use that rarely.
- The answer must stand in the article, as a whole word with exactly the same spelling. Give as "evidence" the piece \
of the article that holds it, copied letter for letter, at most 25 words.
- At least {inside} of the {count} answers must be words that stand in the headline of their own article. At least \
{inside} others must stand only in the text. Check each one against its headline.
- Spread the answers evenly: use every article that has a good word before you take another from the same one.
- Pick words that are a pleasure to find: the people, teams, films and places in the news, and lively everyday words. \
A name only if the story is about it or many readers know it. Not: empty words (YEAR, PEOPLE, SAID), office \
abbreviations, or anything that makes a game of a death, a crime or an illness.
- Mix the lengths: about half of 4 to 6 letters, the rest shorter and longer. Words with common letters cross best.

CLUES: for each answer up to three, each in another style
- "direct": a crisp definition or a widely known fact about the answer. It can be solved by somebody who has not seen \
today's news, yet a reader of the story sees why the word is there.
- "headline": leans on what the headline says. Whoever saw only the headline has a fair chance.
- "body": turns on a telling detail that is in the article's text and not in its headline. Choose one that a person \
who read the story would remember.

A good clue
- is true, and points to one answer only. It fits the answer's grammar: a plural for a plural, a verb for a verb.
- makes sense on its own. It names the event, place or person it is about, and never says "this article" or "he" \
without telling who.
- is short: 4 to 14 words.
- takes its own angle. It is never the headline, or a sentence from the story, with a hole in it. No blanks.
- does not hold the answer, a part of it or a word from the same family (no "ministry" for MINISTER), and does not \
tell the number of letters.
- sounds different from the one before. Over the whole set mix crisp definitions, "who am I" clues, tiny stories, \
questions, and now and then a light pun. Wit never costs fairness, and there are no jokes about somebody's misfortune.

AN EXAMPLE, from made-up news: "Ferry strike leaves island town short of mangoes". The text says that Captain Moss's \
crew wanted shorter nights, and that a bakery switched to papaya.
FERRY (in the headline)
  direct: "It crosses the water all day and never gets anywhere new"
  headline: "Its strike kept mangoes off an island's tables"
  body: "Captain Moss's crew wanted shorter nights on board this"
PAPAYA (only in the text)
  direct: "Orange fruit with a heart full of black seeds"
  headline: "Stand-in fruit when an island ran out of mangoes"
  body: "An island bakery's plan B during the strike at sea"
Poor clues for FERRY: "___ strike leaves island town short of mangoes" (the headline with a hole), "The captain spoke \
about it" (says nothing on its own), "Kind of vessel" (flat, and fits twenty words).
{lessons}{more}
Reply with only this JSON:
{{"candidates": [{{"answer": "FERRY", "article_id": "{topic}-1", "evidence": "...", "clues": [{{"style": "direct", \
"text": "..."}}, {{"style": "headline", "text": "..."}}, {{"style": "body", "text": "..."}}]}}]}}"""

LESSONS = """
WHAT EARLIER PUZZLES TAUGHT YOU, from how solvers really did. Follow these, inside the rules above:
{lessons}
"""
MORE = """
THIS IS A SECOND REQUEST. No good grid could be made from the first answers. So far {have}. Give {count} new answers, \
with above all answers that stand in their headline, short words with common letters, and articles not used yet. \
Do not repeat any of these: {used}.
"""

EDITOR = """You are the fact checker and clue editor of a daily news crossword. You see each clue with its answer and \
its article. You are strict about truth and fairness, and you enjoy a good clue."""
CHECK = """<articles>
{articles}
</articles>

<candidates>
{candidates}
</candidates>

Judge every clue on its own. It is "ok" only if all of this holds:
- true: the article supports it. A "direct" clue may instead rest on a well-known fact.
- one answer: a careful solver would agree that the answer fits, and no other common word of the same length fits as well.
- fair: it matches the answer's grammar, and does not mislead about a fact.
- clear on its own: somebody who does not have the article in front of them knows what is being asked about.
- in good taste: no joke about a death, a crime or an illness.
- written for a solver: it is not a sentence of the article with a hole in it.
Do not judge how hard it is, and do not try to solve it: others take care of that. A hard clue can be perfectly ok.
"fun" is how much pleasure the wording gives: 1 flat, 2 good, 3 delightful.

Reply with only this JSON, with one verdict for every clue id. Give a "reason" of at most 12 words only when ok is false.
{{"verdicts": [{{"id": "0a", "ok": true, "fun": 2}}, {{"id": "0b", "ok": false, "reason": "..."}}]}}"""


class CreateError(Exception):
    pass


def _shown(articles: Iterable[Article]) -> str:
    return "\n".join(f'<article id="{a["id"]}">\nHEADLINE: {a["title"]}\nTEXT: {a["body"]}\n</article>' for a in articles)


def _questions(day: str, articles: list[Article], lessons: list[dict], more: str = "") -> dict[str, str]:
    """The prompt that asks for answers and clues, for each topic."""
    rules = LESSONS.format(lessons="\n".join(f"- {x['text']}" for x in lessons)) if lessons else ""
    return {topic: PROPOSE.format(topic=topic, day=day, articles=_shown(a for a in articles if a["topic"] == topic),
                                  count=PER_TOPIC, inside=IN_HEADLINE, lessons=rules, more=more) for topic in TOPICS}


def judge(candidates: list[dict], articles: list[Article], llm: Model) -> tuple[list[dict], list[dict[str, str]]]:
    """Keeps the clues that a model finds true, fair and clear. Returns (kept, rejected)."""
    if not candidates:
        return [], []
    shown = [{"answer": c["answer"], "article_id": c["article_id"],
              "clues": [{"id": f"{i}{'abcdefghij'[j]}", "style": clue["style"], "text": clue["text"]}
                        for j, clue in enumerate(c["clues"][:10])]} for i, c in enumerate(candidates)]
    used = {c["article_id"] for c in candidates}
    prompt = CHECK.format(articles=_shown(a for a in articles if a["id"] in used),
                          candidates="\n".join(json.dumps(c, ensure_ascii=False) for c in shown))
    verdicts = {v["id"]: v for v in ask_list(llm, CREATOR_MODEL, EDITOR, prompt, "verdicts")
                if isinstance(v, dict) and isinstance(v.get("id"), str)}
    kept, rejected = [], []
    for candidate, listed in zip(candidates, shown):
        clues = []
        for clue in listed["clues"]:
            verdict = verdicts.get(clue["id"], {"reason": "no verdict"})
            if verdict.get("ok") is True:
                clues.append({"style": clue["style"], "text": clue["text"], "fun": verdict.get("fun") if verdict.get("fun") in (1, 2, 3) else 2})
            else:
                rejected.append({"answer": candidate["answer"], "reason": f"clue check: {verdict.get('reason', 'not ok')}"})
        if clues:
            kept.append(candidate | {"clues": clues})
    return kept, rejected


def _mix_is_fine(words: Iterable[dict]) -> bool:
    words = list(words)
    inside = sum(w["answer_in_headline"] for w in words)
    return ({w["topic"] for w in words} == set(TOPICS) and inside >= LEAST_IN and len(words) - inside >= LEAST_OUT
            and len({c["style"] for w in words for c in w["clues"]}) >= LEAST_STYLES)


def _select(pool: list[dict], weights: dict[str, float]):
    if len({c["article_id"] for c in pool}) < WORDS or not _mix_is_fine(pool):  # do not search for what cannot be there
        return None
    by_answer = {c["answer"]: c for c in pool}
    layouts = find_layouts(by_answer, LAYOUTS, article_of={a: c["article_id"] for a, c in by_answer.items()},
                           accept=lambda answers: _mix_is_fine(by_answer[a] for a in answers))
    return choose(layouts, pool, weights)


def _have(pool: list[dict]) -> str:
    topics = Counter(c["topic"] for c in pool)
    return (f"{len(pool)} usable answers from {len({c['article_id'] for c in pool})} articles ("
            + ", ".join(f"{t} {topics[t]}" for t in TOPICS) + f"), {sum(c['answer_in_headline'] for c in pool)} of them in their headline")


def create(day: str, articles: list[Article], state: dict, llm: Model, puzzle_id: str,
           on_event: Callable[[dict], None] = lambda event: None) -> tuple[dict, dict]:
    """A checked puzzle that nobody has played yet, and its trace with no turns. Events hold no answers."""
    by_id = {a["id"]: a for a in articles}
    pool: list[dict] = []
    rejected: list[dict[str, str]] = []
    asked, dropped = Counter(), Counter()  # totals over both tries
    prompts: list[str] = []
    chosen, more = None, ""
    for _ in range(2):  # the second time only when the first answers give no valid grid
        questions = _questions(day, articles, state["lessons"], more)
        prompts += questions.values()
        proposed = {topic: ask_list(llm, CREATOR_MODEL, SETTER, prompt, "candidates") for topic, prompt in questions.items()}
        asked.update({t: len(items) for t, items in proposed.items()})
        on_event({"type": "candidates", "proposed": dict(asked)})
        fresh, by_code = usable_candidates((i for items in proposed.values() for i in items), articles)
        fresh = [c for c in fresh if c["answer"] not in {p["answer"] for p in pool}]
        good, by_model = judge(fresh, articles, llm)
        pool += good
        rejected += by_code + by_model
        dropped.update(rejected_by_code=len(by_code), rejected_by_model=len(by_model))
        on_event({"type": "checks", "usable": len(pool), **dropped})
        if chosen := _select(pool, state["weights"]):
            break
        more = MORE.format(have=_have(pool), count=PER_TOPIC, used=", ".join(c["answer"] for c in pool) or "none")
    if not chosen:
        for prompt in prompts:  # or every later run would get the same answers, and fail in the same way
            llm.forget(CREATOR_MODEL, SETTER, prompt)
        raise CreateError(f"{day}: no valid puzzle after asking twice. There were {_have(pool)}. A puzzle needs {WORDS} words "
                          f"that cross, one per article, every topic, at least {LEAST_IN} answers in their headline and "
                          f"{LEAST_OUT} not, and {LEAST_STYLES} clue styles.")
    layout, clues = chosen
    by_answer = {c["answer"]: c for c in pool}
    puzzle = make_puzzle(layout, puzzle_id, day, {
        a: {"clue": clue["text"], "topic": by_answer[a]["topic"], "source": by_id[by_answer[a]["article_id"]]}
        for a, clue in clues.items()})
    chances = expected(state["weights"], layout, by_answer, clues)
    words = [{"id": s.id, "answer": s.answer, "clue": clues[s.answer]["text"], "style": clues[s.answer]["style"],
              "in_headline": by_answer[s.answer]["answer_in_headline"], "topic": by_answer[s.answer]["topic"],
              "predicted": {who: round(chances[who][s.answer], 3) for who in LIMIT}} for s in layout.slots]
    on_event({"type": "layout", "grid": ["".join("#" if c == "#" else "." for c in row) for row in layout.grid],
              "words": [{"id": s.id, "direction": s.direction, "row": s.row, "col": s.col, "length": len(s.answer),
                         "clue": clues[s.answer]["text"]} for s in layout.slots]})
    return puzzle, {"id": puzzle_id, "news_date": day, "creator_version": state["version"],
                    "candidates_considered": asked.total(), "rejected": rejected, "words": words,
                    "predicted_solves": {who: round(sum(chances[who].values()), 2) for who in LIMIT}, "turns": {}}
