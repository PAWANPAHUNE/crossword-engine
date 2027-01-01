# News crossword engine that learns

Two agents. The **creator** turns one day's news into a 9x9 crossword of 8 connected words. The **player** solves it as
three personas who read different parts of the news. After every puzzle the creator looks at how they did and changes
itself. Its goal: each of them solves 5 or 6 of the 8 words. Nobody steps in between rounds.

One page on the whole project: [ONE_PAGE.md](ONE_PAGE.md).

## Results

**On days that neither had seen, the trained creator (v5) hit the goal in 52% of plays, the first one (v0) in 0%.**
The mean distance from the goal fell from 1.78 words to 0.70. Each made 3 puzzles, and each persona played each puzzle
3 times ([comparison](output/compare/comparison.md)).

| Plays with 5 or 6 solved | Sports fan | Current affairs fan | Entertainment fan | All |
| --- | --- | --- | --- | --- |
| v0, unseen days | 0 of 9 | 0 of 9 | 0 of 9 | 0 of 27 |
| v5, unseen days | 8 of 9 | 5 of 9 | 1 of 9 | 14 of 27 |
| v5, the three finals | 3 of 3 | 2 of 3 | 0 of 3 | 5 of 9 |

- **The five learning rounds alone do not show improvement:** 0, 0, 1, 0 and 0 of 3 personas hit the goal. Every round
  has different news, so the comparison, where v0 and v5 work from the same days, is the evidence.
- **What happened in the rounds:** rounds 1 and 2 were too easy. Round 3, with 6 clues that need a detail from the
  article, was too hard for two of the three. The creator then added hints, and in rounds 4 and 5 everybody solved all
  8. After both it wrote stricter lessons. Round 5 was still made by v4; v5 was first tested in the comparison and the
  finals ([improvement log](output/improvement_log.md)).
- **The finals** ([1](output/finals/final-1.json), [2](output/finals/final-2.json), [3](output/finals/final-3.json)) were
  0.56 words from the goal on average. They use the news of 1 January, 30 December and 31 December.
- **One final was replaced.** The task asks for the day before sending, and sending moved from 1 to 2 January, so final 1
  is now the 1 January puzzle. It is the only puzzle the trained creator made from that day, in live mode, played once.
  The [29 December puzzle](output/finals-earlier/2026-12-29.json) it replaces scored 7, 7 and 5; with it, the finals
  were 4 of 9 on target.

Weak spots:

- The entertainment fan is never really challenged: 7 or 8 words solved in every final.
- VISA and DHAKA were answers on both 29 and 31 December. Nothing stops an answer from coming back on another day.
- 3 puzzles per creator is a small sample: an indication, not a proof.

## For the reviewer: three things to try first

1. **Play a puzzle, then see how the three readers did.** `python3 -m engine serve`, open the address it prints, and stay on
   *Play*. After the last word your result is printed over theirs. This needs no sign-in and makes no model call.
2. **See what it learned.** *Learning* starts with the first creator against the trained one on unseen days, then shows the
   finals, the five rounds and what the creator changed after each. *Watch* replays any game guess by guess.
3. **Watch a new puzzle being made.** *Live*: pick a day. It uses your Claude sign-in (4 Opus calls and about 25 Haiku calls) and
   changes nothing in the results. To see it free and offline, with made-up news and a stand-in model:
   `python3 -m engine rounds --fake`, then `python3 -m engine serve --fake`.

## Check the official results

No sign-in and no model calls:

```
python3 check_puzzle.py output/finals/final-?.json output/rounds/round-?.json
python3 -m unittest discover -s tests
```

`output/` holds the official run, and it is finished: `rounds`, `compare` and `finals` see that and make nothing new there.
To make your own run, which does call the models, name your own folder:

```
python3 -m engine rounds --out my-run
python3 -m engine finals --out my-run
```

## Set up

- Python 3.12. No packages to install.
- For real runs: [Claude Code](https://claude.com/claude-code), installed and signed in, with its program on the `PATH`.
  To use another sign-in folder, set `CROSSWORD_CLAUDE_CONFIG_DIR`.

Run everything from this folder.

## Commands

```
python3 -m engine rounds       # learn: 5 rounds on 21-25 Dec 2026
python3 -m engine compare      # first creator against the last, on 26-28 Dec, which neither has seen
python3 -m engine finals       # the 3 puzzles of the trained creator, 30 Dec to 1 Jan
python3 check_puzzle.py output/finals/final-?.json

python3 -m engine serve        # open the website here, with live mode
python3 -m engine site         # copy the results into web/data, for publishing

python3 -m unittest discover -s tests        # no network, no model
```

Each command takes `--out FOLDER` and `--fake`; the first three also take `--days 2026-12-21 2026-12-22 ...`.

- `--fake` uses made-up news and a stand-in model. It is offline, free and quick, and writes to `output-fake/` unless you
  name a folder. It shows that the loop works, not how good the creator is; the reports say so at the top.
- **Stopped?** Give the same command again. Finished puzzles are never made or played again, and every usable model answer is
  kept in `data/cache/`. At a usage limit the run waits and tries again every 10 minutes.
- A folder holds one run. Other days, another kind of model or a changed player are refused instead of mixed in.

| Written to `output/` | What it is |
| --- | --- |
| `improvement_log.md`, `.json` | one entry per round: solves, expected solves, what the creator changed and why |
| `rounds/`, `finals/` | the puzzles with all three plays, and beside each a `.trace.json` with every step |
| `compare/comparison.md`, `.json` | the first creator (v0) against the last (v5) |
| `state/creator_v0.json` to `creator_v5.json` | everything the creator knows after each round |

## The website

`web/` is plain HTML, CSS and JavaScript with no build step.

- **`serve`** shows the results on this computer only, at port 8000 or any free one. A live run starts from the newest
  creator, teaches it nothing, and saves its puzzle in a temporary folder whose name is printed. Its model answers are kept
  in `data/practice/`, apart from the official ones. One run at a time. Closing the page stops a run at its next step.
- **`site`** copies the results into `web/data/`. Each puzzle has to pass `check_puzzle.py` first. Do not publish after
  `site --fake`: the page then says on every screen that its data is made up. Run `site` again to replace it.
- **GitHub Pages:** run `site`, commit `web/data/` and push. In the repository's *Settings > Pages* choose *Deploy from a
  branch*, `main` and `/ (root)`. The address ends in `/web/`. The published page has no live mode; it says how to start it.

`python3 tests/browser_check.py` tries the website in a real browser. It needs Playwright
(`pip install playwright`, `playwright install chromium`); nothing else here does.

## How a puzzle is made

1. **News** (`news.py`). The New Indian Express, plus its sister site Cinema Express for entertainment. Up to 12 articles
   per topic, dated that day in India (the sites list by UTC day, so the end of the day before is read too). `robots.txt`
   is obeyed, one page a second, and each day is fetched once, which takes about two minutes. A topic with fewer than 4
   articles stops the run with a clear message.
2. **Propose** (`creator.py`, Claude Opus 5.6). For each topic 14 answers, at least 6 of them in a headline and 6 not, each
   with up to three clues: *direct* (a definition or known fact), *headline* (leans on the headline) and *body* (needs a
   detail from the text).
3. **Check by code** (`checks.py`). The quote is really in the article, the answer is really in the quote, and the clue
   does not hold the answer, a related word, a blank or a copy of the headline.
4. **Check by model** (Opus). Is each clue true, fair, clear and in good taste? It is told not to judge difficulty. No
   draft is ever shown to the player.
5. **Choose** (`grid.py`, `learner.py`). Up to 200 valid grids are built and the one with the best expected result is
   kept. Always: one word per article, every topic, at least 2 answers in their headline and 2 not, at least 2 clue
   styles, and no clue that names another answer of the grid.

## How it learns

Only from how the player played. `learner.py` and `creator.py` never read the player's prompts or what it reads.

- **Numbers.** A logistic regression of "will this persona solve this word?". It looks at the persona, whether the word is
  from their own topic, whether the answer stands in its headline, the clue style, the length and the crossings. It starts
  at 70% for everything, and is fitted again on all plays after each round. From it comes each persona's chance of solving
  exactly 5 or 6 words of a grid, and the creator takes the grid and clues where the three chances add up highest.
  Variety, crossings and lively clues count only a little, to decide between grids that are nearly as good.
- **Words.** After each round Opus reads the answers, clues and wrong guesses and rewrites a list of at most 8 lessons,
  each with its evidence. They go into the next *propose* prompt.
- **Is it real?** The log puts the expected solves next to the actual ones. `compare` lets v0 and v5 make puzzles from the
  same unseen days, plays each 3 times per persona, and states how small the sample is.

Known limits of the numbers:

- Words are treated as independent, though one solved word gives letters to the next.
- A word that a persona never got to, because it gave up, is not counted. Those tend to be the hard ones, so the expected
  solves are probably a little too high for a persona that often gives up.

## The player

`player.py`, Claude Haiku 5.5: one fixed prompt per persona, one new call per turn, with no tools, files or memory. It gets
every headline, and the first 600 words of the articles in its own topic, put together from the day's news without looking
at the puzzle. After that come the clues, lengths, known letters and its own wrong guesses: never an answer, a source or a
hint about which articles were used. A missed word can be tried again only when a crossing gives it a new letter. A hash of
its model, prompts and rules is in every log entry, and a run stops if it changes.

## What the official run cost in model calls

It took 2 hours 9 minutes.

| | Opus 5.6 (creator) | tokens in / out | Haiku 5.5 (player) | tokens in / out |
| --- | --- | --- | --- | --- |
| `rounds` (5 puzzles) | 25 calls | 415k / 137k | 119 calls | 1.38M / 79k |
| `compare` (6 puzzles, each played 3 times) | 24 calls | 478k / 169k | 439 calls | 4.81M / 281k |
| `finals` (30 and 31 Dec, and the replaced 29 Dec) | 12 calls | 267k / 106k | 75 calls | 918k / 52k |

A puzzle takes 4 Opus calls (three to propose, one to check), and a round one more for the lessons. If the first answers give
no valid grid, that puzzle takes 4 more. The player makes one call per turn, about 12,000 tokens each, nearly all of it the
news it reads. Every command prints its calls and tokens at the end.

## For other code

```python
from engine.run import run_puzzle
from engine.llm import ClaudeCLI, FakeModel
from engine.learner import new_state            # or json.load of output/state/creator_v5.json

puzzle, trace = run_puzzle("2026-12-31", new_state([]), FakeModel(), "live-1", on_event=print)
```

It writes no puzzle file and learns nothing. `on_event` gets these, in this order; nothing before the first `turn` holds
an answer:

| `type` | Other fields |
| --- | --- |
| `news` | `news_date`, `articles` {topic: number} |
| `candidates` | `proposed` {topic: number} |
| `checks` | `usable`, `rejected_by_code`, `rejected_by_model` (`candidates` and `checks` come again after a second request, with the totals so far) |
| `layout` | `grid` (9 strings, `.` for a letter, `#` for empty), `words` [{id, direction, row, col, length, clue}] |
| `turn` | `persona`, `word`, `pattern_before`, `guess`, `correct`, `miss_streak` |
| `result` | `persona`, `words_solved`, `gave_up` |
| `learn` | `round`, `version`, `weight_changes`, `lessons_added`, `lessons_removed` (only from `rounds`) |
