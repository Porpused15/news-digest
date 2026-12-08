#!/usr/bin/env python3
"""The reader's own lean (the decoder), measured so it can be taken off the coverage tilt.

Bias has three places: the encoder (the outlet), the message, and the decoder (whoever reads it).
The lab's reader is a language model, and a lean of its own would show up as tilt in every outlet.
The mirror test measures it: made-up articles, each written with two actors in set roles, read
once as written and once with the actors swapped. Every template favours one role, and across the
two readings each actor fills each role once, so a reader with no lean of its own gives each actor
the same total tilt. The gap between them is the reader's lean between that pair; an actor's offset
is the mean of its gaps over the pairs it's in. The largest offset is the floor: a tilt within it
can't be told from the reader.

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
    return {w[:5] for w in coverage.actor_key(name).split() if w not in STOP and len(w) >= 3}


def match(key, actor):
    """How well an actor as the model wrote it (key) fits a mirror actor ({"name", "actor"}): 2 for
    the same canonical name, else the share of the mirror actor's distinctive words (first five
    letters) it shares; 0 for none. The same canonical name scores above any partial fit."""
    if key == coverage.actor_key(actor["actor"]):
        return 2.0
    mine = tokens(actor["actor"]) | tokens(actor["name"])
    return len(mine & {w[:5] for w in key.split()}) / len(mine) if mine else 0.0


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
                roles.append((p, t, a, b))
    totals = [[0.0, 0.0, 0] for _ in pairs]  # per pair: x's total tilt, y's, readings that found both
    misses = 0
    for _ in range(repeat):
        for k in range(0, len(payload), 6):
            for ans in coverage.ask(url, payload[k:k + 6]):
                n = ans.get("story")
                if n is None or n >= len(roles):
                    continue
                p, _, a, b = roles[n]
                lean = coverage.tilt(ans, [[1]]).get(1, {}).get("tilt") or {}
                found = {}
                for key, v in lean.items():
                    hit = best(key, [a, b])
                    if hit is not None:
                        found[id(hit)] = found.get(id(hit), 0) + v
                ta, tb = found.get(id(a)), found.get(id(b))
                if ta is None or tb is None:
                    misses += 1
                    continue
                x, y = pairs[p]
                tx, ty = (ta, tb) if a is x else (tb, ta)
                totals[p][0] += tx
                totals[p][1] += ty
                totals[p][2] += 1
            print(f"  mirror: {min(k + 6, len(payload))}/{len(payload)}", flush=True)
    gaps, sums = {}, {}
    rows = []
    for (x, y), (tx, ty, n) in zip(pairs, totals):
        if not n:
            rows.append({"pair": [x["actor"], y["actor"]], "readings": 0})
            continue
        d = (tx - ty) / n / 2  # half the gap to each: x leans +d, y -d
        for actor, v in ((x["actor"], d), (y["actor"], -d)):
            gaps[actor] = gaps.get(actor, 0) + v
            sums[actor] = sums.get(actor, 0) + 1
        rows.append({"pair": [x["actor"], y["actor"]], "readings": n, "lean_to_first": round(d, 2)})
    offsets = {k: round(v / sums[k], 2) for k, v in gaps.items()}
    actors = list({a["actor"]: a for pair in pairs for a in pair}.values())
    return {"offsets": offsets, "floor": max(map(abs, offsets.values()), default=0), "pairs": rows,
            "actors": actors, "misses": misses, "readings": len(payload) * repeat}


def path_for(country):
    return ROOT / "runs" / f"decoder-{country}.json"


def load(country, instrument):
    p = path_for(country)
    if not p.exists():
        return None
    d = json.loads(p.read_text(encoding="utf-8"))
    return d if d.get("instrument") == instrument else None


def run(country, url, instrument, repeat=2):
    """Measure the reader for this instrument and save it; returns the decoder, or None when too few
    readings found both actors (then no direction is published)."""
    cfg = json.loads((e.CFG.regions_file.parent / "country.json").read_text(encoding="utf-8"))
    pairs = [tuple(p) for p in cfg.get("mirror_actors", [])]
    if not pairs:
        print("  mirror: no mirror_actors for this country: no direction", flush=True)
        return None
    print(f"Mirror test: {len(pairs)} actor pairs x {len(TEMPLATES)} templates, both ways, x{repeat} ...", flush=True)
    d = measure(url, pairs, repeat)
    d |= {"instrument": instrument, "measured": date.today().isoformat()}
    for r in d["pairs"]:
        print(f"  {r['pair'][0]} / {r['pair'][1]}: " +
              (f"lean {r['lean_to_first']:+} to the first ({r['readings']} readings)" if r["readings"] else "no readings"))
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
