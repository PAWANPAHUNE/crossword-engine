import json
import unittest
from pathlib import Path

from check_puzzle import check
from engine import grid

POOL = """TRAILER WICKET ALBUM ACTOR SINGER MERGER BUDGET MEDAL ORBIT TUNNEL LANTERN HARBOUR SENATE
TARIFF RECORD STADIUM GOALIE DRAMA COMET TREATY ENGINE RIVER SATELLITE ISLAND NOVEL TENNIS OPERA
ELECTION MARATHON CABINET""".split()
SAMPLE = json.loads((Path(__file__).parent.parent / "sample_puzzle.json").read_text())
SOURCE = {"title": "Made up", "url": "https://example.com/x", "published_date": "2026-01-05"}


def details(layout):
    return {s.answer: {"clue": "A made-up clue", "topic": "other", "source": SOURCE} for s in layout.slots}


class Grid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layouts = grid.find_layouts(POOL, count=40, seed=1)

    def test_finds_many_different_layouts(self):
        self.assertEqual(len(self.layouts), 40)
        self.assertEqual(len({x.grid for x in self.layouts}), 40)
        self.assertGreater(len({frozenset(s.answer for s in x.slots) for x in self.layouts}), 20)

    def test_every_layout_passes_the_official_checker(self):
        for layout in self.layouts:
            puzzle = grid.make_puzzle(layout, "round-1", "2026-01-05", details(layout))
            self.assertEqual(check(puzzle), [])

    def test_same_seed_same_layouts_and_other_seed_differs(self):
        self.assertEqual(grid.find_layouts(POOL, count=5, seed=1), self.layouts[:5])
        self.assertNotEqual(grid.find_layouts(POOL, count=5, seed=2), self.layouts[:5])

    def test_pool_order_does_not_matter(self):
        self.assertEqual(grid.find_layouts(POOL[::-1], count=5, seed=1), self.layouts[:5])

    def test_accept_filters_the_word_sets(self):
        found = grid.find_layouts(POOL, count=5, seed=1, accept=lambda answers: "ORBIT" in answers)
        self.assertEqual(len(found), 5)
        for layout in found:
            self.assertIn("ORBIT", [s.answer for s in layout.slots])

    def test_at_most_one_word_per_article(self):
        article_of = {answer: f"article-{i % 10}" for i, answer in enumerate(POOL)}
        found = grid.find_layouts(POOL, count=20, seed=1, article_of=article_of)
        self.assertEqual(len(found), 20)
        for layout in found:
            self.assertEqual(len({article_of[s.answer] for s in layout.slots}), 8)

    def test_impossible_pool_gives_no_layout(self):
        self.assertEqual(grid.find_layouts(["AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH"], attempts=20), [])
        self.assertEqual(grid.find_layouts(POOL[:7], attempts=20), [])

    def test_a_word_never_swallows_a_shorter_one(self):
        pool = ["CAT", "CATS", "SEA", "SEAT", "TEA", "TEAS", "EAST", "STAR", "STARE", "TAR", "ART", "RATE"]
        for layout in grid.find_layouts(pool, count=20, seed=3):
            puzzle = grid.make_puzzle(layout, "round-1", "2026-01-05", details(layout))
            self.assertEqual(check(puzzle), [])

    def test_numbering_matches_the_sample(self):
        placed = [(w["answer"], w["direction"], w["row"] - 1, w["col"] - 1) for w in SAMPLE["words"]]
        layout = grid.number(placed[::-1])
        self.assertEqual(list(layout.grid), SAMPLE["grid"])
        self.assertEqual({(s.id, s.direction, s.row, s.col, s.answer) for s in layout.slots},
                         {(w["id"], w["direction"], w["row"], w["col"], w["answer"]) for w in SAMPLE["words"]})

    def test_crossings_count_letters_shared_with_other_words(self):
        layout = grid.number([("CAT", "across", 0, 0), ("COT", "down", 0, 0), ("TEN", "down", 0, 2)])
        self.assertEqual(grid.crossings(layout), {"CAT": 2, "COT": 1, "TEN": 1})

    def test_make_puzzle_refuses_what_the_checker_refuses(self):
        layout = self.layouts[0]
        bad = details(layout)
        answer = layout.slots[0].answer
        bad[answer] = bad[answer] | {"clue": f"It is {answer.lower()}"}
        with self.assertRaisesRegex(ValueError, "clue contains the answer"):
            grid.make_puzzle(layout, "round-1", "2026-01-05", bad)


if __name__ == "__main__":
    unittest.main()
