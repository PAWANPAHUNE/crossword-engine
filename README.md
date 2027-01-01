# News crossword engine

Python 3.12, standard library only. Run everything from this folder.

```
python3 -m unittest discover -s tests          # tests, no network
python3 -m engine.news 2026-12-31              # fetch one day's news into data/news/ (not in Git)
```

## Building blocks

News comes from The New Indian Express. `robots.txt` is checked first and pages are read one at a time,
a second apart. A day is fetched once and then read from the cache.

```python
# engine/news.py
load_day(day, cache=CACHE, get=None, log=print) -> list[Article]
    # Article: {id, title, url, published_date, topic, body}; ids look like "sports-3"
    # raises NewsError when a topic has fewer than 4 articles
count_topics(articles) -> dict[str, int]

# engine/checks.py
usable_candidates(items, articles) -> (kept, dropped_reasons)
    # item: {answer, article_id, evidence, clues: [{style, text}]}, straight from the model
    # kept: the same with only its usable clues, plus topic, length, answer_in_headline
answer_in_text(answer, text) -> bool
clue_problem(answer, clue) -> str | None

# engine/grid.py
find_layouts(answers, count=200, seed=0, attempts=5000, article_of=None, accept=...) -> list[Layout]
    # article_of: {answer: article_id}, at most one word per article
    # accept(frozenset of the 8 answers) -> bool, for rules about the mix (topics, headline or not)
    # Layout: .grid (9 strings), .slots (id, direction, row, col, answer); row and col count from 1
    # may return fewer than `count`, or none
crossings(layout) -> dict[answer, int]
make_puzzle(layout, puzzle_id, news_date, details, plays=None) -> dict
    # details[answer]: {clue, topic, source}; source may be the Article itself
    # raises ValueError when check_puzzle.py objects; without plays it uses empty placeholder plays
```
