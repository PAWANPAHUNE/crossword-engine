import io
import json
import tempfile
import unittest
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError, URLError

from engine import news

FIXTURES = Path(__file__).parent / "fixtures"
DAY = "2026-01-05"
SITE = "https://www.newindianexpress.com"


def page(headline, published=f"{DAY}T06:00:00Z", words=150):
    data = {"@type": "NewsArticle", "headline": headline, "datePublished": published, "articleBody": "word " * words}
    return f'<script type="application/ld+json">{json.dumps(data)}</script>'


def site(pages):
    """A get() over made-up pages: {path: html or exception}."""
    urls = "".join(f"<url><loc>{SITE}{path}</loc></url>" for path in pages)

    def get(url):
        if url == news.SITEMAP.format(day=DAY):
            return f"<urlset>{urls}</urlset>"
        get.pages.append(url)
        found = pages[url.removeprefix(SITE)]
        if isinstance(found, Exception):
            raise found
        return found

    get.pages = []
    return get


def full_day(n=5, **extra):
    pages = {f"/{s}/2026/Jan/05/{s}-{i}": page(f"{s} story {i}")
             for s in ("sport", "entertainment", "india", "business", "world") for i in range(n)}
    return pages | extra


class Parsing(unittest.TestCase):
    def test_sitemap_reads_cdata_and_ignores_images_and_other_sites(self):
        urls = news.parse_sitemap((FIXTURES / "sitemap.xml").read_text())
        self.assertEqual(urls, [
            f"{SITE}/sport/cricket/2026/Jan/05/harbour-town-win",
            f"{SITE}/states/kerala/2026/Jan/05/skipped-section",
            f"{SITE}/business/press-releases/2026/Jan/05/skipped-advert",
            f"{SITE}/business/2026/Jan/05/ferry-a-and-b?x=1&y=2",
        ])

    def test_accented_link_is_made_safe_to_request(self):
        self.assertEqual(news.parse_sitemap(f"<loc>{SITE}/india/caf\u00e9-50%25-off</loc>"),
                         [f"{SITE}/india/caf%C3%A9-50%25-off"])

    def test_article_is_cleaned_and_dated_in_ist(self):
        self.assertEqual(news.parse_article((FIXTURES / "article.html").read_text()), {
            "title": "Harbour Town win & top the made-up league",
            "published_date": "2026-01-05",  # 20:15 UTC on the 4th is 01:45 IST on the 5th
            "body": 'Harbour Town won the invented cup. Captain Ira Moss scored twice. The crowd sang "home".',
        })

    def test_page_without_an_article_gives_none(self):
        self.assertIsNone(news.parse_article("<html></html>"))

    def test_time_without_a_zone_gives_none(self):
        self.assertIsNone(news.parse_article(page("x", published="2026-01-05T06:00:00")))


class LoadDay(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.log = []

    def load(self, get):
        return news.load_day(DAY, self.dir, get, self.log.append)

    def test_caps_each_topic_and_mixes_sections(self):
        articles = self.load(site(full_day(15)))
        self.assertEqual(news.count_topics(articles), {"sports": 12, "entertainment": 12, "current_affairs": 12})
        current = [a["url"].split("/")[3] for a in articles if a["topic"] == "current_affairs"]
        self.assertEqual({s: current.count(s) for s in current}, {"india": 4, "business": 4, "world": 4})
        self.assertEqual(set(articles[0]), {"id", "title", "url", "published_date", "topic", "body"})
        self.assertEqual(len({a["id"] for a in articles}), 36)

    def test_drops_wrong_day_short_duplicate_sponsored_and_unmapped(self):
        get = site(full_day() | {
            "/sport/2026/Jan/05/old": page("Old", published="2026-01-04T10:00:00Z"),
            "/sport/2026/Jan/05/next-day-in-ist": page("Late", published=f"{DAY}T19:00:00Z"),
            "/sport/2026/Jan/05/short": page("Short", words=119),
            "/sport/2026/Jan/05/copy": page("SPORT story 0!"),
            "/business/press-releases/2026/Jan/05/advert": page("Advert"),
            "/india/2026/Jan/05/stars": page("Horoscope for Monday"),
            "/states/2026/Jan/05/local": page("Local"),
        })
        titles = {a["title"] for a in self.load(get)}
        self.assertEqual(titles, {f"{s} story {i}" for s in ("sport", "entertainment", "india", "business", "world")
                                  for i in range(5)} - {"india story 4", "business story 4", "world story 4"})
        self.assertFalse([u for u in get.pages if "press-releases" in u or "/states/" in u])

    def test_failing_page_is_skipped_and_reported(self):
        get = site(full_day() | {"/sport/2026/Jan/05/broken": news.NewsError(f"could not read {SITE}/sport/2026/Jan/05/broken: timed out")})
        self.load(get)
        self.assertTrue([line for line in self.log if "broken" in line and "timed out" in line])

    def test_thin_topic_is_a_clear_error_and_is_not_cached(self):
        pages = {k: v for k, v in full_day().items() if not k.startswith("/entertainment")}
        with self.assertRaisesRegex(news.NewsError, "entertainment 0.*at least 4"):
            self.load(site(pages))
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_cached_day_is_never_fetched_again(self):
        first = self.load(site(full_day()))

        def no_network(url):
            self.fail(f"fetched {url}")

        self.assertEqual(self.load(no_network), first)

    def test_bad_date_is_refused(self):
        with self.assertRaises(ValueError):
            news.load_day("../secret", self.dir, site({}), self.log.append)


class Fetching(unittest.TestCase):
    def fetcher(self, *answers, robots="User-agent: *\nAllow: /\n"):
        answers = [robots, *answers]
        self.requests, self.sleeps = [], []

        def open_(request, timeout):
            self.requests.append(request)
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return io.BytesIO(answer.encode())

        return news.Fetcher(open_, self.sleeps.append)

    def test_checks_robots_names_itself_and_waits_between_requests(self):
        get = self.fetcher("one", "two").get
        self.assertEqual([get(SITE + "/a"), get(SITE + "/b")], ["one", "two"])
        self.assertEqual([r.full_url for r in self.requests], [SITE + p for p in ("/robots.txt", "/a", "/b")])
        self.assertEqual({r.get_header("User-agent") for r in self.requests},
                         {"dubdub-crossword-assignment (student project)"})
        self.assertEqual(self.sleeps, [1, 1])

    def test_refuses_when_any_agent_is_disallowed(self):
        for agent in ("ClaudeBot", "Claude-User", "*"):
            with self.subTest(agent=agent):
                get = self.fetcher("page", robots=f"User-agent: {agent}\nDisallow: /\n").get
                with self.assertRaisesRegex(news.NewsError, "robots.txt"):
                    get(SITE + "/a")
                self.assertEqual(len(self.requests), 1)

    def test_retries_then_gives_up(self):
        get = self.fetcher(IncompleteRead(b""), TimeoutError("slow"), "fine").get
        self.assertEqual(get(SITE + "/a"), "fine")
        get = self.fetcher(*[URLError("reset")] * 3).get
        with self.assertRaisesRegex(news.NewsError, "reset"):
            get(SITE + "/a")

    def test_missing_page_is_not_retried(self):
        get = self.fetcher(HTTPError(SITE, 404, "Not Found", None, None)).get
        with self.assertRaisesRegex(news.NewsError, "404"):
            get(SITE + "/a")
        self.assertEqual(len(self.requests), 2)


if __name__ == "__main__":
    unittest.main()
