import json
import socket
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from engine.serve import make_server, serve

SAMPLE = Path(__file__).parent / "fixtures" / "site_output" / "finals"
PUZZLE = json.loads((SAMPLE / "final-1.json").read_text())
TRACE = json.loads((SAMPLE / "final-1.trace.json").read_text())


class ServeTest(unittest.TestCase):
    def start(self, run):
        web = tempfile.TemporaryDirectory()
        self.addCleanup(web.cleanup)
        Path(web.name, "index.html").write_text("<h1>hello</h1>")
        self.state = {"version": 5, "lessons": []}
        server = make_server(run, self.state, "the model", web=Path(web.name), port=0)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.server = server

    def ask(self, method, path, body=None, **headers):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        self.addCleanup(connection.close)
        connection.request(method, path, body, {"X-Live": "1", **headers} if method == "POST" else headers)
        answer = connection.getresponse()
        return answer, answer.read().decode()

    def run_day(self, day="2026-12-30", **headers):
        return self.ask("POST", "/api/run", json.dumps({"day": day}), **headers)

    def events(self, text):
        return [json.loads(block.removeprefix("data: ")) for block in text.split("\n\n") if block]

    def test_streams_each_event_then_the_result(self):
        seen = {}

        def run(day, state, llm, puzzle_id, on_event=None):
            seen.update(day=day, llm=llm, puzzle_id=puzzle_id)
            state["version"] = 99
            on_event({"type": "news", "note": "line one\nline two"})
            on_event({"type": "turn", "guess": "TEA"})
            return PUZZLE, TRACE

        self.start(run)
        answer, text = self.run_day()
        self.assertEqual((answer.status, answer.headers["Content-Type"]), (200, "text/event-stream; charset=utf-8"))
        events = self.events(text)
        self.assertEqual([e["type"] for e in events], ["news", "turn", "done"])
        self.assertEqual(events[0]["note"], "line one\nline two")
        self.assertEqual((events[2]["puzzle"], events[2]["trace"]), (PUZZLE, TRACE))
        self.assertEqual(seen, {"day": "2026-12-30", "llm": "the model", "puzzle_id": "practice-2026-12-30"})
        self.assertEqual(self.state["version"], 5, "a practice run must not change the state")

    def test_a_failed_run_says_why_and_the_next_one_works(self):
        def run(day, state, llm, puzzle_id, on_event=None):
            if day == "2026-12-30":
                raise ConnectionError("the news site did not answer")
            return PUZZLE, TRACE

        self.start(run)
        with self.assertLogs("engine.serve", "ERROR"):
            events = self.events(self.run_day()[1])
        self.assertEqual(events, [{"type": "error", "message": "the news site did not answer"}])
        self.assertEqual(self.events(self.run_day("2026-12-29")[1])[-1]["type"], "done")

    def test_one_run_at_a_time(self):
        started, finish = threading.Event(), threading.Event()

        def run(day, state, llm, puzzle_id, on_event=None):
            started.set()
            finish.wait(10)
            return PUZZLE, TRACE

        self.start(run)
        first = threading.Thread(target=self.run_day)
        first.start()
        started.wait(10)
        self.assertEqual(self.run_day()[0].status, 409)
        self.assertTrue(json.loads(self.ask("GET", "/api/status")[1])["busy"])
        finish.set()
        first.join()
        self.assertFalse(json.loads(self.ask("GET", "/api/status")[1])["busy"])

    def test_refuses_bad_days_and_other_sites(self):
        self.start(lambda *a, **k: self.fail("must not run"))
        for day in ("2999-01-01", "../x", "", None, 5):
            self.assertEqual(self.run_day(day)[0].status, 400, day)
        self.assertEqual(self.ask("POST", "/api/run", "not json")[0].status, 400)
        self.assertEqual(self.ask("POST", "/api/run", "[]")[0].status, 400)
        self.assertEqual(self.run_day(**{"X-Live": ""})[0].status, 403)
        self.assertEqual(self.run_day(Host="evil.example")[0].status, 403)
        self.assertEqual(self.ask("GET", "/api/status", Host="evil.example")[0].status, 403)
        self.assertEqual(self.ask("POST", "/other", "{}")[0].status, 404)

    def test_a_burst_of_connections_is_not_refused(self):
        self.start(None)
        burst = [socket.create_connection(self.server.server_address, timeout=10) for _ in range(40)]
        for s in burst:
            s.sendall(b"GET / HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
        for s in burst:
            with s, s.makefile("rb") as answer:
                self.assertIn(b"200", answer.readline())

    def test_takes_another_port_when_this_one_is_busy(self):
        self.start(None)
        with patch("engine.serve.Server.serve_forever", side_effect=KeyboardInterrupt), patch("builtins.print") as said:
            serve(None, {}, None, port=self.server.server_port)
        self.assertRegex(said.call_args_list[0].args[0], r"^Open http://127\.0\.0\.1:\d+ ")
        self.assertNotIn(str(self.server.server_port), said.call_args_list[0].args[0])

    def test_serves_the_site_on_this_computer_only(self):
        self.start(None)
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertIn("hello", self.ask("GET", "/")[1])
        self.assertEqual(self.ask("GET", "/../../etc/passwd")[0].status, 404)


if __name__ == "__main__":
    unittest.main()
