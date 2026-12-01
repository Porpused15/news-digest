#!/usr/bin/env python3
"""Batched selection test for a local llama-server: the sorting half of the digest, done the
way small/local models handle best.

  1. Code drops non-articles (Google News tag/byline pages, sitemaps, scoreboards, routine
     listings): no model needed.
  2. Batches of --batch articles: the model must answer in/out for EVERY id
     (compare/prompts/select_batch.txt, with made-up examples).
  3. Grouping. Default (--group level): the batches also give each kept article its level
     (select_batch_level.txt), and one call per level groups that level's articles, naming
     each story's single event first (group_level.txt). --group all: the earlier single call
     over every kept article, which gives level and topic (group.txt).

Stdlib only. From the repo root, with llama-server running:
    python3 compare/local_select_test.py --url http://127.0.0.1:8090 [--think] [--batch 40] [--group all]
Writes compare/out/local_results.json; score with compare/score.py.
"""
import argparse
import json
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LEVELS = ["International", "National", "Ontario", "Greater Toronto Area"]
TOPICS = ["Federal politics", "Ontario politics", "Toronto & GTA politics", "Economy & trade", "Housing",
          "Transit & transportation", "Health", "Education", "Justice & policing", "Environment & energy",
          "Labour", "Indigenous affairs", "Other public interest"]

JUNK = re.compile(r"sitemap|stock (quote|price)|latest (news|headlines)|transcripts|\bglance\b|scores, news|"
                  r"rankings|news central|editor's choice|breaking news|venue map", re.I)
ROUTINE = re.compile(r"^where .* break-ins were reported|highway closures for planned roadwork", re.I)


def junk(it):
    """Not an article (checked against the Nov 24 reference: drops 49, no real story)."""
    t = it["title"]
    if JUNK.search(t) or ROUTINE.search(t):
        return True
    # Google News "pages" (tags, bylines, sections): title-only 1-4 word items from AP/CNN
    return it["outlet"] in ("Associated Press", "CNN") and not it["description"] and len(t.split()) <= 4


SELECT_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "integer"}, "in": {"type": "boolean"}}, "required": ["id", "in"]}}
SELECT_LEVEL_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "integer"}, "in": {"type": "boolean"}, "level": {"type": "string", "enum": LEVELS + ["-"]}},
    "required": ["id", "in", "level"]}}
GROUP_LEVEL_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "event": {"type": "string"},
    "article_ids": {"type": "array", "items": {"type": "integer"}},
    "topic": {"type": "string", "enum": TOPICS}}, "required": ["event", "article_ids", "topic"]}}
GROUP_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "article_ids": {"type": "array", "items": {"type": "integer"}},
    "level": {"type": "string", "enum": LEVELS},
    "topic": {"type": "string", "enum": TOPICS}}, "required": ["article_ids", "level", "topic"]}}


def ask(url, prompt, schema, think, max_tokens):
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens,
            "temperature": 0.6 if think else 0.7, "top_p": 0.95 if think else 0.8, "top_k": 20,
            "response_format": {"type": "json_schema", "json_schema": {"name": "out", "strict": True, "schema": schema}},
            "chat_template_kwargs": {"enable_thinking": think}}
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        resp = json.loads(r.read())
    return json.loads(resp["choices"][0]["message"].get("content") or "[]"), resp.get("timings") or {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8090")
    ap.add_argument("--input", default=str(ROOT / "fixtures" / "2026-11-24.json"))
    ap.add_argument("--batch", type=int, default=40)
    ap.add_argument("--think", action="store_true")
    ap.add_argument("--group", choices=["level", "all"], default="level")
    ap.add_argument("--name", default=None)
    a = ap.parse_args()
    per_level = a.group == "level"
    name = a.name or (f"qwen-select-batch{a.batch}" + ("-perlevel" if per_level else "")
                      + ("-think" if a.think else ""))

    items = json.loads(Path(a.input).read_text(encoding="utf-8"))["items"]
    ids = [i for i, it in enumerate(items) if not junk(it)]
    print(f"{len(items)} articles, {len(items) - len(ids)} dropped as non-articles, {len(ids)} to sort "
          f"in batches of {a.batch} (thinking {'on' if a.think else 'off'})", flush=True)

    def article(i):
        it = items[i]
        return {"id": i, "outlet": it["outlet"], "title": it["title"], "description": it["description"]}

    t0 = time.monotonic()
    select_t = (ROOT / "prompts" / ("select_batch_level.txt" if per_level else "select_batch.txt")).read_text(
        encoding="utf-8")
    kept, unanswered, gen, level_of = [], [], 0, {}
    for b in range(0, len(ids), a.batch):
        chunk = ids[b:b + a.batch]
        prompt = select_t.format(articles=json.dumps([article(i) for i in chunk], ensure_ascii=False))
        out, tm = ask(a.url, prompt, SELECT_LEVEL_SCHEMA if per_level else SELECT_SCHEMA, a.think,
                      8000 if a.think else 4000)
        answers = {d.get("id"): d.get("in") for d in out if isinstance(d, dict)}
        level_of.update({d.get("id"): d.get("level") for d in out if isinstance(d, dict)})
        kept += [i for i in chunk if answers.get(i) is True]
        unanswered += [i for i in chunk if i not in answers]
        gen += tm.get("predicted_n") or 0
        print(f"  batch {b // a.batch + 1}: {sum(1 for i in chunk if answers.get(i))} of {len(chunk)} in, "
              f"{sum(1 for i in chunk if i not in answers)} unanswered, {round(time.monotonic() - t0)} s", flush=True)
    t_sel = round(time.monotonic() - t0)

    stories, used, kept_set, sizes = [], set(), set(kept), {}

    def add(ids, level, topic, event=""):
        ids = [i for i in dict.fromkeys(ids) if i in kept_set and i not in used]
        if ids:
            used.update(ids)
            stories.append({"level": level, "topic": topic, "headline": event, "summary": "", "ids": ids})

    if per_level:
        group_t = (ROOT / "prompts" / "group_level.txt").read_text(encoding="utf-8")
        for level in LEVELS:
            # an included article with no level (shouldn't happen) is treated as National
            ids = [i for i in kept if (level_of.get(i) if level_of.get(i) in LEVELS else "National") == level]
            sizes[level] = len(ids)
            if not ids:
                continue
            prompt = group_t.format(level=level, articles=json.dumps([article(i) for i in ids], ensure_ascii=False))
            groups, tm = ask(a.url, prompt, GROUP_LEVEL_SCHEMA, a.think, 16000 if a.think else 8000)
            gen += tm.get("predicted_n") or 0
            for g in groups:
                add(g.get("article_ids", []), level, g.get("topic"), g.get("event", ""))
            print(f"  grouped {level}: {len(ids)} articles, {round(time.monotonic() - t0)} s", flush=True)
    else:
        group_t = (ROOT / "prompts" / "group.txt").read_text(encoding="utf-8")
        prompt = group_t.format(articles=json.dumps([article(i) for i in kept], ensure_ascii=False))
        groups, tm = ask(a.url, prompt, GROUP_SCHEMA, a.think, 16000 if a.think else 8000)
        gen += tm.get("predicted_n") or 0
        for g in groups:
            add(g.get("article_ids", []), g.get("level"), g.get("topic"))
    secs = round(time.monotonic() - t0)

    ungrouped = [i for i in kept if i not in used]
    for i in ungrouped:  # kept but left out of every group: count them as their own story
        stories.append({"level": level_of.get(i), "topic": None, "headline": "", "summary": "", "ids": [i]})

    out = ROOT / "out"; out.mkdir(exist_ok=True)
    path = out / "local_results.json"
    results = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    results[name] = {"seconds": secs, "stories": stories,
                     "stats": {"kept": len(kept), "unanswered": unanswered, "ungrouped": ungrouped,
                               "select_seconds": t_sel, "generated_tokens": gen,
                               "articles_per_level": sizes}}
    path.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Done in {secs // 60} min {secs % 60} s (sorting {t_sel} s): kept {len(kept)}, "
          f"{len(stories)} stories, {len(unanswered)} unanswered, {len(ungrouped)} kept but ungrouped, "
          f"{gen} tokens generated. Saved compare/out/local_results.json as {name}")


if __name__ == "__main__":
    main()
