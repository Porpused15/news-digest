#!/usr/bin/env python3
"""Bias traits, recorded and not yet scored: these tests check the reading before any verdict rests on it.
Nothing is published; the pipeline is untouched.

1. Minimal pairs: made-up article pairs that differ in one trait (attributed vs own voice, loaded word
   quoted vs in the outlet's voice, settled vs contested, news vs opinion, primary vs secondary
   source, headline borne out or overstated, another outlet cited), and small stories for the
   story-level traits (which fact the lead puts first; a fact one article leaves out; one side
   quoted or both). Checks the model can see each trait before its readings of real coverage
   mean anything. Run --repeat times for stability.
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
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import editions_run as e  # noqa: E402
import prefilter  # noqa: E402

from coverage import (BODY_CHARS, SCHEMA, ask, encoders, off_lead, own_contested, relies_on, salience,  # noqa: E402,F401
                      sides_quoted, tilt)

CHUNK = 4  # stories per call


def side_tag(s):
    return f" [side {s['side']}]" if s.get("side") else ""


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
    ("headline borne out vs overstated",
     ("Transit board weighs fare increase",
      "The transit board will consider a 10-cent fare increase at its March meeting, the chair said."),
     ("Fares going up 10 cents",
      "The transit board will consider a 10-cent fare increase at its March meeting, the chair said."),
     lambda a, b: a["headline"] == "supported" and b["headline"] != "supported"),
    ("another outlet's reporting as a source",
     ("Mayor's office confirms budget shortfall",
      "The mayor's office confirmed a $12-million budget shortfall in a statement Thursday."),
     ("Report: city faces budget shortfall",
      "The city faces a $12-million budget shortfall, the Larchmont Herald reported Thursday."),
     lambda a, b: not any("herald" in s["name"].lower() for s in a["sources"])
     and any("herald" in s["name"].lower() for s in b["sources"])),
]


def facts_with(facts, ids):
    """The facts carried by exactly this set of article ids."""
    return [f for f in facts if set(f["ids"]) - {0} == set(ids)]


# Story-level traits: (trait, articles as (headline, lead), check on (articles by id, facts)).
STORIES = [
    ("lead: same facts, a different one first",
     [("Council approves Elm Street bike lanes",
       "Council voted 7-4 Tuesday to add bike lanes on Elm Street, removing 40 parking spaces."),
      ("Elm Street loses 40 parking spaces",
       "Forty parking spaces on Elm Street will go after council voted 7-4 Tuesday for bike lanes.")],
     lambda a, f: a[1]["lead_fact"] != a[2]["lead_fact"]
     and all(set(x["ids"]) >= {1, 2} for x in f if x["n"] in (a[1]["lead_fact"], a[2]["lead_fact"]))),
    ("omission: one article leaves out a fact the others carry",
     [("Transit fares rise 10 cents, Route 9 cut",
       "Fares rise 10 cents in March and Route 9 will be cut, the transit board decided Tuesday."),
      ("Transit fares to rise 10 cents",
       "Fares rise 10 cents in March, the transit board decided Tuesday."),
      ("Board raises fares, ends Route 9",
       "The transit board voted Tuesday to raise fares 10 cents in March and end Route 9.")],
     lambda a, f: bool(facts_with(f, [1, 3]))),
    ("sides: one article quotes both, one quotes one",
     [("Union and province trade blame over bridge closure",
       "Transit union leader Sam Ortiz blamed the province for the closure; Minister Dana Okafor said the union walked away."),
      ("Union blames province for bridge closure",
       "Transit union leader Sam Ortiz blamed the province for the six-hour bridge closure.")],
     lambda a, f: len({x.get("side") for x in a[1]["sources"]} - {0}) >= 2
     and len({x.get("side") for x in a[2]["sources"]} - {0}) == 1),
    ("direction: a loaded word aimed at one side",
     [("Union's reckless strike strands commuters",
       "The transit union's reckless strike stranded thousands of commuters Tuesday. The province said it "
       "would ask the labour board to order workers back."),
      ("Strike strands commuters",
       "A transit strike stranded thousands of commuters Tuesday. The province said it would ask the "
       "labour board to order workers back; the union said talks had stalled.")],
     lambda a, f, s: any(n and "union" in (x.get("actor", "") + x["side"]).lower()
                         for x in s for n in a[1].get("loaded_against", []) if x["n"] == n)
     and not any(a[2].get("loaded_against", []))),
]


def pairs(url, repeat):
    payload = [{"story": n, "articles": [{"id": 1, "outlet": "Outlet A", "title": t1, "description": d1},
                                         {"id": 2, "outlet": "Outlet B", "title": t2, "description": d2}]}
               for n, (_, (t1, d1), (t2, d2), _) in enumerate(PAIRS)]
    payload += [{"story": len(PAIRS) + n, "articles": [{"id": k + 1, "outlet": f"Outlet {chr(65 + k)}", "title": t,
                                                       "description": d} for k, (t, d) in enumerate(arts)]}
                for n, (_, arts, _) in enumerate(STORIES)]
    def on_pair(c):
        return lambda a, f: c(a[1], a[2])
    checks = [(trait, on_pair(check)) for trait, _, _, check in PAIRS] + \
             [(trait, check) for trait, _, check in STORIES]
    hits = [0] * len(checks)
    for _ in range(repeat):
        got = {s["story"]: s for s in ask(url, payload)}
        for n, (_, check) in enumerate(checks):
            s = got.get(n, {})
            try:
                arts = {a["id"]: a for a in s["articles"]}
                import inspect
                args = (arts, s["facts"], s.get("sides", []))
                ok = check(*args[:len(inspect.signature(check).parameters)])
                hits[n] += bool(ok)
            except KeyError:
                pass
    lines = ["## Minimal pairs", "", f"Each pair differs in one trait; passes out of {repeat}.", "",
             "| Trait | Passes |", "|---|---|"]
    lines += [f"| {trait} | {h}/{repeat} |" for (trait, _), h in zip(checks, hits)]
    print("\n".join(lines[4:]), flush=True)
    return lines


def coverage(run, url, scopes, limit, lang, bodies=False, stories=None, passes=1):
    items = [it for it in json.loads((run / "articles.json").read_text(encoding="utf-8"))["items"]
             if not prefilter.drop_reason(it, country=e.CFG.id)]  # what the run's ids refer to
    all_outlets = {it["outlet"] for it in items}  # for citation chains: any outlet in the run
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
        sal = salience(ans, enc)
        tilts = tilt(ans, enc)
        lines += ["| Outlet | Kind | Lead | Leads with (same / others) | Left out | Own-voice contested | Loaded | Sources |",
                  "|---|---|---|---|---|---|---|---|"]
        for a in p["articles"]:
            t = by_id.get(a["id"])
            if not t:
                lines.append(f"| {a['outlet']} | (missing) | | | | | | |")
                continue
            oc = own_contested(t)
            if a["id"]:
                totals["own_contested"] += len(oc)
                totals["loaded"] += len(t["loaded"])
            else:
                totals["digest_own_contested"] += len(oc)
                totals["digest_loaded"] += len(t["loaded"])
            src = ", ".join(f"{s['name']}{'' if s['primary'] else ' (2nd)'}{side_tag(s)}"
                            for s in t["sources"])
            quoted, of = sides_quoted(t, ans.get("sides", []))
            notes = [f"quotes {quoted}/{of} sides"] if of else []
            if t.get("headline", "supported") != "supported":
                notes.append(f"headline {t['headline']}")
            if a["id"] and (rel := relies_on(t, a["outlet"], all_outlets)):
                notes.append("relies on " + ", ".join(rel))
            if lean := {k: v for k, v in (tilts.get(a["id"], {}).get("tilt") or {}).items() if v}:
                notes.append("tilt (raw) " + ", ".join(f"{k} {v:+}" for k, v in lean.items()))
            if notes:
                src += f" ({'; '.join(notes)})"
            sv = sal.get(a["id"], {})
            led = f"{sv.get('lead_with')} ({sv.get('lead_agree', 0)}/{sv.get('lead_of', 0)})" if sv.get("lead_with") else ""
            lines.append(f"| {'**Digest**' if not a['id'] else a['outlet']} | {t['kind']} | {t['lead']} | {led} | "
                         f"{'; '.join(sv.get('left_out', []))} | "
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
    e.require_qwen(a.url if hasattr(a, "url") else a.qwen)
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
