"""The improvement log and the comparison, as text for people. Only numbers from the run go in."""
from statistics import mean

from check_puzzle import LIMIT
from engine.checks import STYLES
from engine.learner import BAND
from engine.llm import CREATOR_MODEL, PLAYER_MODEL
from engine.player import BODY_WORDS

FAKE = ("> **Made with the fake model and made-up news.** This shows that the loop works. It says nothing about how good "
        "the real creator is.\n\n")
NAMES = {who: who.replace("_", " ") for who in LIMIT}


def _cells(*cells: object) -> str:
    return "| " + " | ".join(str(c).replace("|", "/").replace("\n", " ") for c in cells) + " |\n"


def _table(head: list[str], rows: list[list]) -> str:
    return _cells(*head) + _cells(*["---"] * len(head)) + "".join(_cells(*row) for row in rows) + "\n"


def improvement_log(entries: list[dict], traces: list[dict], fake: bool) -> str:
    models = "the fake model" if fake else f"`{PLAYER_MODEL}`; the creator is `{CREATOR_MODEL}`"
    text = (f"# Improvement log\n\n{FAKE if fake else ''}Written by the code after every round. The goal is that each persona solves "
            f"{BAND[0]} or {BAND[1]} of the 8 words. \"Expected\" is what the creator predicted before anybody played.\n\n"
            f"The player is {models}. It reads every headline, and the first {BODY_WORDS} words of each article in its own "
            "topic. Its fingerprint (a hash of its code with the prompts, its model and its miss limits) was "
            f"{', '.join(f'`{f}`' for f in dict.fromkeys(e['player_fingerprint'] for e in entries))} in every round.\n\n## All rounds\n\n")
    text += _table(["Round", "News of", "Creator", *(f"{n}: solved (expected)" for n in NAMES.values()), "In 5-6", "Mean miss of the prediction"],
                   [[e["round"], e["news_date"], f"v{e['creator_version']}",
                     *(f"{p['solved']} ({p['predicted']:.1f})" for p in (e["personas"][who] for who in LIMIT)),
                     f"{sum(p['in_band'] for p in e['personas'].values())} of {len(LIMIT)}",
                     f"{mean(abs(p['solved'] - p['predicted']) for p in e['personas'].values()):.1f} words"] for e in entries])
    text += ("Weights are on the log-odds scale: 0 means no effect, and +1 lifts a 50% chance of solving a word to 73%. "
             "\"Easier\" and \"harder\" compare the new estimate with the one before. "
             "The weights overlap: one easy or hard puzzle moves several of them at once, so read them together.\n\n")
    for e, trace in zip(entries, traces, strict=True):
        words = trace["words"]
        text += f"## Round {e['round']}: news of {e['news_date']}, puzzle by creator v{e['creator_version']}\n\n"
        text += (f"Clues in this puzzle: {', '.join(f'{sum(w['style'] == s for w in words)} {s}' for s in STYLES)}. "
                 f"{sum(w['in_headline'] for w in words)} of 8 answers stand in their headline.\n\n")
        text += _table(["Persona", "Solved", "Expected", "In 5-6", "Gave up"],
                       [[NAMES[who], p["solved"], f"{p['predicted']:.1f}", "yes" if p["in_band"] else
                         "no, too hard" if p["solved"] < BAND[0] else "no, too easy", "yes" if p["gave_up"] else "no"]
                        for who, p in e["personas"].items()])
        text += f"**What the creator changed (v{e['creator_version']} to v{e['creator_version'] + 1})**\n\n"
        text += "Its estimate of what makes a word easy or hard, which decides the next words and clue styles:\n\n"
        text += "".join(f"- {c['label']}: {'easier' if c['new'] > c['old'] else 'harder'} than it thought "
                        f"({c['old']:+.2f} to {c['new']:+.2f})\n" for c in e["weight_changes"]) or "- no change\n"
        text += "\nLessons added to its clue-writing prompt:\n\n"
        text += "".join(f"- {x['text']} *Why: {x['evidence']}*\n" for x in e["lessons_added"]) or "- none\n"
        text += "\nLessons removed or rewritten:\n\n"
        text += ("".join(f"- {x}\n" for x in e["lessons_removed"]) or "- none\n") + "\n"
    return text


def comparison(data: dict, fake: bool) -> str:
    days, repeats, versions = data["days"], data["replicates"], data["versions"]
    (old, before), (new, after) = versions.items()

    def distance(version: dict, day: str, who: str) -> float:
        return mean(max(BAND[0] - p["solved"], p["solved"] - BAND[1], 0) for p in version["plays"]
                    if (p["day"], p["persona"]) == (day, who))

    pairs = [(day, who, distance(before, day, who), distance(after, day, who)) for day in days for who in LIMIT]
    closer, farther = sum(b < a for *_, a, b in pairs), sum(b > a for *_, a, b in pairs)
    gain = before["mean_distance"] - after["mean_distance"]
    signs = (gain, after["in_band_share"] - before["in_band_share"], closer - farther)  # above 0: better
    if signs[0] > 0 and signs[1] >= 0 and signs[2] > 0:
        verdict = f"{new} was closer to the goal than {old} on these days."
    elif max(signs) > 0:
        verdict = (f"The result is mixed: {new} did better than {old} on these days by some of these measures, but not by all. "
                   "This does not show an improvement.")
    elif min(signs) < 0:
        verdict = f"{new} did worse than {old} on these days."
    else:
        verdict = f"{new} was no closer to the goal than {old} on these days: this does not show an improvement."
    text = (f"# Creator {old} against {new}\n\n{FAKE if fake else ''}Both made one puzzle from the news of each of {', '.join(days)}, days that "
            f"neither had seen. Each puzzle was played {repeats} times by each persona. Nothing here was used for learning.\n\n")
    text += _table(["Creator", f"Plays with {BAND[0]} or {BAND[1]} solved", "Mean distance from the goal, in words"],
                   [[name, f"{v['in_band_share']:.0%}", f"{v['mean_distance']:.2f}"] for name, v in versions.items()])
    text += (f"{verdict} Of the {len(pairs)} pairs of a day and a persona, {new} was closer in {closer}, farther in {farther} and "
             f"equal in {len(pairs) - closer - farther}.\n\n**How much to trust this:** {len(before['plays'])} plays per creator, but only "
             f"{len(days)} puzzles each. Plays of the same puzzle are not independent, so treat this as {len(days)} "
             "comparisons: an indication, not a proof.\n\n## Solved words, one number per repeat\n\n")
    text += _table(["News of", "Persona", *versions],
                   [[day, NAMES[who], *(", ".join(str(p["solved"]) for p in v["plays"] if (p["day"], p["persona"]) == (day, who))
                                        for v in versions.values())] for day in days for who in LIMIT])
    return text
