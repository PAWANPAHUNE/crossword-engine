"""Copies the engine's output into web/data/, with an index.json that tells the page what there is."""
import json
import re
from pathlib import Path

from check_puzzle import check

WEB = Path(__file__).parent.parent / "web"


class SiteError(Exception):
    pass


def _read(path: Path) -> tuple[bytes, object]:
    raw = path.read_bytes()
    try:
        return raw, json.loads(raw)
    except ValueError as error:
        raise SiteError(f"{path} is not valid JSON: {error}") from error


def _made_up(out: Path) -> bool:
    """The sample in tests/fixtures, or a run with the fake model. The page then says so on every screen."""
    start = out / "state" / "creator_v0.json"
    return (out / "SAMPLE").exists() or (start.exists() and bool(_read(start)[1].get("fake")))


def build_site(out: Path, web: Path = WEB) -> dict:
    """Checks every file before it touches web/data/, so a bad run never replaces a good site."""
    files: dict[str, bytes] = {}
    index = {"sample": _made_up(out), "finals": [], "rounds": [], "traces": []}
    for group, name in (("finals", "final"), ("rounds", "round")):
        found = [p for p in (out / group).glob(f"{name}-*.json") if re.fullmatch(rf"{name}-\d+", p.stem)]
        for path in sorted(found, key=lambda p: int(p.stem.split("-")[1])):
            files[path.name], puzzle = _read(path)
            try:
                errors = check(puzzle)
            except (KeyError, TypeError, ValueError, AttributeError) as error:
                errors = [f"bad format: {type(error).__name__}: {error}"]
            if errors:
                raise SiteError(f"{path} does not pass check_puzzle.py: {'; '.join(errors)}")
            index[group].append(path.stem)
            trace = path.with_suffix(".trace.json")
            if trace.exists():
                files[trace.name] = _read(trace)[0]
                index["traces"].append(path.stem)
    for key, path in (("log", out / "improvement_log.json"), ("compare", out / "compare" / "comparison.json")):
        index[key] = path.exists()
        if index[key]:
            files[path.name] = _read(path)[0]
    if not files:
        raise SiteError(f"nothing to show in {out}: run the rounds and finals first")
    files["index.json"] = json.dumps(index, indent=1).encode()
    data = web / "data"
    data.mkdir(parents=True, exist_ok=True)
    for old in data.glob("*.json"):
        if old.name not in files:
            old.unlink()
    for name, raw in files.items():
        (data / name).write_bytes(raw)
    return index
