#!/usr/bin/env python3
"""Where did an article go? For each run folder: was it fetched (and from which feed), did the pre-filter
drop it, what did the sort answer, and which story and edition files it ended up in.

    python3 compare/find_article.py "chameleon" "agony for an ambulance" --runs runs/2026-12-0*
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import prefilter  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("patterns", nargs="+", help="text to look for in titles or links (case-insensitive)")
    ap.add_argument("--runs", nargs="+", type=Path, required=True)
    ap.add_argument("--country", default="ca")
    a = ap.parse_args()
    pats = [p.lower() for p in a.patterns]
    for run in a.runs:
        if not (run / "articles.json").exists():
            print(f"\n{run}: no run there (yet)")
            continue
        items = json.loads((run / "articles.json").read_text(encoding="utf-8"))["items"]
        kept = [it for it in items if not prefilter.drop_reason(it, country=a.country)]
        story_files = sorted(run.glob("stories-*.json"))
        saved = json.loads(story_files[-1].read_text(encoding="utf-8")) if story_files else {}
        answers, placed = saved.get("answers", {}), saved.get("placed", {})
        for it in items:
            hay = (it["title"] + " " + it.get("link", "")).lower()
            if not any(p in hay for p in pats):
                continue
            print(f"\n{run.name}: {it['outlet']}: {it['title']}\n  {it.get('link', '')}")
            print(f"  feed_regions: {it.get('feed_regions', [])}")
            print(f"  description: {(it.get('description') or '')[:300]}")
            reason = prefilter.drop_reason(it, country=a.country)
            if reason:
                print(f"  dropped by the pre-filter: {reason}")
                continue
            i = next(n for n, k in enumerate(kept) if k is it)
            print(f"  sort answer: {answers.get(str(i), answers.get(i, 'none'))}")
            print(f"  placed: {placed.get(str(i), placed.get(i, 'not placed'))}")
            for st in saved.get("stories", []):
                if i in st["ids"]:
                    print(f"  story ({len(st['ids'])} articles, scope {st['scope']}, files {st.get('files')}): "
                          f"{(st.get('text', {}).get('en') or [''])[0]}")
    print("\n(nothing listed for a run = not fetched that day)")


if __name__ == "__main__":
    main()
