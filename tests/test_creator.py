import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from check_puzzle import LIMIT, check
from engine import creator, learner
from engine.news import TOPICS
from tests.helpers import DAY, Script
from tests.test_grid import POOL

# One article per word; every other article has its word in the headline.
ARTICLES = [{"id": f"{TOPICS[i % 3]}-{i}", "topic": TOPICS[i % 3], "url": f"https://example.com/{i}", "published_date": DAY,
             "title": f"Town talks of {word.lower() if i % 2 else 'nothing else'} {i}",
             "body": f"People in town number {i} saw the {word.lower()} on Monday."} for i, word in enumerate(POOL)]


def item(i, **changes):
    return {"answer": POOL[i], "article_id": ARTICLES[i]["id"], "evidence": ARTICLES[i]["body"],
            "clues": [{"style": s, "text": f"Plain {s} hint {i}"} for s in learner.STYLES]} | changes


def good_answer(prompt):
    """Proposes every word of the topic in the prompt, and passes every clue."""
    if "<candidates>" in prompt:
        ids = re.findall(r'"id": "(\w+)"', prompt.split("<candidates>")[1])
        return json.dumps({"verdicts": [{"id": i, "ok": True, "fun": 2} for i in ids]})
    return json.dumps({"candidates": [item(i) for i, a in enumerate(ARTICLES) if f'id="{a["id"]}"' in prompt]})


def create(answer, state=None):
    llm = Script(answer)
    events = []
    puzzle, trace = creator.create(DAY, ARTICLES, state or learner.new_state([DAY]), llm, "round-1", events.append)
    return puzzle, trace, llm, events


class Create(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.puzzle, cls.trace, cls.llm, cls.events = create(good_answer)

    def test_puzzle_is_valid_and_keeps_every_hard_rule(self):
        self.assertEqual(check(self.puzzle), [])
        words = self.trace["words"]
        self.assertEqual({w["topic"] for w in words}, set(TOPICS))
        self.assertEqual(len({w["source"]["url"] for w in self.puzzle["words"]}), 8)
        self.assertTrue(2 <= sum(w["in_headline"] for w in words) <= 6)
        self.assertGreaterEqual(len({w["style"] for w in words}), 2)

    def test_trace_has_the_agreed_fields(self):
        self.assertEqual(set(self.trace), {"id", "news_date", "creator_version", "candidates_considered", "rejected",
                                           "words", "predicted_solves", "turns"})
        self.assertEqual((self.trace["id"], self.trace["news_date"], self.trace["creator_version"]), ("round-1", DAY, 0))
        self.assertEqual(self.trace["candidates_considered"], len(POOL))
        for w, listed in zip(self.trace["words"], self.puzzle["words"], strict=True):
            self.assertEqual(set(w), {"id", "answer", "clue", "style", "in_headline", "topic", "predicted"})
            self.assertEqual((w["id"], w["answer"], w["clue"]), (listed["id"], listed["answer"], listed["clue"]))
            self.assertEqual(w["in_headline"], POOL.index(w["answer"]) % 2 == 1)
        for who in LIMIT:
            self.assertAlmostEqual(self.trace["predicted_solves"][who], sum(w["predicted"][who] for w in self.trace["words"]), places=1)

    def test_same_answers_same_puzzle(self):
        self.assertEqual(create(good_answer)[:2], (self.puzzle, self.trace))

    def test_one_proposal_per_topic_and_one_check(self):
        prompts = [a["prompt"] for a in self.llm.asked]
        self.assertEqual(len(prompts), 4)
        self.assertEqual({a["model"] for a in self.llm.asked}, {"claude-opus-5-6"})
        for topic, prompt in zip(TOPICS, prompts):
            for article in ARTICLES:
                self.assertEqual(article["body"] in prompt, article["topic"] == topic)

    def test_proposal_asks_for_enough_headline_answers(self):
        self.assertRegex(self.llm.asked[0]["prompt"], r"[Aa]t least 6[^.]*headline")

    def test_events_before_play_hold_no_answer(self):
        self.assertEqual([e["type"] for e in self.events], ["candidates", "checks", "layout"])
        text = json.dumps(self.events)
        for answer in POOL:
            self.assertNotIn(answer, text)
        layout = self.events[-1]
        self.assertEqual([[c == "#" for c in row] for row in layout["grid"]], [[c == "#" for c in row] for row in self.puzzle["grid"]])


class Steps(unittest.TestCase):
    def test_lessons_reach_the_proposal(self):
        state = learner.new_state([DAY]) | {"lessons": [{"text": "Name the sport.", "evidence": "SECRET EVIDENCE"}]}
        _, _, llm, _ = create(good_answer, state)
        for asked in llm.asked[:3]:
            self.assertIn("Name the sport.", asked["prompt"])
        self.assertNotIn("Name the sport.", llm.asked[3]["prompt"])

    def test_clue_that_fails_or_misses_its_verdict_is_dropped_with_the_reason(self):
        def strict(prompt):
            found = json.loads(good_answer(prompt))
            if "verdicts" in found:
                found["verdicts"] = [v | ({"ok": False, "reason": "two answers fit"} if v["id"].endswith("a") else {})
                                     for v in found["verdicts"] if not v["id"].endswith("b")]
            return json.dumps(found)

        with self.assertRaises(creator.CreateError):  # only body clues are left, so there are never two styles
            create(strict)
        kept, rejected = creator.judge([item(0, topic="sports")], ARTICLES, Script(strict))
        self.assertEqual([c["style"] for c in kept[0]["clues"]], ["body"])
        self.assertEqual(kept[0]["clues"][0]["fun"], 2)
        self.assertEqual([r["reason"] for r in rejected], ["clue check: two answers fit", "clue check: no verdict"])

    def test_check_does_not_ask_about_difficulty_and_shows_the_article(self):
        llm = Script(good_answer)
        creator.judge([item(0)], ARTICLES, llm)
        self.assertIn(ARTICLES[0]["body"], llm.asked[0]["prompt"])
        self.assertNotIn(ARTICLES[1]["body"], llm.asked[0]["prompt"])
        self.assertIn("Do not judge how hard", llm.asked[0]["prompt"])

    def test_too_few_headline_answers_asks_once_more_and_says_what_is_missing(self):
        rounds = []

        def thin(prompt):
            if "<candidates>" in prompt:
                return good_answer(prompt)
            rounds.append(prompt)
            found = json.loads(good_answer(prompt))["candidates"]
            if len(rounds) <= 3:
                found = [c for c in found if POOL.index(c["answer"]) % 2 == 0]
            return json.dumps({"candidates": found})

        puzzle, trace, llm, _ = create(thin)
        self.assertEqual(len(rounds), 6)
        self.assertRegex(rounds[3], "headline")
        self.assertIn("TRAILER", rounds[3].split("</articles>")[1])  # an answer it already has
        self.assertGreaterEqual(sum(w["in_headline"] for w in trace["words"]), 2)
        self.assertEqual(check(puzzle), [])

    def test_events_of_a_second_request_hold_the_totals_so_far(self):
        def with_a_false_quote(prompt):
            if "<candidates>" in prompt:
                return good_answer(prompt)
            return json.dumps({"candidates": json.loads(good_answer(prompt))["candidates"] + [item(0, evidence="Never written.")]})

        events = []
        with mock.patch.object(creator, "_select", return_value=None), self.assertRaises(creator.CreateError):
            creator.create(DAY, ARTICLES, learner.new_state([DAY]), Script(with_a_false_quote), "round-1", events.append)
        proposed, checks, proposed_again, checks_again = events
        self.assertEqual(proposed_again["proposed"], {t: 2 * n for t, n in proposed["proposed"].items()})
        self.assertEqual((checks["rejected_by_code"], checks_again["rejected_by_code"]), (3, 6))

    def test_hopeless_news_fails_with_a_clear_message_after_one_more_try(self):
        llm = Script(lambda p: good_answer(p) if "<candidates>" in p else json.dumps({"candidates": []}))
        with self.assertRaisesRegex(creator.CreateError, "2026-01-05.*0 usable"):
            creator.create(DAY, ARTICLES, learner.new_state([DAY]), llm, "round-1")
        self.assertEqual(len(llm.asked), 6)

    def test_answers_that_gave_no_puzzle_are_not_used_again_by_a_later_run(self):
        with tempfile.TemporaryDirectory() as folder:
            def run(answer):
                llm = Script(answer)
                llm.cache = Path(folder)
                return creator.create(DAY, ARTICLES, learner.new_state([DAY]), llm, "round-1")[0], llm

            with self.assertRaises(creator.CreateError):  # readable, but too few words for a grid
                run(lambda p: good_answer(p) if "<candidates>" in p else json.dumps({"candidates": json.loads(good_answer(p))["candidates"][:1]}))
            puzzle, llm = run(good_answer)
            self.assertEqual(check(puzzle), [])
            again, llm = run(good_answer)
            self.assertEqual((again, llm.asked), (puzzle, []))  # answers that did give a puzzle are kept


if __name__ == "__main__":
    unittest.main()
