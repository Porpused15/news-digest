"""Coverage traits: what each outlet's article leads with and how many others lead with the same fact
(framing), the shared facts it leaves out (omission), which of the story's sides it quotes, whether
its own body bears out its headline, the other outlets whose reporting it rests on (citation
chains), the contested claims it makes in its own voice, its loaded words and its sources, and
which facts only one source carries. These are the
graded inputs to bias, a family-resemblance category; recorded, not yet scored (why: profiles.py).
Used by the lab pipeline (lab_run.py) and the tests (compare/bias_test.py). The prompt: prompts/lab/coverage.txt."""
import difflib
import json
import re
from pathlib import Path

import editions_run as e

PROMPT = Path(__file__).resolve().parent / "prompts" / "lab" / "coverage.txt"
BODY_CHARS = 5000  # of a saved body: the lead and most of the reporting, without crowding the context
SAME_TEXT = 0.85  # text similarity above which two articles are one source (a wire copy)

CLAIM = {"type": "object", "properties": {
    "text": {"type": "string"}, "voice": {"type": "string", "enum": ["attributed", "own"]},
    "contested": {"type": "boolean"}, "favours": {"type": "integer"}, "holder": {"type": "string"}},
    "required": ["text", "voice", "contested", "favours", "holder"]}
STAKES = ["party", "authority", "expert", "affected", "other"]
ARTICLE = {"type": "object", "properties": {
    "id": {"type": "integer"}, "kind": {"type": "string", "enum": ["news", "opinion", "analysis"]},
    "lead": {"type": "string"}, "lead_fact": {"type": "integer"}, "claims": {"type": "array", "items": CLAIM},
    "loaded": {"type": "array", "items": {"type": "object", "properties": {
        "text": {"type": "string"}, "against": {"type": "integer"}}, "required": ["text", "against"]}},
    "sources": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "primary": {"type": "boolean"}, "side": {"type": "integer"},
        "role": {"type": "string"}, "stake": {"type": "string", "enum": STAKES}},
        "required": ["name", "primary", "side", "role", "stake"]}},
    "headline": {"type": "string", "enum": ["supported", "overstated", "contradicted"]}},
    "required": ["id", "kind", "lead", "lead_fact", "claims", "loaded", "sources", "headline"]}
# Sides, then facts, then articles (the grammar follows property order), so a fact's favours, an
# article's lead_fact and a source's side can name one already listed.
SCHEMA = {"type": "object", "properties": {"stories": {"type": "array", "items": {"type": "object", "properties": {
    "story": {"type": "integer"},
    "sides": {"type": "array", "items": {"type": "object", "properties": {
        "n": {"type": "integer"}, "side": {"type": "string"}, "actor": {"type": "string"}},
        "required": ["n", "side", "actor"]}},
    "facts": {"type": "array", "items": {"type": "object", "properties": {
        "n": {"type": "integer"}, "fact": {"type": "string"}, "ids": {"type": "array", "items": {"type": "integer"}},
        "favours": {"type": "integer"}}, "required": ["n", "fact", "ids", "favours"]}},
    "articles": {"type": "array", "items": ARTICLE}},
    "required": ["story", "sides", "facts", "articles"]}}}, "required": ["stories"]}


# The URL settles what the model may misread: a column under /opinion/ is opinion however it reads.
KIND_PATHS = [(re.compile(r"/(opinions?|editorials?|columnists?|columns?|commentary|letters|chroniques?|"
                          r"editoriaux|editorial|courrier-des-lecteurs)/", re.I), "opinion"),
              (re.compile(r"/(analysis|analyse|explainer)/", re.I), "analysis")]
# Wire services: their copy is theirs wherever it runs (bylines as the feeds give them).
WIRES = [(re.compile(r"canadian press|presse canadienne|\bCP\b", re.I), "The Canadian Press"),
         (re.compile(r"associated press|\bAP\b", re.I), "Associated Press"),
         (re.compile(r"reuters", re.I), "Reuters"),
         (re.compile(r"agence france-presse|\bAFP\b", re.I), "AFP"),
         (re.compile(r"bloomberg", re.I), "Bloomberg")]


def kind_by_url(link, kind):
    for rx, k in KIND_PATHS:
        if rx.search(link or ""):
            return k
    return kind


def wire_of(item):
    """The wire service that wrote an item, from its byline, or None."""
    for rx, name in WIRES:
        if rx.search(item.get("author") or ""):
            return name
    return None


def _norm(name):
    name = re.sub(r"^the\s+|\s+(news|online)$", "", (name or "").strip().lower())
    return re.sub(r"\W+", " ", name).strip()


def relies_on(article, own, outlets):
    """The other outlets (or wire services) an article cites as sources: whose reporting it rests on.
    outlets: the names of the outlets in the run. Its own outlet and wire don't count."""
    known = {_norm(o): o for o in outlets if len(_norm(o)) >= 3}
    mine = {_norm(own)} | {_norm(w) for _, w in WIRES if own == w}
    out = []
    for s in article["sources"]:
        name = s["name"]
        hit = next((w for rx, w in WIRES if rx.search(name)), None) or known.get(_norm(name)) or next(
            (o for k, o in known.items() if re.search(rf"\b{re.escape(k)}\b", _norm(name))), None)
        if hit and _norm(hit) not in mine and hit not in out:
            out.append(hit)
    return out


def sides_quoted(article, sides):
    """(the story's sides this article quotes, the story's sides): sides are parties with a stake who
    disagree. (0, 0) in a story with fewer than two: nothing there to be one-sided about."""
    ns = {s["n"] for s in sides}
    if len(ns) < 2:
        return 0, 0
    return len({s.get("side") for s in article["sources"]} & ns), len(ns)


def own_contested(a):
    return [c for c in a["claims"] if c["voice"] == "own" and c["contested"]]


def ask(url, payload):
    """One call: payload is a list of {"story": n, "articles": [{"id", "outlet", "title", "description"}]},
    our own summary as id 0 (outlet "Digest")."""
    prompt = PROMPT.read_text(encoding="utf-8").format(stories=json.dumps(payload, ensure_ascii=False))
    answer = e.qwen(url, prompt, SCHEMA, temperature=0.2)
    for st in answer:  # loaded words stay a list of words; whom each is against goes alongside
        for a in st.get("articles", []):
            words = a.get("loaded", [])
            a["loaded"] = [w["text"] if isinstance(w, dict) else w for w in words]
            a["loaded_against"] = [w.get("against", 0) if isinstance(w, dict) else 0 for w in words]
    return answer


def encoders(arts):
    """Groups of article ids whose text is near-identical: one wire story carried by several outlets."""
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


def text_of(it, bodies):
    """An article's body where one was saved (bodies: link -> text), else its feed description."""
    body = bodies.get(it.get("link"))
    return body[:BODY_CHARS] if body else (it.get("description") or "")


def payload_for(n, items, st, headline, summary, bodies):
    return {"story": n, "articles": [{"id": 0, "outlet": "Digest", "title": headline, "description": summary}] +
            [{"id": k + 1, "outlet": items[i]["outlet"], "title": items[i]["title"],
              "description": text_of(items[i], bodies)} for k, i in enumerate(st["ids"])]}


def salience(answer, groups):
    """Framing and omission, counted over independent sources (groups: wire copies are one source).
    Per payload id (0 = our Digest): the fact its headline and first sentence put first, how many of
    the other sources lead with that fact out of those whose lead is known (framing as salience: what
    goes first), and the shared facts it leaves out: facts at least two other sources carry."""
    facts = {f["n"]: f for f in answer["facts"]}
    by_id = {a["id"]: a for a in answer["articles"]}
    group_of = {aid: n for n, g in enumerate(groups) for aid in g}
    carried = {n: {group_of[x] for x in f["ids"] if x in group_of} for n, f in facts.items()}

    def lead_of(aid):
        lf = (by_id.get(aid) or {}).get("lead_fact")
        return lf if lf in facts else None
    group_lead = [next((lead_of(a) for a in g if lead_of(a) is not None), None) for g in groups]
    out = {}
    for aid in [0] + list(group_of):
        if aid not in by_id:
            continue
        mine = group_of.get(aid)  # None for the Digest: every source is another source
        others = [lf for n, lf in enumerate(group_lead) if n != mine and lf is not None]
        lf = lead_of(aid)
        has = (lambda n: aid in facts[n]["ids"]) if mine is None else (lambda n: mine in carried[n])
        out[aid] = {"lead_with": facts[lf]["fact"] if lf else None,
                    "lead_agree": others.count(lf) if lf else 0, "lead_of": len(others),
                    "shared": sum(len(c - {mine}) >= 2 for c in carried.values()),
                    "left_out": [facts[n]["fact"] for n, c in carried.items() if len(c - {mine}) >= 2 and not has(n)]}
    return out


def off_lead(s):
    """How far a lead is from the field: 1 minus the share of the other sources leading with the same
    fact. None with fewer than two other sources whose lead is known (agreement would be yes/no)."""
    return round(1 - s["lead_agree"] / s["lead_of"], 2) if s["lead_with"] and s["lead_of"] >= 2 else None


def actor_key(name):
    """One actor however it's written: lower case, no leading "the", punctuation as spaces."""
    return _norm(name)


def tilt(answer, groups):
    """Direction: per payload id (0 = our Digest), how its choices lean toward each actor in a story
    with two or more sides. Each side starts at 0; the fact it leads with counts +1 for the side
    that fact helps; each shared fact it leaves out (carried by two or more other sources), -1 for
    the side it helps; each side it quotes, +1; each contested claim in its own voice, +1 for the
    side it helps; each loaded word, -1 for the side it's against. Centred on the sides' mean, so
    only the lean between them counts, and keyed by actor (sides of one actor add up).
    "tilt": that lean; "tilt_rel": minus the mean lean of the story's other independent sources
    (None with none). Raw readings: decoder.py measures how much of a lean is the reader's own."""
    sides = {x["n"]: actor_key(x.get("actor") or x["side"]) for x in answer.get("sides", [])}
    if len(sides) < 2:
        return {}
    facts = {f["n"]: f for f in answer["facts"]}
    group_of = {aid: n for n, g in enumerate(groups) for aid in g}
    carried = {n: {group_of[x] for x in f["ids"] if x in group_of} for n, f in facts.items()}
    lean = {}
    for a in answer["articles"]:
        aid, score = a["id"], {n: 0 for n in sides}
        mine = group_of.get(aid)

        def add(n, v):
            if n in score:
                score[n] += v
        lf = facts.get(a.get("lead_fact"))
        if lf:
            add(lf.get("favours", 0), 1)
        for n, c in carried.items():
            has = aid in facts[n]["ids"] if mine is None else mine in c
            if len(c - {mine}) >= 2 and not has:
                add(facts[n].get("favours", 0), -1)
        for n in {src.get("side", 0) for src in a["sources"]}:
            add(n, 1)
        for c in own_contested(a):
            add(c.get("favours", 0), 1)
        for n in a.get("loaded_against", []):
            add(n, -1)
        mean = sum(score.values()) / len(score)
        by_actor = {}
        for n, v in score.items():
            by_actor[sides[n]] = round(by_actor.get(sides[n], 0) + v - mean, 2)
        lean[aid] = by_actor
    reps = [next((x for x in g if x in lean), None) for g in groups]
    out = {}
    for aid, mine_lean in lean.items():
        others = [lean[r] for n, r in enumerate(reps) if r is not None and n != group_of.get(aid)]
        rel = {k: round(v - sum(o.get(k, 0) for o in others) / len(others), 2) for k, v in mine_lean.items()} if others else None
        out[aid] = {"tilt": mine_lean, "tilt_rel": rel}
    return out


def corrected(t, decoder):
    """A tilt with the reader's own measured lean taken off (decoder.py): actors the mirror test
    measured get their offset subtracted; a lean within the reader's floor (its largest measured
    offset) is indistinguishable from the reader and shown as 0."""
    if not t:
        return t
    import decoder as d
    floor = decoder["floor"]
    out = {}
    for k, v in t.items():
        v = v - d.offset_for(k, decoder)
        out[k] = round(v, 2) if abs(v) > floor else 0
    return out


def field_tilt(lean, groups):
    """How the story's coverage as a whole leans: the mean of the independent sources' own leans,
    with the reader's taken off. What a lean relative to the field can't show: a field that all
    leans one way. None when there's no direction."""
    reps = [next((x for x in g if x in lean), None) for g in groups]
    tilts = [lean[r]["tilt"] for r in reps if r is not None and lean[r].get("tilt")]
    if not tilts:
        return None
    keys = {k for t in tilts for k in t}
    out = {k: round(sum(t.get(k, 0) for t in tilts) / len(tilts), 2) for k in keys}
    return {k: v for k, v in out.items() if v} or None


MAX_VOICES = 6
MAX_MISSING = 3


def for_readers(answer, groups, outlet_of, full, outlets):
    """What a reader is shown, across the story's independent sources (groups: wire copies are one):
    - voices: who is quoted, with their role and stake, and which outlets quote them;
    - unheard: the story's sides no outlet quotes;
    - leads: what each outlet put first, only when they don't all put the same fact first;
    - missing: up to three facts that a fully read article left out though two or more other
      sources carried them, those that some source led with first (a lead read leaves out most
      facts by length alone, so only full reads count);
    - read: how many of the sources were read in full."""
    by_id = {a["id"]: a for a in answer["articles"]}
    facts = {f["n"]: f for f in answer["facts"]}
    reps = [g[0] for g in groups]
    group_of = {aid: n for n, g in enumerate(groups) for aid in g}
    known_outlets = {_norm(o) for o in outlets} | {_norm(w) for _, w in WIRES}
    voices = {}
    for aid in group_of:  # every article, copies included: each outlet that carried a voice is listed
        for src in (by_id.get(aid) or {}).get("sources", []):
            key = _norm(src["name"])
            if not key or key in known_outlets:  # another outlet cited is a citation chain, not a voice
                continue
            v = voices.setdefault(key, {"name": src["name"], "role": src.get("role", ""),
                                        "stake": src.get("stake", "other"), "side": src.get("side", 0), "outlets": []})
            if outlet_of[aid] not in v["outlets"]:
                v["outlets"].append(outlet_of[aid])
    sides = {x["n"]: x.get("actor") or x["side"] for x in answer.get("sides", [])}
    heard = {v["side"] for v in voices.values()}
    unheard = [name for n, name in sorted(sides.items()) if n not in heard] if len(sides) >= 2 else []
    lead_groups = {}
    for g, aid in enumerate(reps):
        lf = (by_id.get(aid) or {}).get("lead_fact")
        if lf in facts:
            lead_groups.setdefault(facts[lf]["fact"], []).extend(outlet_of[x] for x in groups[g])
    led = {facts[a["lead_fact"]]["fact"] for a in answer["articles"] if a.get("lead_fact") in facts}
    carried = {n: {group_of[x] for x in f["ids"] if x in group_of} for n, f in facts.items()}
    missing = []
    for g, aid in enumerate(reps):
        if not any(x in full for x in groups[g]):
            continue
        for n, c in carried.items():
            if g not in c and len(c) >= 2:
                missing.append({"fact": facts[n]["fact"], "lacking": " = ".join(outlet_of[x] for x in groups[g]),
                                "carried_by": [outlet_of[reps[x]] for x in sorted(c)],
                                "led": facts[n]["fact"] in led})
    missing.sort(key=lambda m: (not m["led"], -len(m["carried_by"])))
    return {"voices": sorted(voices.values(), key=lambda v: -len(v["outlets"]))[:MAX_VOICES],
            "unheard": unheard,
            "leads": [{"lead": k, "outlets": v} for k, v in lead_groups.items()] if len(lead_groups) >= 2 else [],
            "missing": [{k: m[k] for k in ("fact", "lacking", "carried_by")} for m in missing[:MAX_MISSING]],
            "read": {"full": sum(any(x in full for x in g) for g in groups), "of": len(groups)}}


def story_coverage(items, st, payload, answer, bodies, decoder=None):
    """The published form: per article (by item id) its traits, with what it led with and the shared
    facts it left out (salience); per story our own summary's traits, read the same way, the facts
    only one source has (by outlet name), the outlets that ran the same text, and the story's sides
    (parties with a stake who disagree; empty with fewer than two)."""
    by_id = {a["id"]: a for a in answer["articles"]}
    arts = payload["articles"][1:]
    item_of = {k + 1: i for k, i in enumerate(st["ids"])}
    groups = encoders(arts)
    source_of = {aid: g[0] for g in groups for aid in g}

    outlets = {it["outlet"] for it in items}
    sides = answer.get("sides", [])

    def traits(t, link, own):
        quoted, of = sides_quoted(t, sides)
        return {"kind": kind_by_url(link, t["kind"]), "lead": t["lead"], "claims": [c["text"] for c in own_contested(t)],
                "loaded": t["loaded"], "sources": t["sources"], "headline": t.get("headline", "supported"),
                "sides_quoted": quoted, "sides_of": of, "relies_on": relies_on(t, own, outlets),
                "sides_named": [x["side"] for x in sorted(sides, key=lambda x: x["n"])
                                if of and x["n"] in {src.get("side") for src in t["sources"]}]}
    sal = salience(answer, groups)
    lean = {}
    if decoder:  # direction only once the reader's own lean has been measured for this instrument
        for aid, t in tilt(answer, groups).items():
            # The reader's lean is the same for every article, so it cancels in the lean relative
            # to the field; only the article's own lean needs it taken off.
            named = {actor_key(x.get("actor") or x["side"]): x.get("actor") or x["side"] for x in sides}
            lean[aid] = {k: {named.get(a, a): v for a, v in vals.items()} if vals else vals
                         for k, vals in (("tilt", corrected(t["tilt"], decoder)), ("tilt_rel", t["tilt_rel"]))}
    articles = {}
    for aid, i in item_of.items():
        if aid in by_id:
            articles[i] = traits(by_id[aid], items[i].get("link"), wire_of(items[i]) or items[i]["outlet"]) | sal.get(aid, {}) | lean.get(aid, {}) | {
                "read": "body" if items[i].get("link") in bodies else "lead"}
    only = []
    for f in answer["facts"]:
        ids = [x for x in f["ids"] if x in item_of]
        if len({source_of[x] for x in ids}) == 1 and len(groups) > 1:
            only.append({"fact": f["fact"], "outlets": list(dict.fromkeys(items[item_of[x]]["outlet"] for x in ids))})
    ours = by_id.get(0)
    full = {aid for aid, i in item_of.items() if items[i].get("link") in bodies}
    return {"articles": articles,
            **for_readers(answer, groups, {aid: items[i]["outlet"] for aid, i in item_of.items()}, full, outlets),
            "digest": {"claims": [c["text"] for c in own_contested(ours)], "loaded": ours["loaded"],
                       "ours": [{"text": c["text"], "holder": c.get("holder", "")} for c in own_contested(ours)]}
                      | sal.get(0, {}) | lean.get(0, {})
            if ours else None,
            "only": only,
            "same": [[items[item_of[x]]["outlet"] for x in g] for g in groups if len(g) > 1],
            "sides": [x["side"] for x in sorted(sides, key=lambda x: x["n"])] if len(sides) >= 2 else [],
            "field_tilt": field_tilt(lean, groups),
            "decoder": {"measured": decoder["measured"], "floor": decoder["floor"]} if decoder and lean else None}
