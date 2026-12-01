#!/usr/bin/env python3
"""Turn a test run into an edition for the Editions app (test data only).

Edition files (read by android/editions):
  editions/index.json            {"dates": [newest first]}
  editions/regions.json          provinces and regions the app offers
  editions/<date>/<lang>/<id>.json   one level's stories in one summary language (en, fr):
                                 id = international | canada | a province code in lower case
                                 (on, qc, ...) | a region id (toronto, ...)
The full format and the rules for publishing it: docs/editions.md.
Each <id>.json: {"format": 4, "date", "edition": id, "name", "scanned", "topic_order",
"test", "stories": [{topic, headline, summary, articles: [{outlet, author, title, link, angle,
also_in, image, image_credit}]}]}. A level with no stories still gets a file (stories: []);
a missing file means that level wasn't published for the day. Publish the day's files before
index.json, so a reader never sees a date whose files aren't up yet.

The test fixtures are the friend's four levels, so they map to one edition:
International -> international, National -> canada, Ontario -> on, Greater Toronto Area -> toronto.

    python3 compare/make_edition.py --results compare/out/local_results.json \\
        --variant qwen-write-qwen-select-batch40-perlevel
    python3 compare/make_edition.py --digest digests/2026-11-30.json     # a Gemini digest, for app testing
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "editions"
LEVEL_FILE = {"International": ("international", "International"), "National": ("canada", "Canada"),
              "Ontario": ("on", "Ontario"), "Greater Toronto Area": ("toronto", "Greater Toronto Area")}
PROVINCES = {"NL": "Newfoundland and Labrador", "PE": "Prince Edward Island", "NS": "Nova Scotia",
             "NB": "New Brunswick", "QC": "Quebec", "ON": "Ontario", "MB": "Manitoba", "SK": "Saskatchewan",
             "AB": "Alberta", "BC": "British Columbia", "YT": "Yukon", "NT": "Northwest Territories",
             "NU": "Nunavut"}
TOPICS = ["Federal politics", "Ontario politics", "Toronto & GTA politics", "Economy & trade", "Housing",
          "Transit & transportation", "Health", "Education", "Justice & policing", "Environment & energy",
          "Labour", "Indigenous affairs", "Other public interest"]


def write_regions():
    regions = json.loads((ROOT / "regions" / "regions.json").read_text(encoding="utf-8"))["regions"]
    count = {p: sum(p in r["provinces"] for r in regions) for p in PROVINCES}
    data = {
        "provinces": [{"code": c, "name": n} for c, n in PROVINCES.items()],
        # whole_province: the province's only region (PEI, the territories): no separate region tab
        "regions": [{"id": r["id"], "name": r["name"], "short": r["short"], "provinces": r["provinces"],
                     "whole_province": len(r["provinces"]) == 1 and count[r["provinces"][0]] == 1}
                    for r in regions],
    }
    (OUT / "regions.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def write_edition(date, stories, scanned, test_note, lang="en"):
    """stories: [{level, topic, headline, summary, articles: [...]}] in significance order."""
    day = OUT / date / lang
    day.mkdir(parents=True, exist_ok=True)
    for f in day.glob("*.json"):
        f.unlink()
    # every level gets a file, empty or not: a missing file then means "not published"
    by_file = {v: [] for v in LEVEL_FILE.values()}
    for st in stories:
        fid, name = LEVEL_FILE.get(st.get("level"), LEVEL_FILE["National"])
        by_file.setdefault((fid, name), []).append(
            {k: st[k] for k in ("topic", "headline", "summary", "articles")})
    for (fid, name), sts in by_file.items():
        doc = {"format": 4, "date": date, "edition": fid, "name": name, "scanned": scanned,
               "topic_order": TOPICS, "test": test_note, "stories": sts}
        (day / f"{fid}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    dates = sorted((p.name for p in OUT.iterdir() if p.is_dir()), reverse=True)
    (OUT / "index.json").write_text(json.dumps({"dates": dates}, indent=1), encoding="utf-8")
    print(f"editions/{date}/{lang}: " + ", ".join(f"{fid} {len(s)}" for (fid, _), s in by_file.items()))


def article(it, angle=""):
    return {"outlet": it["outlet"], "author": it.get("author", ""), "title": it["title"], "link": it["link"],
            "angle": angle, "also_in": it.get("also_in", []), "image": it.get("image", ""),
            "image_credit": it.get("image_credit", "")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results")
    ap.add_argument("--variant")
    ap.add_argument("--input", default=str(ROOT / "compare" / "fixtures" / "2026-11-24.json"))
    ap.add_argument("--date", default="2026-11-24")
    ap.add_argument("--digest", help="a digests/<date>.json (format 3) instead of a test result")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    write_regions()

    if a.digest:
        d = json.loads(Path(a.digest).read_text(encoding="utf-8"))
        write_edition(d["date"], d["stories"], d.get("scanned", 0), "Gemini digest, converted for testing")
        return
    if not (a.results and a.variant):
        sys.exit("--results and --variant, or --digest")
    items = json.loads(Path(a.input).read_text(encoding="utf-8"))["items"]
    run = json.loads(Path(a.results).read_text(encoding="utf-8"))[a.variant]
    stories = []
    for st in run["stories"]:
        if not st.get("headline"):
            continue  # not written
        notes = {int(k): v for k, v in (st.get("notes") or {}).items()}
        stories.append({"level": st.get("level"), "topic": st.get("topic") or "Other public interest",
                        "headline": st["headline"], "summary": st.get("summary", ""),
                        "articles": [article(items[i], notes.get(i, "")) for i in st["ids"]]})
    write_edition(a.date, stories, len(items), f"Test run: {a.variant} on the {a.date} articles")


if __name__ == "__main__":
    main()
