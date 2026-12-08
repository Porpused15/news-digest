"""Coverage traits: what each outlet's article leads with and how many others lead with the same fact
(framing), the shared facts it leaves out (omission), the contested claims it makes in its own
voice, its loaded words and its sources, and which facts only one source carries. These are the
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
    "contested": {"type": "boolean"}}, "required": ["text", "voice", "contested"]}
ARTICLE = {"type": "object", "properties": {
    "id": {"type": "integer"}, "kind": {"type": "string", "enum": ["news", "opinion", "analysis"]},
    "lead": {"type": "string"}, "lead_fact": {"type": "integer"}, "claims": {"type": "array", "items": CLAIM},
    "loaded": {"type": "array", "items": {"type": "string"}},
    "sources": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "primary": {"type": "boolean"}}, "required": ["name", "primary"]}}},
    "required": ["id", "kind", "lead", "lead_fact", "claims", "loaded", "sources"]}
# Facts come before articles (the grammar follows property order), so each article's lead_fact can
# name a fact already listed.
SCHEMA = {"type": "object", "properties": {"stories": {"type": "array", "items": {"type": "object", "properties": {
    "story": {"type": "integer"},
    "facts": {"type": "array", "items": {"type": "object", "properties": {
        "n": {"type": "integer"}, "fact": {"type": "string"}, "ids": {"type": "array", "items": {"type": "integer"}}},
        "required": ["n", "fact", "ids"]}},
    "articles": {"type": "array", "items": ARTICLE}},
    "required": ["story", "facts", "articles"]}}}, "required": ["stories"]}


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


def own_contested(a):
    return [c for c in a["claims"] if c["voice"] == "own" and c["contested"]]


def ask(url, payload):
    """One call: payload is a list of {"story": n, "articles": [{"id", "outlet", "title", "description"}]},
    our own summary as id 0 (outlet "Digest")."""
    prompt = PROMPT.read_text(encoding="utf-8").format(stories=json.dumps(payload, ensure_ascii=False))
    return e.qwen(url, prompt, SCHEMA, temperature=0.2)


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


def story_coverage(items, st, payload, answer, bodies):
    """The published form: per article (by item id) its traits, with what it led with and the shared
    facts it left out (salience); per story our own summary's traits, read the same way, the facts
    only one source has (by outlet name) and the outlets that ran the same text."""
    by_id = {a["id"]: a for a in answer["articles"]}
    arts = payload["articles"][1:]
    item_of = {k + 1: i for k, i in enumerate(st["ids"])}
    groups = encoders(arts)
    source_of = {aid: g[0] for g in groups for aid in g}

    def traits(t, link):
        return {"kind": kind_by_url(link, t["kind"]), "lead": t["lead"], "claims": [c["text"] for c in own_contested(t)],
                "loaded": t["loaded"], "sources": t["sources"]}
    sal = salience(answer, groups)
    articles = {}
    for aid, i in item_of.items():
        if aid in by_id:
            articles[i] = traits(by_id[aid], items[i].get("link")) | sal.get(aid, {}) | {
                "read": "body" if items[i].get("link") in bodies else "lead"}
    only = []
    for f in answer["facts"]:
        ids = [x for x in f["ids"] if x in item_of]
        if len({source_of[x] for x in ids}) == 1 and len(groups) > 1:
            only.append({"fact": f["fact"], "outlets": list(dict.fromkeys(items[item_of[x]]["outlet"] for x in ids))})
    ours = by_id.get(0)
    return {"articles": articles,
            "digest": {"claims": [c["text"] for c in own_contested(ours)], "loaded": ours["loaded"]} | sal.get(0, {})
            if ours else None,
            "only": only,
            "same": [[items[item_of[x]]["outlet"] for x in g] for g in groups if len(g) > 1]}
