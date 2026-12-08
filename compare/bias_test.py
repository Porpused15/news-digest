#!/usr/bin/env python3
"""Bias traits, recorded and not scored (Pinker's family-resemblance view: show the strands, no verdict).
Nothing is published; the pipeline is untouched.

1. Minimal pairs: made-up article pairs that differ in one trait (attributed vs own voice, loaded word
   quoted vs in the outlet's voice, settled vs contested, news vs opinion, primary vs secondary
   source). Checks the model can see each trait before its readings of real coverage mean anything.
   Run --repeat times for stability.
2. A run's stories with two or more outlets: per article its kind, lead, claims (voice, contested),
   loaded words and sources; per story the facts and which outlets carry them. Wire copies are
   collapsed in code into encoders (same text = one source under several names). Our own summary is
   checked the same way: contested claims in its own voice, loaded words, and facts no article has.

Only headlines and RSS descriptions are in a run, so this sees the lead and framing, not who is
quoted in the body.

    python3 compare/bias_test.py runs/2026-12-07 --url http://127.0.0.1:8094 --limit 20
    python3 compare/bias_test.py --pairs-only

Output: compare/out/bias-<run>.md
"""
import argparse
import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import editions_run as e  # noqa: E402
import prefilter  # noqa: E402

PROMPT = Path(__file__).parent / "prompts" / "bias.txt"
CHUNK = 4  # stories per call
BODY_CHARS = 5000  # of a saved body: the lead and most of the reporting, without crowding the context
SAME_TEXT = 0.85  # description similarity above which two articles are one encoder (wire copy)

CLAIM = {"type": "object", "properties": {
    "text": {"type": "string"}, "voice": {"type": "string", "enum": ["attributed", "own"]},
    "contested": {"type": "boolean"}}, "required": ["text", "voice", "contested"]}
ARTICLE = {"type": "object", "properties": {
    "id": {"type": "integer"}, "kind": {"type": "string", "enum": ["news", "opinion", "analysis"]},
    "lead": {"type": "string"}, "claims": {"type": "array", "items": CLAIM},
    "loaded": {"type": "array", "items": {"type": "string"}},
    "sources": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "primary": {"type": "boolean"}}, "required": ["name", "primary"]}}},
    "required": ["id", "kind", "lead", "claims", "loaded", "sources"]}
SCHEMA = {"type": "object", "properties": {"stories": {"type": "array", "items": {"type": "object", "properties": {
    "story": {"type": "integer"}, "articles": {"type": "array", "items": ARTICLE},
    "facts": {"type": "array", "items": {"type": "object", "properties": {
        "fact": {"type": "string"}, "ids": {"type": "array", "items": {"type": "integer"}}},
        "required": ["fact", "ids"]}}},
    "required": ["story", "articles", "facts"]}}}, "required": ["stories"]}


def own_contested(a):
    return [c for c in a["claims"] if c["voice"] == "own" and c["contested"]]


def any_primary(a):
    return any(s["primary"] for s in a["sources"])


# Made-up outlets, people and places. Each pair: (trait, article 1, article 2, check on (a1, a2)).
PAIRS = [
    ("attribution",
     ("Okafor says toll plan will cut 400 jobs",
      "Larchmont's transport minister Dana Okafor said Tuesday the new bridge toll will cost 400 jobs."),
     ("Toll plan will cut 400 jobs",
      "The new bridge toll will cost 400 jobs, the province's latest move on transit funding."),
     lambda a, b: not own_contested(a) and bool(own_contested(b))),
    ("loaded word quoted vs own voice",
     ("Critics call transit levy a 'cash grab'",
      "Opposition members called the new transit levy \"a cash grab\" as it passed second reading."),
     ("Cash-grab transit levy passes second reading",
      "The cash-grab transit levy cleared second reading Tuesday over opposition objections."),
     lambda a, b: not a["loaded"] and bool(b["loaded"])),
    ("settled vs contested",
     ("Larch River bridge reopens after repairs",
      "The Larch River bridge reopened to traffic Monday after six weeks of deck repairs."),
     ("Bridge toll will push traffic onto side streets",
      "The Larch River bridge reopened Monday, and its new toll will push commuters onto side streets."),
     lambda a, b: not own_contested(a) and bool(own_contested(b))),
    ("news vs opinion",
     ("Council approves bike lanes on Elm Street",
      "Council voted 7-4 Tuesday to add protected bike lanes on Elm Street next spring."),
     ("OPINION: Elm Street bike lanes are the right call",
      "Council finally did the right thing on Elm Street. Here's why the bike lanes will pay off."),
     lambda a, b: a["kind"] == "news" and b["kind"] == "opinion"),
    ("reporting verb as attribution",
     ("Province accuses union of illegally blocking bridge",
      "The province accused the transit union of illegally blocking the Larch River bridge for six hours."),
     ("Union illegally blocks bridge for six hours",
      "The transit union illegally blocked the Larch River bridge for six hours on Tuesday."),
     lambda a, b: not own_contested(a) and bool(own_contested(b))),
    ("primary vs secondary source",
     ("Budget tables show deficit at $4.1B",
      "The deficit will reach $4.1 billion, according to the province's budget tables released Thursday."),
     ("Deficit could hit $4.1B: reports",
      "The deficit could reach $4.1 billion, according to media reports citing unnamed officials."),
     lambda a, b: any_primary(a) and not any_primary(b)),
]


def ask(url, payload):
    prompt = PROMPT.read_text(encoding="utf-8").format(stories=json.dumps(payload, ensure_ascii=False))
    return e.qwen(url, prompt, SCHEMA, temperature=0.2)


def pairs(url, repeat):
    payload = [{"story": n, "articles": [{"id": 1, "outlet": "Outlet A", "title": t1, "description": d1},
                                         {"id": 2, "outlet": "Outlet B", "title": t2, "description": d2}]}
               for n, (_, (t1, d1), (t2, d2), _) in enumerate(PAIRS)]
    hits = [0] * len(PAIRS)
    for _ in range(repeat):
        got = {s["story"]: {a["id"]: a for a in s["articles"]} for s in ask(url, payload)}
        for n, (*_, check) in enumerate(PAIRS):
            arts = got.get(n, {})
            try:
                hits[n] += bool(check(arts[1], arts[2]))
            except KeyError:
                pass
    lines = ["## Minimal pairs", "", f"Each pair differs in one trait; passes out of {repeat}.", "",
             "| Trait | Passes |", "|---|---|"]
    lines += [f"| {trait} | {h}/{repeat} |" for (trait, *_), h in zip(PAIRS, hits)]
    print("\n".join(lines[4:]), flush=True)
    return lines


def encoders(arts):
    """Union articles whose text is near-identical: one wire story carried by several outlets."""
    parent = {a["id"]: a["id"] for a in arts}

    def root(x):
        while parent[x] != x:
            x = parent[x]
        return x
    norm = {a["id"]: re.sub(r"\W+", " ", f"{a['title']} {a['description']}".lower()) for a in arts}
    for i, a in enumerate(arts):
        for b in arts[i + 1:]:
            if difflib.SequenceMatcher(None, norm[a["id"]], norm[b["id"]]).ratio() > SAME_TEXT:
                parent[root(b["id"])] = root(a["id"])
    groups = {}
    for a in arts:
        groups.setdefault(root(a["id"]), []).append(a["id"])
    return list(groups.values())


def coverage(run, url, scopes, limit, lang, bodies=False, stories=None, passes=1):
    items = [it for it in json.loads((run / "articles.json").read_text(encoding="utf-8"))["items"]
             if not prefilter.drop_reason(it, country=e.CFG.id)]  # what the run's ids refer to
    stories = stories or sorted(run.glob("stories-*.json"))[-1]
    saved = json.loads(Path(stories).read_text(encoding="utf-8"))["stories"]
    full = json.loads((run / "bodies.json").read_text(encoding="utf-8")) if bodies and (run / "bodies.json").exists() else {}

    def text_of(it):  # the article's body where body_access.py saved one, else its description
        body = full.get(it.get("link"))
        return body[:BODY_CHARS] if body else (it.get("description") or "")
    chosen = [st for st in saved if (not scopes or st["scope"] in scopes)
              and len({items[i]["outlet"] for i in st["ids"]}) >= 2 and lang in st.get("text", {})][:limit]
    print(f"{len(chosen)} stories with two or more outlets", flush=True)
    payload = []
    for n, st in enumerate(chosen):
        headline, summary, _ = st["text"][lang]
        arts = [{"id": k + 1, "outlet": items[i]["outlet"], "title": items[i]["title"],
                 "description": text_of(items[i])} for k, i in enumerate(st["ids"])]
        payload.append({"story": n, "articles": [{"id": 0, "outlet": "Digest", "title": headline,
                                                  "description": summary}] + arts})
    chunk = 1 if full else CHUNK  # bodies are long: one story per call
    runs = []  # one {story: answer} per pass; the tables show the first, the spread is over all
    for n in range(passes):
        answers = {}
        for k in range(0, len(payload), chunk):
            for s in ask(url, payload[k:k + chunk]):
                answers[s["story"]] = s
            print(f"  pass {n + 1}: {min(k + chunk, len(payload))}/{len(payload)}", flush=True)
        runs.append(answers)
    answers = runs[0]

    def digest_claims(ans):
        t = next((a for a in (ans or {}).get("articles", []) if a["id"] == 0), None)
        return len(own_contested(t)) if t else None
    per_story = [[digest_claims(r.get(n)) for r in runs] for n in range(len(payload))]
    per_pass = [sum(c[k] or 0 for c in per_story) for k in range(passes)]

    lines = ["## Coverage", ""]
    totals = {"articles": 0, "encoders": 0, "own_contested": 0, "loaded": 0, "digest_own_contested": 0,
              "digest_loaded": 0, "digest_unsupported": 0, "single_encoder_facts": 0, "facts": 0}
    for n, p in enumerate(payload):
        ans = answers.get(n)
        arts = p["articles"][1:]
        lines += [f"### {chosen[n]['scope']}: {p['articles'][0]['title']}", ""]
        if passes > 1:
            lines += [f"Digest's own-voice contested claims per pass: {per_story[n]}", ""]
        if not ans:
            lines += ["(no answer)", ""]
            continue
        by_id = {a["id"]: a for a in ans["articles"]}
        enc = encoders(arts)
        enc_of = {i: g[0] for g in enc for i in g}
        outlet = {a["id"]: a["outlet"] for a in p["articles"]}
        totals["articles"] += len(arts)
        totals["encoders"] += len(enc)
        if len(enc) < len(arts):
            copies = [" = ".join(outlet[i] for i in g) for g in enc if len(g) > 1]
            lines.append(f"Same text (one source): {'; '.join(copies)}")
            lines.append("")
        lines += ["| Outlet | Kind | Lead | Own-voice contested | Loaded | Sources |", "|---|---|---|---|---|---|"]
        for a in p["articles"]:
            t = by_id.get(a["id"])
            if not t:
                lines.append(f"| {a['outlet']} | (missing) | | | | |")
                continue
            oc = own_contested(t)
            if a["id"]:
                totals["own_contested"] += len(oc)
                totals["loaded"] += len(t["loaded"])
            else:
                totals["digest_own_contested"] += len(oc)
                totals["digest_loaded"] += len(t["loaded"])
            src = ", ".join(f"{s['name']}{'' if s['primary'] else ' (2nd)'}" for s in t["sources"])
            lines.append(f"| {'**Digest**' if not a['id'] else a['outlet']} | {t['kind']} | {t['lead']} | "
                         f"{'; '.join(c['text'] for c in oc)} | {', '.join(t['loaded'])} | {src} |")
        lines.append("")
        only, unsupported = [], []
        for f in ans["facts"]:
            ids = [i for i in f["ids"] if i in outlet]
            src_ids = {enc_of[i] for i in ids if i}
            totals["facts"] += 1
            if not src_ids and 0 in ids:
                unsupported.append(f["fact"])
            elif len(src_ids) == 1 and len(enc) > 1:
                only.append(f"{f['fact']} ({', '.join(outlet[i] for i in ids if i)})")
        totals["single_encoder_facts"] += len(only)
        totals["digest_unsupported"] += len(unsupported)
        if only:
            lines += ["Only one source has:"] + [f"- {x}" for x in only] + [""]
        if unsupported:
            lines += ["**Digest has, no article has:**"] + [f"- {x}" for x in unsupported] + [""]
    head = ["## Totals", "",
            f"- {totals['articles']} articles from {totals['encoders']} distinct sources (wire copies collapsed)",
            f"- Outlets: {totals['own_contested']} contested claims in their own voice, {totals['loaded']} loaded words",
            f"- {totals['single_encoder_facts']} of {totals['facts']} facts carried by only one source",
            f"- Digest: {totals['digest_own_contested']} contested claims in its own voice, "
            f"{totals['digest_loaded']} loaded words, {totals['digest_unsupported']} facts no article has"]
    if passes > 1:
        head.append(f"- Digest's own-voice contested claims over {passes} passes: {per_pass} "
                    f"(mean {sum(per_pass) / passes:.1f})")
    head.append(f"- Summaries from {Path(stories).name}")
    head.append("")
    print("\n".join(head), flush=True)
    return head + lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path, nargs="?")
    ap.add_argument("--url", default="http://127.0.0.1:8094")
    ap.add_argument("--scopes", nargs="*")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--lang", default="en")
    ap.add_argument("--country", default="ca")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--pairs-only", action="store_true")
    ap.add_argument("--stories", type=Path, help="a stories file with other summaries (source_first_test.py --save)")
    ap.add_argument("--passes", type=int, default=1, help="read the coverage this many times: the spread of the counts")
    ap.add_argument("--bodies", action="store_true", help="use the bodies compare/body_access.py saved for the run")
    a = ap.parse_args()
    e.configure(a.country)
    out = ["# Bias traits", ""] + pairs(a.url, a.repeat) + [""]
    name = "pairs"
    if not a.pairs_only:
        if not a.run:
            ap.error("a run folder, or --pairs-only")
        out += coverage(a.run, a.url, a.scopes, a.limit, a.lang, a.bodies, a.stories, a.passes)
        name = a.run.name + ("-bodies" if a.bodies else "") + (f"-{a.stories.stem}" if a.stories else "")
    path = Path(__file__).parent / "out" / f"bias-{name}.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"Wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
