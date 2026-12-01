#!/usr/bin/env python3
"""Test every candidate feed in feed_candidates.py and write the working ones into regions.json.

A feed counts as working when robots.txt allows it, it parses, and it has at least one article
from the last 7 days. One request per URL (shared URLs are fetched once), hosts spaced 3 s apart.
Writes regions/feed_report.md (every candidate and why it passed or failed).

    python3 regions/check_feeds.py              # Canada: regions/
    python3 regions/check_feeds.py --dir us     # another country's folder (same files)
A "_national" key in the candidates is checked too and written to <dir>/national.json.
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

HERE = Path(__file__).resolve().parent
C = {}  # region id -> {outlet: url}; loaded from <dir>/feed_candidates.py in main()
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


def robots_rules(text, agent):
    """The Allow/Disallow rules that apply to `agent` (RFC 9309: the group naming the agent,
    else the "*" group; consecutive User-agent lines share one group)."""
    groups, cur, in_agents = [], None, False
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, val = (x.strip() for x in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if not in_agents:
                cur = {"agents": [], "rules": []}
                groups.append(cur)
            cur["agents"].append(val.lower())
            in_agents = True
        elif key in ("allow", "disallow") and cur is not None:
            in_agents = False
            if val:
                cur["rules"].append((key == "allow", val))
        else:
            in_agents = False
    token = agent.lower()
    named = [g for g in groups if any(a != "*" and a in token for a in g["agents"])]
    chosen = named or [g for g in groups if "*" in g["agents"]]
    return [r for g in chosen for r in g["rules"]]


def rule_matches(pattern, path):
    rx = "".join(".*" if c == "*" else ("$" if c == "$" and i == len(pattern) - 1 else re.escape(c))
                 for i, c in enumerate(pattern))
    return re.match(rx, path) is not None


def robots_allow(text, agent, url):
    """Longest matching rule wins; Allow wins a tie (RFC 9309, with * and $ wildcards)."""
    parts = urlsplit(url)
    path = (parts.path or "/") + ("?" + parts.query if parts.query else "")
    best = None
    for allow, pattern in robots_rules(text, agent):
        if rule_matches(pattern, path):
            key = (len(pattern), allow)
            if best is None or key > best:
                best = key
    return best is None or best[1]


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


def check(url):
    if not allowed(url):
        return {"ok": False, "why": "robots.txt disallows"}
    forbids, blocked = ai_stance(url)
    if forbids:
        return {"ok": False, "why": "robots.txt forbids AI use of the content"}
    if sitemap.is_sitemap(url):
        from datetime import datetime, timedelta, timezone
        f = sitemap.parse(url, plain_get, datetime.now(timezone.utc) - timedelta(days=FRESH_DAYS))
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
    if age is not None and age > FRESH_DAYS:
        return {"ok": False, "why": f"stale: newest item {age:.0f} days old", "items": len(f.entries)}
    imgs = sum(1 for e in f.entries if e.get("media_content") or e.get("media_thumbnail")
               or any(l.get("type", "").startswith("image") for l in e.get("links", [])))
    return {"ok": True, "items": len(f.entries), "last_24h": recent,
            "newest_hours": None if age is None else round(age * 24, 1), "with_images": imgs,
            "final_url": f.get("href", url), "blocks_ai_bots": blocked}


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
    urls = sorted({u for feeds in C.values() for u in feeds.values()})
    by_host = defaultdict(list)
    for u in urls:
        by_host[urlsplit(u).netloc].append(u)

    results = {}

    def run_host(host_urls):
        for n, u in enumerate(host_urls):
            if n:
                time.sleep(3)
            try:
                results[u] = check(u)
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
        reg["feeds"] = [{"outlet": name, "url": u} for name, u in cands.items() if results[u]["ok"]]
        lines += [f"## {reg['name']} ({reg['id']}): {len(reg['feeds'])} of {len(cands)} work", ""]
        for name, u in cands.items():
            r = results[u]
            lines.append(f"- {'✓' if r['ok'] else '✗'} {name}: "
                         + (f"{r['items']} items, {r['last_24h']} in last 24 h, newest {r['newest_hours']} h old, "
                            f"{r['with_images']} with images"
                            + (f"; blocks AI crawlers ({len(r['blocks_ai_bots'])})" if r.get("blocks_ai_bots") else "")
                            if r["ok"] else r["why"]) + f" — {u}")
        lines.append("")
        if len(reg["feeds"]) < 2:
            thin.append(reg["id"])
    good = [u for u in urls if results[u]["ok"]]
    per_day = sum(min(results[u]["last_24h"], CAP) for u in good)
    lines += ["## Thin regions (fewer than 2 working feeds)", "", ", ".join(thin) or "none", "",
              f"Daily volume: about {per_day} articles from the {len(good)} working feeds "
              f"(last 24 h, at most {CAP} per feed; before removing copies of the same article).", ""]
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
