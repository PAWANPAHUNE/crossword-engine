"""The player: one fixed prompt per persona, no memory, no tools, and never an answer.

It is sealed in three ways. The reading pack is made from the day's news alone, before the puzzle is looked at.
The prompt is made from `Board.view()`, which holds no answers and no sources. Each turn is a new call.
Nothing here may change during a run: `fingerprint()` is written to the log every round.
"""
import hashlib
import json
import re
import unicodedata
from collections.abc import Callable, Iterable
from pathlib import Path

from check_puzzle import LIMIT
from engine.llm import PLAYER_MODEL, Model, find_object

SOURCE = Path(__file__).read_text(encoding="utf-8")  # read once, so that it is the code that runs
BODY_WORDS = 600  # of each article in the own topic
READS = {"sports_fan": "sports: cricket, football and every other game",
         "entertainment_fan": "films, music and celebrities",
         "current_affairs_fan": "politics, business and technology"}
SYSTEM = {who: f"You follow the news on {what}. This morning you read those stories in full. Of everything else you "
               "only saw the headlines. Now you are solving the day's small news crossword for fun. You have what you "
               "read, and the general knowledge of an ordinary reader with your interests. Work out answers from the "
               "clue, the number of letters and the letters already in the grid. Do not act as if you know something "
               "you would not know: when nothing comes to mind, leave the guess empty." for who, what in READS.items()}
TURN = """
<puzzle>
You can answer these now. Each line has the word's number and direction, its length, the letters known so far and the clue.
{open}
These have to wait until a crossing word gives them a new letter:
{closed}
Solved so far: {solved}
</puzzle>

Choose the one word you are most sure about from the first list. The guess must fit the length and the known letters.
If nothing comes to mind for any of them, choose the one you would skip and leave its guess empty.
Reply with only this JSON: {{"word": "12D", "guess": "EXAMPLE"}}, or {{"word": "12D", "guess": ""}} for no idea."""
AGAIN = """

That last reply could not be used. Reply with only the JSON, and choose a word from the first list."""


def fingerprint() -> str:
    """Stays the same as long as the model, the miss limits and everything in this file do, even a comment."""
    fixed = [SOURCE, PLAYER_MODEL, SYSTEM, TURN, AGAIN, BODY_WORDS, LIMIT]
    return hashlib.sha256(json.dumps(fixed, sort_keys=True).encode()).hexdigest()[:12]


def reading_pack(persona: str, articles: Iterable[dict]) -> str:
    """Every headline in the same order for everybody; the text below it only in the persona's own topic."""
    lines = []
    for article in articles:
        lines.append(f"* {article['title']}")
        if persona == article["topic"] + "_fan":
            lines.append(" ".join(article["body"].split()[:BODY_WORDS]) + "\n")
    return "What you saw in today's news:\n" + "\n".join(lines)


class Board:
    """The referee. It knows the answers; `view` gives only what a person at the grid could see."""

    def __init__(self, words: Iterable[dict]):
        self._words = {w["id"]: w for w in words}
        self._letters: dict[tuple[int, int], str] = {}
        self._tried: dict[str, str] = {}  # the pattern a word had when it was last missed
        self._wrong: dict[str, list[str]] = {i: [] for i in self._words}
        self.solved: list[str] = []

    def _cells(self, word_id: str) -> list[tuple[int, int]]:
        w = self._words[word_id]
        down = w["direction"] == "down"
        return [(w["row"] + i * down, w["col"] + i * (not down)) for i in range(len(w["answer"]))]

    def pattern(self, word_id: str) -> str:
        return " ".join(self._letters.get(cell, "_") for cell in self._cells(word_id))

    def open(self) -> list[str]:
        """Unsolved words that were never missed, or gained a letter since."""
        return [i for i in self._words if i not in self.solved and self._tried.get(i) != self.pattern(i)]

    def view(self) -> list[dict]:
        can_try = self.open()
        return [{"id": i, "direction": w["direction"], "length": len(w["answer"]), "pattern": self.pattern(i),
                 "clue": w["clue"], "wrong": list(self._wrong[i]), "open": i in can_try}
                for i, w in self._words.items() if i not in self.solved]

    def guess(self, word_id: str, guess: str) -> bool:
        answer = self._words[word_id]["answer"]
        if guess == answer:
            self._letters.update(zip(self._cells(word_id), answer))
            self.solved.append(word_id)
            return True
        self._tried[word_id] = self.pattern(word_id)
        if guess:
            self._wrong[word_id].append(guess)
        return False


def turn_prompt(reading: str, view: list[dict], solved: list[str]) -> str:
    lines: dict[bool, list[str]] = {True: [], False: []}
    for w in view:
        wrong = f" (your wrong guesses: {', '.join(w['wrong'])})" if w["wrong"] else ""
        lines[w["open"]].append(f"{w['id']} {w['direction']}, {w['length']} letters, {w['pattern']} : {w['clue']}{wrong}")
    return reading + "\n" + TURN.format(open="\n".join(lines[True]), closed="\n".join(lines[False]) or "none",
                                        solved=", ".join(solved) or "none")


def _normal(guess: str) -> str:
    return re.sub(r"[^A-Z]", "", unicodedata.normalize("NFKD", guess).upper())


def _ask(llm: Model, persona: str, prompt: str, can_try: list[str], replicate: int) -> tuple[str, str]:
    for question in (prompt, prompt + AGAIN):
        found = find_object(llm.complete(PLAYER_MODEL, SYSTEM[persona], question, replicate), "word", "guess")
        if found and isinstance(found["word"], str) and isinstance(found["guess"], str):
            word = found["word"].strip().upper()
            if word in can_try:
                return word, _normal(found["guess"])
    return can_try[0], ""


def play(persona: str, reading: str, words: list[dict], llm: Model, replicate: int = 0,
         on_turn: Callable[[dict], None] = lambda turn: None) -> tuple[dict, list[dict]]:
    """One persona, one puzzle. Returns the play for the puzzle file and the turns for the trace."""
    board = Board(words)
    turns: list[dict] = []
    streak = 0
    while streak < LIMIT[persona] and (can_try := board.open()):
        prompt = turn_prompt(reading, board.view(), board.solved)
        word, guess = _ask(llm, persona, prompt, can_try, replicate)
        pattern = board.pattern(word)
        correct = board.guess(word, guess)
        streak = 0 if correct else streak + 1
        turns.append({"word": word, "pattern_before": pattern, "guess": guess, "correct": correct, "miss_streak": streak})
        on_turn(turns[-1])
    return {"persona": persona, "attempts": [{"word": t["word"], "guess": t["guess"]} for t in turns],
            "gave_up": streak >= LIMIT[persona], "words_solved": len(board.solved)}, turns
