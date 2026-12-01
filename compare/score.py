#!/usr/bin/env python3
"""Score compare results against a hand-labelled reference.

    python compare/score.py results.json [gold module, default gold_2026-11-24]

Per variant: stories found (recall over CORE), false positives (selected articles outside
CORE and NEUTRAL), splits (one CORE story spread over several output stories), merges (one
output story mixing CORE stories), and commentary (summaries using interpretive phrases the
articles rarely say themselves).
"""
import importlib
import json
import re
import sys
from pathlib import Path

COMMENTARY = re.compile(
    r"\b(underscor\w*|highlight\w*|signal\w*|demonstrat\w*|reflects?|raising questions|raises questions|"
    r"mounting|growing (?:concern|pressure|tension)s?|marks? a|setback|blow to|significant(?:ly)?|"
    r"amid (?:growing|rising|mounting|ongoing)|could (?:have|lead|mean)|potentially|likely to)\b", re.I)


def score(stories, gold):
    core_of = {i: name for name, ids in gold.CORE.items() for i in ids}
    selected = [i for st in stories for i in st["ids"]]
    found = {core_of[i] for i in selected if i in core_of}
    fps = [i for i in selected if i not in core_of and i not in gold.NEUTRAL]
    spans = {}
    for k, st in enumerate(stories):
        for i in st["ids"]:
            if i in core_of:
                spans.setdefault(core_of[i], set()).add(k)
    splits = {n: len(s) for n, s in spans.items() if len(s) > 1}
    merges = [(st.get("headline") or "", sorted({core_of[i] for i in st["ids"] if i in core_of}))
              for st in stories if len({core_of[i] for i in st["ids"] if i in core_of}) > 1]
    commentary = [st for st in stories if COMMENTARY.search(st.get("summary", ""))]
    return {
        "stories": len(stories),
        "found": len(found), "of": len(gold.CORE),
        "missed": sorted(set(gold.CORE) - found),
        "false_pos": fps,
        "splits": splits,
        "merges": merges,
        "commentary": [(st["headline"], COMMENTARY.findall(st["summary"])) for st in commentary],
        "has_summaries": any("summary" in st for st in stories),
    }


def main():
    results = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    sys.path.insert(0, str(Path(__file__).parent))
    gold = importlib.import_module(sys.argv[2] if len(sys.argv) > 2 else "gold_2026-11-24")
    items = None
    inp = Path(sys.argv[1]).with_name("input.json")
    if not inp.exists():  # local runs: the fixture the gold labels belong to
        inp = Path(__file__).parent / "fixtures" / "2026-11-24.json"
    if inp.exists():
        items = json.loads(inp.read_text(encoding="utf-8"))["items"]
    for name, r in results.items():
        if "error" in r:
            print(f"== {name}: failed: {r['error'][:200]}")
            continue
        s = score(r["stories"], gold)
        print(f"== {name} ({r.get('seconds', '?')} s): {s['stories']} stories, "
              f"found {s['found']}/{s['of']}, false positives {len(s['false_pos'])}, "
              f"splits {len(s['splits'])}, merges {len(s['merges'])}"
              + (f", commentary in {len(s['commentary'])} summaries" if s["has_summaries"] else ""))
        for m in s["missed"]:
            print(f"   missed: {m}")
        for i in s["false_pos"]:
            print(f"   false positive: {i} {items[i]['title'][:90] if items else ''}")
        for n, k in s["splits"].items():
            print(f"   split into {k}: {n}")
        for h, names in s["merges"]:
            print(f"   merged: {h + ' = ' if h else ''}{' + '.join(names)}")
        for h, words in s["commentary"]:
            print(f"   commentary ({', '.join(sorted({w.lower() for w in words}))}): {h}")


if __name__ == "__main__":
    main()
