import itertools
import json
import math
import random
import unittest
from pathlib import Path

from check_puzzle import LIMIT
from engine import learner
from engine.grid import find_layouts
from tests.helpers import DAY, TOPIC, Script, puzzle
from tests.test_grid import POOL

LESSONS = json.dumps({"lessons": [{"text": "Say which sport it is.", "evidence": "WICKET was missed twice."}]})


def word(topic="sports", in_headline=False, style="body", length=6, crossings=2):
    return {"topic": topic, "in_headline": in_headline, "style": style, "length": length, "crossings": crossings}


def seen(persona, solved, **features):
    return word(**features) | {"persona": persona, "solved": solved}


def trace(turns):
    words = [{"id": w["id"], "answer": w["answer"], "clue": w["clue"], "style": "body", "in_headline": w["id"] == "3A",
              "topic": w["topic"], "predicted": dict.fromkeys(LIMIT, 0.7)} for w in puzzle()["words"]]
    return {"id": "round-1", "news_date": DAY, "creator_version": 0, "words": words,
            "predicted_solves": dict.fromkeys(LIMIT, 5.6), "turns": turns}


def turn(word_id, guess, correct):
    return {"word": word_id, "pattern_before": "", "guess": guess, "correct": correct, "miss_streak": 0}


TURNS = {"sports_fan": [turn("2D", "POCKET", False), turn("7A", "ACTOR", True), turn("2D", "WICKET", True),
                        turn("1D", "", False), turn("3A", "ALARM", False), turn("4D", "", False)],
         "entertainment_fan": [turn("3A", "ALBUM", True)], "current_affairs_fan": []}


def played():
    p = puzzle()
    for play in p["plays"]:
        turns = TURNS[play["persona"]]
        play |= {"attempts": [{"word": t["word"], "guess": t["guess"]} for t in turns],
                 "words_solved": sum(t["correct"] for t in turns), "gave_up": play["persona"] == "sports_fan"}
    return p


class Numbers(unittest.TestCase):
    def test_before_any_play_every_word_has_the_same_chance(self):
        weights = learner.new_state([DAY])["weights"]
        for persona, own, style, length in itertools.product(LIMIT, learner.TOPICS, learner.STYLES, (3, 9)):
            self.assertAlmostEqual(learner.chance(weights, persona, word(own, True, style, length)), 0.7)

    def test_predictions_move_towards_what_happened(self):
        plays = [seen("sports_fan", 1, topic="sports")] * 6 + [seen("sports_fan", 0, topic="entertainment")] * 6
        weights = learner.fit(plays)
        own, other = (learner.chance(weights, "sports_fan", word(t)) for t in ("sports", "entertainment"))
        self.assertGreater(own, 0.7)
        self.assertLess(other, own - 0.35)
        # It learned about "own topic", so it carries over to a persona it has not seen.
        self.assertGreater(learner.chance(weights, "entertainment_fan", word("entertainment")),
                           learner.chance(weights, "entertainment_fan", word("sports")))

    def test_styles_headline_length_and_crossings_are_told_apart(self):
        for low, high in [({"style": "body"}, {"style": "direct"}), ({"in_headline": False}, {"in_headline": True}),
                          ({"length": 9}, {"length": 4}), ({"crossings": 1}, {"crossings": 3})]:
            weights = learner.fit([seen(p, 0, **low) for p in LIMIT] * 4 + [seen(p, 1, **high) for p in LIMIT] * 4)
            self.assertGreater(learner.chance(weights, "sports_fan", word(**high)),
                               learner.chance(weights, "sports_fan", word(**low)) + 0.2, high)

    def test_fit_recovers_the_chances_behind_many_plays(self):
        rng = random.Random(0)
        real = learner.new_state([DAY])["weights"] | {"bias": 0.2, "own_topic": 1.0, "style_direct": 0.8, "length": -0.4}
        plays = []
        for _ in range(3000):
            persona = rng.choice(list(LIMIT))
            w = word(rng.choice(learner.TOPICS), rng.random() < 0.4, rng.choice(learner.STYLES), rng.randint(3, 9), rng.randint(1, 4))
            plays.append(w | {"persona": persona, "solved": int(rng.random() < learner.chance(real, persona, w))})
        found = learner.fit(plays)
        for persona, w in itertools.product(LIMIT, (word(), word("entertainment", True, "direct", 4))):
            self.assertAlmostEqual(learner.chance(found, persona, w), learner.chance(real, persona, w), delta=0.07)

    def test_fit_is_the_same_every_time_and_stays_finite_on_one_sided_plays(self):
        plays = [seen(p, 1, style=s) for p in LIMIT for s in learner.STYLES] * 40
        weights = learner.fit(plays)
        self.assertEqual(weights, learner.fit(plays))
        self.assertTrue(all(abs(v) < 5 for v in weights.values()))
        self.assertEqual(learner.fit([]), learner.new_state([DAY])["weights"])

    def test_chance_of_five_or_six_matches_counting_every_outcome(self):
        ps = [0.9, 0.2, 0.7, 0.5, 0.35, 0.99, 0.6, 0.8]
        total = sum(math.prod(p if hit else 1 - p for p, hit in zip(ps, hits))
                    for hits in itertools.product((0, 1), repeat=8) if sum(hits) in (5, 6))
        self.assertAlmostEqual(learner.band_chance(ps), total)


class Choosing(unittest.TestCase):
    def candidates(self):
        return [{"answer": a, "article_id": a, "topic": learner.TOPICS[i % 3], "length": len(a), "answer_in_headline": i % 2 == 0,
                 "clues": [{"style": s, "text": f"{s} clue", "fun": 2} for s in learner.STYLES]} for i, a in enumerate(POOL)]

    def test_chooses_the_clues_that_bring_the_expected_solves_into_the_band(self):
        layouts = find_layouts(POOL, count=15, seed=1)
        base = learner.new_state([DAY])["weights"]
        for change in ({"style_body": -4.0, "style_direct": 4.0}, {"bias": 3.0, "style_body": -5.0}):
            weights = base | change
            layout, clues = learner.choose(layouts, self.candidates(), weights)
            self.assertEqual(set(clues), {s.answer for s in layout.slots})
            self.assertGreaterEqual(len({c["style"] for c in clues.values()}), 2)
            solves = learner.expected(weights, layout, {c["answer"]: c for c in self.candidates()}, clues)
            for persona, chances in solves.items():
                self.assertTrue(4.6 < sum(chances.values()) < 6.4, (persona, sum(chances.values())))

    def test_same_input_same_choice_and_one_style_is_refused(self):
        layouts = find_layouts(POOL, count=5, seed=1)
        weights = learner.new_state([DAY])["weights"]
        self.assertEqual(learner.choose(layouts, self.candidates(), weights), learner.choose(layouts, self.candidates(), weights))
        plain = [c | {"clues": c["clues"][:1]} for c in self.candidates()]
        self.assertIsNone(learner.choose(layouts, plain, weights))


    def test_no_clue_gives_away_another_answer_of_the_puzzle(self):
        layouts = find_layouts(POOL, count=15, seed=1)
        plain = self.candidates()
        weights = learner.new_state([DAY])["weights"]
        layout, clues = learner.choose(layouts, plain, weights)
        victim, other = [s.answer for s in layout.slots][:2]
        for c in plain:
            if c["answer"] == victim:  # the clue that was chosen now names another answer of the same grid
                c["clues"] = [k | {"text": f"Seen with the {other.lower()}"} if k["style"] == clues[victim]["style"] else k
                              for k in c["clues"]]
        layout, clues = learner.choose(layouts, plain, weights)
        answers = [s.answer for s in layout.slots]
        for answer, clue in clues.items():
            for a in answers:
                self.assertNotIn(a.lower(), clue["text"].lower().split(), (answer, a))


class FromPlay(unittest.TestCase):
    def test_one_observation_per_word_that_was_tried(self):
        found = learner.observations(played(), trace(TURNS))
        self.assertEqual({(o["persona"], o["answer"]): o["solved"] for o in found}, {
            ("sports_fan", "WICKET"): 1, ("sports_fan", "ACTOR"): 1, ("sports_fan", "TRAILER"): 0,
            ("sports_fan", "ALBUM"): 0, ("sports_fan", "BUDGET"): 0, ("entertainment_fan", "ALBUM"): 1})
        album = next(o for o in found if o["answer"] == "ALBUM")
        self.assertEqual({k: album[k] for k in word()}, word("entertainment", True, "body", 5, 3))

    def learn(self, state, reply=LESSONS):
        llm = Script([reply])
        new, entry = learner.learn(state, 1, played(), trace(TURNS), llm, "abc")
        return new, entry, llm

    def test_new_state_and_log_entry(self):
        old = learner.new_state([DAY])
        old["lessons"] = [{"text": "Old rule.", "evidence": "x"}]
        new, entry, _ = self.learn(old)
        self.assertEqual((old["version"], new["version"], len(old["observations"]), len(new["observations"])), (0, 1, 0, 6))
        self.assertEqual(new["weights"], learner.fit(new["observations"]))
        self.assertEqual(new["lessons"], json.loads(LESSONS)["lessons"])
        self.assertEqual(set(entry), {"round", "news_date", "creator_version", "player_fingerprint", "personas",
                                      "weight_changes", "lessons_added", "lessons_removed"})
        self.assertEqual(entry["personas"]["sports_fan"], {"solved": 2, "gave_up": True, "in_band": False, "predicted": 5.6})
        self.assertEqual((entry["lessons_added"], entry["lessons_removed"]), (new["lessons"], ["Old rule."]))
        for change in entry["weight_changes"]:
            self.assertEqual(change["new"], new["weights"][change["feature"]])
            self.assertEqual(change["old"], old["weights"][change["feature"]])
            self.assertTrue(change["label"])

    def test_lessons_are_written_from_results_only_and_are_at_most_eight(self):
        many = json.dumps({"lessons": [{"text": f"Rule {i}", "evidence": "e"} for i in range(12)] + [{"text": 3}]})
        old = learner.new_state([DAY]) | {"lessons": [{"text": "Old rule.", "evidence": "x"}]}
        new, _, llm = self.learn(old, many)
        self.assertEqual([x["text"] for x in new["lessons"]], [f"Rule {i}" for i in range(8)])
        prompt = llm.asked[0]["prompt"]
        for text in ("WICKET", "POCKET", "ALARM", "Old rule.", "never tried"):
            self.assertIn(text, prompt)
        self.assertEqual(llm.asked[0]["model"], "claude-opus-5-6")

    def test_creator_side_never_reads_the_player(self):
        for name in ("learner", "creator", "grid", "checks"):
            source = (Path(learner.__file__).parent / f"{name}.py").read_text()
            self.assertNotRegex(source, r"(import|from)[^\n]*\bplayer\b", name)


if __name__ == "__main__":
    unittest.main()
