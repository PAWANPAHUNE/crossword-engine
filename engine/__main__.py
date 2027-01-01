"""`python3 -m engine rounds | finals | compare`, each with --fake, --days and --out."""
import argparse
import sys
from datetime import date
from pathlib import Path

from check_puzzle import WORDS, check
from engine import run
from engine.creator import CreateError
from engine.llm import ClaudeCLI, FakeModel, ModelError
from engine.news import NewsError

ROOT = Path(__file__).parent.parent
COMMANDS = {
    "rounds": ("learn: 5 rounds, each on another day's news", [f"2026-12-{d}" for d in (21, 22, 23, 24, 25)]),
    "finals": ("the trained creator makes the 3 puzzles to send", [f"2026-12-{d}" for d in (29, 30, 31)]),
    "compare": ("the first creator against the last, on days neither has seen", [f"2026-12-{d}" for d in (26, 27, 28)]),
}


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python3 -m engine", description="A news crossword engine that learns from play.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (what, days) in COMMANDS.items():
        one = commands.add_parser(name, help=what, description=what)
        one.add_argument("--fake", action="store_true", help="made-up news and a stand-in model: offline and free")
        one.add_argument("--days", nargs="+", default=days, metavar="YYYY-MM-DD", help=f"default: {' '.join(days)}; for other days: "
                         "--days 2026-12-16 2026-12-17; take days that are over in India, or their news is incomplete")
        one.add_argument("--out", type=Path, help="folder for the results; default: output, or output-fake with --fake")
    args = parser.parse_args(argv)
    try:
        args.days = [date.fromisoformat(day).isoformat() for day in args.days]
    except ValueError as error:
        parser.error(f"--days: {error}")
    if len(set(args.days)) < len(args.days):
        parser.error("--days: every day must be another one")
    args.out = args.out or ROOT / ("output-fake" if args.fake else "output")
    return args


def _tell(event: dict) -> None:
    match event["type"]:
        case "news":
            print(f"\n{event['news_date']}: " + ", ".join(f"{n} {topic}" for topic, n in event["articles"].items()) + " articles")
        case "candidates":
            print(f"  {sum(event['proposed'].values())} answers proposed")
        case "checks":
            print(f"  {event['usable']} usable; dropped by code {event['rejected_by_code']}, by the clue check {event['rejected_by_model']}")
        case "layout":
            print("  puzzle made; playing")
        case "result":
            print(f"  {event['persona']}: {event['words_solved']} of {WORDS}" + (", gave up" if event["gave_up"] else ""))
        case "learn":
            print(f"  learned: creator v{event['version']}, {len(event['weight_changes'])} weights changed, "
                  f"{len(event['lessons_added'])} lessons added, {len(event['lessons_removed'])} removed")
    sys.stdout.flush()


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    llm = FakeModel() if args.fake else ClaudeCLI()
    failed = False
    try:
        if args.command == "rounds":
            run.rounds(args.days, args.out, llm, _tell)
            print(f"\nlog: {args.out / 'improvement_log.md'}")
        elif args.command == "finals":
            for path in run.finals(args.days, args.out, llm, _tell):
                problems = check(run._load(path))
                failed |= bool(problems)
                print(f"{'FAIL' if problems else 'PASS'} {path}", *problems, sep="\n  - " if problems else "")
        else:
            run.compare(args.days, args.out, llm, _tell)
            print(f"\nreport: {args.out / 'compare' / 'comparison.md'}")
    except (ModelError, NewsError, CreateError, run.RunError) as error:
        print(f"error: {error}", file=sys.stderr)
        failed = True
    except KeyboardInterrupt:
        print("\nstopped; the same command goes on from here", file=sys.stderr)
        failed = True
    print(llm.summary())
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
