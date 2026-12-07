"""Fetching articles from feeds and news sitemaps: shared by the digest (news_digest.py) and
the editions run (editions_run.py). Needs only feedparser (and sitemap.py, stdlib)."""
import html
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import feedparser
import sitemap

USER_AGENT ="Mozilla/5.0 (compatible; daily-news-digest/1.0)"
MAX_DESC_CHARS = 600


def clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def clean_author(raw: str) -> str:
    """'jane@x.com (Jane Doe)' -> 'Jane Doe'; drops bare emails and a leading 'By'."""
    a = clean(raw)
    m = re.search(r"\(([^)]+)\)", a)
    if m and "@" in a:
        a = m.group(1)
    a = re.sub(r"\S+@\S+", "", a)
    a = re.sub(r"^by\s+", "", a, flags=re.I)
    return re.sub(r"\s+", " ", a).strip(" ,;")


def entry_image(e) -> tuple[str, str]:
    """(image URL, credit) the feed itself supplies for an entry: media:content/thumbnail,
    an image enclosure, or the first <img> in the HTML summary. ("", "") if none."""
    url = ""
    for m in e.get("media_content", []) + e.get("media_thumbnail", []):
        if m.get("url") and m.get("medium", "image") == "image":
            url = m["url"]
            break
    if not url:
        for link in e.get("links", []):
            href = link.get("href", "")
            if link.get("rel") == "enclosure" and (link.get("type", "").startswith("image")
                                                  or re.search(r"\.(jpe?g|png|webp)\b", href, re.I)):
                url = href
                break
    if not url:
        html_ = e.get("summary", "") + "".join(c.get("value", "") for c in e.get("content", []))
        m = re.search(r'<img[^>]+src="([^"]+)"', html_)
        url = html.unescape(m.group(1)) if m else ""
    if not url.startswith("https://"):
        return "", ""
    credit = e.get("media_credit")
    if isinstance(credit, list):
        credit = next((c.get("content", "") for c in credit if c.get("content")), "")
    credit = clean(credit or "")
    return url, credit[:120]


def title_key(title: str) -> str:
    return " ".join(re.findall(r"\w+", title.lower()))


def entry_time(e) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        t = e.get(key)
        if t:
            return datetime(*t[:6], tzinfo=timezone.utc)
    return None


HOST_GAP = 5.0      # seconds between requests to the same site (the Star returned 429 even at 2 s)
_last_hit: dict[str, float] = {}


def _wait_for(host: str):
    wait = HOST_GAP - (time.monotonic() - _last_hit.get(host, 0))
    if wait > 0:
        time.sleep(wait)


def polite_get(url: str) -> tuple[int, bytes]:
    """One GET with our user agent and the per-host gap (for sitemaps and article pages)."""
    import urllib.error
    import urllib.request
    from urllib.parse import urlsplit
    host = urlsplit(url).netloc
    _wait_for(host)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    finally:
        _last_hit[host] = time.monotonic()


def feed_url(feed) -> str:
    """A feed is its URL, or a dict with "url" (and a sitemap's "paths"/"skip" filters)."""
    return feed if isinstance(feed, str) else feed["url"]


def get_feed(feed, cutoff: datetime):
    """feedparser.parse with per-host spacing and one retry on HTTP 429; sitemap URLs go to
    sitemap.parse (outlets whose robots.txt blocks their RSS but allows their sitemaps)."""
    url = feed_url(feed)
    if sitemap.is_sitemap(url):
        opts = {} if isinstance(feed, str) else feed
        return sitemap.parse(url, polite_get, cutoff, opts.get("paths", ()), opts.get("skip", ()))
    from urllib.parse import urlsplit
    host = urlsplit(url).netloc
    for attempt in range(2):
        _wait_for(host)
        feed = feedparser.parse(url, agent=USER_AGENT)
        _last_hit[host] = time.monotonic()
        if getattr(feed, "status", None) != 429 or attempt:
            return feed
        retry_after = (getattr(feed, "headers", {}) or {}).get("retry-after", "")
        time.sleep(min(int(retry_after), 60) if retry_after.isdigit() else 15)
    return feed


def fetch_items(feeds: dict, lookback_hours: int):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    items, errors, seen_links, seen_titles = [], [], {}, {}
    counts = {o: 0 for o in feeds}  # articles each outlet's feeds delivered in the window

    for outlet, specs in feeds.items():
        for spec in specs:
            url = feed_url(spec)
            try:
                feed = get_feed(spec, cutoff)
            except Exception as exc:  # network-level failure
                errors.append(f"{outlet}: {url} ({exc})")
                continue
            status = getattr(feed, "status", None)
            if (status and status >= 400) or (feed.bozo and not feed.entries):
                errors.append(f"{outlet}: {url} (status {status}, {getattr(feed, 'bozo_exception', '')})")
                continue
            if not feed.entries:
                errors.append(f"{outlet}: {url} (no entries)")
                continue

            # the language the feed declares (RSS <language>, a news sitemap's news:language)
            feed_lang = (feed.get("feed") or {}).get("language", "")
            for e in feed.entries:
                published = entry_time(e)
                if published and published < cutoff:
                    continue
                link = e.get("link", "").strip()
                title = clean(e.get("title", ""))
                if "news.google.com" in url and " - " in title:
                    # Google News appends " - Publisher"; the name may contain hyphens
                    title = title.rsplit(" - ", 1)[0]
                if not link:
                    continue
                if link in seen_links:
                    # the same article from another of the outlet's feeds (a sitemap and an RSS
                    # feed): keep what the richer copy adds (a sitemap has no description)
                    first = items[seen_links[link]] if seen_links[link] is not None else None
                    desc = "" if "news.google.com" in url else clean(e.get("summary", ""))
                    if first is not None and not first["description"] and desc:
                        first["description"] = desc[:MAX_DESC_CHARS]
                        if first["title_from_slug"] and not e.get("title_from_slug"):
                            first["title"], first["title_from_slug"] = title, False
                        if not first["image"]:
                            first["image"], first["image_credit"] = entry_image(e)
                    continue
                seen_links[link] = None  # (set to its index once it's kept)
                counts[outlet] += 1
                # Same headline already seen = same report (often one wire story run by
                # several outlets): keep the first copy and note where else it ran.
                key = title_key(title)
                if key in seen_titles and len(key.split()) >= 4:
                    first = items[seen_titles[key]]
                    if outlet != first["outlet"] and outlet not in first["also_in"]:
                        first["also_in"].append(outlet)
                    elif outlet == first["outlet"] and not first["description"] and "news.google.com" not in url:
                        # the outlet's own other feed, its link spelled differently: keep its description
                        first["description"] = clean(e.get("summary", ""))[:MAX_DESC_CHARS]
                    continue
                # Google News "descriptions" are only the headline again (sometimes with
                # punctuation differences), never a teaser: treat its items as title-only.
                desc = "" if "news.google.com" in url else clean(e.get("summary", ""))
                image, credit = entry_image(e)
                seen_titles[key] = seen_links[link] = len(items)
                items.append({
                    "outlet": outlet,
                    "author": clean_author(e.get("author", "")),
                    "title": title,
                    "link": link,
                    "description": desc[:MAX_DESC_CHARS],
                    "also_in": [],
                    "image": image,
                    "image_credit": credit,
                    "title_from_slug": bool(e.get("title_from_slug")),
                    "lang": (e.get("language") or feed_lang or "").split("-")[0].lower()[:2],
                    # the feed's own categories (Global News tags items; most feeds don't)
                    "tags": [clean(t.get("term", "")) for t in e.get("tags", []) if t.get("term")][:12],
                })
    return items, errors, counts


def fix_slug_titles(stories):
    """Torstar's sitemaps have no headlines (sorting used the URL slug): fetch the page's own
    headline for the few articles that made it into the digest. An article whose headline
    can't be fetched is dropped (a slug isn't fit to show), and so is a story left empty."""
    for st in stories:
        kept = []
        for a in st["articles"]:
            if a.pop("title_from_slug", False):
                title = sitemap.page_title(polite_get, a["link"])
                if not title:
                    print(f"Dropped (no headline on the page): {a['link']}", file=sys.stderr)
                    continue
                a["title"] = title
            kept.append(a)
        st["articles"] = kept
    stories[:] = [st for st in stories if st["articles"]]
