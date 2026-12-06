"""News sitemaps as feeds, for outlets whose robots.txt disallows their RSS but allows (and
lists) their sitemaps: Postmedia and SaltWire (Google News sitemaps, with headline, date and
image) and Torstar (dated sitemaps with URL and date only: the headline comes from the URL slug).

Returns a feedparser-like object so the fetch loop doesn't care which kind of feed it got.
A sitemap index is followed to the child sitemaps modified since the cutoff.

A feed entry's "paths" keeps only articles whose path starts with one of them, and "skip" drops
those starting with any of its own (Torstar's sitemaps carry every section, sports and the shared
wire included).

Checked Dec 2026: ultimate-sitemap-parser fetches a whole index tree (Torstar's has a child per
day, years back), and its parse-from-text leaves an index's children without their dates, so the
walk limited to recent children stays here.
"""
import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
      "news": "http://www.google.com/schemas/sitemap-news/0.9",
      "image": "http://www.google.com/schemas/sitemap-image/1.1"}
MAX_CHILDREN = 3


class Feed(dict):
    """The parts of feedparser's result the digest uses."""
    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k)


def is_sitemap(url: str) -> bool:
    return "sitemap" in urlsplit(url).path.lower()


def _when(text):
    try:
        d = datetime.fromisoformat((text or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def slug_title(link: str) -> str:
    """'.../help-murray-state-turn-back-washington-state-76-72/article_<uuid>.html' ->
    'Help murray state turn back washington state 76 72'. Lowercase and unpunctuated: good
    enough to sort on; the digest replaces it with the page's own headline once selected."""
    parts = [p for p in urlsplit(link).path.split("/") if p and not p.startswith("article_")]
    slug = re.sub(r"\.html?$", "", parts[-1]) if parts else ""
    words = slug.replace("-", " ").strip()
    return words[:1].upper() + words[1:]


def parse(url: str, get, cutoff: datetime, paths=(), skip=()) -> Feed:
    """get(url) -> (status, bytes), with the caller's politeness rules; cutoff is UTC."""
    base = url
    status, body = get(base)
    out = Feed(status=status, href=base, entries=[], bozo=0)
    if status >= 400:
        return out
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        out.update(bozo=1, bozo_exception=e)
        return out

    if root.tag.endswith("sitemapindex"):
        children = [(s.findtext("sm:loc", "", NS).strip(), _when(s.findtext("sm:lastmod", "", NS)))
                    for s in root.findall("sm:sitemap", NS)]
        # a child's lastmod can be the start of the period it covers (Torstar: midnight of
        # that day), so allow a day's slack; entries are filtered by their own dates anyway
        recent = [u for u, t in children if t and t >= cutoff - timedelta(days=1)]
        recent = sorted(recent, key=lambda u: dict(children)[u], reverse=True)[:MAX_CHILDREN]
        for child in recent:
            sub = parse(child, get, cutoff, paths, skip)
            out.entries += sub.entries
        return out

    for u in root.findall("sm:url", NS):
        link = u.findtext("sm:loc", "", NS).strip()
        path = urlsplit(link).path
        if not link or (paths and not path.startswith(tuple(paths))) or (skip and path.startswith(tuple(skip))):
            continue
        news_title = u.findtext("news:news/news:title", "", NS).strip()
        when = _when(u.findtext("news:news/news:publication_date", "", NS)) or _when(u.findtext("sm:lastmod", "", NS))
        img = u.findtext("image:image/image:loc", "", NS).strip()
        lang = u.findtext("news:news/news:publication/news:language", "", NS).strip()
        out.entries.append({
            "link": link,
            "title": news_title or slug_title(link),
            "title_from_slug": not news_title,
            "summary": "",
            "language": lang,  # the sitemap's own declaration (Google News sitemaps)
            "published_parsed": when.timetuple() if when else None,
            "media_content": [{"url": img}] if img.startswith("https://") else [],
        })
    return out


OG_TITLE = re.compile(r'<meta\b[^>]*?(?:property=["\']og:title["\'][^>]*?content=["\']([^"\']+)'
                      r'|content=["\']([^"\']+)["\'][^>]*?property=["\']og:title)', re.I)


def page_title(get, link: str) -> str:
    """The article's own headline (og:title) from its page, or "" if it can't be read."""
    try:
        status, body = get(link)
    except Exception:
        return ""
    m = OG_TITLE.search(body[:200_000].decode("utf-8", "replace")) if status < 400 else None
    return html.unescape(m.group(1) or m.group(2)).strip() if m else ""
