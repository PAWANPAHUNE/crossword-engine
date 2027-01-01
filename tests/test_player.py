import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from check_puzzle import LIMIT, check
from engine import player
from tests.helpers import DAY, Script, puzzle

ARTICLES = [{"id": f"{topic}-{i}", "title": f"{topic} headline {i}", "url": f"https://example.com/{topic}/{i}",
             "published_date": DAY, "topic": topic, "body": f"{topic}body{i} " + "filler " * 700 + "endofbody"}
            for topic in ("sports", "entertainment", "current_affairs") for i in (1, 2)]


def say(word, guess):
    return json.dumps({"word": word, "guess": guess})


def play(persona, answers, puzzle_=None):
    llm = Script(answers)
    p = puzzle_ or puzzle()
    result, turns = player.play(persona, "READING", p["words"], llm)
    return result, turns, llm


class Reading(unittest.TestCase):
    def test_full_text_of_the_own_topic_and_headlines_of_everything(self):
        for persona in LIMIT:
            pack = player.reading_pack(persona, ARTICLES)
            for article in ARTICLES:
                self.assertEqual(pack.count(article["title"]), 1)
                own = persona == article["topic"] + "_fan"
                self.assertEqual(article["body"].split()[0] in pack, own)
                self.assertNotIn(article["url"], pack)
                self.assertNotIn(article["id"], pack)
            self.assertNotIn("endofbody", pack)  # cut at 600 words
            self.assertEqual(pack.count("filler"), 2 * 599)

    def test_same_order_for_everyone(self):
        for persona in LIMIT:
            pack = player.reading_pack(persona, ARTICLES)
            places = [pack.index(a["title"]) for a in ARTICLES]
            self.assertEqual(places, sorted(places))


class BoardView(unittest.TestCase):
    def setUp(self):
        self.board = player.Board(puzzle()["words"])

    def test_nothing_of_an_answer_shows_before_a_right_guess(self):
        for word in puzzle()["words"]:
            self.assertEqual(self.board.pattern(word["id"]), " ".join("_" * len(word["answer"])))
        self.board.guess("3A", "ALARM")
        self.assertEqual(self.board.pattern("3A"), "_ _ _ _ _")
        self.assertEqual(self.board.pattern("1D"), "_ _ _ _ _ _ _")

    def test_right_guess_fills_only_the_crossing_letters_of_other_words(self):
        self.assertTrue(self.board.guess("3A", "ALBUM"))
        self.assertEqual(self.board.pattern("1D"), "_ _ A _ _ _ _")
        self.assertEqual(self.board.pattern("4D"), "B _ _ _ _ _")
        self.assertEqual(self.board.pattern("2D"), "_ _ _ _ _ _")

    def test_view_holds_no_answer_and_no_source(self):
        self.board.guess("3A", "ALBUM")
        self.board.guess("1D", "TRAFFIC")
        text = json.dumps(self.board.view())
        for word in puzzle()["words"]:
            self.assertNotIn(word["answer"], text)
            self.assertNotIn(word["source"]["title"], text)
            self.assertNotIn(word["source"]["url"], text)
        self.assertIn("TRAFFIC", text)

    def test_missed_word_opens_again_only_after_it_gains_a_letter(self):
        self.board.guess("1D", "TRAFFIC")
        self.board.guess("4D", "")
        self.assertNotIn("1D", self.board.open())
        self.assertNotIn("4D", self.board.open())
        self.board.guess("2D", "WICKET")  # crosses neither
        self.assertNotIn("1D", self.board.open())
        self.board.guess("3A", "ALBUM")
        self.assertIn("1D", self.board.open())
        self.assertIn("4D", self.board.open())
        self.assertNotIn("3A", self.board.open())


class Playing(unittest.TestCase):
    def test_gives_up_at_the_own_miss_limit(self):
        ids = [w["id"] for w in puzzle()["words"]]
        for persona, limit in LIMIT.items():
            result, turns, _ = play(persona, [say(i, "") for i in ids])
            self.assertEqual((result["gave_up"], result["words_solved"], len(result["attempts"])), (True, 0, limit))
            self.assertEqual([t["miss_streak"] for t in turns], list(range(1, limit + 1)))

    def test_right_guess_resets_the_streak(self):
        result, _, _ = play("sports_fan", [say("1D", "X"), say("2D", "Y"), say("3A", "album!"), say("1D", "X"),
                                           say("5D", "Y"), say("6D", "")])
        self.assertEqual((result["gave_up"], result["words_solved"], len(result["attempts"])), (True, 1, 6))
        self.assertEqual(result["attempts"][2], {"word": "3A", "guess": "ALBUM"})

    def test_solving_everything_ends_without_giving_up(self):
        p = puzzle()
        result, turns, _ = play("sports_fan", [say(w["id"], w["answer"].lower()) for w in p["words"]])
        self.assertEqual((result["gave_up"], result["words_solved"]), (False, 8))
        self.assertEqual(turns[2], {"word": "3A", "pattern_before": "A _ _ _ _", "guess": "ALBUM", "correct": True,
                                    "miss_streak": 0})

    def test_stops_without_giving_up_when_no_word_is_open(self):
        p = puzzle()
        right = {w["id"]: w["answer"] for w in p["words"]}
        # Everything but 2D and 6D is solved; each is missed once after its last new letter.
        answers = [say(i, right[i]) for i in ("1D", "3A", "4D", "5D", "7A", "8A")] + [say("2D", "POCKET"), say("6D", "")]
        result, _, _ = play("sports_fan", answers)
        self.assertEqual((result["gave_up"], result["words_solved"], len(result["attempts"])), (False, 6, 8))

    def test_unusable_reply_is_asked_once_more_then_counts_as_a_miss_on_the_first_open_word(self):
        for bad in ("no idea", say("9A", "X"), '{"word": "1D", "guess": null}', '{"word": ["1D"], "guess": "X"}'):
            _, turns, llm = play("sports_fan", [bad, say("3A", "ALBUM"), bad, bad, say("2D", ""), say("5D", "")])
            self.assertEqual([(t["word"], t["guess"]) for t in turns], [("3A", "ALBUM"), ("1D", ""), ("2D", ""), ("5D", "")])
            self.assertNotEqual(llm.asked[0]["prompt"], llm.asked[1]["prompt"])

    def test_closed_word_is_not_accepted(self):
        _, turns, _ = play("sports_fan", [say("1D", "X"), say("1D", "TRAILER"), say("2D", "Y"), say("3A", "Z")])
        self.assertEqual([t["word"] for t in turns], ["1D", "2D", "3A"])

    def test_plays_pass_the_official_checker(self):
        p = puzzle()
        p["plays"] = [play(who, [say(i, "") for i in ("1D", "2D", "3A", "4D", "5D", "6D")])[0] for who in LIMIT]
        self.assertEqual(check(p), [])


class Sealed(unittest.TestCase):
    def test_prompt_has_the_reading_first_and_no_answer_or_source_after_it(self):
        p = puzzle()
        _, _, llm = play("current_affairs_fan", [say("3A", "ALBUM"), say("7A", "ACTOR")] + [say(i, "") for i in
                                                 ("1D", "2D", "4D", "5D", "6D", "8A")])
        for asked in llm.asked:
            self.assertTrue(asked["prompt"].startswith("READING"))
            for word in p["words"]:
                self.assertNotIn(word["answer"], asked["prompt"] + asked["system"])
                self.assertNotIn(word["source"]["title"], asked["prompt"])
            self.assertNotIn("http", asked["prompt"])
            self.assertEqual(asked["model"], "claude-haiku-5-5")
        last = llm.asked[2]["prompt"]
        self.assertIn("_ _ A _ _ _ _", last)
        self.assertIn("Clue number 0", last)
        self.assertRegex(last, r"Solved[^\n]*3A, 7A")

    def test_own_wrong_guesses_are_shown(self):
        _, _, llm = play("sports_fan", [say("1D", "TRAFFIC"), say("3A", "ALBUM"), say("2D", ""), say("5D", ""), say("6D", "")])
        self.assertIn("TRAFFIC", llm.asked[1]["prompt"])

    def test_replicate_reaches_the_model(self):
        llm = Script([say("1D", ""), say("2D", ""), say("3A", "")])
        player.play("sports_fan", "R", puzzle()["words"], llm, replicate=2)
        self.assertEqual({a["replicate"] for a in llm.asked}, {2})

    def test_fingerprint_changes_with_any_prompt(self):
        self.assertRegex(player.fingerprint(), r"^[0-9a-f]{12}$")
        before = player.fingerprint()
        old = player.TURN
        self.addCleanup(setattr, player, "TURN", old)
        player.TURN = old + " "
        self.assertNotEqual(player.fingerprint(), before)

    def test_fingerprint_changes_with_the_code_the_model_and_the_miss_limits(self):
        def copy_with(old, new):
            source = Path(player.__file__).read_text(encoding="utf-8")
            self.assertIn(old, source)
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "player_copy.py"
                path.write_text(source.replace(old, new), encoding="utf-8")
                spec = importlib.util.spec_from_file_location("player_copy", path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                return module.fingerprint()

        self.assertEqual(copy_with("streak + 1", "streak + 1"), player.fingerprint())  # the folder does not count
        self.assertNotEqual(copy_with("streak + 1", "streak + 2"), player.fingerprint())
        for name, value in (("PLAYER_MODEL", "another"), ("LIMIT", player.LIMIT | {"sports_fan": 9})):
            before = player.fingerprint()
            with mock.patch.object(player, name, value):
                self.assertNotEqual(player.fingerprint(), before, name)


if __name__ == "__main__":
    unittest.main()
