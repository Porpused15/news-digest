#!/usr/bin/env python3
"""Why is a region's edition thin? For each region and run, the funnel from its own feeds to its
edition file: articles fetched per feed (and feed errors), dropped by the pre-filter, left out by the
sort, placed elsewhere (another region, the state, national, international), placed here; plus
articles from other feeds the sort placed here, and the stories in the region's file.

    python3 compare/region_trace.py denver co --runs runs/us-2026-12-0*
    python3 compare/region_trace.py --thin --runs runs/us-2026-12-07     (every region with under 2 stories)
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import prefilter  # noqa: E402


def trace(run, region_ids, country, regions, thin):
    items = json.loads((run / "articles.json").read_text(encoding="utf-8"))
    errors, items = items["errors"], items["items"]
    kept = [it for it in items if not prefilter.drop_reason(it, country=country)]
    index = {id(it): n for n, it in enumerate(kept)}
    files = sorted(run.glob("stories-*.json"))
    saved = json.loads(files[-1].read_text(encoding="utf-8")) if files else {}
    answers, placed = saved.get("answers", {}), saved.get("placed", {})
    stories = saved.get("stories", [])
    in_file = Counter(f for st in stories for f in st.get("files", []))
    provinces = sorted({p for r in regions.values() for p in r["provinces"]})
    if thin:
        region_ids = [r for r in regions if in_file[r] < 2 and not r.endswith("-statewide")]
        region_ids += [p.lower() for p in provinces if in_file[p.lower()] < 2]
        print(f"\n{run.name}: {len(region_ids)} editions with under 2 stories")
    for rid in region_ids:
        # a state or province: its statewide feeds (US), and articles placed at its level
        prov = rid.upper() if rid.upper() in provinces and rid not in regions else None
        if prov:
            r = regions.get(f"{rid}-statewide", {"name": prov, "feeds": []})
            hint = f"{rid}-statewide"
        else:
            r = regions.get(rid)
            hint = rid
        if not r:
            print(f"\n{rid}: not a region or province id")
            continue
        feeds = {f.get("feed", f["outlet"]) for f in r.get("feeds", [])}
        own = [it for it in items if hint in it.get("feed_regions", [])]
        funnel = Counter()
        per_feed = defaultdict(Counter)
        elsewhere = Counter()
        for it in own:
            feed = it["outlet"]
            per_feed[feed]["fetched"] += 1
            reason = prefilter.drop_reason(it, country=country)
            if reason:
                funnel[f"pre-filter: {reason}"] += 1
                per_feed[feed]["pre-filter"] += 1
                continue
            i = index[id(it)]
            p = placed.get(str(i))
            if str(i) not in answers:
                funnel["sort: unanswered"] += 1
            elif not p:
                funnel["sort: left out"] += 1
                per_feed[feed]["left out"] += 1
            elif (p[0] == "province" and p[1] == prov) if prov else (p[0] == "region" and rid in p[2]):
                funnel["placed here"] += 1
                per_feed[feed]["here"] += 1
            else:
                where = p[0] if p[0] != "region" else f"region {','.join(p[2])}"
                where = f"{where} {p[1]}".strip()
                elsewhere[where] += 1
                funnel["placed elsewhere"] += 1
                per_feed[feed]["elsewhere"] += 1
        def here(p):
            return (p[0] == "province" and p[1] == prov) if prov else (p[0] == "region" and rid in p[2])
        from_others = sum(1 for k, p in placed.items() if here(p) and hint not in kept[int(k)].get("feed_regions", []))
        if thin:
            print(f"  {rid:16} stories {in_file[rid]:2}  feeds {len(feeds):2}  fetched {len(own):3}  "
                  f"pre-filter {sum(v for k, v in funnel.items() if k.startswith('pre-filter')):3}  "
                  f"left out {funnel['sort: left out']:3}  elsewhere {funnel['placed elsewhere']:3}  "
                  f"here {funnel['placed here']:3}  from other feeds {from_others:3}")
            continue
        print(f"\n{run.name} · {rid} ({r.get('name', '')}): {in_file[rid]} stories in its file")
        print(f"  its feeds: {', '.join(sorted(feeds)) or 'none'}")
        for feed in sorted(feeds):
            c = per_feed.get(feed, Counter())
            errs = [e for e in errors if e.startswith(feed + ":") or e.startswith(feed + " ")]
            print(f"    {feed}: {dict(c) or 'nothing fetched'}" + (f"  ERROR {errs[0][len(feed) + 1:][:120]}" if errs else ""))
        print(f"  funnel: {dict(funnel)}")
        if elsewhere:
            print(f"  placed elsewhere: {dict(elsewhere.most_common(6))}")
        print(f"  placed here from other feeds: {from_others}")
        left = [it for it in own if not prefilter.drop_reason(it, country=country)
                and str(index[id(it)]) in answers and not placed.get(str(index[id(it)]))]
        for it in left[:6]:
            print(f"    left out: {it['outlet']}: {it['title'][:100]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("regions", nargs="*")
    ap.add_argument("--runs", nargs="+", type=Path, required=True)
    ap.add_argument("--thin", action="store_true", help="every region whose file has under 2 stories")
    a = ap.parse_args()
    us = any(run.name.startswith("us-") for run in a.runs)
    country = "us" if us else "ca"
    regions = {r["id"]: r for r in json.loads((ROOT / ("us" if us else "regions") / "regions.json")
                                               .read_text(encoding="utf-8"))["regions"]}
    for run in a.runs:
        if not (run / "articles.json").exists():
            print(f"\n{run}: no run there")
            continue
        trace(run, a.regions, country, regions, a.thin)


if __name__ == "__main__":
    main()
