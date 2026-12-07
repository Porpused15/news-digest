#!/usr/bin/env python3
"""Test every candidate feed in feed_candidates.py and write the working ones into regions.json.

A feed counts as working when robots.txt allows it, it parses, and it has at least one article
from the last 7 days. One request per URL (shared URLs are fetched once), hosts spaced 3 s apart.
Writes regions/feed_report.md (every candidate and why it passed or failed).

    python3 regions/check_feeds.py              # Canada: regions/
    python3 regions/check_feeds.py --dir us     # another country's folder (same files)
A "_national" key in the candidates is checked too and written to <dir>/national.json.
Feeds are written with their outlet (from country.json's brands table), their own label and any
sitemap filters (see docs/editions.md, "Countries and feeds"). robots.txt: Protego.
"""
import calendar
import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import feedparser
from protego import Protego

HERE = Path(__file__).resolve().parent
C = {}  # region id -> {label: url or {"url", "paths", "skip"}}; from <dir>/feed_candidates.py
THIN = 5  # a region whose feeds together average fewer articles a day than this is "thin"
RATE_DAYS = 7  # the average is over up to a week of items, so a weekend check isn't misleading
CAP = 15  # most articles a feed contributes per day in the editions run (volume estimate)

sys.path.insert(0, str(HERE.parent))
import sitemap  # noqa: E402


def plain_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""

AGENT = "Mozilla/5.0 (compatible; daily-news-digest/1.0)"
FRESH_DAYS = 7
ROBOTS_TEXT = {}
# Publisher statements in robots.txt that forbid AI use of their content. A feed whose
# robots.txt says this is left out even though our user agent isn't blocked.
AI_TERMS = re.compile(r"(language models?|LLMs?\b|machine learning|artificial intelligence|"
                      r"intelligence artificielle|apprentissage automatique)", re.I)
NOT_PERMITTED = re.compile(r"not (permitted|allowed|authori[sz]ed)|prohibited|n'est pas autoris|interdit", re.I)
AI_BOTS = ["GPTBot", "ChatGPT-User", "ClaudeBot", "Claude-Web", "anthropic-ai", "Google-Extended",
           "CCBot", "PerplexityBot", "Applebot-Extended"]


def robots_allow(text, agent, url):
    """robots.txt rules (RFC 9309, with * and $) as Protego, Scrapy's parser, reads them."""
    return Protego.parse(text).can_fetch(url, agent)


def allowed(url):
    """robots.txt fetched as our own user agent (urllib's RobotFileParser sends "Python-urllib",
    which many CDNs refuse, and it doesn't understand * or $ in rules)."""
    host = "{0.scheme}://{0.netloc}".format(urlsplit(url))
    if host not in ROBOTS_TEXT:
        try:
            req = urllib.request.Request(host + "/robots.txt", headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=15) as r:
                ROBOTS_TEXT[host] = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            # robots.txt refused to us: stay out; missing: no rules
            ROBOTS_TEXT[host] = "User-agent: *\nDisallow: /" if e.code in (401, 403) else ""
        except Exception:
            ROBOTS_TEXT[host] = ""
    return robots_allow(ROBOTS_TEXT[host], "daily-news-digest", url)


def ai_stance(url):
    """(forbids AI use in its own words?, AI crawlers it blocks): an informational signal of the
    publisher's position, separate from whether our own user agent may fetch the feed."""
    text = ROBOTS_TEXT.get("{0.scheme}://{0.netloc}".format(urlsplit(url)), "")
    comments = " ".join(l for l in text.splitlines() if l.lstrip().startswith("#"))
    forbids = bool(AI_TERMS.search(comments) and NOT_PERMITTED.search(comments))
    blocked = [b for b in AI_BOTS if text and not robots_allow(text, b, url)]
    return forbids, blocked


def check(spec):
    url = spec if isinstance(spec, str) else spec["url"]
    if not allowed(url):
        return {"ok": False, "why": "robots.txt disallows"}
    forbids, blocked = ai_stance(url)
    if forbids:
        return {"ok": False, "why": "robots.txt forbids AI use of the content"}
    if sitemap.is_sitemap(url):
        from datetime import datetime, timedelta, timezone
        opts = {} if isinstance(spec, str) else spec
        f = sitemap.parse(url, plain_get, datetime.now(timezone.utc) - timedelta(days=FRESH_DAYS),
                          opts.get("paths", ()), opts.get("skip", ()))
    else:
        f = feedparser.parse(url, agent=AGENT)
    status = getattr(f, "status", None)
    if status and status >= 400:
        return {"ok": False, "why": f"HTTP {status}"}
    if not f.entries:
        return {"ok": False, "why": f"no items (HTTP {status}, {type(f.get('bozo_exception')).__name__ if f.get('bozo') else 'parsed'})"}
    stamps = [calendar.timegm(t) for e in f.entries
              for t in [e.get("published_parsed") or e.get("updated_parsed")] if t]
    age = (time.time() - max(stamps)) / 86400 if stamps else None
    recent = sum(1 for s in stamps if time.time() - s < 86400)
    # articles a day: the items of the last week over the days they span (a feed showing only its
    # latest 10 items spans less than a week; it counts over the days it does show)
    span = min(RATE_DAYS, max(1.0, (time.time() - min(stamps)) / 86400)) if stamps else 1.0
    per_day = round(sum(1 for s in stamps if time.time() - s < span * 86400) / span, 1)
    if age is not None and age > FRESH_DAYS:
        return {"ok": False, "why": f"stale: newest item {age:.0f} days old", "items": len(f.entries)}
    imgs = sum(1 for e in f.entries if e.get("media_content") or e.get("media_thumbnail")
               or any(l.get("type", "").startswith("image") for l in e.get("links", [])))
    return {"ok": True, "items": len(f.entries), "last_24h": recent, "per_day": per_day,
            "newest_hours": None if age is None else round(age * 24, 1), "with_images": imgs,
            "final_url": f.get("href", url), "blocks_ai_bots": blocked}


def key(v) -> str:
    """One string per feed: its URL, with any sitemap filters (the same URL can be filtered two ways)."""
    if isinstance(v, str):
        return v
    extra = ",".join(v.get("paths", [])) + (" -" + ",-".join(v["skip"]) if v.get("skip") else "")
    return v["url"] + (f" [{extra}]" if extra else "")


def entry(label: str, v, brands: dict) -> dict:
    """A working feed as regions.json lists it: the outlet readers see ("CBC News"), the feed's own
    label ("CBC Toronto"), the URL and any sitemap filters. The outlet comes from the country's
    brands table (by the label's first word: "CBC Toronto" -> "CBC News"), or else the label
    without a section in brackets ("NBC News (world)" -> "NBC News")."""
    first = label.split(" ", 1)[0]
    outlet = brands[first] if " " in label and first in brands else label.split(" (")[0]
    e = {"outlet": outlet, "feed": label}
    if isinstance(v, str):
        e["url"] = v
    else:
        e.update({k: v[k] for k in ("url", "paths", "skip") if v.get(k)})
    return e


def main():
    global C
    import argparse
    import importlib.util
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(HERE))
    d = Path(ap.parse_args().dir).resolve()
    spec = importlib.util.spec_from_file_location("feed_candidates", d / "feed_candidates.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    C = mod.C
    country = json.loads((d / "country.json").read_text(encoding="utf-8"))
    specs = {key(v): v for feeds in C.values() for v in feeds.values()}
    urls = sorted(specs)
    by_host = defaultdict(list)
    for u in urls:
        by_host[urlsplit(specs[u] if isinstance(specs[u], str) else specs[u]["url"]).netloc].append(u)

    results = {}

    def run_host(host_urls):
        for n, u in enumerate(host_urls):
            if n:
                time.sleep(3)
            try:
                results[u] = check(specs[u])
            except Exception as e:
                results[u] = {"ok": False, "why": f"{type(e).__name__}: {e}"[:120]}

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(run_host, by_host.values()))

    regions = json.loads((d / "regions.json").read_text(encoding="utf-8"))
    lines = ["# Region feed check", "", f"Checked {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}. "
             f"{sum(r['ok'] for r in results.values())} of {len(urls)} URLs work.", ""]
    thin = []
    region_list = regions["regions"] if isinstance(regions, dict) else regions
    if "_national" in C:
        region_list = [{"id": "_national", "name": "National and international"}] + region_list
    for reg in region_list:
        cands = C.get(reg["id"], {})
        reg["feeds"] = [entry(name, v, country["brands"]) for name, v in cands.items() if results[key(v)]["ok"]]
        volume = round(sum(min(results[key(v)].get("per_day", 0), CAP) for v in cands.values()
                           if results[key(v)]["ok"]), 1)
        lines += [f"## {reg['name']} ({reg['id']}): {len(reg['feeds'])} of {len(cands)} work, "
                  f"about {volume} articles a day", ""]
        for name, v in cands.items():
            u, r = key(v), results[key(v)]
            lines.append(f"- {'✓' if r['ok'] else '✗'} {name}: "
                         + (f"{r['items']} items, about {r['per_day']} a day, {r['last_24h']} in last 24 h, "
                            f"newest {r['newest_hours']} h old, "
                            f"{r['with_images']} with images"
                            + (f"; blocks AI crawlers ({len(r['blocks_ai_bots'])})" if r.get("blocks_ai_bots") else "")
                            if r["ok"] else r["why"]) + f" — {u}")
        lines.append("")
        if reg["id"] != "_national" and volume < THIN:
            thin.append(f"{reg['id']} ({volume})")
    good = [u for u in urls if results[u]["ok"]]
    per_day = round(sum(min(results[u]["per_day"], CAP) for u in good))
    lines += [f"## Thin regions (fewer than {THIN} articles a day from all their feeds, averaged over up to "
              f"{RATE_DAYS} days)", "", ", ".join(thin) or "none", "",
              f"Daily volume: about {per_day} articles from the {len(good)} working feeds "
              f"(average per day, at most {CAP} per feed; before removing copies of the same article).", ""]
    if "_national" in C:
        national = region_list.pop(0)
        (d / "national.json").write_text(json.dumps(national["feeds"], ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    (d / "regions.json").write_text(json.dumps(regions, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "feed_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(lines[2])
    print(lines[-2])
    print("Thin regions:", ", ".join(thin) or "none")


if __name__ == "__main__":
    main()
