"""One way to ask a model: `complete(model, system, prompt, replicate)`.

Answers are kept on disk, so a stopped run goes on where it was and no question is paid for, or played, twice.
"""
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path

from engine.fake import BANK

CREATOR_MODEL = "claude-opus-5-6"  # proposes words, checks clues, writes lessons
PLAYER_MODEL = "claude-haiku-5-5"
CACHE = Path(__file__).parent.parent / "data" / "cache"
USAGE_LIMIT = re.compile(r"(hit|reached) your .*limit|usage limit reached|limit .*resets", re.I)
LIMIT_WAIT, TIME_OUT, BACKOFF = 600, 900, (5, 30, 120)  # seconds


class ModelError(Exception):
    pass


class Model:
    """Counting and the disk cache; a subclass does the asking."""
    fake = False

    def __init__(self, cache: Path | None = None):
        self.cache = cache
        self.calls: Counter[str] = Counter()
        self.reused: Counter[str] = Counter()
        self.tokens_in: Counter[str] = Counter()
        self.tokens_out: Counter[str] = Counter()

    def _path(self, model: str, system: str, prompt: str, replicate: int = 0) -> Path | None:
        key = hashlib.sha256(json.dumps([model, system, prompt, replicate]).encode()).hexdigest()
        return self.cache / f"{key}.json" if self.cache else None

    def complete(self, model: str, system: str, prompt: str, replicate: int = 0,
                 usable: Callable[[str], bool] = lambda answer: True, again: Iterable[str] = ()) -> str:
        """While the answer is not usable, the questions in `again` are asked. A usable answer is kept under `prompt`,
        whichever question it came from; an unusable one is never kept, so a later run asks again."""
        path = self._path(model, system, prompt, replicate)
        if path and path.exists():
            self.reused[model] += 1
            return json.loads(path.read_text(encoding="utf-8"))["answer"]
        for question in (prompt, *again):
            answer, tokens_in, tokens_out = self._ask(model, system, question, replicate)
            self.calls[model] += 1
            self.tokens_in[model] += tokens_in
            self.tokens_out[model] += tokens_out
            if usable(answer):
                if path:
                    save_json(path, {"model": model, "replicate": replicate, "answer": answer})
                break
        return answer

    def forget(self, model: str, system: str, prompt: str) -> None:
        """Drop a kept answer that was readable but led nowhere, so that a later run asks again."""
        if path := self._path(model, system, prompt):
            path.unlink(missing_ok=True)

    def _ask(self, model: str, system: str, prompt: str, replicate: int) -> tuple[str, int, int]:
        """The answer, tokens in and tokens out."""
        raise NotImplementedError

    def summary(self) -> str:
        return "\n".join(f"{m}: {self.calls[m]} calls, {self.tokens_in[m]} tokens in, {self.tokens_out[m]} out, "
                         f"{self.reused[m]} answers reused" for m in sorted(self.calls | self.reused)) or "no model calls"


class ClaudeCLI(Model):
    """Each call is a new `claude -p` with no tools, files, project instructions, plugins or memory."""

    def __init__(self, cache: Path | None = CACHE, run: Callable = subprocess.run,
                 sleep: Callable[[float], None] = time.sleep, log: Callable[[str], None] = print):
        super().__init__(cache)
        self._run, self._sleep, self._log = run, sleep, log

    def _ask(self, model: str, system: str, prompt: str, replicate: int) -> tuple[str, int, int]:
        failures = 0
        while True:
            try:
                return self._once(model, system, prompt)
            except FileNotFoundError:
                raise ModelError("the `claude` program was not found; install Claude Code and sign in first") from None
            except (ModelError, OSError, subprocess.TimeoutExpired) as error:
                if USAGE_LIMIT.search(str(error)):
                    self._log(f"usage limit: {str(error)[:200]}; trying again in {LIMIT_WAIT // 60} minutes")
                    self._sleep(LIMIT_WAIT)
                    continue
                if failures == len(BACKOFF):
                    raise ModelError(f"{model} failed {failures + 1} times: {str(error)[:500]}") from error
                self._log(f"{model} failed, trying again in {BACKOFF[failures]} s: {str(error)[:200]}")
                self._sleep(BACKOFF[failures])
                failures += 1

    def _once(self, model: str, system: str, prompt: str) -> tuple[str, int, int]:
        command = ["claude", "-p", "--model", model, "--safe-mode", "--tools", "", "--strict-mcp-config",
                   "--disable-slash-commands", "--no-session-persistence", "--system-prompt", system,
                   "--output-format", "json"]
        env = {name: os.environ[name] for name in ("HOME", "USER", "PATH", "LANG") if name in os.environ}
        env["TERM"] = "dumb"
        if folder := os.environ.get("CROSSWORD_CLAUDE_CONFIG_DIR"):
            env["CLAUDE_CONFIG_DIR"] = folder
        with tempfile.TemporaryDirectory() as empty:
            done = self._run(command, input=prompt, capture_output=True, text=True, encoding="utf-8", env=env,
                             cwd=empty, timeout=TIME_OUT)
        try:
            found = json.loads(done.stdout)
            if isinstance(found, list):
                found = next(item for item in found if item.get("type") == "result")
            answer, usage = found["result"], found.get("usage") or {}
        except (ValueError, LookupError, TypeError, AttributeError, StopIteration):
            raise ModelError((done.stderr + " " + done.stdout).strip() or f"no output, exit code {done.returncode}") from None
        if found.get("is_error") or done.returncode or not isinstance(answer, str):
            raise ModelError(f"{answer} {done.stderr}".strip())
        if len(answer) < 300 and USAGE_LIMIT.search(answer):  # a limit notice that was not marked as an error
            raise ModelError(answer)
        tokens_in = sum(usage.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        return answer, tokens_in, usage.get("output_tokens") or 0


class FakeModel(Model):
    """Stands in for both models offline. It reads the same prompts and answers in the same formats, always the same way.

    Its player finds a clue's names in the reading pack and "knows" some definitions, so how well it does depends on
    what the persona read, as with a real one. It shows that the loop works; it says nothing about the real result.
    """
    fake = True

    def _ask(self, model: str, system: str, prompt: str, replicate: int) -> tuple[str, int, int]:
        handler = (self._play if "<puzzle>" in prompt else self._coach if "<results>" in prompt
                   else self._check if "<candidates>" in prompt else self._propose)
        answer = json.dumps(handler(system, prompt, replicate))
        return answer, len(system + prompt) // 4, len(answer) // 4

    @staticmethod
    def _dice(*parts: object) -> float:
        """A fixed "random" number from 0 to 1 for these parts."""
        return int(hashlib.sha256(repr(parts).encode()).hexdigest()[:8], 16) / 16 ** 8

    def _propose(self, system: str, prompt: str, replicate: int) -> dict:
        bank = BANK[re.search(r'<articles topic="(\w+)"', prompt)[1]]
        first, later = [], []
        for name, title, text in re.findall(r'<article id="(.*?)">\nHEADLINE: (.*)\nTEXT: (.*)', prompt):
            for sentence in re.split(r"(?<=\.) ", text):
                for answer in (w for w in re.findall(r"[A-Z]+", sentence.upper()) if w in bank):
                    clues = [{"style": "direct", "text": bank[answer]},
                             {"style": "body", "text": f"What was it that {' '.join(sentence.split()[:2])} liked so much?"}]
                    inside = title.upper().startswith(answer)
                    if inside:
                        clues.append({"style": "headline", "text": "It " + title.split(" ", 1)[1]})
                    (first if inside else later).append({"answer": answer, "article_id": name, "evidence": sentence, "clues": clues})
        unseen = {"answer": "NOWHERE", "article_id": "sports-1", "evidence": "It is in no article.", "clues": []}
        return {"candidates": (first + later)[:14] + [unseen]}

    def _check(self, system: str, prompt: str, replicate: int) -> dict:
        lines = prompt.split("<candidates>\n")[1].split("\n</candidates>")[0].splitlines()
        verdicts = []
        for clue in (c for line in lines for c in json.loads(line)["clues"]):
            dice = self._dice("check", clue["text"])
            verdicts.append({"id": clue["id"], "ok": True, "fun": 1 + int(dice * 3)} if dice > 0.05 else
                            {"id": clue["id"], "ok": False, "reason": "not clear on its own"})
        return {"verdicts": verdicts}

    def _coach(self, system: str, prompt: str, replicate: int) -> dict:
        part = {tag: json.loads(prompt.split(f"<{tag}>\n")[1].split(f"\n</{tag}>")[0]) for tag in ("results", "current_lessons")}
        results: dict[str, list[bool]] = {}
        for word in part["results"]["words"]:
            for solver in part["results"]["solvers"]:
                if word[solver] != "never tried":
                    results.setdefault(word["style"], []).append(word[solver].startswith("solved"))
        style = min(sorted(results), key=lambda s: sum(results[s]) / len(results[s]))
        lesson = {"text": f'In a "{style}" clue, name the event as well as the person, so that there are two ways in.',
                  "evidence": f'"{style}" clues were solved in {sum(results[style])} of {len(results[style])} tries.'}
        return {"lessons": [x for x in part["current_lessons"] if x["text"] != lesson["text"]][-3:] + [lesson]}

    def _play(self, system: str, prompt: str, replicate: int) -> dict:
        reading, state = prompt.split("<puzzle>")
        sentences = re.split(r"\n|(?<=\.) ", reading)
        known = {clue: answer for words in BANK.values() for answer, clue in words.items()}
        lines = re.findall(r"^(\d+[AD]) \w+, \d+ letters, ([A-Z_ ]+) : (.*?)(?: \(your wrong guesses: (.*)\))?$",
                           state.split("These have to wait")[0], re.M)
        for word, pattern, clue, wrong in lines:
            dice = self._dice(system, clue, replicate)
            names = re.findall(r"(?<= )[A-Z][a-z]+(?: [A-Z][a-z]+)?", clue)
            seen = {w for s in sentences if any(n in s for n in names) for w in re.findall(r"[A-Z]+", s.upper())}
            options = [known[clue]] if clue in known and dice < 0.6 else sorted(seen & set(known.values())) if dice < 0.85 else []
            fits = [a for a in options if re.fullmatch(pattern.replace(" ", "").replace("_", "."), a) and a not in wrong.split(", ")]
            if fits:
                return {"word": word, "guess": fits[int(dice * 97) % len(fits)]}
        return {"word": lines[0][0], "guess": ""}


def save_json(path: Path, data: object) -> None:
    """Write all of it or nothing, so that a stopped run never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    part.replace(path)


def find_object(text: str, *keys: str) -> dict | None:
    """The first JSON object in the text that has all the keys; models like to add words or a code fence around it."""
    start = text.find("{")
    while start != -1:
        try:
            found, _ = json.JSONDecoder(strict=False).raw_decode(text, start)
            if all(key in found for key in keys):
                return found
        except ValueError:
            pass
        start = text.find("{", start + 1)
    return None


def ask_list(llm: Model, model: str, system: str, prompt: str, key: str) -> list:
    """The list under `key` in the JSON answer. Asks up to 3 times; only a readable answer is kept in the cache."""
    def read(text: str) -> list | None:
        found = find_object(text, key)
        return found[key] if found and isinstance(found[key], list) else None

    again = [f'{prompt}\n\nTry {attempt}: the last answer could not be read. Reply with only the JSON object, '
             f'with the list "{key}".' for attempt in (2, 3)]
    found = read(llm.complete(model, system, prompt, usable=lambda text: read(text) is not None, again=again))
    if found is None:
        raise ModelError(f'{model} gave no readable list "{key}" in 3 tries')
    return found
