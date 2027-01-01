import contextlib
import hashlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from check_puzzle import LIMIT, check
from engine import __main__ as cli
from engine import creator, learner, news, player, report, run
from engine.checks import clue_problem
from engine.fake import BANK, fake_day
from engine.llm import ClaudeCLI, FakeModel, ModelError

FINALS = ["2026-12-29", "2026-12-30", "2026-12-31"]


def command(*args):
    """Runs the command line with few layouts per puzzle, to be quick. Returns (exit code, what it printed)."""
    printed = io.StringIO()
    with (mock.patch.object(creator, "LAYOUTS", 25), mock.patch.object(news, "load_day", side_effect=AssertionError("network")),
          contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed)):
        try:
            code = cli.main([*args])
        except SystemExit as stop:
            code = stop.code
    return code, printed.getvalue() + (code if isinstance(code, str) else "")


def files(folder):
    return {str(p.relative_to(folder)): hashlib.md5(p.read_bytes()).hexdigest() for p in Path(folder).rglob("*") if p.is_file()}


def load(path):
    return json.loads(Path(path).read_text())


class Temporary(unittest.TestCase):
    def folder(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return Path(folder.name) / "out"


class FakeWorld(unittest.TestCase):
    def test_made_up_news_is_the_same_every_time_and_has_enough(self):
        self.assertEqual(fake_day("2026-12-21"), fake_day("2026-12-21"))
        self.assertNotEqual(fake_day("2026-12-21"), fake_day("2026-12-22"))
        self.assertGreaterEqual(min(news.count_topics(fake_day("2026-12-21")).values()), 4)

    def test_every_definition_is_a_fair_clue(self):
        answers = [a for words in BANK.values() for a in words]
        self.assertEqual(len(answers), len(set(answers)))
        for words in BANK.values():
            for answer, clue in words.items():
                self.assertIsNone(clue_problem(answer, clue), answer)


class WholeRun(unittest.TestCase):
    """rounds, finals and compare with the fake model, once for all the tests here."""

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.out = Path(folder.name) / "out"
        cls.asked = []
        original = FakeModel._ask

        def spy(self, model, system, prompt, replicate):
            cls.asked.append((model, system, prompt, replicate))
            return original(self, model, system, prompt, replicate)

        with mock.patch.object(FakeModel, "_ask", spy):
            cls.rounds = command("rounds", "--fake", "--out", str(cls.out))
            cls.after_rounds = files(cls.out)
            cls.finals = command("finals", "--fake", "--out", str(cls.out))
            cls.compare = command("compare", "--fake", "--out", str(cls.out))

    def test_commands_succeed_and_leave_the_rounds_and_state_alone(self):
        for code, text in (self.rounds, self.finals, self.compare):
            self.assertEqual(code, 0, text)
        now = files(self.out)
        self.assertEqual({k: now[k] for k in self.after_rounds}, self.after_rounds)
        self.assertEqual({k.split("/")[0] for k in now.keys() - self.after_rounds.keys()}, {"finals", "compare"})

    def test_every_puzzle_passes_the_checker(self):
        found = [p for p in self.out.rglob("*.json") if re.fullmatch(r"(round|final)-\d|v\d-[\d-]+-r\d", p.stem)]
        self.assertEqual(len(found), 5 + 3 + 18)
        for path in found:
            self.assertEqual(check(load(path)), [], path.name)
        self.assertEqual([load(self.out / f"finals/final-{i}.json")["news_date"] for i in (1, 2, 3)], FINALS)
        self.assertEqual(self.finals[1].count("PASS"), 3)

    def test_trace_matches_its_puzzle(self):
        for k in range(1, 6):
            p, t = load(self.out / f"rounds/round-{k}.json"), load(self.out / f"rounds/round-{k}.trace.json")
            self.assertEqual((t["id"], t["news_date"], t["creator_version"]), (p["puzzle_id"], p["news_date"], k - 1))
            for play in p["plays"]:
                turns = t["turns"][play["persona"]]
                self.assertEqual([{"word": x["word"], "guess": x["guess"]} for x in turns], play["attempts"])
                self.assertEqual(set(turns[0]), {"word", "pattern_before", "guess", "correct", "miss_streak"})
        self.assertEqual({load(p)["creator_version"] for p in (self.out / "finals").glob("*.trace.json")}, {5})

    def test_state_grows_by_one_version_each_round(self):
        states = [load(self.out / f"state/creator_v{k}.json") for k in range(6)]
        self.assertEqual([s["version"] for s in states], list(range(6)))
        sizes = [len(s["observations"]) for s in states]
        self.assertEqual(sizes, sorted(set(sizes)))
        for s in states:
            self.assertEqual(s["weights"], learner.fit(s["observations"]))
            self.assertLessEqual(len(s["lessons"]), 8)

    def test_log_has_one_full_entry_per_round(self):
        log = load(self.out / "improvement_log.json")
        self.assertEqual([e["round"] for e in log], [1, 2, 3, 4, 5])
        for k, e in enumerate(log, 1):
            p = load(self.out / f"rounds/round-{k}.json")
            self.assertEqual({who: x["solved"] for who, x in e["personas"].items()},
                             {x["persona"]: x["words_solved"] for x in p["plays"]})
            self.assertEqual(e["player_fingerprint"], player.fingerprint())
        text = (self.out / "improvement_log.md").read_text()
        for needed in ("fake model", "Round 5", "expected", "first 600 words", player.fingerprint(), log[0]["lessons_added"][0]["text"],
                       log[0]["weight_changes"][0]["label"]):
            self.assertIn(needed, text)
        self.assertIn("weights overlap: one easy or hard puzzle moves several of them at once, so read them together", text)
        for k in range(1, 6):  # what the creator did with what it knew: the clue styles it chose
            words = load(self.out / f"rounds/round-{k}.trace.json")["words"]
            mix = ", ".join(f"{sum(w['style'] == s for w in words)} {s}" for s in ("direct", "headline", "body"))
            self.assertIn(f"Clues in this puzzle: {mix}. {sum(w['in_headline'] for w in words)} of 8 answers", text)

    def test_comparison_is_complete_and_says_how_small_it_is(self):
        data = load(self.out / "compare/comparison.json")
        self.assertEqual(set(data), {"days", "replicates", "versions"})
        self.assertEqual((data["days"], data["replicates"], set(data["versions"])),
                         (["2026-12-26", "2026-12-27", "2026-12-28"], 3, {"v0", "v5"}))
        for version in data["versions"].values():
            solved = [p["solved"] for p in version["plays"]]
            self.assertEqual(len(solved), 27)
            self.assertAlmostEqual(version["in_band_share"], sum(s in (5, 6) for s in solved) / 27, places=3)
            self.assertAlmostEqual(version["mean_distance"], sum(max(5 - s, s - 6, 0) for s in solved) / 27, places=3)
        text = (self.out / "compare/comparison.md").read_text()
        self.assertIn("fake model", text)
        self.assertRegex(text, r"27 plays.*3 puzzles")

    def test_each_side_of_the_comparison_uses_its_own_weights(self):
        for version in (0, 5):
            weights = load(self.out / f"state/creator_v{version}.json")["weights"]
            for path in (self.out / "compare").glob(f"v{version}-*.trace.json"):
                trace = load(path)
                puzzle = load(path.with_name(path.name.replace(".trace", "")))
                for o in learner.observations(puzzle, trace):
                    predicted = next(w for w in trace["words"] if w["answer"] == o["answer"])["predicted"][o["persona"]]
                    self.assertAlmostEqual(predicted, learner.chance(weights, o["persona"], o), places=3)

    def test_nothing_of_an_answer_or_its_source_reaches_the_player(self):
        puzzles = [load(p) for p in self.out.rglob("*.json") if re.fullmatch(r"(round|final)-\d|v\d-[\d-]+-r\d", p.stem)]
        by_clue = {w["clue"]: w for p in puzzles for w in p["words"]}
        packs = {player.reading_pack(who, fake_day(p["news_date"])) for p in puzzles for who in LIMIT}
        turns = [a for a in self.asked if a[0] == "claude-haiku-5-5"]
        self.assertGreater(len(turns), 200)
        for _, system, prompt, _ in turns:
            reading, state = prompt.split("<puzzle>")
            self.assertIn(system, player.SYSTEM.values())
            self.assertIn(reading.strip(), {p.strip() for p in packs})  # exactly the day's ordinary pack, nothing added
            self.assertNotIn("http", prompt)
            for clue, w in by_clue.items():
                if clue in state:
                    self.assertNotIn(w["answer"], state)
                    self.assertNotIn(w["source"]["title"], state)

    def test_running_again_asks_nothing_and_changes_nothing(self):
        before = files(self.out)
        with mock.patch.object(FakeModel, "_ask", side_effect=AssertionError("asked again")):
            for name in ("rounds", "finals", "compare"):
                code, text = command(name, "--fake", "--out", str(self.out))
                self.assertEqual(code, 0, text)
        self.assertEqual(files(self.out), before)

    def test_days_it_learned_from_are_refused_as_unseen(self):
        for name in ("finals", "compare"):
            code, text = command(name, "--fake", "--out", str(self.out), "--days", "2026-12-21")
            self.assertRegex(text, "learned from 2026-12-21")
            self.assertNotEqual(code, 0)

    def test_final_of_another_day_is_never_overwritten(self):
        before = files(self.out)
        code, text = command("finals", "--fake", "--out", str(self.out), "--days", "2026-12-30", "2026-12-31", "2027-01-01")
        self.assertRegex(text, "final-1.*2026-12-29")
        self.assertNotEqual(code, 0)
        self.assertEqual(files(self.out), before)


class Verdict(unittest.TestCase):
    """What the comparison claims. Each list has the words solved per persona, on one day, played once."""

    def text(self, before, after):
        def version(solved):
            away = [max(5 - s, s - 6, 0) for s in solved]
            return {"in_band_share": round(away.count(0) / len(away), 4), "mean_distance": round(sum(away) / len(away), 4),
                    "plays": [{"day": "2026-12-26", "persona": who, "replicate": 0, "solved": s} for who, s in zip(LIMIT, solved)]}

        return report.comparison({"days": ["2026-12-26"], "replicates": 1,
                                  "versions": {"v0": version(before), "v5": version(after)}}, False)

    def test_closer_needs_all_three_signs(self):
        self.assertIn("v5 was closer to the goal than v0", self.text([1, 2, 5], [3, 5, 5]))
        self.assertIn("v5 was closer to the goal than v0", self.text([1, 1, 5], [3, 3, 5]))  # the share stayed the same

    def test_mixed_when_the_signs_disagree(self):
        for before, after in [([0, 5, 2], [3, 4, 3]),  # closer on average and in more plays, but fewer in the goal
                              ([0, 4, 4], [4, 3, 3]),  # closer on average, farther in more
                              ([0, 2, 5], [3, 1, 5]),  # closer on average, as many closer as farther
                              ([4, 4, 5], [5, 5, 0])]:  # farther on average, closer in more plays
            text = self.text(before, after)
            self.assertIn("The result is mixed", text, (before, after))
            self.assertNotIn("v5 was closer to the goal than", text)

    def test_worse_and_equal_are_said_plainly(self):
        self.assertIn("v5 did worse than v0", self.text([5, 5, 5], [5, 5, 1]))
        self.assertIn("v5 was no closer to the goal than v0", self.text([5, 4, 2], [5, 4, 2]))


class Resuming(Temporary):
    DAYS = ("--days", "2026-12-21", "2026-12-22", "2026-12-23")

    def test_stopped_run_goes_on_without_replaying_and_ends_the_same(self):
        whole, stopped = self.folder(), self.folder()
        self.assertEqual(command("rounds", "--fake", "--out", str(whole), *self.DAYS)[0], 0)
        original, count = FakeModel._ask, []

        def breaks(model, *args):
            count.append(1)
            if len(count) == 60:
                raise ModelError("the line went dead")
            return original(model, *args)

        with mock.patch.object(FakeModel, "_ask", breaks):
            code, text = command("rounds", "--fake", "--out", str(stopped), *self.DAYS)
        self.assertIn("the line went dead", text)
        self.assertNotEqual(code, 0)
        done = {k: v for k, v in files(stopped).items() if k.startswith("rounds")}
        self.assertTrue(0 < len(done) < 6, done)
        code, text = command("finals", "--fake", "--out", str(stopped))
        self.assertRegex(text, "rounds.*first")  # a half-trained creator makes no finals
        self.assertEqual(command("rounds", "--fake", "--out", str(stopped), *self.DAYS)[0], 0)
        self.assertEqual(files(stopped), files(whole))

    def test_puzzle_that_was_played_is_not_played_again_when_learning_was_cut_off(self):
        out = self.folder()
        original = FakeModel._ask

        def no_lessons(model, name, system, prompt, replicate):
            if "<results>" in prompt:
                raise ModelError("stopped")
            return original(model, name, system, prompt, replicate)

        with mock.patch.object(FakeModel, "_ask", no_lessons):
            command("rounds", "--fake", "--out", str(out), *self.DAYS)
        self.assertEqual(sorted(k for k in files(out) if k.startswith("rounds")), ["rounds/round-1.json", "rounds/round-1.trace.json"])
        asked = []

        def first(model, name, system, prompt, replicate):
            asked.append(prompt)
            return original(model, name, system, prompt, replicate)

        with mock.patch.object(FakeModel, "_ask", first):
            command("rounds", "--fake", "--out", str(out), *self.DAYS)
        self.assertIn("<results>", asked[0])

    def test_run_is_not_mixed_with_other_days_another_model_or_another_player(self):
        out = self.folder()
        command("rounds", "--fake", "--out", str(out), "--days", "2026-12-21")
        before = files(out)
        self.assertRegex(command("rounds", "--fake", "--out", str(out), "--days", "2026-12-22")[1], "other days")
        self.assertRegex(command("rounds", "--out", str(out), "--days", "2026-12-21")[1], "fake model")
        with mock.patch.object(player, "TURN", player.TURN + " "):
            self.assertRegex(command("rounds", "--fake", "--out", str(out), "--days", "2026-12-21")[1], "player has changed")
        self.assertEqual(files(out), before)

    def test_bad_days_are_refused(self):
        for days in (["2026-13-01"], ["2026-12-21", "2026-12-21"]):
            code, _ = command("rounds", "--fake", "--out", str(self.folder()), "--days", *days)
            self.assertNotEqual(code, 0, days)

    def test_help_says_how_to_take_other_days(self):
        text = io.StringIO()
        with mock.patch.dict("os.environ", COLUMNS="400"), contextlib.redirect_stdout(text), self.assertRaises(SystemExit):
            cli.parse(["finals", "--help"])
        text = " ".join(text.getvalue().split())
        self.assertIn("default: 2026-12-29 2026-12-30 2026-12-31", text)
        self.assertRegex(text, r"other days: --days \d{4}-\d\d-\d\d \d{4}-\d\d-\d\d.*over in India")

    def test_fake_run_without_a_folder_stays_out_of_the_official_output(self):
        args = cli.parse(["rounds", "--fake"])
        self.assertEqual((args.out.name, cli.parse(["rounds"]).out.name), ("output-fake", "output"))


class Website(Temporary):
    """`site` and `serve`, without opening a port: what they hand to the page and what they leave alone."""

    def setUp(self):
        self.out = self.folder()
        command("rounds", "--fake", "--out", str(self.out), "--days", "2026-12-21", "2026-12-22")
        self.web = self.folder()
        self.web.mkdir()
        (self.web / "index.html").write_text("the page")
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(cli, "WEB", self.web).start()

    def serve(self, *args, during=lambda *a: None):
        with mock.patch.object(cli, "serve", side_effect=during) as served:
            code, text = command("serve", "--out", str(self.out), *args)
        return code, text, served

    def test_site_copies_the_results_into_the_website(self):
        code, text = command("site", "--fake", "--out", str(self.out))
        self.assertEqual(code, 0, text)
        self.assertEqual(load(self.web / "data" / "index.json")["rounds"], ["round-1", "round-2"])

    def test_site_with_nothing_to_show_says_so(self):
        code, text = command("site", "--out", str(self.folder()))
        self.assertEqual(code, 1)
        self.assertIn("run the rounds and finals first", text)

    def test_practice_run_uses_the_last_creator_and_leaves_results_and_website_alone(self):
        before = files(self.out), files(self.web)

        def practice(run_puzzle, state, llm, web):
            self.assertTrue(llm.fake)
            self.assertEqual(state["version"], 2)
            self.assertEqual((web / "index.html").read_text(), "the page")
            self.assertEqual(load(web / "data" / "index.json")["rounds"], ["round-1", "round-2"])
            puzzle, _ = run_puzzle("2026-12-30", state, llm, "practice-2026-12-30")
            self.assertEqual(check(puzzle), [])

        code, text, served = self.serve("--fake", during=practice)
        self.assertEqual(code, 0, text)
        served.assert_called_once()
        self.assertEqual((files(self.out), files(self.web)), before)

    def test_serve_takes_creator_10_after_9(self):
        last = load(self.out / "state" / "creator_v2.json")
        for version in (9, 10):
            (self.out / "state" / f"creator_v{version}.json").write_text(json.dumps(last | {"version": version}))
        self.assertEqual(self.serve("--fake")[2].call_args.args[1]["version"], 10)

    def test_serve_uses_the_real_model_and_keeps_its_answers_apart_from_the_official_ones(self):
        start = self.out / "state" / "creator_v0.json"
        start.write_text(json.dumps(load(start) | {"fake": False}))
        code, text, served = self.serve()
        self.assertEqual(code, 0, text)
        llm = served.call_args.args[2]
        self.assertIsInstance(llm, ClaudeCLI)
        self.assertNotEqual(llm.cache, ClaudeCLI().cache)

    def test_serve_refuses_a_creator_of_another_model_or_none(self):
        code, text, served = self.serve()
        self.assertEqual(code, 1)
        self.assertIn("fake model", text)
        served.assert_not_called()
        self.out = self.folder()
        code, text, served = self.serve("--fake")
        self.assertEqual(code, 1)
        self.assertIn("run `rounds` first", text)
        served.assert_not_called()


class RunPuzzle(unittest.TestCase):
    def test_runs_from_news_to_plays_and_tells_each_step(self):
        events = []
        with mock.patch.object(creator, "LAYOUTS", 25):
            puzzle, trace = run.run_puzzle("2026-12-15", learner.new_state([]), FakeModel(), "live-1", events.append)
        self.assertEqual(check(puzzle), [])
        kinds = [e["type"] for e in events]
        self.assertEqual(kinds[:4], ["news", "candidates", "checks", "layout"])
        self.assertEqual(kinds.count("result"), 3)
        self.assertEqual(kinds.count("turn"), sum(map(len, trace["turns"].values())))
        before_play = json.dumps(events[:4])
        for w in puzzle["words"]:
            self.assertNotIn(f'"{w["answer"]}"', before_play)
        turn = next(e for e in events if e["type"] == "turn")
        self.assertEqual(set(turn), {"type", "persona", "word", "pattern_before", "guess", "correct", "miss_streak"})
        self.assertEqual(run.run_puzzle.__code__.co_varnames[:5], ("day", "state", "llm", "puzzle_id", "on_event"))


if __name__ == "__main__":
    unittest.main()
