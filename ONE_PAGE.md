# A news crossword maker that learns from its solver

**Result.** On three days neither version had seen, the trained creator (v5) landed a persona on 5 or 6 solved words in **52%** of plays. The untrained one (v0) did so in **0%**. It still cannot challenge the entertainment fan.

## Key choices
- **Opus 5.6 creates, Haiku 5.5 plays.** A smaller player is less likely to simply know every answer.
- **The model never places letters.** It proposes words and clues from the day's articles; code checks that each answer is in its article, a second model call rejects ambiguous clues, and a search builds the 9×9 grid. `check_puzzle.py` is the gate.
- **Learning uses only how the player played**, in two forms. *Numbers:* a logistic regression estimates each persona's chance per word; the creator picks the grid and clue styles most likely to give all three 5 or 6. *Words:* after each round Opus rewrites a short list of clue-writing lessons, each with its evidence.
- **The player is sealed:** no memory, tools or answers, and a fingerprint of its code was the same in all 5 rounds.
- News: New Indian Express and Cinema Express, whose `robots.txt` allows it. Indian Express and The Guardian block Claude, so I left them out.

## Rejected
- Letting the model lay out the grid (unreliable, and hard to check).
- A private practice player to pre-test puzzles: the creator would learn from something other than the player.
- Rewriting the prompt alone: I could not show *why* anything changed.
- Fine-tuning: far too little data.

**A limit:** a "direct" clue may use general knowledge, so only its answer comes from that day's article (2 of the 24 final clues).

## What the creator learned
- Clues needing a detail from the article are the hardest kind; dictionary-style clues, own-topic words and answers visible in a headline are easy.
- So: ask for a story detail and add only one broad hint; avoid an answer's signature fact; do not clue a widely reported old event; do not echo the headline.

## Did it improve?
**The five rounds alone do not show it.** Solved words (sports / entertainment / current affairs):

| Round | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Solved | 7/8/7 | 7/8/7 | 4/6/3 | 8/8/8 | 8/8/8 |

Too easy, then too hard (six article-detail clues), then hints that gave too much away, then tighter lessons in v5, which no round had played. The evidence is therefore the later test, each puzzle played 3 times:

| Plays in 5–6 | Sports | Entertainment | Current affairs |
|---|---|---|---|
| v0 | 0 of 9 | 0 of 9 | 0 of 9 |
| v5 | 8 of 9 | 1 of 9 | 5 of 9 |

The 3 final puzzles agree roughly: 5 of 9 plays in range (4 of 9 before I swapped 29 December for 1 January, to match the sending date). **How far to trust it:** only 3 puzzles per creator, so an indication, not proof. I cannot tell whether the numbers or the lessons did the work, and the regression's own predictions missed by 1 to 2.4 words a round.

**Why the entertainment fan stays too strong:** entertainment words are what keep the others down (they solve about half), and that fan solves 97% of them, plus 88% of everything else.

## Where the player is unlike a real person
- It reads every headline, and the first 600 words of each article on its own topic, the same morning and forgets nothing: in v5's puzzles and the finals it solved 95 of 96 own-topic words.
- It has a model's general knowledge, is told at once whether a word is right, and gives up on an exact count of misses, never from boredom.
- It cannot say whether a puzzle was fun. The checks allow repeats across days (VISA and DHAKA came up on both 29 and 31 December), and some clues turn on very small details.

**Next:** test numbers and lessons separately, stop repeats across days, and have real people solve a week of puzzles.

*Built with Claude Code.*
