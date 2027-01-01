"""One day's news from The New Indian Express and Cinema Express: `python3 -m engine.news 2026-12-15`."""
import html
import json
import re
import sys
import time
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from http.client import HTTPException
from itertools import zip_longest
from pathlib import Path
from typing import TypedDict
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

SITEMAP = "{site}/sitemap/sitemap-daily-{day}.xml"
USER_AGENT = "dubdub-crossword-assignment (student project)"
ROBOT_NAMES = ("ClaudeBot", "Claude-User", "*")
CACHE = Path(__file__).parent.parent / "data" / "news"
TOPICS = ("sports", "entertainment", "current_affairs")
# Site -> its sections (first part of the path) -> topic. Sections that are not here are skipped. The order of the
# sites counts: a later one only fills what the earlier ones leave open.
SOURCES = {
    "https://www.newindianexpress.com": {
        "sport": "sports", "cricket": "sports", "entertainment": "entertainment", "india": "current_affairs",
        "nation": "current_affairs", "business": "current_affairs", "world": "current_affairs"},
    "https://www.cinemaexpress.com": dict.fromkeys(
        ("hindi", "english", "tamil", "telugu", "malayalam", "kannada", "international", "ott"), "entertainment"),
}
MOST, LEAST, MIN_WORDS = 12, 4, 120
VERSION = 2  # raise it when a day's news is put together in another way; days cached before that are fetched again
IST = timezone(timedelta(hours=5, minutes=30))
SKIP_PATH = re.compile(r"/(press-releases?|sponsored|partner-content|brand-?\w*)/")
SKIP_TITLE = re.compile(r"\b(sponsored|advertorial|horoscope|astrology|on this day|this day in history|(gold|petrol|fuel) "
                        r"(price|rate)s? today)\b", re.I)
FOOTER = re.compile(r"\s*Follow The New Indian Express channel on WhatsApp.*$")


class NewsError(Exception):
    pass


class Article(TypedDict):
    id: str
    title: str
    url: str
    published_date: str
    topic: str
    body: str


class Fetcher:
    """Polite GET: obeys robots.txt, one request at a time, a second apart, three tries."""

    def __init__(self, open_: Callable = urlopen, sleep: Callable[[float], None] = time.sleep):
        self._open, self._sleep = open_, sleep
        self._robots: dict[str, RobotFileParser] = {}
        self._started = False

    def get(self, url: str) -> str:
        site = "{0.scheme}://{0.netloc}".format(urlsplit(url))
        if site not in self._robots:
            robots = RobotFileParser()
            robots.parse(self._request(site + "/robots.txt").splitlines())
            self._robots[site] = robots
        for name in ROBOT_NAMES:
            if not self._robots[site].can_fetch(name, url):
                raise NewsError(f"robots.txt does not allow {name} to read {url}")
        return self._request(url)

    def _request(self, url: str) -> str:
        problem: Exception | None = None
        for attempt in range(3):
            if self._started:
                self._sleep(1 + 2 * attempt)
            self._started = True
            try:
                with self._open(Request(url, headers={"User-Agent": USER_AGENT}), timeout=20) as reply:
                    return reply.read().decode("utf-8", "replace")
            except (OSError, HTTPException) as error:  # OSError includes URLError, HTTPError and time-outs
                problem = error
                if isinstance(error, HTTPError) and error.code < 500 and error.code != 429:
                    break
        raise NewsError(f"could not read {url}: {problem}")


def parse_sitemap(xml: str, site: str, since: datetime | None = None) -> list[str]:
    """Links to pages of the site; with `since`, without those that were last changed before it."""
    urls = []
    for block in xml.split("</url>"):
        link = re.search(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^\s\]<]+)", block)
        changed = re.search(r"<lastmod>\s*(\d{4}-\d\d-\d\dT[\d:.]+(?:Z|[+-]\d\d:\d\d))\s*</lastmod>", block)
        if link and not (since and changed and datetime.fromisoformat(changed[1]) < since):
            urls.append(quote(html.unescape(link[1]), safe="%/:?&=#+,;@!$'()*~"))  # some links hold accented letters
    return [url for url in urls if url.startswith(site + "/")]


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html.unescape(text))
    text = re.sub(r"(?<=[a-z][.!?])(?=[A-Z])", " ", text)  # the site joins paragraphs without a space
    return " ".join(text.split())


def parse_article(page: str) -> dict[str, str] | None:
    """Title, IST date and body, or None when the page holds no usable article."""
    for block in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.S):
        try:
            data = json.loads(block, strict=False)
        except ValueError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if not isinstance(item, dict) or not item.get("articleBody"):
                continue
            try:
                published = datetime.fromisoformat(item["datePublished"])
            except (KeyError, TypeError, ValueError):
                return None
            if published.tzinfo is None or not item.get("headline"):
                return None
            return {"title": _clean(item["headline"]), "published_date": published.astimezone(IST).date().isoformat(),
                    "body": FOOTER.sub("", _clean(item["articleBody"]))}
    return None


def _section(url: str) -> str:
    return urlsplit(url).path.split("/")[1]


def count_topics(articles: list[Article]) -> dict[str, int]:
    return {topic: sum(a["topic"] == topic for a in articles) for topic in TOPICS}


def _collect(day: str, get: Callable[[str], str], log: Callable[[str], None]) -> list[Article]:
    # The sitemaps go by UTC, so what came out before 05:30 in India is listed under the day before.
    midnight = datetime.fromisoformat(day).replace(tzinfo=IST)
    eve = (midnight - timedelta(days=1)).date().isoformat()
    links: dict[str, list[str]] = {}
    for site in SOURCES:
        links[site] = list(dict.fromkeys(parse_sitemap(get(SITEMAP.format(site=site, day=day)), site)
                                         + parse_sitemap(get(SITEMAP.format(site=site, day=eve)), site, midnight)))
        log(f"{day}: {len(links[site])} links on {site}; sections: "
            + ", ".join(f"{name} {n}" for name, n in Counter(map(_section, links[site])).most_common()))
    articles: list[Article] = []
    titles: set[str] = set()
    for topic in TOPICS:
        queue: list[str] = []
        for site, topic_of in SOURCES.items():
            # Take turns between sections, so that one busy section does not fill the topic.
            sections = [[u for u in links[site] if _section(u) == name] for name, t in topic_of.items() if t == topic]
            queue += [u for turn in zip_longest(*sections) for u in turn if u]
        kept = 0
        for url in queue:
            if kept == MOST:
                break
            if SKIP_PATH.search(url):
                continue
            try:
                found = parse_article(get(url))
            except NewsError as error:
                log(f"  skipped: {error}")
                continue
            if not found or found["published_date"] != day or len(found["body"].split()) < MIN_WORDS:
                continue
            key = re.sub(r"\W", "", found["title"].casefold())
            if key in titles or SKIP_TITLE.search(found["title"]):
                continue
            titles.add(key)
            kept += 1
            articles.append({"id": f"{topic}-{kept}", "title": found["title"], "url": url, "published_date": day,
                             "topic": topic, "body": found["body"]})
            log(f"  {topic}-{kept}: {found['title']}")
    return articles


def load_day(day: str, cache: Path = CACHE, get: Callable[[str], str] | None = None,
             log: Callable[[str], None] = print) -> list[Article]:
    """The day's articles, up to 12 per topic. Fetched once and then read from the cache, but only when the day is over."""
    day = date.fromisoformat(day).isoformat()
    path = cache / f"{day}.json"
    over = day < datetime.now(IST).date().isoformat()  # asked before fetching, which can go on past midnight
    if not over:
        log(f"warning: {day} is not over in India; its news is incomplete, so it is not kept")
    elif path.exists():
        cached = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(cached, dict) and cached.get("version") == VERSION:
            return cached["articles"]
        log(f"{day} was cached in an older way; fetching it again")
    articles = _collect(day, get or Fetcher().get, log)
    counts = count_topics(articles)
    if min(counts.values()) < LEAST:
        raise NewsError(f"{day} has too little news: " + ", ".join(f"{t} {n}" for t, n in counts.items())
                        + f"; each topic needs at least {LEAST}")
    if not over:
        return articles
    cache.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps({"version": VERSION, "articles": articles}, ensure_ascii=False, indent=1),
                    encoding="utf-8")
    part.replace(path)
    return articles


if __name__ == "__main__":
    try:
        for wanted in sys.argv[1:]:
            print(wanted, count_topics(load_day(wanted)))
    except (NewsError, ValueError) as problem:
        sys.exit(f"error: {problem}")
