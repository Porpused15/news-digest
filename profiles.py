#!/usr/bin/env python3
"""Outlet profiles: each outlet's coverage traits added up over the lab's recent days. Bias belongs
to the encoder (the outlet), not to one article.

Bias is a family-resemblance category (Pinker, Rationality, ch. 3): no trait defines it, but
overlapping traits run through its members, each present to a degree. Such a category still has a
verdict: each trait weighted by how diagnostic it is, summed, a member above a threshold, and the
higher the sum the clearer the case. The weights aren't set by hand; they're learned from labelled
examples, and traits that interact (a loaded word means one thing in news, another in opinion) need
more than a plain sum. We have no labelled examples yet and the trait reader isn't validated
(compare/bias_test.py), so a profile is the traits' rates side by side, with no verdict:

- own-voice contested claims and loaded words per 1,000 words read;
- sources per article and the share of them that are primary (a document, data, the person or body
  speaking for itself);
- facts per article that no other source in the story carried (what it adds, or what the others left out);
- framing as salience: how far its leads are from the field (1 minus the share of the story's other
  sources leading with the same fact; stories with at least two other sources only);
- omission: the share of shared facts (carried by at least two other sources) it left out. A lead
  read leaves out most of them by length alone, so only body reads say much here;
- sides: the share of a story's sides it quotes, in stories where at least two parties disagree (a
  court ruling or a weather report has nothing to be one-sided about); body reads say most here;
- headlines its own text doesn't bear out (overstated or contradicted); body reads only, really:
  a lead read compares the headline with its own first sentence;
- citation chains: the share of its articles that cite another outlet's reporting as a source;
- direction (tilt): per actor it covered as a side in three or more stories, its mean lean toward
  that actor relative to the other sources in each story, and how consistently it runs that way.
  Relative to the field, the reader's own lean (decoder.py) cancels out; that bias belongs to the
  encoder comes from here: an outlet's lean that runs one way story after story;

An outlet is who wrote the words: wire copy (The Canadian Press, AP, Reuters...) counts for the
wire service wherever it ran, and copies of one text with no wire byline are left out (no one to
credit). Only rows read with the latest instrument (coverage prompt and model) are added up: a
changed reader would otherwise be mixed with the old one.

News, opinion and analysis are kept apart (taking a side is an opinion piece's job), and so are
articles read from full bodies and from feed leads only: a lead is a few dozen words chosen to
hook, so its rates per 1,000 words aren't comparable with a whole article's. The rows come
from lab_run.py (runs/<date>/lab-traits.json, one per article it read).

    python3 profiles.py --country ca [--days 28]
"""
import argparse
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MIN_ARTICLES = 10  # fewer: listed, but marked as too few to compare


def rows(country, days, today=None):
    today = today or date.today()
    first = (today - timedelta(days=days)).isoformat()
    prefix = "us-" if country == "us" else ""
    out = []
    for f in sorted((ROOT / "runs").glob(f"{prefix}20*/lab-traits.json")):
        day = f.parent.name.removeprefix("us-")
        if (country == "us") != f.parent.name.startswith("us-") or day < first:
            continue
        out += json.loads(f.read_text(encoding="utf-8"))["articles"]
    return out


def latest_instrument(rs):
    return max(rs, key=lambda r: r["date"]).get("instrument") if rs else None


def mean(xs):
    return round(sum(xs) / len(xs), 2) if xs else None


def direction(g, least=3):
    """Per actor, over the stories it was a side in (at least `least`): the mean lean relative to the
    other sources in each story; consistency, the share of those stories leaning the same way as
    the mean; and own_mean, its own lean with the reader's taken off (decoder.py), which also shows
    a lean the whole field shares. A lean that only ever runs one way comes out near 1; careless or mixed near 0.5."""
    by_actor, own = defaultdict(list), defaultdict(list)
    for r in g:
        for k, v in (r.get("tilt_rel") or {}).items():
            by_actor[k].append(v)
        for k, v in (r.get("tilt") or {}).items():
            own[k].append(v)
    out = {}
    for k, vs in by_actor.items():
        if len(vs) < least:
            continue
        m = sum(vs) / len(vs)
        signed = [v for v in vs if v]
        same = sum((v > 0) == (m > 0) for v in signed) / len(signed) if signed and m else None
        out[k] = {"mean": round(m, 2), "stories": len(vs), "consistency": round(same, 2) if same is not None else None,
                  "own_mean": round(sum(own[k]) / len(own[k]), 2) if own[k] else None}
    return dict(sorted(out.items(), key=lambda kv: -abs(kv[1]["mean"])))


def profile(rs, days):
    inst = latest_instrument(rs)
    groups = defaultdict(list)
    for r in rs:
        if r.get("instrument") != inst or r.get("unattributed_copy"):
            continue
        groups[(r.get("source", r["outlet"]), r["kind"], r["read"])].append(r)
    result = []
    for (outlet, kind, read), g in groups.items():
        words = sum(r["words"] for r in g) or 1
        sources = sum(r["sources"] for r in g)
        result.append({
            "outlet": outlet, "kind": kind, "read": read, "articles": len(g), "enough": len(g) >= MIN_ARTICLES,
            "days": len({r["date"] for r in g}),
            "own_voice_claims_per_1000_words": round(1000 * sum(r["claims"] for r in g) / words, 2),
            "loaded_words_per_1000_words": round(1000 * sum(r["loaded"] for r in g) / words, 2),
            "sources_per_article": round(sources / len(g), 2),
            "primary_sources_share": round(sum(r["primary"] for r in g) / sources, 2) if sources else None,
            "facts_only_it_had_per_article": round(sum(r["only"] for r in g) / len(g), 2),
            "off_consensus_lead": mean([r["off_lead"] for r in g if r.get("off_lead") is not None]),
            "shared_facts_left_out_share": (round(sum(r.get("left_out", 0) for r in g) / shared, 2)
                                            if (shared := sum(r.get("shared", 0) for r in g)) else None),
            "sides_quoted_share": mean([r["sides_quoted"] / r["sides_of"] for r in g if r.get("sides_of", 0) >= 2]),
            "headlines_overstated_or_contradicted": mean([float(r.get("headline_off", False)) for r in g]),
            "resting_on_other_outlets": mean([float(r.get("relies", False)) for r in g]),
            "tilt": direction(g),
        })
    return sorted(result, key=lambda p: (p["read"] != "body", p["kind"] != "news", -p["articles"], p["outlet"]))


def write(country, out_dir, days=28, today=None):
    rs = rows(country, days, today)
    doc = {"days": days, "through": (today or date.today()).isoformat(), "articles": len(rs),
           "instrument": latest_instrument(rs),
           "outlets": profile(rs, days)}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "outlets.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--country", choices=["ca", "us"], default="ca")
    ap.add_argument("--days", type=int, default=28)
    a = ap.parse_args()
    rs = rows(a.country, a.days)
    print(f"Instrument: {latest_instrument(rs)}")
    ps = profile(rs, a.days)
    print(f"{'outlet':28} {'kind':8} {'read':4} {'art':>4} {'claims/1k':>9} {'loaded/1k':>9} "
          f"{'src/art':>7} {'primary':>7} {'only/art':>8} {'off-lead':>8} {'left out':>8} {'sides':>6} "
          f"{'hl off':>6} {'chain':>6}")
    for p in ps:
        print(f"{p['outlet'][:28]:28} {p['kind']:8} {p['read']:4} {p['articles']:4} "
              f"{p['own_voice_claims_per_1000_words']:9} {p['loaded_words_per_1000_words']:9} "
              f"{p['sources_per_article']:7} {str(p['primary_sources_share']):>7} "
              f"{p['facts_only_it_had_per_article']:8} {str(p['off_consensus_lead']):>8} "
              f"{str(p['shared_facts_left_out_share']):>8} {str(p['sides_quoted_share']):>6} "
              f"{str(p['headlines_overstated_or_contradicted']):>6} {str(p['resting_on_other_outlets']):>6}"
              f"{'' if p['enough'] else '  (too few)'}")
        for k, t in list(p["tilt"].items())[:3]:
            print(f"    leans {t['mean']:+.2f} toward {k[:40]} over {t['stories']} stories, consistency {t['consistency']}")


if __name__ == "__main__":
    main()
