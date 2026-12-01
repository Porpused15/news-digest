"""Code-only first pass: drops items that are never public-affairs news (sports, entertainment,
life, obituaries, horoscopes, cartoons, letters, opinion columns, world news with no Canadian
mention) before any model sees them. Measured on the Dec 1 2026 run (1,293 articles): see
docs/editions.md. A section rule can be rescued by a public-interest word in the title or
description (a sports story about government funding, a world story about Canada).
"""
import re
from urllib.parse import urlsplit

# URL path words (any segment before the slug) whose items are dropped
DROP_SECTIONS = {
    "sports", "sport", "hockey", "football", "soccer", "basketball", "baseball", "golf", "nhl", "cfl",
    "national-sports", "local-sports", "montreal-canadiens", "toronto-maple-leafs", "cape-breton-eagles",
    "entertainment", "celebrity", "movies", "music", "television", "arts", "arts-life", "culture",
    "life", "lifestyle", "living", "food", "travel", "style", "fashion", "health-wellness", "shopping",
    "horoscopes", "obituaries", "obituary", "puzzles", "games", "comics",
    "opinion", "columnists", "editorials", "letters", "editorial-cartoons", "cartoons",
    "sponsored", "partner-content", "advertorial",
    "world", "world-news", "international", "russia-ukraine-war", "us-news", "u-s",
}
# Sections dropped unless rescued (these sometimes carry Canadian public affairs)
# (Not "video": Radio-Canada files much of its public-affairs reporting under /videos/.)
RESCUABLE = {"sports", "sport", "national-sports", "local-sports", "world", "world-news", "international",
             "russia-ukraine-war", "us-news", "u-s"}
RESCUE = re.compile(r"\b(canad\w*|ottawa|carney|federal|f[ée]d[ée]ral\w*|provinc\w*|premier|minist\w*|"
                    r"government|gouvernement|council|conseil|mayor|maire\w*|funding|financement|tariff\w*|"
                    r"tarif\w*|trade|commerce|legislat\w*|l[ée]gislat\w*|parliament|parlement|court|tribunal)\b",
                    re.I)
# Feed categories (Global News tags its items): dropped when one of these is present and nothing
# marks the item as public affairs (a politics tag, or a RESCUE word in the title or description).
DROP_TAGS = {"sports", "nhl", "nfl", "nba", "mlb", "cfl", "mls", "hockey", "soccer", "basketball", "baseball",
             "football", "golf", "tennis", "entertainment", "celebrity", "music", "movies", "tv", "television",
             "lifestyle", "horoscope", "obituaries", "weather"}
KEEP_TAGS = re.compile(r"politic|government|legislat|health|education|economy|housing|transit|environment", re.I)
# Emergencies are public safety, whatever they're tagged
EMERGENCY = re.compile(r"\b(emergenc\w*|urgence|evacuat\w*|[ée]vacu\w*|flood\w*|inond\w*|wildfire\w*|"
                       r"outage\w*|panne\w*|state of emergency|boil[- ]water)\b", re.I)

# Titles that are never news, whatever the section
DROP_TITLE = re.compile(r"cartoon|horoscope|crossword|sudoku|wordle|letters? to the editor|\| letters|"
                        r"\bobituar(y|ies)\b|sponsored|^watch:|^listen:|^in photos:|^photos:", re.I)


# The US run rescues world and sports items by American public-affairs words instead
RESCUE_US = re.compile(r"(\bu\.s\.|\bunited states\b|\bamerican\w*|\bwashington\b|\bcongress\w*|\bsenat\w*|"
                       r"\bwhite house\b|\bpentagon\b|\bfederal\b|\bgovernor\b|\bstate legislat\w*|\bmayor\b|"
                       r"\bcouncil\b|\btariff\w*|\btrade\b|\bfunding\b|\bcourt\b|\bsupreme court\b)", re.I)


def drop_reason(it, country: str = "canada") -> str | None:
    """Why an item is dropped before the model, or None to keep it."""
    rescue = RESCUE_US if country == "us" else RESCUE
    title = it.get("title", "")
    if DROP_TITLE.search(title):
        return "title"
    text = title + " " + it.get("description", "")
    tags = {t.lower() for t in it.get("tags") or []}
    bad_tags = tags & DROP_TAGS
    if bad_tags and not any(KEEP_TAGS.search(t) for t in tags) and not rescue.search(text) \
            and not EMERGENCY.search(text):
        return "tag:" + sorted(bad_tags)[0]
    segs = {p for p in urlsplit(it.get("link", "")).path.lower().split("/")[:-1] if p}
    hit = segs & DROP_SECTIONS
    if not hit:
        return None
    if hit <= RESCUABLE and rescue.search(text):
        return None
    return "section:" + sorted(hit)[0]
