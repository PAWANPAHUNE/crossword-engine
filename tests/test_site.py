import json
import shutil
import tempfile
import unittest
from pathlib import Path

from engine.site import SiteError, build_site

SAMPLE = Path(__file__).parent / "fixtures" / "site_output"


class SiteTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out, self.web = Path(folder.name, "output"), Path(folder.name, "web")
        shutil.copytree(SAMPLE, self.out)

    def index(self):
        return json.loads((self.web / "data" / "index.json").read_text())

    def test_copies_everything_and_lists_it(self):
        build_site(self.out, self.web)
        self.assertEqual(self.index(), {
            "sample": True, "finals": ["final-1", "final-2", "final-3"], "rounds": [f"round-{n}" for n in range(1, 6)],
            "traces": ["final-1", "final-2", "final-3"] + [f"round-{n}" for n in range(1, 6)], "log": True, "compare": True})
        for source in self.out.rglob("*.json"):
            self.assertEqual((self.web / "data" / source.name).read_bytes(), source.read_bytes())

    def test_partial_output_is_listed_as_partial_and_old_files_go(self):
        build_site(self.out, self.web)
        shutil.rmtree(self.out / "finals")
        shutil.rmtree(self.out / "compare")
        (self.out / "SAMPLE").unlink()
        (self.out / "rounds" / "round-2.trace.json").unlink()
        build_site(self.out, self.web)
        index = self.index()
        self.assertEqual((index["finals"], index["compare"], index["sample"]), ([], False, False))
        self.assertNotIn("round-2", index["traces"])
        self.assertFalse((self.web / "data" / "final-1.json").exists())
        self.assertFalse((self.web / "data" / "round-2.trace.json").exists())

    def test_a_run_with_the_fake_model_is_marked_as_made_up(self):
        (self.out / "SAMPLE").unlink()
        (self.out / "state").mkdir()
        for fake in (True, False):
            (self.out / "state" / "creator_v0.json").write_text(json.dumps({"fake": fake}))
            self.assertEqual(build_site(self.out, self.web)["sample"], fake)

    def test_a_bad_puzzle_stops_the_build_and_keeps_the_old_site(self):
        build_site(self.out, self.web)
        path = self.out / "finals" / "final-2.json"
        puzzle = json.loads(path.read_text())
        puzzle["plays"][0]["words_solved"] += 1
        for broken in (json.dumps(puzzle), "{", "{}"):
            path.write_text(broken)
            with self.assertRaisesRegex(SiteError, "final-2"):
                build_site(self.out, self.web)
        self.assertEqual(self.index()["finals"], ["final-1", "final-2", "final-3"])

    def test_nothing_to_show_is_an_error(self):
        with self.assertRaisesRegex(SiteError, "rounds"):
            build_site(self.out / "empty", self.web)


if __name__ == "__main__":
    unittest.main()
