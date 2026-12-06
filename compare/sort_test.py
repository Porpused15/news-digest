#!/usr/bin/env python3
"""Another sorting prompt on a day's articles: the run's pre-filtered articles sorted again by
DeepSeek with classify.txt from --prompts, compared with what the run placed that morning.

    python3 compare/sort_test.py runs/2026-12-04 --prompts prompts/editions/next --tag next

Output: compare/out/sort-<run>-<tag>.md (newly in, newly out, moved, by level) and the answers as
sort-<run>-<tag>.json. Costs one day's sorting (about 10 cents). Nothing is published.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import editions_run as e  # noqa: E402
import prefilter  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--prompts", type=Path, required=True)
    ap.add_argument("--country", default="ca")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    e.configure(a.country)
    e.CFG.prompts = a.prompts.resolve()
    items = [it for it in json.loads((a.run / "articles.json").read_text(encoding="utf-8"))["items"]
             if not prefilter.drop_reason(it, country=e.CFG.id)]
    saved = json.loads(sorted(a.run.glob("stories-*.json"))[-1].read_text(encoding="utf-8"))
    before = {int(k): tuple(v[:2]) for k, v in saved["placed"].items()}
    regions = json.loads(e.CFG.regions_file.read_text(encoding="utf-8"))["regions"]
    by_id = {r["id"]: r for r in regions}

    answers = e.classify(items, regions, 250)
    after = {i: p[:2] for i in range(len(items)) if (p := e.place(answers, items, i, by_id))}

    def where(p):
        return p[0] + (f" {p[1]}" if p[1] else "")

    def line(i, extra=""):
        return f"- {items[i]['outlet']}: {items[i]['title'][:120]}{extra}"

    level = lambda d: Counter(p[0] for p in d.values())  # noqa: E731
    summary = (f"{len(items)} articles: in {len(before)} -> {len(after)}; by level {dict(level(before))} -> "
               f"{dict(level(after))}\n{e.cost_estimate()}")
    print(summary)
    newly_in = sorted(set(after) - set(before), key=lambda i: after[i])
    newly_out = sorted(set(before) - set(after), key=lambda i: before[i])
    moved = sorted((i for i in set(before) & set(after) if before[i] != after[i]), key=lambda i: after[i])
    md = [f"# Sorting with {a.prompts} vs the run, {a.run.name}\n", "```\n" + summary + "\n```\n",
          f"\n## Newly in ({len(newly_in)})\n"] + [line(i, f"  -> {where(after[i])}") for i in newly_in] + \
         [f"\n## Newly out ({len(newly_out)})\n"] + [line(i, f"  (was {where(before[i])})") for i in newly_out] + \
         [f"\n## Moved ({len(moved)})\n"] + [line(i, f"  {where(before[i])} -> {where(after[i])}") for i in moved]
    out = ROOT / "compare" / "out" / f"sort-{a.run.name}{'-' + a.tag if a.tag else ''}"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    out.with_suffix(".json").write_text(json.dumps(answers, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {out}.md")


if __name__ == "__main__":
    main()
