"""Made-up words and a model that answers from a script, for the tests."""
from engine.grid import make_puzzle, number
from engine.llm import Model

DAY = "2026-01-05"
# The words and places of sample_puzzle.json, so that the tests can follow every letter.
PLACED = [("TRAILER", "down", 0, 0), ("ALBUM", "across", 2, 0), ("BUDGET", "down", 2, 2), ("WICKET", "down", 0, 6),
          ("ACTOR", "across", 5, 4), ("MEDAL", "down", 2, 4), ("MERGER", "down", 3, 8), ("SINGER", "across", 8, 3)]
TOPIC = {"TRAILER": "entertainment", "ALBUM": "entertainment", "ACTOR": "entertainment", "SINGER": "entertainment",
         "WICKET": "sports", "MEDAL": "sports", "BUDGET": "current_affairs", "MERGER": "current_affairs"}


def puzzle():
    """The layout of sample_puzzle.json: 1D TRAILER, 2D WICKET, 3A ALBUM, 4D BUDGET, 5D MEDAL, 6D MERGER, 7A ACTOR, 8A SINGER."""
    details = {a: {"clue": f"Clue number {i}", "topic": TOPIC[a],
                   "source": {"title": f"Headline {i}", "url": f"https://example.com/{i}", "published_date": DAY}}
               for i, (a, *_) in enumerate(PLACED)}
    return make_puzzle(number(PLACED), "round-1", DAY, details)


class Script(Model):
    """Answers with whatever `answer(prompt)` gives, or with the next item of a list. Keeps every prompt."""

    def __init__(self, answer):
        super().__init__()
        self.answer = answer if callable(answer) else lambda prompt, items=iter(answer): next(items)
        self.asked = []

    def _ask(self, model, system, prompt, replicate):
        self.asked.append({"model": model, "system": system, "prompt": prompt, "replicate": replicate})
        return self.answer(prompt), 1, 1
