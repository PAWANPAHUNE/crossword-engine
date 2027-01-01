# Improvement log

Written by the code after every round. The goal is that each persona solves 5 or 6 of the 8 words. "Expected" is what the creator predicted before anybody played.

The player is `claude-haiku-5-5`; the creator is `claude-opus-5-6`. It reads every headline, and the first 600 words of each article in its own topic. Its fingerprint (a hash of its code with the prompts, its model and its miss limits) was `b1efa8bd2477` in every round.

## All rounds

| Round | News of | Creator | sports fan: solved (expected) | entertainment fan: solved (expected) | current affairs fan: solved (expected) | In 5-6 | Mean miss of the prediction |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-21 | v0 | 7 (5.6) | 8 (5.6) | 7 (5.6) | 0 of 3 | 1.7 words |
| 2 | 2026-12-22 | v1 | 7 (6.2) | 8 (6.9) | 7 (6.0) | 0 of 3 | 1.0 words |
| 3 | 2026-12-23 | v2 | 4 (6.3) | 6 (7.1) | 3 (6.2) | 1 of 3 | 2.2 words |
| 4 | 2026-12-24 | v3 | 8 (5.5) | 8 (6.1) | 8 (5.3) | 0 of 3 | 2.4 words |
| 5 | 2026-12-25 | v4 | 8 (5.5) | 8 (6.6) | 8 (5.5) | 0 of 3 | 2.1 words |

Weights are on the log-odds scale: 0 means no effect, and +1 lifts a 50% chance of solving a word to 73%. "Easier" and "harder" compare the new estimate with the one before. The weights overlap: one easy or hard puzzle moves several of them at once, so read them together.

## Round 1: news of 2026-12-21, puzzle by creator v0

Clues in this puzzle: 3 direct, 3 headline, 2 body. 3 of 8 answers stand in their headline.

| Persona | Solved | Expected | In 5-6 | Gave up |
| --- | --- | --- | --- | --- |
| sports fan | 7 | 5.6 | no, too easy | no |
| entertainment fan | 8 | 5.6 | no, too easy | no |
| current affairs fan | 7 | 5.6 | no, too easy | no |

**What the creator changed (v0 to v1)**

Its estimate of what makes a word easy or hard, which decides the next words and clue styles:

- One more letter is shared with another word: easier than it thought (+0.00 to +0.97)
- Every word, whoever plays: easier than it thought (+0.85 to +1.56)
- The entertainment fan plays: easier than it thought (+0.00 to +0.63)
- Headline clue: leans on what the headline says: easier than it thought (+0.00 to +0.48)
- Own topic and in the headline, on top of both: harder than it thought (+0.00 to -0.45)
- The answer stands in its headline: easier than it thought (+0.00 to +0.34)
- Body clue: needs a detail from the article text: easier than it thought (+0.00 to +0.13)
- Direct clue: a definition or a known fact: easier than it thought (+0.00 to +0.11)
- The sports fan plays: easier than it thought (+0.00 to +0.08)

Lessons added to its clue-writing prompt:

- For a body clue, pick an answer that does not stand in its headline, and ask for a detail found only in the article text. Do not add hints that let someone who skipped the story work it out. *Why: MEXICO, a body clue whose answer was in the headline, was solved by all three, including the two who do not read entertainment in full; ARSENAL, a body clue whose answer was not in the headline, was missed by current_affairs_fan.*
- In a headline clue, let the headline do the work: do not add a general-knowledge definition that gives the answer away by itself. Keep the wording fair, so that someone who saw the headline can still get there. *Why: All three headline clues (CRICKET, SHAMI, EARTH) were solved by all three solvers, and CRICKET's clue opened with a broad definition, 'India's favourite sport'.*
- In a direct clue, avoid stock nicknames and lists of obvious effects that point straight to the answer. Use a fresher, less direct angle that is still accurate and fits only one answer. *Why: CAMELS ('Ships of the desert') and POWER ('the fan stops and the candles come out') were solved by all three, while PAN, with a more oblique clue, was missed by sports_fan only.*

Lessons removed or rewritten:

- none

## Round 2: news of 2026-12-22, puzzle by creator v1

Clues in this puzzle: 6 direct, 0 headline, 2 body. 3 of 8 answers stand in their headline.

| Persona | Solved | Expected | In 5-6 | Gave up |
| --- | --- | --- | --- | --- |
| sports fan | 7 | 6.2 | no, too easy | no |
| entertainment fan | 8 | 6.9 | no, too easy | no |
| current affairs fan | 7 | 6.0 | no, too easy | no |

**What the creator changed (v1 to v2)**

Its estimate of what makes a word easy or hard, which decides the next words and clue styles:

- One more letter is shared with another word: harder than it thought (+0.97 to +0.03)
- Body clue: needs a detail from the article text: harder than it thought (+0.13 to -0.61)
- Direct clue: a definition or a known fact: easier than it thought (+0.11 to +0.73)
- The word is from the persona's own topic: easier than it thought (+0.03 to +0.31)
- The entertainment fan plays: easier than it thought (+0.63 to +0.84)
- Headline clue: leans on what the headline says: easier than it thought (+0.48 to +0.64)
- The answer is two letters longer: easier than it thought (+0.04 to +0.17)
- The sports fan plays: harder than it thought (+0.08 to -0.04)
- The answer stands in its headline: easier than it thought (+0.34 to +0.44)
- The current affairs fan plays: harder than it thought (+0.01 to -0.04)

Lessons added to its clue-writing prompt:

- In a direct clue, a playful tone does not make it harder: leave out the extra fact, category or setting that settles the answer by itself. Give one accurate, less obvious angle that still fits only one answer. *Why: All six direct clues (DRAFT, SAILING, GOLD, THEATRE, TENNIS, SENSEX) were solved by all three solvers despite playful wording, and several carried strong pointers such as 'Olympic sport' with 'wind' for SAILING and 'Thirty big companies' with 'Mumbai number' for SENSEX.*
- For direct clues, do not propose only answers that every solver knows at once. Include some that are fair and familiar but come to mind less readily from a definition. *Why: The direct answers DRAFT, SAILING, GOLD, THEATRE, TENNIS and SENSEX were all widely known and none was missed by any solver, which alone gave each of them 6 of the 8 words.*

Lessons removed or rewritten:

- In a direct clue, avoid stock nicknames and lists of obvious effects that point straight to the answer. Use a fresher, less direct angle that is still accurate and fits only one answer.

## Round 3: news of 2026-12-23, puzzle by creator v2

Clues in this puzzle: 1 direct, 1 headline, 6 body. 2 of 8 answers stand in their headline.

| Persona | Solved | Expected | In 5-6 | Gave up |
| --- | --- | --- | --- | --- |
| sports fan | 4 | 6.3 | no, too hard | yes |
| entertainment fan | 6 | 7.1 | yes | no |
| current affairs fan | 3 | 6.2 | no, too hard | no |

**What the creator changed (v2 to v3)**

Its estimate of what makes a word easy or hard, which decides the next words and clue styles:

- The word is from the persona's own topic: easier than it thought (+0.31 to +1.00)
- Body clue: needs a detail from the article text: harder than it thought (-0.61 to -1.30)
- The answer stands in its headline: easier than it thought (+0.44 to +0.95)
- One more letter is shared with another word: easier than it thought (+0.03 to +0.40)
- Every word, whoever plays: harder than it thought (+1.61 to +1.24)
- The current affairs fan plays: harder than it thought (-0.04 to -0.33)
- Direct clue: a definition or a known fact: easier than it thought (+0.73 to +0.95)
- Headline clue: leans on what the headline says: easier than it thought (+0.64 to +0.74)
- The sports fan plays: harder than it thought (-0.04 to -0.11)
- Own topic and in the headline, on top of both: harder than it thought (-0.47 to -0.53)

Lessons added to its clue-writing prompt:

- For a body clue, ask for a detail found only in the article text, but give solvers who skipped the story a fair foothold: pair the detail with one true general hint about the answer, such as what it is known for or where it lies. The hint should narrow the field without settling the answer by itself. *Why: DIU, KHAKI, WAYANAD and DAIRY gave little help beyond the story, and every solver who does not read that topic in full missed them, mostly with 'no idea', leaving sports_fan on 4 and current_affairs_fan on 3.*
- In a body clue, say exactly what kind of thing the answer is (a country, an airport, a colour, a district), not just 'here', 'what' or a loose category. Check that no other everyday word would fit the clue equally well. *Why: UKRAINE ('which country') and CHANGI ('this airport') were each solved by entertainment_fan from outside their full reading, while DIU and WAYANAD ('here') and KHAKI ('what do they wear') were solved by no such outsider, and DAIRY's 'this kind of product' drew the reasonable guess SHIRT from current_affairs_fan.*
- For body clues, look for answers that are central to the story and that a regular reader of that topic would remember, not a passing background detail. *Why: DAIRY, a detail about an athlete's third shop, was missed by all three solvers, including sports_fan, who reads sports stories in full; this is a single case.*

Lessons removed or rewritten:

- For a body clue, pick an answer that does not stand in its headline, and ask for a detail found only in the article text. Do not add hints that let someone who skipped the story work it out.
- For direct clues, do not propose only answers that every solver knows at once. Include some that are fair and familiar but come to mind less readily from a definition.

## Round 4: news of 2026-12-24, puzzle by creator v3

Clues in this puzzle: 4 direct, 0 headline, 4 body. 2 of 8 answers stand in their headline.

| Persona | Solved | Expected | In 5-6 | Gave up |
| --- | --- | --- | --- | --- |
| sports fan | 8 | 5.5 | no, too easy | no |
| entertainment fan | 8 | 6.1 | no, too easy | no |
| current affairs fan | 8 | 5.3 | no, too easy | no |

**What the creator changed (v3 to v4)**

Its estimate of what makes a word easy or hard, which decides the next words and clue styles:

- The answer is two letters longer: harder than it thought (+0.21 to -0.28)
- The answer stands in its headline: harder than it thought (+0.95 to +0.66)
- Body clue: needs a detail from the article text: easier than it thought (-1.30 to -1.01)
- Every word, whoever plays: easier than it thought (+1.24 to +1.44)
- Headline clue: leans on what the headline says: harder than it thought (+0.74 to +0.64)
- The current affairs fan plays: easier than it thought (-0.33 to -0.25)
- The sports fan plays: easier than it thought (-0.11 to -0.03)
- Own topic and in the headline, on top of both: harder than it thought (-0.53 to -0.60)
- One more letter is shared with another word: harder than it thought (+0.40 to +0.34)

Lessons added to its clue-writing prompt:

- For a body clue, build it around a detail found only in the article text, and give solvers who skipped the story just one broad, true hint that leaves several plausible answers open. Then cover the story detail and read what is left: if it works as a definition or points to one obvious answer, make the hint vaguer. *Why: DEW ('evening moisture'), BLITZ ('fastest format'), SOLAR ('power that rests at night') and OIL ('imported fuel, sold in barrels') were solved by all three solvers, including those who saw only the headlines of those topics, whereas in an earlier puzzle DIU, KHAKI, WAYANAD and DAIRY gave almost no hint and were missed by every solver who does not read that topic in full.*
- In a body clue, say what kind of thing the answer is (a country, an airport, a colour, a district), not just 'here', 'what' or a loose category, but do not add a well-known trait that picks it out from others of its kind. Check that no other everyday word would fit the whole clue equally well. *Why: In this puzzle BLITZ and SOLAR named the kind of thing and added a telling trait ('fastest', 'rests at night'), and all three solvers got them; earlier, the vague 'here' in DIU and WAYANAD left outsiders with nothing, and DAIRY's loose 'this kind of product' drew the reasonable guess SHIRT.*
- In a direct clue, do not use the answer's most famous fact or signature feature, and do not offer two separate routes to it; a playful tone does not make up for either. Give one accurate, less obvious angle that fits only one answer but takes some thought, even for someone who follows that topic. *Why: All four direct clues were solved by all three solvers: DELOREAN (gull-wing doors), ALTMAN (sacked and brought back within five days) and NORWAY (Peace Prize) used signature facts, and TARA gave two routes, though ALTMAN and TARA also stood in their headlines, which may have helped.*

Lessons removed or rewritten:

- For a body clue, ask for a detail found only in the article text, but give solvers who skipped the story a fair foothold: pair the detail with one true general hint about the answer, such as what it is known for or where it lies. The hint should narrow the field without settling the answer by itself.
- In a body clue, say exactly what kind of thing the answer is (a country, an airport, a colour, a district), not just 'here', 'what' or a loose category. Check that no other everyday word would fit the clue equally well.
- In a direct clue, a playful tone does not make it harder: leave out the extra fact, category or setting that settles the answer by itself. Give one accurate, less obvious angle that still fits only one answer.

## Round 5: news of 2026-12-25, puzzle by creator v4

Clues in this puzzle: 1 direct, 0 headline, 7 body. 3 of 8 answers stand in their headline.

| Persona | Solved | Expected | In 5-6 | Gave up |
| --- | --- | --- | --- | --- |
| sports fan | 8 | 5.5 | no, too easy | no |
| entertainment fan | 8 | 6.6 | no, too easy | no |
| current affairs fan | 8 | 5.5 | no, too easy | no |

**What the creator changed (v4 to v5)**

Its estimate of what makes a word easy or hard, which decides the next words and clue styles:

- The answer is two letters longer: easier than it thought (-0.28 to +0.18)
- Body clue: needs a detail from the article text: easier than it thought (-1.01 to -0.68)
- The answer stands in its headline: easier than it thought (+0.66 to +0.92)
- One more letter is shared with another word: harder than it thought (+0.34 to +0.13)
- Every word, whoever plays: easier than it thought (+1.44 to +1.60)
- Direct clue: a definition or a known fact: harder than it thought (+0.96 to +0.81)
- The sports fan plays: easier than it thought (-0.03 to +0.09)
- Own topic and in the headline, on top of both: easier than it thought (-0.60 to -0.51)

Lessons added to its clue-writing prompt:

- For a body clue, build it around a detail found only in the article text, and give solvers who skipped the story just one broad, true hint that leaves several plausible answers open. Then cover the names, dates and numbers from the story and read what is left: if it works as a definition, or a sensible first guess would be the answer, make the hint vaguer. *Why: All seven body clues were solved by all three solvers, including those who saw only the headlines of those topics; STREAK ('sequence ... kept alive') and ARREARS ('payments ... will not get') still read as near-definitions with the story detail covered.*
- In a body clue, say what kind of thing the answer is (a country, an airport, a colour, a district), but do not add a trait, setting or companion that cuts that kind down to a few well-known members. Check that no other everyday word would fit the whole clue equally well. *Why: IRELAND ('besides England, the country' in a cricket clue), MANALI ('hill town' at Christmas) and LADDU (food given with theertham) each named the kind and narrowed it, and all three solvers got them; earlier, the vague 'here' in DIU and WAYANAD left outsiders with nothing.*
- Do not rest a body clue on a past event that was widely reported in its own right, even if the article retells it. Use a detail that is new in this story, so that general knowledge alone does not give the answer. *Why: HELSINKI was clued by the well-known 2018 Trump-Putin episode and was solved by all three solvers, including sports_fan and entertainment_fan, who do not read that topic in full; this is a single case.*
- For body clues, look first for answers that do not stand in the headline. If the answer does stand there, do not repeat or paraphrase the headline's other words in the clue, because that lets headline-only readers match the two. *Why: STREAK and ODISHA were body clues whose answers stood in their headlines, and all three solvers got them; this may have helped, but the results do not prove it, since the five body answers not in headlines were also solved by all.*
- In a direct clue, do not use the answer's most famous fact, signature feature or standard definition, even reworded playfully, and do not offer two separate routes to it. Give one accurate, less obvious angle that fits only one answer but takes some thought, even for someone who follows that topic. *Why: EXTRA, the only direct clue, was a playful rewording of the standard cricket definition and was solved by all three solvers, as were all four direct clues in an earlier puzzle (DELOREAN, ALTMAN, NORWAY, TARA), though EXTRA also stood in its headline, which may have helped.*

Lessons removed or rewritten:

- For a body clue, build it around a detail found only in the article text, and give solvers who skipped the story just one broad, true hint that leaves several plausible answers open. Then cover the story detail and read what is left: if it works as a definition or points to one obvious answer, make the hint vaguer.
- In a body clue, say what kind of thing the answer is (a country, an airport, a colour, a district), not just 'here', 'what' or a loose category, but do not add a well-known trait that picks it out from others of its kind. Check that no other everyday word would fit the whole clue equally well.
- In a direct clue, do not use the answer's most famous fact or signature feature, and do not offer two separate routes to it; a playful tone does not make up for either. Give one accurate, less obvious angle that fits only one answer but takes some thought, even for someone who follows that topic.

