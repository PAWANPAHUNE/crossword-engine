"""The site on this computer, with live mode: a visitor picks a day and watches a puzzle being made and played.

Runs started here are practice. They get a copy of the creator's state, and the result goes to a temporary folder.
"""
import copy
import errno
import json
import logging
import tempfile
import threading
from collections.abc import Callable
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from engine.site import WEB

log = logging.getLogger(__name__)


class PageClosed(Exception):
    """Separate from ConnectionError, which a failed news or model call may raise too."""


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, run: Callable, state, llm, busy: threading.Lock, **kwargs):
        self.run, self.state, self.llm, self.busy = run, state, llm, busy
        super().__init__(*args, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def log_message(self, *args):
        pass

    def _json(self, status: int, data: dict):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _local(self) -> bool:
        """Another website could point its own name at this server; its Host header gives it away."""
        if self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost"):
            return True
        self._json(403, {"error": "Open this page as http://127.0.0.1"})
        return False

    def do_GET(self):
        if not self._local():
            return
        if self.path == "/api/status":
            self._json(200, {"live": True, "busy": self.busy.locked(), "fake": bool(getattr(self.llm, "fake", False))})
        else:
            super().do_GET()

    def do_POST(self):
        if not self._local():
            return
        if self.path != "/api/run":
            return self._json(404, {"error": "No such page"})
        # A page on another website cannot send this header without permission, so it cannot start paid model calls.
        if self.headers.get("X-Live") != "1":
            return self._json(403, {"error": "Runs start only from the live page"})
        try:
            day = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 1000)))["day"]
            if date.fromisoformat(day) > date.today():
                raise ValueError
            day = date.fromisoformat(day).isoformat()
        except (ValueError, KeyError, TypeError):
            return self._json(400, {"error": "Choose a day up to today"})
        if not self.busy.acquire(blocking=False):
            return self._json(409, {"error": "A run is already going. Wait for it to end."})
        try:
            self._stream(day)
        finally:
            self.busy.release()

    def _stream(self, day: str):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.end_headers()
        writing = threading.Lock()

        def send(event: dict):
            try:
                with writing:
                    self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
                    self.wfile.flush()
            except ConnectionError as error:
                raise PageClosed from error

        try:
            puzzle, trace = self.run(day, copy.deepcopy(self.state), self.llm, f"practice-{day}", on_event=send)
            folder = Path(tempfile.mkdtemp(prefix="crossword-practice-"))
            (folder / "puzzle.json").write_text(json.dumps(puzzle, indent=1), encoding="utf-8")
            (folder / "trace.json").write_text(json.dumps(trace, indent=1), encoding="utf-8")
            print(f"Practice puzzle for {day}: {folder}", flush=True)
            send({"type": "done", "puzzle": puzzle, "trace": trace})
        except PageClosed:
            print("The page was closed, so the run was stopped.", flush=True)
        except Exception as error:
            log.exception("The practice run failed")
            try:
                send({"type": "error", "message": str(error) or type(error).__name__})
            except PageClosed:
                pass


class Server(ThreadingHTTPServer):
    request_queue_size = 64  # the default of 5 refuses connections when a browser asks for all files at once


def make_server(run_puzzle: Callable, state, llm, web: Path = WEB, port: int = 8000) -> ThreadingHTTPServer:
    handler = partial(Handler, run=run_puzzle, state=state, llm=llm, busy=threading.Lock(), directory=str(web))
    return Server(("127.0.0.1", port), handler)


def serve(run_puzzle: Callable, state, llm, web: Path = WEB, port: int = 8000) -> None:
    try:
        server = make_server(run_puzzle, state, llm, web, port)
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        server = make_server(run_puzzle, state, llm, web, 0)  # another program has the port: take any free one
    with server:
        print(f"Open http://127.0.0.1:{server.server_port} (stop with Ctrl+C)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print()
