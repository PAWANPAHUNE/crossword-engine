import unittest

from engine import checks

ARTICLE = {
    "id": "sports-1", "title": "Harbour Town’s late wicket stuns New Delhi", "url": "https://example.com/1",
    "published_date": "2026-01-05", "topic": "sports",
    "body": "Ira Moss took the final wicket in New Delhi. Moss, Gill and coach Zoë Brandt cheered the "
            "team’s by-pass plan – a “quiet” win for the T20 side. The box office sold out.",
}


def candidate(answer="WICKET", evidence="Ira Moss took the final wicket in New Delhi.", clues=None, **extra):
    clues = clues or [{"style": "direct", "text": "Three stumps and two bails"}]
    return {"answer": answer, "article_id": "sports-1", "evidence": evidence, "clues": clues} | extra


class AnswerInText(unittest.TestCase):
    def test_whole_words_only(self):
        yes = [("MOSS", "Ira Moss won"), ("INDIA", "India’s win"), ("NEWDELHI", "in New Delhi."), ("BRANDT", "(Brandt)"),
               ("ZOE", "coach Zoë"), ("BYPASS", "the by-pass plan"), ("OBRIEN", "Pat O'Brien")]
        no = [("WICKET", "two wickets"), ("INDIAS", "India’s win"), ("BOXOFFICE", "the box office"),
              ("MOSSGILL", "Moss, Gill"), ("TSIDE", "T20 side"), ("ART", "a party")]
        for answer, text in yes:
            self.assertTrue(checks.answer_in_text(answer, text), (answer, text))
        for answer, text in no:
            self.assertFalse(checks.answer_in_text(answer, text), (answer, text))


class ClueProblem(unittest.TestCase):
    def test_bad_clues(self):
        for answer, clue in [("WICKET", "It is a wic-ket"), ("WINNER", "One who wins"), ("ELECTION", "They elected him"),
                             ("NEWDELHI", "Delhi, but recent"), ("CRICKETER", "Plays cricket"), ("VOTING", "To vote"),
                             ("MINISTER", "Head of a ministry"), ("PARTY", "Two parties met"), ("ALBUM", "  "),
                             ("ALBUM", None)]:
            self.assertIsNotNone(checks.clue_problem(answer, clue), (answer, clue))

    def test_fair_clues(self):
        for answer, clue in [("WICKET", "Three stumps and two bails"), ("CONTRACT", "It gives control of a deal"),
                             ("ALBUM", "Eleven new songs"), ("TREATY", "A pact that two nations sign")]:
            self.assertIsNone(checks.clue_problem(answer, clue), (answer, clue))


class UsableCandidates(unittest.TestCase):
    def one(self, **changes):
        return checks.usable_candidates([candidate(**changes)], [ARTICLE])

    def test_good_candidate_gets_computed_features(self):
        kept, dropped = self.one(topic="entertainment", length=99, answer_in_headline=False)
        self.assertEqual(dropped, [])
        self.assertEqual((kept[0]["topic"], kept[0]["length"], kept[0]["answer_in_headline"]), ("sports", 6, True))
        kept, _ = self.one(answer="MOSS")
        self.assertFalse(kept[0]["answer_in_headline"])

    def test_evidence_may_differ_only_in_quotes_dashes_and_spaces(self):
        quote = 'cheered  the team\'s by-pass plan - a "quiet" win'
        self.assertEqual(len(self.one(answer="QUIET", evidence=quote)[0]), 1)

    def test_evidence_may_repair_a_missing_space_between_paragraphs(self):
        article = ARTICLE | {"body": 'It was "fine," he added."When Moss bowled, all was well.'}
        good = candidate(answer="MOSS", evidence='he added. "When Moss bowled')
        self.assertEqual(len(checks.usable_candidates([good], [article])[0]), 1)

    def test_evidence_cut_inside_a_word_does_not_make_an_answer(self):
        article = ARTICLE | {"body": "Shares of Sunrise rose on Monday."}
        kept, dropped = checks.usable_candidates([candidate(answer="SUN", evidence="Shares of Sun")], [article])
        self.assertEqual(kept, [])
        self.assertIn("not in the article as whole words", dropped[0]["reason"])

    def test_answer_at_a_seam_between_glued_paragraphs_is_kept(self):
        for body, answer, evidence in [("A big night in SpainMadrid needed a goal.", "MADRID", "Madrid needed a goal"),
                                       ("A big night in SpainMadrid needed a goal.", "SPAIN", "A big night in Spain"),
                                       ("The film is Lantern 2Moss plays the lead.", "MOSS", "Moss plays the lead"),
                                       ("The coach is Zo\u00ebBrandt is her captain.", "BRANDT", "Brandt is her captain")]:
            kept, dropped = checks.usable_candidates([candidate(answer=answer, evidence=evidence)], [ARTICLE | {"body": body}])
            self.assertEqual([c["answer"] for c in kept], [answer], dropped)

    def test_bad_candidates_are_dropped_with_a_reason(self):
        for changes, reason in [
            ({"answer": "Wicket"}, "A-Z"), ({"answer": "AB"}, "3 to 9"), ({"answer": "ABCDEFGHIJ"}, "3 to 9"),
            ({"answer": None}, "A-Z"), ({"article_id": "sports-9"}, "unknown article"), ({"article_id": []}, "unknown article"),
            ({"evidence": "Moss took a wicket in Delhi"}, "evidence is not in"), ({"evidence": ""}, "evidence is not in"),
            ({"evidence": "The box office sold out."}, "answer is not in"),
            ({"clues": [{"style": "direct", "text": "A wicket"}]}, "no usable clue"), ({"clues": "x"}, "no usable clue"),
            ({"clues": [{"style": "riddle", "text": "Three stumps"}]}, "no usable clue"),
        ]:
            with self.subTest(changes=changes):
                item = candidate() | changes
                kept, dropped = checks.usable_candidates([item], [ARTICLE])
                self.assertEqual(kept, [])
                self.assertIn(reason, dropped[-1]["reason"])

    def test_only_the_bad_clue_is_dropped(self):
        clues = [{"style": "direct", "text": "Two wickets make a pitch"}, {"style": "body", "text": "Moss took the last one"}]
        kept, dropped = self.one(clues=clues)
        self.assertEqual(kept[0]["clues"], clues[1:])
        self.assertEqual(len(dropped), 1)

    def test_repeated_answer_and_non_dict_are_dropped(self):
        kept, dropped = checks.usable_candidates([candidate(), candidate(), "junk"], [ARTICLE])
        self.assertEqual(len(kept), 1)
        self.assertEqual(dropped, [{"answer": "WICKET", "reason": "answer is already used"},
                                   {"answer": "", "reason": "candidate is not an object"}])

    def test_headline_or_quote_with_a_hole_in_it_is_no_clue(self):
        for text in ("Harbour Town's late ___ stuns New Delhi", "Harbour Town's late something stuns New Delhi",
                     "Ira Moss took the final one in New Delhi", "Final ____ of the day"):
            kept, dropped = self.one(clues=[{"style": "headline", "text": text}])
            self.assertEqual(kept, [], text)
            self.assertRegex(dropped[0]["reason"], "copies|blank")
        kept, _ = self.one(clues=[{"style": "headline", "text": "It fell late, to the shock of New Delhi"}])
        self.assertEqual(len(kept), 1)


if __name__ == "__main__":
    unittest.main()
