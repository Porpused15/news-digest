#!/usr/bin/env python3
"""Another local model grouping a day's sorted articles: the same placed articles the run grouped
(runs/<date>/stories-*.json), grouped again with the production group step and prompt by the model
at --url, and compared with the run's own grouping.

    python3 compare/group_test.py runs/2026-12-04 --url http://127.0.0.1:8094 --tag qwen4

Agreement is over pairs of articles put in the same story: of the run's pairs, how many the model
also made (recall), and of the model's pairs, how many the run also made (precision).
Output: compare/out/group-<run>-<tag>.md. Nothing is published.
"""
import argparse
import json
import sys
import time
from collections import Counter
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import editions_run as e  # noqa: E402
import prefilter  # noqa: E402


def pairs(stories):
    return {tuple(sorted(p)) for st in stories for p in combinations(st["ids"], 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path, help="a run folder, e.g. runs/2026-12-04")
    ap.add_argument("--url", default="http://127.0.0.1:8094")
    ap.add_argument("--country", default="ca")
    ap.add_argument("--scopes", nargs="*", help="only these scopes (canada, international, ON, ...)")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    e.configure(a.country)
    e.MODELS["group"] = "qwen"
    e.QWEN_URL["url"] = a.url
    e.api_key = lambda: None  # no DeepSeek fallback: a scope the model fails stays ungrouped and is reported
    items = [it for it in json.loads((a.run / "articles.json").read_text(encoding="utf-8"))["items"]
             if not prefilter.drop_reason(it, country=e.CFG.id)]
    saved = json.loads(sorted(a.run.glob("stories-*.json"))[-1].read_text(encoding="utf-8"))
    placed = {int(k): v for k, v in saved["placed"].items()}
    ref = saved["stories"]
    if a.scopes:
        placed = {i: p for i, p in placed.items()
                  if (p[0] if p[0] in ("international", e.CFG.id) else p[1]) in a.scopes}
        ref = [st for st in ref if st["scope"] in a.scopes]
    regions = json.loads(e.CFG.regions_file.read_text(encoding="utf-8"))["regions"]
    count = Counter(p for r in regions for p in r["provinces"])
    for r in regions:
        r["whole_province"] = r.get("whole_province") or (len(r["provinces"]) == 1 and count[r["provinces"][0]] == 1)
    regions_by_id = {r["id"]: r for r in regions}

    t0 = time.monotonic()
    new = e.group(items, placed, regions_by_id)
    seconds = time.monotonic() - t0

    # the run saved its stories after trimming each to MAX_ARTICLES links, so compare only articles it kept
    kept = {i for st in ref for i in st["ids"]}
    pr = pairs(ref)
    pn = {p for p in pairs(new) if p[0] in kept and p[1] in kept}
    both = pr & pn
    recall = len(both) / max(len(pr), 1)
    precision = len(both) / max(len(pn), 1)
    multi = lambda ss: sum(len(s["ids"]) > 1 for s in ss)  # noqa: E731
    summary = (f"{len(placed)} articles: {len(new)} stories ({multi(new)} with several articles) against the run's "
               f"{len(ref)} ({multi(ref)}); pairs: recall {recall:.0%}, precision {precision:.0%}; "
               f"{seconds:.0f} s, {e.USAGE['local_out']:,} tokens out; failed scopes: {e.GROUP_FAILURES or 'none'}")
    print(summary)

    # where they differ: each of the model's stories that the run split, and each run story the model split
    title = lambda i: f"{items[i]['outlet']}: {items[i]['title'][:100]}"  # noqa: E731
    story_of = lambda ss: {i: n for n, s in enumerate(ss) for i in s["ids"]}  # noqa: E731
    in_ref, in_new = story_of(ref), story_of(new)
    md = [f"# Grouping: model vs the run, {a.run.name}\n", summary + "\n",
          "\n## Merged by the model, separate in the run\n"]
    for s in new:
        if len({in_ref[i] for i in s["ids"] if i in in_ref}) > 1:
            md.append(f"- [{s['scope']}] {s['event']}")
            md += [f"    - ({in_ref.get(i, 'trimmed')}) {title(i)}" for i in s["ids"]]
    md.append("\n## Merged in the run, split by the model\n")
    for n, s in enumerate(ref):
        if len({in_new.get(i) for i in s["ids"]}) > 1:
            md.append(f"- [{s['scope']}] {s.get('event', '')}")
            md += [f"    - ({in_new.get(i)}) {title(i)}" for i in s["ids"]]
    out = ROOT / "compare" / "out" / f"group-{a.run.name}{'-' + a.tag if a.tag else ''}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
