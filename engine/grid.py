"""Build 9x9 layouts of 8 connected words, number them, and pass them through the official checker."""
import random
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from check_puzzle import LIMIT, SIZE, WORDS, check

Placed = tuple[str, str, int, int]  # answer, direction, row, col (from 0)
STEP = {"across": (0, 1), "down": (1, 0)}


@dataclass(frozen=True)
class Slot:
    id: str
    direction: str
    row: int  # row and col count from 1, as in the puzzle file
    col: int
    answer: str


@dataclass(frozen=True)
class Layout:
    grid: tuple[str, ...]
    slots: tuple[Slot, ...]


def _cells(answer: str, direction: str, row: int, col: int) -> list[tuple[int, int]]:
    dr, dc = STEP[direction]
    return [(row + i * dr, col + i * dc) for i in range(len(answer))]


def number(placed: Iterable[Placed]) -> Layout:
    """Standard numbering: start cells in reading order; an across and a down word may share one."""
    placed = sorted(placed, key=lambda p: (p[2], p[3], p[1]))
    starts = sorted({(row, col) for _, _, row, col in placed})
    grid = [["#"] * SIZE for _ in range(SIZE)]
    slots = []
    for answer, direction, row, col in placed:
        for (r, c), letter in zip(_cells(answer, direction, row, col), answer):
            grid[r][c] = letter
        slots.append(Slot(f"{starts.index((row, col)) + 1}{direction[0].upper()}", direction, row + 1, col + 1, answer))
    return Layout(tuple(map("".join, grid)), tuple(slots))


def crossings(layout: Layout) -> dict[str, int]:
    """For each answer, how many of its letters are shared with another word."""
    cells = {s.answer: set(_cells(s.answer, s.direction, s.row, s.col)) for s in layout.slots}
    return {a: sum(len(mine & other) for b, other in cells.items() if b != a) for a, mine in cells.items()}


def make_puzzle(layout: Layout, puzzle_id: str, news_date: str, details: Mapping[str, Mapping],
                plays: list[dict] | None = None) -> dict:
    """The puzzle file as a dict. `details[answer]` has clue, topic and source. Raises if the checker objects.

    Without `plays` it holds empty placeholder plays, so that it can be checked before anybody plays it.
    """
    if plays is None:
        plays = [{"persona": who, "attempts": [], "gave_up": False, "words_solved": 0} for who in LIMIT]
    words = [{"id": s.id, "direction": s.direction, "row": s.row, "col": s.col, "answer": s.answer,
              "clue": details[s.answer]["clue"], "topic": details[s.answer]["topic"],
              "source": {k: details[s.answer]["source"][k] for k in ("title", "url", "published_date")}}
             for s in layout.slots]
    puzzle = {"puzzle_id": puzzle_id, "news_date": news_date, "grid": list(layout.grid), "words": words, "plays": plays}
    if problems := check(puzzle):
        raise ValueError(f"{puzzle_id} fails check_puzzle.py: " + "; ".join(problems))
    return puzzle


def _fit(answer: str, direction: str, row: int, col: int, letters: dict, used: set) -> int:
    """How many words it would cross there, or 0 when it does not fit."""
    dr, dc = STEP[direction]
    if (row - dr, col - dc) in letters or (row + len(answer) * dr, col + len(answer) * dc) in letters:
        return 0
    crossed, r, c = 0, row, col
    for letter in answer:
        there = letters.get((r, c))
        if there is not None:
            if there != letter or (r, c, direction) in used:
                return 0
            crossed += 1
        elif (r + dc, c + dr) in letters or (r - dc, c - dr) in letters:  # would touch a parallel word
            return 0
        r += dr
        c += dc
    return crossed


def _options(pool: list[str], letters: dict, used: set) -> tuple[list[Placed], list[int]]:
    rows, cols = [r for r, _ in letters], [c for _, c in letters]
    top, bottom, left, right = min(rows), max(rows), min(cols), max(cols)
    # A letter can only be crossed in the direction that no word runs through it yet.
    free = [(r, c, letter, d) for (r, c), letter in letters.items() for d in STEP if (r, c, d) not in used]
    options, weights = [], []
    for answer in pool:
        reach = len(answer) - 1
        places = set()
        for r, c, letter, direction in free:
            if letter not in answer:
                continue
            for i, own in enumerate(answer):
                if own == letter:
                    row, col = (r, c - i) if direction == "across" else (r - i, c)
                    # The whole layout has to stay inside 9x9.
                    if (bottom - row < SIZE and right - col < SIZE
                            and (col + reach - left < SIZE if direction == "across" else row + reach - top < SIZE)):
                        places.add((direction, row, col))
        for direction, row, col in sorted(places):
            if crossed := _fit(answer, direction, row, col, letters, used):
                options.append((answer, direction, row, col))
                weights.append(8 ** (crossed - 1))  # prefer words that cross more than one other
    return options, weights


def _attempt(pool: list[str], article_of: Mapping[str, str], rng: random.Random) -> list[Placed] | None:
    """Grow one layout at random from a first word. The plane is open; only the overall size is limited to 9x9."""
    placed: list[Placed] = []
    letters: dict[tuple[int, int], str] = {}
    used: set[tuple[int, int, str]] = set()
    left = pool
    choice: Placed = (rng.choice(pool), rng.choice(("across", "down")), 0, 0)
    while True:
        placed.append(choice)
        for (r, c), letter in zip(_cells(*choice), choice[0]):
            letters[r, c] = letter
            used.add((r, c, choice[1]))
        if len(placed) == WORDS:
            break
        left = [a for a in left if article_of[a] != article_of[choice[0]]]
        options, weights = _options(left, letters, used)
        if not options:
            return None
        choice = rng.choices(options, weights)[0]
    rows, cols = [r for r, _ in letters], [c for _, c in letters]
    down = (SIZE - 1 - max(rows) - min(rows)) // 2  # centre it
    across = (SIZE - 1 - max(cols) - min(cols)) // 2
    return [(answer, direction, row + down, col + across) for answer, direction, row, col in placed]


def find_layouts(answers: Iterable[str], count: int = 200, seed: int = 0, attempts: int = 5000,
                 article_of: Mapping[str, str] | None = None,
                 accept: Callable[[frozenset[str]], bool] = lambda answers: True) -> list[Layout]:
    """Up to `count` different layouts, the same for the same answers and seed.

    With `article_of` (answer to article id) a layout never has two words from one article.
    `accept` sees the 8 answers of a layout and says whether that mix of words is allowed.
    """
    pool = sorted(a for a in set(answers) if 3 <= len(a) <= SIZE)
    if len(pool) < WORDS:
        return []
    rng = random.Random(seed)
    found: dict[tuple[str, ...], Layout] = {}
    for _ in range(attempts):
        if len(found) == count:
            break
        placed = _attempt(pool, article_of or {a: a for a in pool}, rng)
        if not placed or not accept(frozenset(p[0] for p in placed)):
            continue
        layout = number(placed)
        blank = {"clue": "", "topic": "other",
                 "source": {"title": "", "url": "http://placeholder", "published_date": "2000-01-01"}}
        make_puzzle(layout, "draft", "2000-01-01", {s.answer: blank for s in layout.slots})
        found.setdefault(layout.grid, layout)
    return list(found.values())
