#!/usr/bin/env python3
"""Lab test: how did a year's big Canadian stories turn out?

From Wikipedia's "<year> in Canada" (openly licensed): Qwen marks which events were open-ended (a bill,
project, trial, inquiry...), the biggest of those are picked by the length of their article, and Qwen
quotes from each article what was expected at the time and what happened. Every quote is checked
against the text; one that isn't there is flagged. The review file is for checking by hand before
anything is built on this.

    python3 research/outcomes.py --year 2016 --n 10 --qwen http://127.0.0.1:8094 --out research/outcomes/2016
    python3 research/outcomes.py --stories research/stories-2016.json --qwen http://127.0.0.1:8094 --out research/outcomes/2016
    python3 research/outcomes.py --stories research/stories-2016.json --dry-run --out /tmp/o   # fetch only, write a prompt

Needs the server in news mode (mode-news) unless --dry-run.
"""
import argparse, html, json, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
UA = "news-digest-research/1.0 (personal research)"
MONTHS = "January February March April May June July August September October November December".split()

TRIAGE = {"type": "object", "properties": {"events": {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "integer"}, "open_ended": {"type": "boolean"}, "article": {"type": "string"}, "pending": {"type": "string"}},
    "required": ["id", "open_ended", "article", "pending"]}}}, "required": ["events"]}
EXTRACT = {"type": "object", "properties": {"answer": {"type": "array", "minItems": 1, "maxItems": 1, "items": {"type": "object", "properties": {
    "expected": {"type": "string"}, "expected_by": {"type": "string"}, "outcome": {"type": "string"},
    "outcome_date": {"type": "string"}, "status": {"type": "string", "enum": ["resolved", "partly", "open", "no outcome found"]},
    "note": {"type": "string"}}, "required": ["expected", "expected_by", "outcome", "outcome_date", "status", "note"]}}},
    "required": ["answer"]}


def export(titles):
    """Wikipedia wikitext for several pages in one Special:Export call (the API rate-limits)."""
    data = urllib.parse.urlencode({"pages": "\n".join(titles), "curonly": 1, "templates": 0}).encode()
    req = urllib.request.Request("https://en.wikipedia.org/wiki/Special:Export", data, {"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        root = ET.fromstring(r.read())
    ns = root.tag.split("}")[0] + "}"
    pages = {p.find(ns + "title").text: (p.find(f".//{ns}text").text or "") for p in root.iter(ns + "page")}
    for t, x in list(pages.items()):  # follow redirects once
        m = re.match(r"#REDIRECT\s*\[\[([^\]|#]+)", x, re.I)
        if m:
            target = export([m.group(1)]).get(m.group(1).strip(), "") if m.group(1).strip() not in pages else pages[m.group(1).strip()]
            pages[t] = target
    return pages


def plain(x):
    """Wikitext to readable text: drop refs, templates, tables, files; keep link labels."""
    x = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>|<!--.*?-->", "", x, flags=re.S)
    for _ in range(6):
        x = re.sub(r"\{\{[^{}]*\}\}", "", x)
    x = re.sub(r"\{\|.*?\|\}", "", x, flags=re.S)
    x = re.sub(r"\[\[(?:File|Image|Category):[^\]]*(?:\[\[[^\]]*\]\][^\]]*)*\]\]", "", x)
    x = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", x)
    x = re.sub(r"\[https?://\S+ ([^\]]*)\]", r"\1", x)
    x = re.sub(r"'{2,}|<[^>]+>", "", x)
    return html.unescape(re.sub(r"\n{3,}", "\n\n", x)).strip()


def events(year):
    text = export([f"{year} in Canada"])[f"{year} in Canada"]
    body = text[text.find("== Events"):]
    body = body[:re.search(r"\n==[^=]", body[5:]).start() + 5] if re.search(r"\n==[^=]", body[5:]) else body
    out, month = [], ""
    for line in body.splitlines():
        h = re.match(r"===\s*(\w+)\s*===", line)
        if h: month = h.group(1); continue
        if not line.startswith("*"): continue
        raw = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", line.lstrip("* "), flags=re.S)
        links = [l.split("|")[0].strip() for l in re.findall(r"\[\[([^\]]+)\]\]", raw)]
        links = [l for l in links if not re.fullmatch(r"(%s)( \d+)?|\d{4}" % "|".join(MONTHS), l)]
        txt = plain(raw)
        d = re.match(r"((?:%s) \d+)\s*[–-]\s*" % "|".join(MONTHS), txt)
        date = f"{d.group(1)}, {year}" if d else f"{month} {year}"
        out.append({"id": len(out) + 1, "date": date, "text": txt[d.end():] if d else txt, "links": links})
    return out


def norm(s):
    return re.sub(r"\W+", " ", s).lower().strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, help="pick from Wikipedia's '<year> in Canada' (pages vary in layout; 2016, 2022, 2023 parse)")
    ap.add_argument("--stories", help="a JSON list of chosen stories instead: [{date, event, article}]")
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--qwen", default="http://127.0.0.1:8094"); ap.add_argument("--out", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if not (a.year or a.stories): ap.error("give --year or --stories")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    ev = [] if a.stories else events(a.year)
    if ev: print(f"{len(ev)} events in {a.year} in Canada")
    tri_prompt = (ROOT / "prompts/lab/outcome_triage.txt").read_text()
    ext_prompt = (ROOT / "prompts/lab/outcome_extract.txt").read_text()
    listing = lambda batch: "\n".join(json.dumps({"id": e["id"], "date": e["date"], "text": e["text"], "links": e["links"]}, ensure_ascii=False) for e in batch)
    if a.stories:  # a chosen list: each {"date", "event", "article"}; no triage
        cands = [{"date": s["date"], "text": s["event"], "article": s["article"], "pending": s.get("pending", "")} for s in json.loads(Path(a.stories).read_text())]
        arts = export([c["article"] for c in cands])
        for c in cands:
            c["article_text"] = plain(arts.get(c["article"], ""))
            if len(c["article_text"]) < 1500: print(f"  {c['article']}: article missing or too short ({len(c['article_text'])} chars)")
        if a.dry_run:
            c = cands[0]
            (out / "extract_prompt.txt").write_text(ext_prompt.format(date=c["date"], event=c["text"], title=c["article"], article=c["article_text"][:40000]))
            print(f"dry run: {sum(len(c['article_text']) >= 1500 for c in cands)} of {len(cands)} articles found; first prompt in {out}"); return
    elif a.dry_run:
        (out / "events.json").write_text(json.dumps(ev, indent=1, ensure_ascii=False))
        (out / "triage_prompt.txt").write_text(tri_prompt.format(year=a.year, events=listing(ev[:20])))
        print(f"dry run: events.json and a triage prompt in {out}"); return

    import editions_run as e
    e.require_qwen(a.qwen)
    if a.stories:
        picked = cands
    else:
        marks = {}
        for i in range(0, len(ev), 20):  # triage in batches of 20
            for m in e.qwen(a.qwen, tri_prompt.format(year=a.year, events=listing(ev[i:i + 20])), TRIAGE, temperature=0.2):
                marks[m["id"]] = m
        cands = [dict(x, **marks[x["id"]]) for x in ev if marks.get(x["id"], {}).get("open_ended") and marks[x["id"]]["article"] in x["links"]]
        print(f"{len(cands)} open-ended events with an article")
        arts = export(sorted({c["article"] for c in cands}))
        for c in cands:
            c["article_text"] = plain(arts.get(c["article"], ""))
        cands = sorted([c for c in cands if len(c["article_text"]) > 1500], key=lambda c: -len(c["article_text"]))
        seen, picked = set(), []
        for c in cands:  # one entry per article
            if c["article"] not in seen: seen.add(c["article"]); picked.append(c)
        picked = picked[:a.n]

    results = []
    for c in picked:
        art = c["article_text"][:40000]
        r = (e.qwen(a.qwen, ext_prompt.format(date=c["date"], event=c["text"], title=c["article"], article=art), EXTRACT, temperature=0.2) or [{}])[0]
        hay = norm(art + " " + c["text"])
        for k in ("expected", "outcome"):
            r[f"{k}_verified"] = (not r.get(k)) or norm(r[k]) in hay
        results.append({"date": c["date"], "event": c["text"], "article": c["article"], "pending_in_event": c["pending"],
                        "article_chars": len(c["article_text"]), **r})
        print(f"  {c['article']}: {r.get('status')}")
    (out / "outcomes.json").write_text(json.dumps({"year": a.year, "stories_file": a.stories, "events": len(ev), "open_ended": len(cands), "stories": results}, indent=1, ensure_ascii=False))

    source = (f"{len(results)} chosen stories ({a.stories})" if a.stories else
              f"{len(ev)} events on Wikipedia's page; {len(cands)} open-ended with an article; the {len(results)} with the longest articles")
    md = [f"# How the big stories turned out (lab test, check by hand)\n", source + ".\n",
          "Mark each: expectation right? outcome right? status right? Quotes marked ✗ were not found in the text.\n"]
    for r in results:
        v = lambda k: "" if r.get(f"{k}_verified", True) else " ✗"
        md += [f"## {r['article']} ({r['date']})", f"**Event:** {r['event']}", "",
               f"- **Expected** ({r.get('expected_by') or 'no holder named'}): {r.get('expected') or '—'}{v('expected')}",
               f"- **Outcome** ({r.get('outcome_date') or 'no date'}): {r.get('outcome') or '—'}{v('outcome')}",
               f"- **Status:** {r.get('status')}  ·  {r.get('note') or ''}",
               "- Check: expectation ☐ outcome ☐ status ☐", ""]
    (out / "review.md").write_text("\n".join(md))
    print(f"review.md and outcomes.json in {out}")


if __name__ == "__main__":
    main()
