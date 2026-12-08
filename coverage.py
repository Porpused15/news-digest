"""Coverage traits: what each outlet's article leads with, the contested claims it makes in its own
voice, its loaded words and its sources, and which facts only one source carries. Recorded, not yet
scored: bias is a family-resemblance category (no single defining trait), which still allows a
verdict across the strands (k of n), but not until the reading is validated and enough days are in.
Used by the lab pipeline
(lab_run.py) and the tests (compare/bias_test.py). The prompt: prompts/lab/coverage.txt."""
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


def story_coverage(items, st, payload, answer, bodies):
    """The published form: per article (by item id) its traits; per story our own summary's traits,
    the facts only one source has (by outlet name) and the outlets that ran the same text."""
    by_id = {a["id"]: a for a in answer["articles"]}
    arts = payload["articles"][1:]
    item_of = {k + 1: i for k, i in enumerate(st["ids"])}
    groups = encoders(arts)
    source_of = {aid: g[0] for g in groups for aid in g}

    def traits(t, link):
        return {"kind": kind_by_url(link, t["kind"]), "lead": t["lead"], "claims": [c["text"] for c in own_contested(t)],
                "loaded": t["loaded"], "sources": t["sources"]}
    articles = {}
    for aid, i in item_of.items():
        if aid in by_id:
            articles[i] = traits(by_id[aid], items[i].get("link")) | {"read": "body" if items[i].get("link") in bodies else "lead"}
    only = []
    for f in answer["facts"]:
        ids = [x for x in f["ids"] if x in item_of]
        if len({source_of[x] for x in ids}) == 1 and len(groups) > 1:
            only.append({"fact": f["fact"], "outlets": list(dict.fromkeys(items[item_of[x]]["outlet"] for x in ids))})
    ours = by_id.get(0)
    return {"articles": articles,
            "digest": {"claims": [c["text"] for c in own_contested(ours)], "loaded": ours["loaded"]} if ours else None,
            "only": only,
            "same": [[items[item_of[x]]["outlet"] for x in g] for g in groups if len(g) > 1]}
