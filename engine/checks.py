"""Code checks on the candidates a model proposes, and the features that code, not the model, works out."""
import re
import unicodedata
from collections.abc import Iterable
from difflib import SequenceMatcher

from engine.news import Article

STYLES = ("direct", "headline", "body")
SAME = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "‐": "-", "‑": "-", "–": "-", "—": "-"})
ENDINGS = ("INGS", "IONS", "ING", "ION", "ERS", "ORS", "ER", "OR", "ED", "ES", "RY", "LY", "S", "Y", "E")


def _plain(text: str) -> str:
    """Same quotes, dashes and spaces everywhere; accents removed."""
    text = unicodedata.normalize("NFKD", text.translate(SAME))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def answer_in_text(answer: str, text: str) -> bool:
    """Is the answer there as whole words? A joined phrase (NEWDELHI) counts only when each word has a capital."""
    text = re.sub(r"'s\b", "", _plain(text), flags=re.I)
    pattern = r"(?<![A-Za-z0-9])" + r"[ .'\-]*".join(answer) + r"(?![A-Za-z0-9])"
    return any(len(parts) == 1 or all(p[0].isupper() for p in parts)
               for m in re.finditer(pattern, text, re.I) for parts in [m[0].split()])


def _stem(word: str) -> str:
    if word.endswith("IES") and len(word) > 5:
        word = word[:-3] + "Y"
    for ending in ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            word = word[: -len(ending)]
            break
    return word[:-1] if len(word) > 3 and word[-1] == word[-2] else word


def clue_problem(answer: str, clue: object) -> str | None:
    """Why this clue cannot be used, or None."""
    if not isinstance(clue, str) or not clue.strip():
        return "clue is empty"
    if "__" in clue:
        return "clue is a sentence with a blank"
    if answer.lower() in re.sub(r"[^a-z]", "", clue.lower()):  # the rule in check_puzzle.py
        return "clue contains the answer"
    for word in re.findall(r"[A-Z]+", _plain(clue).upper()):
        if (len(word) >= 4 and word in answer) or _stem(word) == _stem(answer):
            return f"clue uses a form of the answer: {word}"
    return None


def _copies(clue: str, source: str) -> bool:
    """Is the clue just the source sentence with a word or two changed?"""
    mine, theirs = (re.findall(r"[a-z0-9']+", _plain(text).lower()) for text in (clue, source))
    return SequenceMatcher(None, mine, theirs, autojunk=False).ratio() > 0.75


def _problem(item: dict, articles: dict[str, Article]) -> str | None:
    answer, article_id, evidence = item.get("answer"), item.get("article_id"), item.get("evidence")
    if not isinstance(answer, str) or not re.fullmatch(r"[A-Z]+", answer):
        return "answer is not A-Z capitals"
    if not 3 <= len(answer) <= 9:
        return "answer is not 3 to 9 letters"
    if not isinstance(article_id, str) or article_id not in articles:
        return "unknown article"
    article = articles[article_id]
    # Spaces are ignored: the site glues paragraphs together, and a model quoting them puts the space back.
    quote = _plain(evidence).replace(" ", "") if isinstance(evidence, str) else ""
    if not quote or not any(quote in _plain(article[part]).replace(" ", "") for part in ("title", "body")):
        return "evidence is not in the article"
    if not answer_in_text(answer, evidence):
        return "answer is not in the evidence as whole words"
    # The evidence may stop inside a word of the article (Sun|rise). A capital in mid-word is a seam between paragraphs.
    texts = [_plain(article[part]) for part in ("title", "body")]
    if not any(answer_in_text(answer, t) for text in texts for t in (text, re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text))):
        return "answer is not in the article as whole words"
    return None


def usable_candidates(items: Iterable[object], articles: Iterable[Article]) -> tuple[list[dict], list[dict[str, str]]]:
    """Returns (kept, dropped). Everything dropped, a whole candidate or one clue, is {answer, reason}.

    A kept candidate has only its usable clues, plus topic, length and answer_in_headline worked out here.
    """
    by_id = {a["id"]: a for a in articles}
    kept: dict[str, dict] = {}
    dropped: list[dict[str, str]] = []
    for item in items:
        if not isinstance(item, dict):
            dropped.append({"answer": "", "reason": "candidate is not an object"})
            continue
        answer = item.get("answer")
        name = str(answer or "")
        problem = _problem(item, by_id) or ("answer is already used" if answer in kept else None)
        if problem:
            dropped.append({"answer": name, "reason": problem})
            continue
        article = by_id[item["article_id"]]
        clues = []
        for clue in item["clues"] if isinstance(item.get("clues"), list) else []:
            style, text = (clue.get("style"), clue.get("text")) if isinstance(clue, dict) else (None, None)
            bad = clue_problem(answer, text) if style in STYLES else "unknown clue style"
            if not bad and (_copies(text, article["title"]) or _copies(text, item["evidence"])):
                bad = "clue copies the article"
            if bad:
                dropped.append({"answer": name, "reason": bad})
            else:
                clues.append({"style": style, "text": text.strip()})
        if not clues:
            dropped.append({"answer": name, "reason": "no usable clue"})
            continue
        kept[answer] = {"answer": answer, "article_id": article["id"], "evidence": item["evidence"], "clues": clues,
                        "topic": article["topic"], "length": len(answer),
                        "answer_in_headline": answer_in_text(answer, article["title"])}
    return list(kept.values()), dropped
