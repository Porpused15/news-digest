#!/usr/bin/env python3
"""What sections does a feed or news sitemap carry? Counts the last 48 hours' articles by the first
two parts of their URL path, with sample titles, ignoring any paths/skip filter, so we can pick the
sections worth adding. Uses the digest's own fetching (user agent, per-host spacing, sitemaps).

    python3 compare/sections.py https://www.thestar.com/tncms/sitemap/editorial.xml https://nationalpost.com/news-sitemap.xml
"""
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fetching  # noqa: E402


def section(link):
    parts = [p for p in urlsplit(link).path.split("/") if p]
    return "/" + "/".join(parts[:2]) + "/" if len(parts) > 2 else "/" + (parts[0] if parts else "") + "/"


def main():
    cutoff = datetime.now(timezone.utc) - timedelta(hours=48)
    for url in sys.argv[1:]:
        f = fetching.get_feed(url, cutoff)
        entries = f.get("entries", []) if isinstance(f, dict) else f.entries
        print(f"\n== {url}  (HTTP {f.get('status', '?')}, {len(entries)} entries)")
        by = defaultdict(list)
        for e in entries:
            by[section(e.get("link", ""))].append(e.get("title", ""))
        for sec, titles in sorted(by.items(), key=lambda kv: -len(kv[1])):
            print(f"  {len(titles):4}  {sec}   e.g. {' | '.join(t[:70] for t in titles[:2])}")


if __name__ == "__main__":
    main()
