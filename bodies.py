"""Article bodies, for reading coverage (lab_run.py, compare/body_access.py). Fetched only where the
outlet allows it, by the rule the feeds follow (regions/check_feeds.py): robots.txt read for our own
user agent decides, and a publisher's own statement forbidding AI use of its content is a no. Blocks
on AI companies' crawlers (GPTBot, ClaudeBot...) are about their collection, so are only listed.
Bodies are kept in the run folder on the server, never published.

Needs: pip install --user --break-system-packages trafilatura protego"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "regions"))
import trafilatura  # noqa: E402

import check_feeds  # noqa: E402
import fetching  # noqa: E402

FULL = 1500  # characters of extracted body that count as the article, not a teaser or paywall


def body(url):
    status, raw = fetching.polite_get(url)
    if status != 200 or not raw:
        return None, f"HTTP {status}"
    text = trafilatura.extract(raw.decode("utf-8", "replace"), include_comments=False, include_tables=False,
                               favor_precision=True) or ""
    return text, None


def fetch(links, bodies, progress=True):
    """Fills bodies (link -> text) for the links it may read; returns (link -> "full" or why not,
    host -> AI crawlers its robots.txt blocks)."""
    result, ai_bots = {}, {}
    for n, link in enumerate(links, 1):
        if link in bodies and len(bodies[link]) >= FULL:
            result[link] = "full"
        elif not check_feeds.allowed(link):
            result[link] = "robots.txt disallows"
        else:
            forbids, blocked = check_feeds.ai_stance(link)
            ai_bots[link] = blocked
            if forbids:
                result[link] = "forbids AI use"
            else:
                text, err = body(link)
                if err:
                    result[link] = err
                elif len(text) < FULL:
                    result[link] = "teaser or paywall"
                else:
                    bodies[link] = text
                    result[link] = "full"
        if progress and n % 25 == 0:
            print(f"  bodies {n}/{len(links)}", flush=True)
    return result, ai_bots
