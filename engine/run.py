"""The three jobs: learn in rounds, make the finals, compare the first creator with the last.

Everything finished is on disk and is never made or played again, so the same command goes on after a stop.
"""
import json
from collections.abc import Callable
from pathlib import Path

from check_puzzle import LIMIT, check
from engine import player, report
from engine.creator import create
from engine.fake import fake_day
from engine.learner import BAND, learn, new_state
from engine.llm import Model, save_json
from engine.news import Article, count_topics, load_day

OnEvent = Callable[[dict], None]
REPLICATES = 3


class RunError(Exception):
    pass


def _silent(event: dict) -> None:
    pass


def _make(day: str, state: dict, llm: Model, puzzle_id: str, on_event: OnEvent) -> tuple[dict, dict, list[Article]]:
    articles = fake_day(day) if llm.fake else load_day(day)
    on_event({"type": "news", "news_date": day, "articles": count_topics(articles)})
    return *create(day, articles, state, llm, puzzle_id, on_event), articles


def _play(puzzle: dict, trace: dict, articles: list[Article], llm: Model, on_event: OnEvent, replicate: int = 0) -> tuple[dict, dict]:
    """All three personas play. What they read depends on the day's articles only, never on the puzzle."""
    packs = {who: player.reading_pack(who, articles) for who in LIMIT}
    plays, turns = [], {}
    for who in LIMIT:
        play, turns[who] = player.play(who, packs[who], puzzle["words"], llm, replicate,
                                       lambda turn: on_event({"type": "turn", "persona": who} | turn))
        plays.append(play)
        on_event({"type": "result", "persona": who, "words_solved": play["words_solved"], "gave_up": play["gave_up"]})
    puzzle = puzzle | {"plays": plays}
    if problems := check(puzzle):
        raise RunError(f"{puzzle['puzzle_id']} fails check_puzzle.py: " + "; ".join(problems))
    return puzzle, trace | {"turns": turns}


def run_puzzle(day: str, state: dict, llm: Model, puzzle_id: str, on_event: OnEvent | None = None) -> tuple[dict, dict]:
    """One puzzle from the day's news to the three plays: (puzzle, trace). Writes no file and learns nothing."""
    puzzle, trace, articles = _make(day, state, llm, puzzle_id, on_event or _silent)
    return _play(puzzle, trace, articles, llm, on_event or _silent)


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _trace_path(path: Path) -> Path:
    return path.with_suffix(".trace.json")


def _finished(path: Path, day: str, version: int) -> bool:
    """Is this puzzle made and played? Refuses a file of another day or creator instead of writing over it."""
    if not (path.exists() and _trace_path(path).exists()):
        return False
    trace = _load(_trace_path(path))
    if (trace["news_date"], trace["creator_version"]) != (day, version):
        raise RunError(f"{path.stem} is already there, made for {trace['news_date']} by creator v{trace['creator_version']}. "
                       "Move it away, or use another --out folder")
    return True


def _keep(path: Path, puzzle: dict, trace: dict) -> None:
    save_json(_trace_path(path), trace)
    save_json(path, puzzle)


def _state_path(out: Path, version: int) -> Path:
    return out / "state" / f"creator_v{version}.json"


def _check_same_run(start: dict, out: Path, llm: Model) -> None:
    if start["fake"] != llm.fake:
        raise RunError(f"{out} was made with {'the fake model' if start['fake'] else 'the real models'}, this command uses "
                       f"{'the fake model' if llm.fake else 'the real models'}. Use another --out folder")
    if start["player_fingerprint"] != player.fingerprint():
        raise RunError(f"the player has changed since {out} was started, so its rounds cannot be compared. Use another --out folder")


def rounds(days: list[str], out: Path, llm: Model, on_event: OnEvent = _silent) -> dict:
    """One round per day: make a puzzle, play it, learn from the play. Returns the last state."""
    if _state_path(out, 0).exists():
        state = _load(_state_path(out, 0))
        _check_same_run(state, out, llm)
        if state["days"] != days:
            raise RunError(f"{out} is a run over other days ({', '.join(state['days'])}). Use another --out folder")
    else:
        if list((out / "rounds").glob("*.json")):
            raise RunError(f"{out} holds rounds but no state to go on from. Move it away, or use another --out folder")
        state = new_state(days, llm.fake, player.fingerprint())
        save_json(_state_path(out, 0), state)
    for k, day in enumerate(days, 1):
        if _state_path(out, k).exists():
            state = _load(_state_path(out, k))
            continue
        path = out / "rounds" / f"round-{k}.json"
        if not _finished(path, day, state["version"]):
            _keep(path, *run_puzzle(day, state, llm, path.stem, on_event))
        state, entry = learn(state, k, _load(path), _load(_trace_path(path)), llm, player.fingerprint())
        log = out / "improvement_log.json"
        entries = (_load(log)[:k - 1] if log.exists() else []) + [entry]
        traces = [_load(out / "rounds" / f"round-{i}.trace.json") for i in range(1, k + 1)]
        save_json(log, entries)
        log.with_suffix(".md").write_text(report.improvement_log(entries, traces, llm.fake), encoding="utf-8")
        save_json(_state_path(out, k), state)  # last: it marks the round as finished
        on_event({"type": "learn", "round": k, "version": state["version"], **{key: entry[key] for key in
                  ("weight_changes", "lessons_added", "lessons_removed")}})
    return state


def _trained(out: Path, days: list[str], llm: Model) -> tuple[dict, dict]:
    """The creator before round 1 and after the last round, for use on days it has not learned from."""
    if not _state_path(out, 0).exists():
        raise RunError(f"{out} has no trained creator; run `rounds` first")
    first = _load(_state_path(out, 0))
    _check_same_run(first, out, llm)
    if not _state_path(out, len(first["days"])).exists():
        raise RunError(f"{out} has unfinished rounds; run `rounds` to the end first")
    if seen := sorted(set(days) & set(first["days"])):
        raise RunError(f"the creator learned from {', '.join(seen)}; choose days it has not seen")
    return first, _load(_state_path(out, len(first["days"])))


def newest_creator(out: Path, llm: Model) -> dict:
    """What the creator has learned so far, for practice runs; the rounds need not be finished."""
    states = sorted((out / "state").glob("creator_v*.json"), key=lambda path: int(path.stem.removeprefix("creator_v")))
    if not states:
        raise RunError(f"{out} has no creator yet; run `rounds` first")
    _check_same_run(_load(_state_path(out, 0)), out, llm)
    return _load(states[-1])


def finals(days: list[str], out: Path, llm: Model, on_event: OnEvent = _silent) -> list[Path]:
    """One puzzle per unseen day by the last creator, played once. Learns nothing."""
    _, state = _trained(out, days, llm)
    paths = [out / "finals" / f"final-{i}.json" for i in range(1, len(days) + 1)]
    todo = [not _finished(path, day, state["version"]) for path, day in zip(paths, days)]  # all, before any is made
    for path, day, needed in zip(paths, days, todo):
        if needed:
            _keep(path, *run_puzzle(day, state, llm, path.stem, on_event))
    return paths


def compare(days: list[str], out: Path, llm: Model, on_event: OnEvent = _silent) -> dict:
    """The first and the last creator each make a puzzle from the same unseen days; each is played 3 times. Learns nothing."""
    plays: dict[str, list[dict]] = {}
    for state in _trained(out, days, llm):
        name = f"v{state['version']}"
        plays[name] = []
        for day in days:
            made = None
            for replicate in range(REPLICATES):
                path = out / "compare" / f"{name}-{day}-r{replicate}.json"
                if not _finished(path, day, state["version"]):
                    made = made or _make(day, state, llm, f"{name}-{day}", on_event)
                    _keep(path, *_play(*made, llm, on_event, replicate))
                plays[name] += [{"day": day, "persona": p["persona"], "replicate": replicate, "solved": p["words_solved"]}
                                for p in _load(path)["plays"]]
    versions = {}
    for name, found in plays.items():
        distance = [max(BAND[0] - p["solved"], p["solved"] - BAND[1], 0) for p in found]
        versions[name] = {"in_band_share": round(distance.count(0) / len(found), 4),
                          "mean_distance": round(sum(distance) / len(found), 4), "plays": found}
    result = {"days": days, "replicates": REPLICATES, "versions": versions}
    save_json(out / "compare" / "comparison.json", result)
    (out / "compare" / "comparison.md").write_text(report.comparison(result, llm.fake), encoding="utf-8")
    return result
