import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engine import llm


def reply(result="hello", code=0, **extra):
    body = {"type": "result", "result": result, "is_error": False,
            "usage": {"input_tokens": 5, "cache_read_input_tokens": 20, "output_tokens": 7}} | extra
    return subprocess.CompletedProcess([], code, json.dumps(body), "")


class CLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cache = Path(folder.name)
        self.runs, self.sleeps, self.log = [], [], []

    def model(self, *answers):
        answers = list(answers)

        def run(command, **options):
            self.runs.append((command, options, os.listdir(options["cwd"])))
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        return llm.ClaudeCLI(self.cache, run, self.sleeps.append, self.log.append)

    def test_call_is_sealed(self):
        secret = {"HOME": "/h", "USER": "u", "PATH": "/bin", "LANG": "C", "ANTHROPIC_API_KEY": "x", "CLAUDECODE": "1",
                  "CROSSWORD_CLAUDE_CONFIG_DIR": "/conf"}
        with mock.patch.dict(os.environ, secret, clear=True):
            self.assertEqual(self.model(reply()).complete("m", "sys", "ask"), "hello")
        command, options, files = self.runs[0]
        self.assertEqual(command, ["claude", "-p", "--model", "m", "--safe-mode", "--tools", "", "--strict-mcp-config",
                                   "--disable-slash-commands", "--no-session-persistence", "--system-prompt", "sys",
                                   "--output-format", "json"])
        self.assertEqual(options["input"], "ask")
        self.assertEqual(options["env"], {"HOME": "/h", "USER": "u", "PATH": "/bin", "LANG": "C", "TERM": "dumb",
                                          "CLAUDE_CONFIG_DIR": "/conf"})
        self.assertEqual(files, [])
        self.assertFalse(Path(options["cwd"]).exists())

    def test_a_real_child_process_gets_the_prompt_and_nothing_else(self):
        stub = ("import json, os, sys; print(json.dumps({'type': 'result', 'is_error': False, 'result': json.dumps("
                "{'args': sys.argv[1:], 'env': sorted(os.environ), 'files': os.listdir(), "
                "'prompt': sys.stdin.buffer.read().decode('utf-8')})}))")
        model = llm.ClaudeCLI(self.cache, lambda command, **options: subprocess.run([sys.executable, "-c", stub, *command[1:]], **options))
        with mock.patch.dict(os.environ, {"SECRET_TOKEN": "x"}):
            got = json.loads(model.complete("m", "sys", "Zo\u00eb\u2019s \u20b950 \u2013 clue\n" * 3000))
        self.assertEqual(got["prompt"], "Zo\u00eb\u2019s \u20b950 \u2013 clue\n" * 3000)
        self.assertEqual(got["files"], [])
        self.assertLessEqual({n for n in got["env"] if not n.startswith("__")},  # macOS adds names of its own
                             {"HOME", "USER", "PATH", "TERM", "LANG", "LC_CTYPE", "CLAUDE_CONFIG_DIR"})
        self.assertEqual(got["args"][got["args"].index("--tools") + 1], "")

    def test_answer_may_be_an_item_in_a_list(self):
        body = [{"type": "system"}, json.loads(reply("listed").stdout)]
        done = subprocess.CompletedProcess([], 0, json.dumps(body), "")
        self.assertEqual(self.model(done).complete("m", "s", "p"), "listed")

    def test_same_question_is_asked_once_even_by_a_new_run(self):
        first = self.model(reply("one"), reply("two"))
        self.assertEqual(first.complete("m", "s", "p"), "one")
        self.assertEqual(first.complete("m", "s", "p", replicate=1), "two")
        again = self.model()
        self.assertEqual([again.complete("m", "s", "p", r) for r in (0, 1)], ["one", "two"])
        self.assertEqual((first.calls["m"], again.calls["m"], again.reused["m"]), (2, 0, 2))

    def test_counts_tokens(self):
        model = self.model(reply())
        model.complete("m", "s", "p")
        self.assertIn("m: 1 calls, 25 tokens in, 7 out, 0 answers reused", model.summary())

    def test_usage_limit_waits_ten_minutes_as_often_as_needed(self):
        limits = [reply("You've hit your session limit · resets 3pm", 1, is_error=True),
                  reply("Claude usage limit reached", is_error=True),
                  subprocess.CompletedProcess([], 1, "", "You have reached your weekly limit")] * 3
        self.assertEqual(self.model(*limits, reply("fine")).complete("m", "s", "p"), "fine")
        self.assertEqual(self.sleeps, [600] * 9)
        self.assertIn("usage limit", self.log[0])

    def test_answer_that_only_talks_about_limits_is_an_answer(self):
        text = json.dumps({"clue": "x" * 400 + " the spending limit that resets yearly"})
        self.assertEqual(self.model(reply(text)).complete("m", "s", "p"), text)

    def test_other_errors_are_tried_three_more_times_then_fail_clearly(self):
        bad = [reply("overloaded", 1, is_error=True), subprocess.TimeoutExpired("claude", 9),
               subprocess.CompletedProcess([], 0, "not json", ""), reply("still overloaded", is_error=True)]
        with self.assertRaisesRegex(llm.ModelError, "still overloaded"):
            self.model(*bad).complete("m", "s", "p")
        self.assertEqual(len(self.sleeps), 3)
        self.assertEqual(self.sleeps, sorted(self.sleeps))
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_missing_program_fails_at_once(self):
        with self.assertRaisesRegex(llm.ModelError, "claude.*not found"):
            self.model(FileNotFoundError()).complete("m", "s", "p")
        self.assertEqual(self.sleeps, [])


class Json(unittest.TestCase):
    def test_finds_the_object_with_the_wanted_keys(self):
        for text in ('{"word": "3A", "guess": "X"}', 'Sure!\n```json\n{"word": "3A", "guess": "X"}\n```',
                     'I think {maybe} {"a": {"word": "3A", "guess": "X"}}'):
            self.assertEqual(llm.find_object(text, "word", "guess"), {"word": "3A", "guess": "X"}, text)
        for text in ("", "3A ALBUM", '{"word": "3A"}', '{"word": "3A", "guess": "X"', '["word", "guess"]'):
            self.assertIsNone(llm.find_object(text, "word", "guess"), text)

    def test_asks_again_with_another_question_when_the_list_is_missing(self):
        asked = []

        class Model(llm.Model):
            def _ask(self, model, system, prompt, replicate):
                asked.append(prompt)
                return ("no", '{"items": 3}', '{"items": [1]}', "no", "no", "no")[len(asked) - 1], 0, 0

        model = Model()
        self.assertEqual(llm.ask_list(model, "m", "s", "give items", "items"), [1])
        self.assertEqual(len(set(asked)), 3)
        with self.assertRaisesRegex(llm.ModelError, "items"):
            llm.ask_list(model, "m", "s", "give items", "items")

    def test_only_a_readable_list_is_kept_so_a_later_run_can_do_better(self):
        answers = ["no", "no", "no", "no", '{"items": [1]}']

        class Model(llm.Model):
            def _ask(self, model, system, prompt, replicate):
                return answers.pop(0), 0, 0

        with tempfile.TemporaryDirectory() as folder:
            def run():
                return llm.ask_list(Model(Path(folder)), "m", "s", "give items", "items")

            with self.assertRaises(llm.ModelError):
                run()
            self.assertEqual(run(), [1])
            self.assertEqual(run(), [1])  # the good answer came on the second try, and is still asked for only once
        self.assertEqual(answers, [])


if __name__ == "__main__":
    unittest.main()
