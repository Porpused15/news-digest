#!/usr/bin/env python3
"""Compare two sorters on the same articles: the sort-deepseek.json and sort-qwen.json that
`editions_run.py --sort-only` saved in one folder.

    python3 compare/sorter_compare.py runs/sorttest-canada-2026-12-03
Prints a summary and writes sorter-compare.md in that folder: what each kept, where they placed
it, and which stories one grouped together that the other split.
"""
import json
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path


def load(p):
    d = json.loads(p.read_text(encoding="utf-8"))
    placed = {int(k): tuple(v[:2]) + (tuple(v[2]),) for k, v in d["placed"].items()}
    story_of = {i: n for n, st in enumerate(d["stories"]) for i in st["ids"]}
    return d, placed, story_of


def pairs(story_of, ids):
    by = {}
    for i in ids:
        by.setdefault(story_of.get(i), []).append(i)
    return {p for g in by.values() for p in combinations(sorted(g), 2)}


def where(p):
    level, prov, regs = p
    return level + (f" {prov}" if prov else "") + (f" {','.join(regs)}" if regs else "")


def main():
    folder = Path(sys.argv[1])
    A, B = "deepseek", "qwen"
    (da, pa, sa), (db, pb, sb) = load(folder / f"sort-{A}.json"), load(folder / f"sort-{B}.json")
    items = da["items"]
    t = lambda i: f"{items[i]['title'][:110]} ({items[i]['outlet']})"
    both = sorted(set(pa) & set(pb))
    only_a, only_b = sorted(set(pa) - set(pb)), sorted(set(pb) - set(pa))
    level_diff = [i for i in both if pa[i][0] != pb[i][0]]
    place_diff = [i for i in both if pa[i][0] == pb[i][0] and pa[i] != pb[i]]
    pairs_a, pairs_b = pairs(sa, both), pairs(sb, both)
    common = pairs_a & pairs_b

    out = [f"# {A} vs {B} on {len(items)} articles\n"]
    summary = [
        f"time: {A} {da['total_seconds']} s (sort {da['sort_seconds']}), {B} {db['total_seconds']} s (sort {db['sort_seconds']})",
        f"kept: {A} {len(pa)}, {B} {len(pb)}; both {len(both)}, only {A} {len(only_a)}, only {B} {len(only_b)}",
        f"same level for {len(both) - len(level_diff)}/{len(both)} kept by both; same level but other "
        f"province/region for {len(place_diff)}",
        f"stories: {A} {len(da['stories'])}, {B} {len(db['stories'])}",
        f"grouped-together pairs (articles both kept): {A} {len(pairs_a)}, {B} {len(pairs_b)}, in common {len(common)}"
        f" ({100 * len(common) // max(len(pairs_a), 1)}% of {A}'s, {100 * len(common) // max(len(pairs_b), 1)}% of {B}'s)",
    ]
    out += [f"- {x}" for x in summary]

    levels = Counter((pa[i][0], pb[i][0]) for i in level_diff)
    out.append(f"\n## Level differences ({A} -> {B})\n")
    out += [f"- {x} -> {y}: {n}" for (x, y), n in levels.most_common()]
    for title, ids, show in (
            (f"Kept only by {A}", only_a, lambda i: where(pa[i])),
            (f"Kept only by {B}", only_b, lambda i: where(pb[i])),
            ("Different level", level_diff, lambda i: f"{where(pa[i])} | {where(pb[i])}"),
            ("Same level, different province or region", place_diff, lambda i: f"{where(pa[i])} | {where(pb[i])}")):
        out.append(f"\n## {title} ({len(ids)})\n")
        out += [f"- {t(i)}: {show(i)}" for i in ids]

    def splits(x_name, xd, xs, y_name, ys):
        """x's stories (2+ articles both kept) that y spread over several stories."""
        lines = []
        for st in xd["stories"]:
            ids = [i for i in st["ids"] if i in set(both)]
            parts = Counter(ys.get(i) for i in ids)
            if len(ids) >= 2 and len(parts) > 1:
                lines.append(f"\n**{st.get('event') or t(ids[0])}** ({x_name} story, {len(ids)} articles; "
                             f"{y_name} split it {len(parts)} ways)")
                for part in parts:
                    lines += [f"  - [{y_name} story {part}] {t(i)}" for i in ids if ys.get(i) == part]
        return lines

    a_split = splits(A, da, sa, B, sb)
    b_split = splits(B, db, sb, A, sa)
    out.append(f"\n## {A} grouped, {B} split\n")
    out += a_split
    out.append(f"\n## {B} grouped, {A} split\n")
    out += b_split

    (folder / "sorter-compare.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(summary))
    print(f"details: {folder / 'sorter-compare.md'}")


if __name__ == "__main__":
    main()
