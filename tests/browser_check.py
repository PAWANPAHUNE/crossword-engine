"""Drives the website in a real browser: `python3 tests/browser_check.py` (needs Playwright; not part of the unit tests)."""
import json
import shutil
import sys
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from engine import run  # noqa: E402
from engine.learner import new_state  # noqa: E402
from engine.llm import FakeModel  # noqa: E402
from engine.serve import Server, make_server  # noqa: E402
from engine.site import build_site  # noqa: E402

SAMPLE = ROOT / "tests" / "fixtures" / "site_output"
EVIL = '<img src=x onerror="window.hacked=1">'


def copy_site(folder: Path, name: str, data: Path | None = SAMPLE) -> Path:
    web = folder / name
    shutil.copytree(ROOT / "web", web, ignore=shutil.ignore_patterns("data", "screenshots"))
    if data:
        build_site(data, web)
    return web


def start(server) -> str:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}/"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def static(web: Path) -> str:
    """Like GitHub Pages: files only, no live mode."""
    server = Server(("127.0.0.1", 0), partial(Quiet, directory=str(web)))
    return start(server)


HOLD = {kind: threading.Event() for kind in ("news", "layout")}  # a live run waits after these, so that the page can be looked at


def run_puzzle(day, state, llm, puzzle_id, on_event=None):
    """The real engine with the stand-in model, so this also checks that the page understands the engine's events."""
    if day == "2026-12-01":
        raise RuntimeError(f"Only 2 sports articles {EVIL}")

    def tell(event):
        on_event(event)
        if event["type"] in HOLD:
            assert HOLD[event["type"]].wait(20)

    return run.run_puzzle(day, state, llm, puzzle_id, tell)


def play(page, url):
    puzzle = json.loads((SAMPLE / "finals" / "final-1.json").read_text())
    words = sorted(puzzle["words"], key=lambda w: (w["direction"], int(w["id"][:-1])))
    page.goto(url)
    assert "Sealed" in page.inner_text(".inkbar"), "the readers' scores must stay hidden before the end"
    page.locator(".tile.here").focus()
    here = page.locator(".tile.here").get_attribute("aria-label")
    page.keyboard.press("ArrowRight")
    assert page.locator(".tile.here").get_attribute("aria-label") != here
    page.locator(".clues button").first.click()
    page.keyboard.type("Q" * len(words[0]["answer"]))
    page.locator(".actions button:text-is('Check')").focus()
    page.keyboard.press("Enter")
    assert page.locator(".tile.wrong").count() == len(words[0]["answer"])
    assert page.evaluate("document.activeElement.textContent") == "Check", "a keyboard user must keep their place after Check"
    page.locator(".clues button").first.click()
    for word in words[:-1]:
        page.locator(f".clues li button:has(b:text-is('{word['id'][:-1]}'))").nth(
            [w["id"] for w in words if w["id"][:-1] == word["id"][:-1]].index(word["id"])).click()
        page.locator(".tile.in-word").first.click()
        if word["id"] not in page.inner_text(".clue-now"):
            page.keyboard.press("Space")
        page.keyboard.type(word["answer"])
    page.reload()
    assert page.locator(".tile", has_text=words[0]["answer"][0]).count(), "the game must survive a reload"
    page.click("text=Check")
    assert page.locator(".found a[href^='https://']").count() >= 7, "every solved word links to its article"
    if page.locator(".result").is_hidden():
        page.locator(".clues li:not(:has(.found)) button").first.click()
        page.click("text=Reveal")
    page.wait_for_selector(".result .overprint")
    solved = page.inner_text(".inkbar .k")
    assert "Sealed" not in page.inner_text(".inkbar") and ("7 of 8" in solved or "8 of 8" in solved), solved
    page.click("text=Start again")
    assert page.locator(".tile.solved").count() == 0 and page.locator(".result").is_hidden()


def watch(page, url):
    page.goto(url + "#/watch/final-1/current_affairs_fan")
    play_data = next(p for p in json.loads((SAMPLE / "finals" / "final-1.json").read_text())["plays"] if p["persona"] == "current_affairs_fan")
    page.wait_for_selector(".turns li")
    assert page.locator(".turns li").count() == len(play_data["attempts"])
    page.locator(".turns button").last.click()
    assert f"{play_data['words_solved']} words solved" in page.inner_text(".verdict")
    page.click("text=Play again")
    page.wait_for_selector("text=Pause")
    page.goto(url + "#/learning")
    page.wait_for_selector(".proofs")


def live(page, url):
    page.goto(url + "#/live")
    page.fill("#day", "2026-12-01")
    page.click("text=Make a puzzle")
    page.wait_for_selector(".error:has-text('Only 2 sports articles')")
    page.fill("#day", "2026-12-30")
    page.click("text=Make a puzzle")
    # An event tells that its step is finished, so the page has to show the next one as going on.
    page.wait_for_selector(".stages .now:has-text('Suggesting words')")
    assert "8 sports, 8 entertainment, 8 current affairs" in page.inner_text(".stages .past")
    HOLD["news"].set()
    page.wait_for_selector(".stages .now:has-text('Three readers play')")
    notes = page.locator(".stages .past").all_inner_texts()
    assert len(notes) == 4 and "usable" in notes[2] and "dropped" in notes[2], notes
    assert page.locator(".sheet .blank rect").count() > 20 and not page.locator(".sheet .let").count(), "an empty grid before play"
    HOLD["layout"].set()
    page.wait_for_selector(".answers li")
    assert page.locator(".stages .past").count() == 6 and page.locator(".feed li").count() >= 8
    assert page.inner_text(".error") == "" and page.locator(".answers li").count() == 8


def published(page, folder):
    """The results as they are committed in web/data, on a phone: the test on unseen days comes first, in its own numbers."""
    web = folder / "published"
    shutil.copytree(ROOT / "web", web, ignore=shutil.ignore_patterns("screenshots"))
    url, read = static(web), lambda name: json.loads((web / "data" / f"{name}.json").read_text())
    page.set_viewport_size({"width": 390, "height": 844})
    for route in ("play", "watch", "learning", "how", "live"):
        page.goto("about:blank")
        page.goto(f"{url}#/{route}")
        page.wait_for_selector("main h1:not(:text('Loading'))")
        assert page.locator(".sample").is_hidden() and "could not be shown" not in page.inner_text("main"), route
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"{route} is wider than a phone"
    page.goto(f"{url}#/learning")
    page.wait_for_selector(".learning")
    for version in read("comparison")["versions"].values():
        assert f"{version['in_band_share']:.0%}" in page.inner_text("h1"), "the headline is the comparison"
    for entry in read("improvement_log"):
        assert page.locator(f".proofs a[href='#/watch/round-{entry['round']}']").count() == 1
    plays = [p["words_solved"] for name in read("index")["finals"] for p in read(name)["plays"]]
    assert f"{sum(n in (5, 6) for n in plays)} of {len(plays)} plays" in page.inner_text(".finals h2")
    page.set_viewport_size({"width": 1280, "height": 720})


def hostile(folder: Path) -> Path:
    """Article text is not ours: every string that reaches the page is turned into an attack."""
    out = folder / "hostile"
    shutil.copytree(SAMPLE, out)
    for path in out.glob("finals/final-*.json"):
        data = json.loads(path.read_text())
        for word in data["words"]:
            word["clue"] = EVIL
            if "source" in word:
                word["source"]["title"] = EVIL
                word["source"]["url"] = 'http" onclick="window.hacked=1'
        if "rejected" in data:
            data["rejected"] = [{"answer": EVIL, "reason": EVIL}, {"answer": EVIL, "reason": f"clue check: {EVIL}"}]
        path.write_text(json.dumps(data))
    log = json.loads((out / "improvement_log.json").read_text())
    log[-1].update(lessons_added=[{"text": EVIL, "evidence": EVIL}], lessons_removed=[EVIL])
    log[-1]["weight_changes"][0]["label"] = EVIL
    (out / "improvement_log.json").write_text(json.dumps(log))
    return out


def main():
    with tempfile.TemporaryDirectory() as name, sync_playwright() as p:
        folder = Path(name)
        browser = p.chromium.launch()
        context = browser.new_context(reduced_motion="reduce")
        page = context.new_page()
        page.set_default_timeout(5000)
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        served = start(make_server(run_puzzle, new_state([]), FakeModel(), web=copy_site(folder, "full"), port=0))
        for check in (play, watch, live):
            check(page, served)
            print("ok", check.__name__)

        published(page, folder)
        print("ok published results")
        url = static(copy_site(folder, "evil", hostile(folder)))
        for route in ("play", "watch", "learning", "how"):
            page.goto("about:blank")
            page.goto(f"{url}#/{route}")
            page.wait_for_selector("main h1:not(:text('Loading'))")
            assert not page.locator("main img").count() and not page.evaluate("window.hacked"), route
        print("ok hostile text stays text")
        page.goto(url + "#/live")
        page.wait_for_selector("text=Live mode runs on your own computer")
        print("ok static site explains live mode")

        rounds_only = folder / "rounds-only"
        shutil.copytree(SAMPLE / "rounds", rounds_only / "rounds", ignore=shutil.ignore_patterns("*.trace.json", "round-3*"))
        shutil.copy(SAMPLE / "improvement_log.json", rounds_only)
        for label, data in (("no data", None), ("rounds only", rounds_only)):
            url = static(copy_site(folder, "site " + label, data))
            for route in ("play", "watch", "learning", "how", "live"):
                page.goto("about:blank")
                page.goto(f"{url}#/{route}")
                page.wait_for_selector("main h1:not(:text('Loading'))")
                assert "could not be shown" not in page.inner_text("main"), (label, route)
                assert not {"undefined", "NaN", "null", "false"} & set(page.inner_text("main").split()), (label, route)
            print("ok", label)
        assert not problems, problems
        browser.close()


if __name__ == "__main__":
    main()
