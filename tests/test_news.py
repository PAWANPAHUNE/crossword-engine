import io
import json
import tempfile
import unittest
from datetime import datetime
from http.client import IncompleteRead
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError, URLError

from engine import news

FIXTURES = Path(__file__).parent / "fixtures"
DAY, EVE = "2026-01-05", "2026-01-04"
SITE = "https://www.newindianexpress.com"
CINEMA = "https://www.cinemaexpress.com"


def page(headline, published=f"{DAY}T06:00:00Z", words=150):
    data = {"@type": "NewsArticle", "headline": headline, "datePublished": published, "articleBody": "word " * words}
    return f'<script type="application/ld+json">{json.dumps(data)}</script>'


def site(pages, cinema={}, eve={}):
    """A get() over the made-up pages of both sites: {path: html or exception}. `eve` is in the first site's sitemap of the
    day before: {path: (last change, html)}."""
    everything = {SITE + path: page for path, page in pages.items()} | {CINEMA + path: p for path, p in cinema.items()}

    def get(url):
        for home in (SITE, CINEMA):
            if url == f"{home}/sitemap/sitemap-daily-{EVE}.xml":
                return "".join(f"<url><loc>{SITE}{p}</loc><lastmod>{changed}</lastmod></url>" for p, (changed, _) in eve.items()
                               if home == SITE)
            if url == f"{home}/sitemap/sitemap-daily-{DAY}.xml":
                return "".join(f"<url><loc>{u}</loc></url>" for u in everything if u.startswith(home))
        get.pages.append(url)
        found = everything.get(url) or eve[url.removeprefix(SITE)][1]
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
        urls = news.parse_sitemap((FIXTURES / "sitemap.xml").read_text(), SITE)
        self.assertEqual(urls, [
            f"{SITE}/sport/cricket/2026/Jan/05/harbour-town-win",
            f"{SITE}/states/kerala/2026/Jan/05/skipped-section",
            f"{SITE}/business/press-releases/2026/Jan/05/skipped-advert",
            f"{SITE}/business/2026/Jan/05/ferry-a-and-b?x=1&y=2",
        ])

    def test_accented_link_is_made_safe_to_request(self):
        self.assertEqual(news.parse_sitemap(f"<loc>{SITE}/india/caf\u00e9-50%25-off</loc>", SITE),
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

    def test_day_that_is_not_over_in_india_is_fetched_every_time_and_never_kept(self):
        class Evening(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 1, 5, 23, 59, tzinfo=news.IST).astimezone(tz)

        with mock.patch.object(news, "datetime", Evening):
            self.assertEqual(len(self.load(site(full_day(4)))), 20)
            self.assertTrue([line for line in self.log if "not over in India" in line])
            self.assertEqual(list(self.dir.iterdir()), [])
            (self.dir / f"{DAY}.json").write_text(json.dumps({"version": news.VERSION, "articles": []}))
            self.assertEqual(len(self.load(site(full_day(4)))), 20)

    def test_cinema_express_fills_entertainment_up_to_the_cap_after_the_first_source(self):
        cinema = {f"/{s}/news/2026/Jan/05/{s}-{i}": page(f"{s} film {i}") for s in ("tamil", "english") for i in range(9)}
        articles = self.load(site(full_day(5), cinema))
        urls = [a["url"] for a in articles if a["topic"] == "entertainment"]
        self.assertEqual(len(urls), 12)
        self.assertTrue(all(u.startswith(SITE) for u in urls[:5]))
        self.assertTrue(all(u.startswith(CINEMA) for u in urls[5:]))
        self.assertEqual({u.split("/")[3] for u in urls[5:]}, {"tamil", "english"})
        self.assertFalse([a for a in articles if a["topic"] != "entertainment" and a["url"].startswith(CINEMA)])

    def test_cinema_express_alone_is_enough_entertainment(self):
        pages = {k: v for k, v in full_day().items() if not k.startswith("/entertainment")}
        cinema = {f"/hindi/news/2026/Jan/05/{i}": page(f"Film {i}") for i in range(4)}
        cinema["/hindi/news/2026/Jan/05/old"] = page("Old film", published="2026-01-03T10:00:00Z")
        self.assertEqual(news.count_topics(self.load(site(pages, cinema)))["entertainment"], 4)

    def test_early_hours_in_india_are_found_in_the_sitemap_of_the_day_before(self):
        pages = {k: v for k, v in full_day().items() if not k.startswith("/sport")}
        pages |= {f"/sport/2026/Jan/05/{i}": page(f"Day match {i}") for i in range(2)}
        eve = {f"/sport/2026/Jan/04/night-{i}": (f"{EVE}T19:0{i}:00.000Z", page(f"Night match {i}", f"{EVE}T18:45:00Z"))
               for i in range(2)}
        eve["/sport/2026/Jan/04/changed-later"] = (f"{DAY}T03:00:00.000Z", page("Evening match", f"{EVE}T12:00:00Z"))
        eve["/sport/2026/Jan/04/afternoon"] = (f"{EVE}T18:29:00.000Z", page("Afternoon match", f"{EVE}T10:00:00Z"))
        get = site(pages, eve=eve)
        found = [a["title"] for a in self.load(get) if a["topic"] == "sports"]
        self.assertEqual(found, ["Day match 0", "Day match 1", "Night match 0", "Night match 1"])
        self.assertFalse([u for u in get.pages if "afternoon" in u])  # cannot be from this day, so it is not even read

    def test_day_cached_in_an_older_way_is_fetched_again_and_says_so(self):
        first = self.load(site(full_day()))
        path = self.dir / f"{DAY}.json"
        for old in (first[:1], {"sources": [SITE], "articles": first[:1]},
                    {"version": news.VERSION - 1, "articles": first[:1]}):
            path.write_text(json.dumps(old))
            self.log.clear()
            self.assertEqual(self.load(site(full_day())), first)
            self.assertTrue([line for line in self.log if "fetching it again" in line])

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

    def test_reads_the_robots_file_of_each_site(self):
        get = self.fetcher("one", "User-agent: *\nDisallow: /\n").get
        get(SITE + "/a")
        with self.assertRaisesRegex(news.NewsError, "robots.txt"):
            get(CINEMA + "/b")
        self.assertEqual([r.full_url for r in self.requests], [SITE + "/robots.txt", SITE + "/a", CINEMA + "/robots.txt"])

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
