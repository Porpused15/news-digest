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
    """(text, None), or (None, why not). A site that times out or drops the connection costs its
    article's body, not the run (polite_get raises network errors; its other callers handle them)."""
    import http.client
    try:
        status, raw = fetching.polite_get(url)
    except (OSError, http.client.HTTPException) as e:  # URLError, TimeoutError, resets, SSL errors
        return None, f"unreachable ({type(e).__name__})"
    if status != 200 or not raw:
        return None, f"HTTP {status}"
    text = trafilatura.extract(raw.decode("utf-8", "replace"), include_comments=False, include_tables=False,
                               favor_precision=True) or ""
    return text, None


def fetch(links, bodies, progress=True, sites=8):
    """Fills bodies (link -> text) for the links it may read; returns (link -> "full" or why not,
    link -> AI crawlers its site's robots.txt blocks). Sites are fetched side by side, each one's
    pages one after another (fetching.polite_get spaces requests to the same host)."""
    from collections import defaultdict
    from concurrent.futures import ThreadPoolExecutor
    from urllib.parse import urlsplit
    result, ai_bots = {}, {}
    by_site = defaultdict(list)
    for link in links:
        by_site[urlsplit(link).netloc].append(link)
    done = [0]

    def one(link):
        if link in bodies and len(bodies[link]) >= FULL:
            return "full"
        if not check_feeds.allowed(link):
            return "robots.txt disallows"
        forbids, blocked = check_feeds.ai_stance(link)
        ai_bots[link] = blocked
        if forbids:
            return "forbids AI use"
        text, err = body(link)
        if err:
            return err
        if len(text) < FULL:
            return "teaser or paywall"
        bodies[link] = text
        return "full"

    def site(site_links):
        for link in site_links:
            result[link] = one(link)
            done[0] += 1
            if progress and done[0] % 50 == 0:
                print(f"  bodies {done[0]}/{len(links)}", flush=True)
    with ThreadPoolExecutor(sites) as pool:
        list(pool.map(site, by_site.values()))
    return result, ai_bots
