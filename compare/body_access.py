#!/usr/bin/env python3
"""Which articles' full text can we read for the bias test? For a run's stories with two or more
outlets, fetches each article page where the outlet allows it, extracts the body (trafilatura) and
saves it to <run>/bodies.json (kept on the server, never published). Reports per outlet and how
many stories keep two or more distinct full-text sources.

The rule, as for feeds (regions/check_feeds.py): robots.txt read for our own user agent decides,
and a publisher's own statement in robots.txt forbidding AI use of its content is a no. Blocks on
AI companies' crawlers (GPTBot, ClaudeBot...) are listed for information only: they're about those
companies' collection, not this.

    python3 compare/body_access.py runs/2026-12-07 --limit 30

Needs: pip install --user --break-system-packages trafilatura protego
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
import bodies as fetcher  # noqa: E402
import prefilter  # noqa: E402
from coverage import encoders  # noqa: E402

FULL = fetcher.FULL


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--scopes", nargs="*")
    ap.add_argument("--country", default="ca")
    a = ap.parse_args()
    items = [it for it in json.loads((a.run / "articles.json").read_text(encoding="utf-8"))["items"]
             if not prefilter.drop_reason(it, country=a.country)]  # what the run's ids refer to
    saved = json.loads(sorted(a.run.glob("stories-*.json"))[-1].read_text(encoding="utf-8"))["stories"]
    chosen = [st for st in saved if (not a.scopes or st["scope"] in a.scopes)
              and len({items[i]["outlet"] for i in st["ids"]}) >= 2][:a.limit]
    path = a.run / "bodies.json"
    bodies = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    per = defaultdict(lambda: defaultdict(int))
    links = list(dict.fromkeys(items[i]["link"] for st in chosen for i in st["ids"]))
    outlet_of = {items[i]["link"]: items[i]["outlet"] for st in chosen for i in st["ids"]}
    print(f"{len(chosen)} stories, {len(links)} articles", flush=True)
    result, bots = fetcher.fetch(links, bodies)
    ai_bots = {outlet_of[link]: b for link, b in bots.items()}
    for link in links:
        per[outlet_of[link]][result[link]] += 1
    path.write_text(json.dumps(bodies, ensure_ascii=False), encoding="utf-8")

    print("\nPer outlet (articles):")
    for o in sorted(per, key=lambda o: (-per[o].get("full", 0), o)):
        counts = ", ".join(f"{k} {v}" for k, v in sorted(per[o].items(), key=lambda kv: kv[0] != "full"))
        bots = f"  [blocks {', '.join(ai_bots[o])}]" if ai_bots.get(o) else ""
        print(f"  {o}: {counts}{bots}")

    kept = defaultdict(int)
    for st in chosen:
        arts = [{"id": i, "title": items[i]["title"], "description": items[i].get("description") or ""}
                for i in st["ids"]]
        full = sum(any(result.get(items[i]["link"]) == "full" for i in g) for g in encoders(arts))
        kept[min(full, 2)] += 1
    print(f"\nStories by distinct full-text sources: none {kept[0]}, one {kept[1]}, two or more {kept[2]}"
          f" (of {len(chosen)})")
    print(f"Saved {sum(len(b) >= FULL for b in bodies.values())} bodies to {path}")


if __name__ == "__main__":
    main()
