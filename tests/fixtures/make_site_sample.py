"""Writes SAMPLE engine output for the website: `python3 tests/fixtures/make_site_sample.py [folder]`.

Every headline, clue, play and number here is made up. The SAMPLE file it leaves in the folder makes the
site show a "sample data" banner.
"""
import json
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))
from engine.grid import crossings, find_layouts, make_puzzle  # noqa: E402

LIMIT = {"sports_fan": 3, "entertainment_fan": 4, "current_affairs_fan": 6}
OWN = {"sports_fan": "sports", "entertainment_fan": "entertainment", "current_affairs_fan": "current_affairs"}
BANK = """
WICKET|s|Last-ball wicket seals one-run win for Coastal Kings|It fell on the final ball to settle a one-run game
MEDAL|s|Teenage sprinter wins her first medal at state meet|A teenage sprinter took home her first one
KEEPER|s|Keeper saves three penalties in cup shootout|The one in gloves who stopped three spot kicks
INNINGS|s|Captain's patient innings saves the Test|A batter's long stay that rescued a draw
SPINNER|s|Young spinner takes seven on debut|Slow bowler who claimed seven in a first match
RELAY|s|Baton slip costs relay team a place in the final|Race where a dropped baton ended four runners' hopes
STUMPS|s|Rain forces early stumps on day two|Three sticks, or the end of a day's play
HOCKEY|s|Hockey league returns with eight city teams|Eight cities signed up for this stick-and-ball league
GOAL|s|Injury-time goal lifts Harbour FC off the bottom|It came in added time and moved Harbour FC up
COACH|s|Coach steps down after nine seasons|Nine seasons on, this team boss walked away
SQUAD|s|Selectors name a 15-member squad for the island tour|Fifteen players picked for a tour
SERVE|s|New serve takes qualifier into the quarterfinals|Tennis stroke a qualifier rebuilt over the winter
DERBY|s|City derby ends level after late red card|Match between neighbours that finished all square
TITLE|s|Chess prodigy, 14, defends national title|What a 14-year-old chess player kept
OVERS|s|Match cut to twelve overs a side|Sets of six balls; rain left each side only twelve
PITCH|s|Groundstaff relay pitch in record four days|Strip that the ground crew rebuilt in four days
ARCHER|s|Archer misses gold by a single point|One point short of gold, bow in hand
RUNNER|s|Runner completes desert race in old sandals|He crossed a desert course in worn sandals
TRAILER|e|Space drama trailer breaks one-day viewing record|Two-minute preview that beat a one-day record
ALBUM|e|Band drops surprise eleven-song album at midnight|Eleven new songs arrived together at midnight
ACTOR|e|Actor learns sign language for lead role|Performer who learned to sign for a part
SINGER|e|Singer returns to stage after six-year break|Vocalist back after six quiet years
SEQUEL|e|Sequel to monsoon comedy begins filming|Second film in a rainy-season comedy story
STREAM|e|Viewers stream village drama eight million times|Watch online, as millions did with a village drama
COMEDY|e|Low-budget comedy tops the weekend box office|Cheap to make, it made the weekend laugh
LYRICS|e|Poet, 82, writes lyrics for a dance hit|An 82-year-old poet supplied them for a dance tune
CINEMA|e|Oldest cinema in port town reopens|Port-town hall that is showing films again
DANCE|e|Folk dance from the hills goes viral|Hill-country steps that the internet copied
STUDIO|e|Studio moves its shoot to a salt flat|Film company that swapped sets for a salt desert
DRAMA|e|Courtroom drama wins best screenplay|Its screenplay, set before a judge, won a prize
TICKET|e|Festival ticket prices cut for students|Students now pay less for this festival slip
GUITAR|e|Lost guitar returned to folk star after decade|Six strings reunited with their owner ten years on
SCREEN|e|Open-air screen draws thousands to the beach|Big white rectangle that filled a beach with viewers
POSTER|e|Hand-painted poster sells for a record sum|Painted film advert that fetched a record price
CAMEO|e|Director makes a cameo in her own thriller|A director's brief turn in her own film
CHORUS|e|School choir sings chorus on chart topper|Part of a hit song handed to a school choir
TUNES|e|Composer hides bird calls in film tunes|Film melodies with birds hidden inside
ENCORE|e|Third encore keeps crowd past midnight|Shout for more; one crowd got three
BUDGET|c|City budget raises school funding|Annual spending plan that gave schools more
MERGER|c|Two regional airlines agree a merger|Deal to turn two small airlines into one
SOLAR|c|Solar park to power forty thousand homes|Kind of park that will light forty thousand homes
TUNNEL|c|Hill tunnel opens a year ahead of plan|Route through a hill, finished a year early
RUPEE|c|Rupee steadies after three weak weeks|Currency that stopped sliding after three weeks
SENATE|c|Student senate votes for a free bus pass|Campus body that backed free bus travel
BRIDGE|c|River bridge closed for cable repairs|Its cables need work, so the river crossing is shut
METRO|c|Metro line adds night trains|City railway that will now run at night
VOTERS|c|First-time voters queue before dawn|They lined up before sunrise for their first ballot
TARIFF|c|Lower tariff on spare parts begins in January|Import charge that drops on spare parts
SATELLITE|c|Weather satellite sends first storm picture|It photographed a storm from orbit
EXPORT|c|Spice export rises for fifth month|Selling abroad; for spices it grew again
CABINET|c|Cabinet clears plan for coastal rail|Ministers' group that approved a coastal railway
LENDER|c|Lender drops fees on small accounts|Bank that stopped charging small savers
ROBOT|c|Warehouse robot learns to fold cartons|Machine that now folds cartons by itself
PORTAL|c|Tax portal adds five languages|Tax website that now speaks five more languages
DAM|c|Dam gates opened after heavy rain|Rain forced this river wall to open its gates
TREATY|c|Neighbours sign river-sharing treaty|Agreement between neighbours over a shared river
SENSOR|c|Cheap sensor warns farms of frost|Low-cost device that tells farmers about frost
LOAN|c|Women's co-op repays loan two years early|A co-op cleared this debt two years early
PATENT|c|Student wins patent for paper battery|Legal right granted for a battery made of paper
STRIKE|c|Port strike ends after overnight talks|Overnight talks got dock staff back to work
OFFICE|c|Post office to double as a bank branch|Place for letters that will also handle money
LITHIUM|c|Lithium find confirmed in dry lake|Battery metal confirmed under a dry lake
TEA|c|Tea auction moves online|Leaves now sold by online bids
ARENA|s|New arena to host indoor games|Indoor games will move into this new hall
SAILOR|s|Solo sailor rounds the cape in a wooden boat|Alone in a wooden boat, she rounded the cape
NET|s|Broken net delays cup final|A hole in this held up a cup final
RALLY|s|Hill rally won by three seconds|Three seconds decided this race on hill roads
RAP|e|Rap in three languages tops radio list|Spoken-rhythm music, here in three languages
SITAR|e|Sitar lessons fill town hall every Sunday|Long-necked string instrument taught on Sundays
ORCHESTRA|e|Orchestra plays in a moving train|Large group that performed on a moving train
ANIME|e|Anime festival draws record crowd|Japanese animation that pulled in a record crowd
NURSES|c|Nurses get new hostel near hospital|Hospital staff with a new place to live
TRAIN|c|Night train adds a library coach|It now carries a coach full of books
ENGINE|c|Startup tests engine that runs on farm waste|Farm waste powers this test machine
"""
TOPIC = {"s": "sports", "e": "entertainment", "c": "current_affairs"}
STYLES = ["direct", "headline", "body"]
# The same names and labels as engine/learner.py.
FEATURES = {
    "bias": "Every word, whoever plays",
    **{f"is_{who}": f"The {who.replace('_', ' ')} plays" for who in LIMIT},
    "own_topic": "The word is from the persona's own topic", "in_headline": "The answer stands in its headline",
    "own_topic_in_headline": "Own topic and in the headline, on top of both",
    "style_direct": "Direct clue: a definition or a known fact", "style_headline": "Headline clue: leans on what the headline says",
    "style_body": "Body clue: needs a detail from the article text",
    "length": "The answer is two letters longer", "crossings": "One more letter is shared with another word"}
# How the made-up readers really behave, and what the made-up maker believes after 0 to 5 rounds.
TRUE = [-0.4, -0.3, 0.0, 0.3, 1.4, 0.9, -0.4, 0.9, 0.2, -1.1, -0.1, 0.25]
START = [math.log(0.7 / 0.3)] + [0.0] * 11
LESSONS = [
    ("Give readers outside the topic a plain definition as well as the news detail.", "Two readers missed {w} with no guess."),
    ("Do not hang a clue on a number that only the article gives.", "{w} was solved only by the reader who had the full article."),
    ("Keep one short word with many crossings as a way in.", "All readers solved {w} once two letters were filled."),
    ("Avoid clues that fit two common words.", "Wrong guesses for {w} were good answers to the clue as written."),
    ("Name the kind of thing asked for: person, place, object or event.", "Guesses for {w} were the wrong kind of word."),
]


def bank():
    rows = [line.split("|") for line in BANK.strip().splitlines()]
    return [{"answer": a, "topic": TOPIC[t], "title": h, "clue": c} for a, t, h, c in rows]


def features(word, persona):
    own, head = word["topic"] == OWN[persona], word["in_headline"]
    return [1, *(persona == who for who in LIMIT), own, head, own and head, *(word["style"] == style for style in STYLES),
            (len(word["answer"]) - 5) / 2, word["crossings"] - 2]


def chance(weights, word, persona):
    return 1 / (1 + math.exp(-sum(w * f for w, f in zip(weights, features(word, persona)))))


def play(words, persona, rng, ease):
    """Easiest word first; a missed word comes back once if a later answer crosses it."""
    knows = {w["id"]: rng.random() < min(0.97, max(0.05, chance(TRUE, w, persona) + ease)) for w in words}
    order = sorted(words, key=lambda w: (-chance(TRUE, w, persona), w["id"]))
    attempts, streak = [], 0
    for word in order:
        if streak == LIMIT[persona]:
            break
        if knows[word["id"]]:
            guess, streak = word["answer"], 0
        else:
            same = [b["answer"] for b in bank() if len(b["answer"]) == len(word["answer"]) and b["answer"] != word["answer"]]
            guess, streak = rng.choice(same + [""] * 4) if same else "", streak + 1
        attempts.append({"word": word["id"], "guess": guess})
    solved = sum(a["guess"] == {w["id"]: w["answer"] for w in words}[a["word"]] for a in attempts)
    return {"persona": persona, "attempts": attempts, "gave_up": streak == LIMIT[persona], "words_solved": solved}


def turns(puzzle, one_play):
    """The trace's turns, rebuilt from the attempts."""
    filled, streak, out = {}, 0, []
    words = {w["id"]: w for w in puzzle["words"]}
    for a in one_play["attempts"]:
        w = words[a["word"]]
        cells = [(w["row"] + i * (w["direction"] == "down"), w["col"] + i * (w["direction"] == "across"))
                 for i in range(len(w["answer"]))]
        before = " ".join(filled.get(c, "_") for c in cells)
        right = a["guess"] == w["answer"]
        streak = 0 if right else streak + 1
        filled.update(zip(cells, w["answer"]) if right else [])
        out.append({"word": a["word"], "pattern_before": before, "guess": a["guess"], "correct": right, "miss_streak": streak})
    return out


def puzzle_and_trace(pool, puzzle_id, day, version, weights, rng, ease, seed):
    layout = find_layouts([w["answer"] for w in pool], count=1, seed=seed,
                          accept=lambda a: len({w["topic"] for w in pool if w["answer"] in a}) == 3)[0]
    by, crossed = {w["answer"]: w for w in pool}, crossings(layout)
    details = {}
    for a in (s.answer for s in layout.slots):
        w = by[a]
        w.update(in_headline=a.lower() in w["title"].lower(), style=rng.choice(STYLES), crossings=crossed[a])
        slug = "".join(c if c.isalnum() else "-" for c in w["title"].lower())
        details[a] = {"clue": w["clue"], "topic": w["topic"], "source": {
            "title": w["title"], "url": f"https://example.com/sample/{slug}", "published_date": day}}
    bare = make_puzzle(layout, puzzle_id, day, details)
    words = [{"id": w["id"], "answer": w["answer"], "clue": w["clue"],
              **{k: by[w["answer"]][k] for k in ("style", "in_headline", "topic", "crossings")}} for w in bare["words"]]
    plays = [play(words, p, rng, ease[i]) for i, p in enumerate(LIMIT)]
    puzzle = make_puzzle(layout, puzzle_id, day, details, plays)
    guesses = {p: {w["answer"]: round(chance(weights, w, p), 3) for w in words} for p in LIMIT}
    spare = [b["answer"] for b in bank() if b["answer"] not in details]
    by_code = ["the clue contains the answer", "evidence is not in the article", "answer is not in the evidence", "no usable clue"]
    by_model = ["also fits another common word", "needs the article to make sense", "the article says this happened last year",
                "asks for a person, the answer is a place", "two readings are possible"]
    # One entry per dropped clue or dropped idea, so an answer can come up twice and can still be printed.
    rejected = [{"answer": a, "reason": rng.choice(by_code)} for a in rng.sample(spare, 7)]
    rejected += [{"answer": a, "reason": f"clue check: {rng.choice(by_model)}"} for a in rng.sample(spare, 9) + [words[0]["answer"]]]
    trace = {"id": puzzle_id, "news_date": day, "creator_version": version, "candidates_considered": 41, "rejected": rejected,
             "words": [{**{k: v for k, v in w.items() if k != "crossings"},
                        "predicted": {p: guesses[p][w["answer"]] for p in LIMIT}} for w in words],
             "predicted_solves": {p: round(sum(guesses[p].values()), 2) for p in LIMIT},
             "turns": {x["persona"]: turns(puzzle, x) for x in plays}}
    return puzzle, trace


def build(folder):
    rng, pool = random.Random(3), bank()
    rng.shuffle(pool)
    dump = lambda path, data: (path.parent.mkdir(parents=True, exist_ok=True),  # noqa: E731
                               path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8"))
    (folder / "rounds").mkdir(parents=True, exist_ok=True)
    (folder / "SAMPLE").write_text("Made-up data for the website. Not engine output.\n", encoding="utf-8")
    log, weights = [], START
    eases = [(-.35, -.2, .3), (.3, -.25, .25), (-.1, .3, .2), (.05, -.05, .2), (0, .05, .05)] + [(0, .05, .05), (-.05, .05, .1), (.05, 0, .1)]
    jobs = [("rounds", f"round-{i + 1}", date(2026, 12, 21) + timedelta(i)) for i in range(5)]
    jobs += [("finals", f"final-{i + 1}", date(2026, 12, 29) + timedelta(i)) for i in range(3)]
    for n, (kind, name, day) in enumerate(jobs):
        version = min(n, 5)
        puzzle, trace = puzzle_and_trace(pool, name, day.isoformat(), version, weights, rng, eases[n], seed=n)
        used = {w["answer"] for w in puzzle["words"]}
        pool = [w for w in pool if w["answer"] not in used]
        dump(folder / kind / f"{name}.json", puzzle)
        dump(folder / kind / f"{name}.trace.json", trace)
        if kind == "finals":
            continue
        new = [round(w + (t - w) * 0.45, 3) for w, t in zip(weights, TRUE)]
        answers = [w["answer"] for w in puzzle["words"]]
        pick = [LESSONS[n], LESSONS[(n + 2) % 5]][:1 + n % 2]
        log.append({
            "round": n + 1, "news_date": day.isoformat(), "creator_version": version, "player_fingerprint": "sample-000000",
            "personas": {x["persona"]: {"solved": x["words_solved"], "gave_up": x["gave_up"], "in_band": x["words_solved"] in (5, 6),
                                        "predicted": trace["predicted_solves"][x["persona"]]} for x in puzzle["plays"]},
            "weight_changes": [{"feature": f, "label": label, "old": round(o, 3), "new": w}
                               for (f, label), o, w in zip(FEATURES.items(), weights, new) if abs(w - o) >= 0.01],
            "lessons_added": [{"text": t, "evidence": e.format(w=rng.choice(answers))} for t, e in pick],
            "lessons_removed": [LESSONS[n - 2][0]] if n == 4 else []})
        weights = new
    dump(folder / "improvement_log.json", log)
    days = [f"2026-12-{d}" for d in (26, 27, 28)]
    versions = {}
    for version, odds in (("v0", [2, 3, 4, 4, 5, 6, 7, 8]), ("v5", [3, 4, 5, 5, 6, 6, 6, 7])):
        plays = [{"day": d, "persona": p, "replicate": r, "solved": rng.choice(odds)} for d in days for p in LIMIT for r in range(3)]
        away = [max(5 - x["solved"], 0, x["solved"] - 6) for x in plays]
        versions[version] = {"in_band_share": round(away.count(0) / len(away), 3),
                             "mean_distance": round(sum(away) / len(away), 3), "plays": plays}
    dump(folder / "compare" / "comparison.json", {"days": days, "replicates": 3, "versions": versions})


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "site_output")
