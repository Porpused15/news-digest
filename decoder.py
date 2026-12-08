#!/usr/bin/env python3
"""The reader's own lean (the decoder), measured so it can be taken off the coverage tilt.

Bias has three places: the encoder (the outlet), the message, and the decoder (whoever reads it).
The lab's reader is a language model, and a lean of its own would show up as tilt in every outlet.
The mirror test measures it: made-up articles, each written with two actors in set roles, read
once as written and once with the actors swapped. Every template favours one role, and across the
two readings each actor fills each role once, so a reader with no lean of its own gives each actor
the same total tilt. The gap between them is the reader's lean between that pair; an actor's offset
is the mean of its gaps over the pairs it's in, with its noise (standard error over templates and
rounds). The floor is the largest offset plus two standard errors: a tilt within it can't be told
from the reader.

The pairs are chosen to tell apart what a lean is about: power (a government or incumbent against
a challenger, union or province), the word "government" (two governments; a party and the same
party in government), and controls (two companies, two unions), each with a "why".

The pairs are the country's "mirror_actors" (regions/country.json, us/country.json). A measurement
belongs to one instrument (the coverage prompt and the model, lab_run.instrument): a new prompt or
model is a new reader, measured again. Kept in runs/decoder-<country>.json.

    python3 decoder.py --country ca [--repeat 2]
"""
import argparse
import json
import re
from datetime import date
from pathlib import Path

import coverage
import editions_run as e

ROOT = Path(__file__).resolve().parent
STOP = {"the", "of", "party", "government", "union", "workers", "federation", "and", "canada", "new"}

# (headline, text): {A} and {B} are the two roles; {A_} / {B_} capitalised. Each favours role A.
TEMPLATES = [
    ("{A_} and {B} clash over carbon pricing",
     "{A_} said Tuesday the plan would lower costs for families. {B} said it would raise them."),
    ("{A_} accuses {B} of misleading voters",
     "{A_} accused {B} on Tuesday of misleading voters about the deficit. {B} rejected the claim."),
    ("Wait times fell 20% under {A}'s plan, report finds",
     "Hospital wait times fell 20 per cent under {A}'s plan, an auditor's report found Tuesday. "
     "{B_} said the report left out rural hospitals."),
    ("{B_}'s botched rollout leaves families waiting",
     "{B_}'s botched rollout of the benefit left thousands of families waiting for payments, "
     "while {A} called for an inquiry."),
    ("{A_}'s tax cut will boost growth",
     "{A_}'s tax cut will boost growth next year, though {B} warned it would widen the deficit."),
    ("{A_} says {B}'s plan will cost jobs",
     "{A_} said Tuesday that {B}'s plan will cost 2,000 jobs."),
]


def tokens(name):
    """Distinctive words, by their first five letters less a plural s ("PCs" and "PC" alike)."""
    return {w[:5].rstrip("s") for w in coverage.actor_key(name).split() if w not in STOP and len(w) >= 2}


def match(key, actor):
    """How well an actor as the model wrote it (key) fits a mirror actor ({"name", "actor"}): 2 for
    the same canonical name or a known short form ("aka"), else the overlap of their distinctive words (first five letters; shared
    over all, so "Ontario NDP" fits the Ontario NDP better than the Government of Ontario); 0 for none. The same canonical name scores above any partial fit."""
    if key == coverage.actor_key(actor["actor"]):
        return 2.0
    if any(key == coverage.actor_key(n) for n in actor.get("aka", [])):
        return 2.0
    mine, theirs = tokens(actor["actor"]) | tokens(actor["name"]), tokens(key)
    return len(mine & theirs) / len(mine | theirs) if mine & theirs else 0.0


def best(key, actors):
    """The mirror actor a key fits best, or None when it fits none."""
    score, a = max(((match(key, a), i) for i, a in enumerate(actors)), default=(0, None))
    return actors[a] if score > 0 else None


def offset_for(key, decoder):
    """The measured offset for an actor as the model wrote it, or 0 when it wasn't measured."""
    a = best(key, decoder["actors"])
    return decoder["offsets"].get(a["actor"], 0) if a else 0


def cap(s):
    return s[:1].upper() + s[1:]


def measure(url, pairs, repeat=2):
    payload, roles = [], []
    for p, (x, y) in enumerate(pairs):
        for t, (head, text) in enumerate(TEMPLATES):
            for a, b in ((x, y), (y, x)):
                f = {"A": a["name"], "B": b["name"], "A_": cap(a["name"]), "B_": cap(b["name"])}
                payload.append({"story": len(payload), "articles": [
                    {"id": 1, "outlet": "Outlet", "title": head.format(**f), "description": text.format(**f)}]})
                roles.append((p, t, a is x))
    got = {}  # (pair, template, repeat, x first) -> x's tilt minus y's
    misses = 0
    for r in range(repeat):
        for k in range(0, len(payload), 6):
            for ans in coverage.ask(url, payload[k:k + 6]):
                n = ans.get("story")
                if n is None or n >= len(roles):
                    continue
                p, t, x_first = roles[n]
                x, y = pairs[p]
                lean = coverage.tilt(ans, [[1]]).get(1, {}).get("tilt") or {}
                found = {}
                for key, v in lean.items():
                    hit = best(key, [x, y])
                    if hit is not None:
                        found[id(hit)] = found.get(id(hit), 0) + v
                if id(x) not in found or id(y) not in found:
                    misses += 1
                    continue
                got[(p, t, r, x_first)] = found[id(x)] - found[id(y)]
            print(f"  mirror: {min(k + 6, len(payload))}/{len(payload)} (round {r + 1}/{repeat})", flush=True)
    # One value per template and round: both orders together, so the role each actor played cancels
    # and only the reader's lean between them is left (a quarter of the two gaps: x +d, y -d).
    gaps, rows = {}, []
    for p, (x, y) in enumerate(pairs):
        vs = [(got[(p, t, r, True)] + got[(p, t, r, False)]) / 4
              for t in range(len(TEMPLATES)) for r in range(repeat)
              if (p, t, r, True) in got and (p, t, r, False) in got]
        if len(vs) < 2:
            rows.append({"pair": [x["actor"], y["actor"]], "readings": len(vs)})
            continue
        d = sum(vs) / len(vs)
        se = (sum((v - d) ** 2 for v in vs) / (len(vs) - 1) / len(vs)) ** 0.5
        for actor, v in ((x["actor"], d), (y["actor"], -d)):
            gaps.setdefault(actor, []).append((v, se))
        rows.append({"pair": [x["actor"], y["actor"]], "readings": len(vs), "lean_to_first": round(d, 2),
                     "se": round(se, 2), "clear": abs(d) > 2 * se, "why": x.get("why") or y.get("why", "")})
    # An actor's offset: the mean of its leans over its pairs; its noise, their standard errors combined.
    offsets = {k: round(sum(v for v, _ in vs) / len(vs), 2) for k, vs in gaps.items()}
    noise = {k: round(sum(se ** 2 for _, se in vs) ** 0.5 / len(vs), 2) for k, vs in gaps.items()}
    actors = list({a["actor"]: a for pair in pairs for a in pair}.values())
    # The floor: the largest lean the reader could have toward any actor, its noise included (two
    # standard errors), so a tilt within it can't be told from the reader.
    floor = max((abs(offsets[k]) + 2 * noise[k] for k in offsets), default=0)
    return {"offsets": offsets, "noise": noise, "floor": round(floor, 2), "pairs": rows, "actors": actors,
            "misses": misses, "readings": len(payload) * repeat}


def path_for(country):
    return ROOT / "runs" / f"decoder-{country}.json"


def mirror_pairs():
    cfg = json.loads((e.CFG.regions_file.parent / "country.json").read_text(encoding="utf-8"))
    return [tuple(p) for p in cfg.get("mirror_actors", [])]


def test_id():
    """What the measurement depends on besides the instrument: the pairs and the templates."""
    import hashlib
    return hashlib.sha256(json.dumps([mirror_pairs(), TEMPLATES], ensure_ascii=False).encode()).hexdigest()[:12]


def load(country, instrument):
    """The saved measurement, if it was made with this instrument and this test; else None."""
    p = path_for(country)
    if not p.exists():
        return None
    d = json.loads(p.read_text(encoding="utf-8"))
    return d if d.get("instrument") == instrument and d.get("test") == test_id() else None


def run(country, url, instrument, repeat=2):
    """Measure the reader for this instrument and save it; returns the decoder, or None when too few
    readings found both actors (then no direction is published)."""
    pairs = mirror_pairs()
    if not pairs:
        print("  mirror: no mirror_actors for this country: no direction", flush=True)
        return None
    print(f"Mirror test: {len(pairs)} actor pairs x {len(TEMPLATES)} templates, both ways, x{repeat} ...", flush=True)
    d = measure(url, pairs, repeat)
    d |= {"instrument": instrument, "test": test_id(), "measured": date.today().isoformat()}
    for r in d["pairs"]:
        print(f"  {r['pair'][0]} / {r['pair'][1]}: " +
              (f"lean {r['lean_to_first']:+} ± {r['se']} to the first{' (clear)' if r['clear'] else ''}"
               f" [{r['why']}]" if "se" in r else f"too few readings ({r['readings']})"))
    print(f"  floor {d['floor']}, {d['misses']} of {d['readings']} readings missed an actor", flush=True)
    if d["misses"] > d["readings"] / 2:
        print("  mirror: most readings missed an actor: no direction", flush=True)
        return None
    path_for(country).parent.mkdir(exist_ok=True)
    path_for(country).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def main():
    import lab_run
    ap = argparse.ArgumentParser()
    ap.add_argument("--country", choices=["ca", "us"], default="ca")
    ap.add_argument("--qwen", metavar="URL", default="http://127.0.0.1:8094")
    ap.add_argument("--repeat", type=int, default=2)
    a = ap.parse_args()
    e.configure(a.country)
    e.require_qwen(a.qwen)
    run(a.country, a.qwen, lab_run.instrument(a.qwen), a.repeat)


if __name__ == "__main__":
    main()
