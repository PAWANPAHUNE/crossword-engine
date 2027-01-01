"""Made-up news, so that everything runs offline with `--fake`. Every name and event here is invented."""
import random

from engine.news import TOPICS, Article

# Words of each topic with a plain definition: what the made-up stories are about, and what FakeModel "knows".
BANK = {
    "sports": {
        "WICKET": "Three stumps and two bails", "STADIUM": "Bowl where the crowd roars", "GOALIE": "Last line of defence, in gloves",
        "MEDAL": "It hangs from a winner's neck", "TENNIS": "Love means nothing here", "RELAY": "Race with a baton",
        "COACH": "Shouts advice from the touchline", "UMPIRE": "He raises a finger and you walk", "SPRINT": "All-out dash",
        "HOCKEY": "Sticks, a ball and sixteen shins", "ARCHER": "Aims for the gold in the middle", "ROWER": "Travels backwards to win",
        "TROPHY": "Silverware for the cabinet", "INNINGS": "A side's turn to bat", "PENALTY": "Shot from twelve yards",
        "MARATHON": "Just over 42 kilometres on foot", "BOXER": "Works in a ring without a phone", "CHESS": "War on 64 squares",
        "RACKET": "Strung tool, or a loud noise", "SKATER": "Glides on thin blades", "DERBY": "Match between neighbours",
        "JERSEY": "Shirt with a number on its back", "REFEREE": "Carries cards, never plays them", "SAILOR": "Needs the wind to win",
    },
    "entertainment": {
        "TRAILER": "Two-minute taste of a film", "ALBUM": "A dozen songs under one title", "ACTOR": "Paid to be somebody else",
        "SINGER": "Has the mic and the melody", "DRAMA": "Tears on stage", "SEQUEL": "The story goes on, and so does the ticket price",
        "COMEDY": "It is no good without laughs", "GUITAR": "Six strings and a strap", "POSTER": "Paper advert on a wall",
        "STUDIO": "Where the red light means silence", "VILLAIN": "Everyone boos this part", "DANCER": "Talks with the feet",
        "OPERA": "Where people die singing", "CAMERA": "It never blinks on set", "TICKET": "Small paper that opens a big door",
        "SCRIPT": "An actor learns it by heart", "BALLAD": "Slow song with a story", "ENCORE": "Shouted when nobody wants to go home",
        "MUSICAL": "Play that bursts into song", "PREMIERE": "First night, red carpet", "CARTOON": "Drawn to make you laugh",
        "VIOLIN": "Held under the chin", "CIRCUS": "Clowns under canvas", "LYRICS": "What you hum when you forget them",
    },
    "current_affairs": {
        "BUDGET": "Yearly sums of a finance minister", "MERGER": "Two firms become one", "SENATE": "Upper house of many a land",
        "TARIFF": "Tax at the border", "TREATY": "Peace on paper", "TUNNEL": "Shortest way past a mountain",
        "HARBOUR": "Ships sleep here", "SATELLITE": "It rings the planet without a bell", "ELECTION": "The day of the inky finger",
        "CABINET": "Ministers, or a cupboard", "ROBOT": "Worker that never asks for tea", "MARKET": "Where prices are made",
        "LOAN": "Money with a way back", "STRIKE": "Work stops to be heard", "RAILWAY": "It runs on two parallel lines",
        "PATENT": "An inventor's fence", "INFLATION": "It makes a note buy less", "BRIDGE": "It gets over a river",
        "CENSUS": "Counting heads, all of them", "COURT": "Order is kept here with a hammer", "SHARES": "Small slices of a company",
        "FACTORY": "Where shifts change at a siren", "EMBASSY": "A bit of home in a foreign capital", "PIPELINE": "Long thin road for gas",
    },
}
PLACES = """Ashby Birk Calder Dunmore Eastwick Farholm Glenby Harrow Inver Jorvik Kelby Lorne Marsham Norby Oakham Penrith
Quorn Redmire Selby Thorne Ulver Varley Wexcombe Yarrow""".split()
FIRST = "Ada Bo Cleo Dev Esi Finn Gita Hugo Ines Jai Kofi Lena".split()
LAST = "Amberly Brook Castor Dahl Ekholm Fenwick Gosling Holt Irwin Jansen Kestrel Lunde".split()
DOES = ("steals the show in {}", "surprises the whole of {}", "keeps {} awake", "is the talk of {}", "comes home to {}",
        "splits opinion in {}", "draws a record crowd to {}", "makes {} smile")
PER_TOPIC = 8


def fake_day(day: str) -> list[Article]:
    """8 stories per topic, always the same for the same day. Each has one bank word in its headline and two more in its text."""
    rng = random.Random(day)
    places = rng.sample(PLACES, len(PLACES))
    people = rng.sample([f"{first} {last}" for first in FIRST for last in LAST], 3 * len(PLACES))
    articles: list[Article] = []
    for topic in TOPICS:
        words = rng.sample(sorted(BANK[topic]), 3 * PER_TOPIC)
        for i in range(PER_TOPIC):
            place, (one, two, three), (ann, ben, cat) = places.pop(), words[3 * i:3 * i + 3], [people.pop() for _ in range(3)]
            articles.append({
                "id": f"{topic}-{i + 1}", "title": f"{one.capitalize()} {rng.choice(DOES).format(place)}", "topic": topic,
                "url": f"https://example.com/{day}/{topic}-{i + 1}", "published_date": day,
                "body": f"{ann} drew a picture of the {one.lower()} for the town hall. {ben} wrote a poem about the {two.lower()} "
                        f"and read it aloud. {cat} gave the {three.lower()} a round of applause at noon."})
    return articles
