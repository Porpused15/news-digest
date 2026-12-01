#!/usr/bin/env python3
"""Writing-only test for a local llama-server: the stories are already selected and grouped,
the model only writes headline, summary and notes (compare/prompts/write.txt).

Stdlib only. From the repo root, with llama-server running:
    python3 compare/local_write_test.py --url http://127.0.0.1:8090          # groups = reference
    python3 compare/local_write_test.py --groups compare/out/results.json --variant select:medium
Writes compare/out/local_results.json (scorer format) and prints a sample.
"""
import argparse
import importlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "story": {"type": "integer"},
            "headline": {"type": "string"},
            "summary": {"type": "string"},
            "notes": {"type": "array", "items": {
                "type": "object",
                "properties": {"id": {"type": "integer"}, "angle": {"type": "string"}},
                "required": ["id", "angle"]}},
        },
        "required": ["story", "headline", "summary", "notes"],
    },
}


def post(url, body, timeout):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8090")
    ap.add_argument("--groups", default="gold", help='"gold" (reference labels) or a results.json')
    ap.add_argument("--variant", help="which variant in --groups to take the grouping from")
    ap.add_argument("--input", default=str(ROOT / "fixtures" / "2026-11-24.json"))
    ap.add_argument("--think", action="store_true")
    ap.add_argument("--max-tokens", type=int, default=21000)
    ap.add_argument("--name", default=None)
    a = ap.parse_args()

    items = json.loads(Path(a.input).read_text(encoding="utf-8"))["items"]
    if a.groups == "gold":
        sys.path.insert(0, str(ROOT))
        groups = list(importlib.import_module("gold_2026-11-24").CORE.values())
        meta = [{} for _ in groups]
    else:
        res = json.loads(Path(a.groups).read_text(encoding="utf-8"))
        groups = [st["ids"] for st in res[a.variant]["stories"]]
        # level and topic from the sorting run, carried through for make_edition.py
        meta = [{"level": st.get("level"), "topic": st.get("topic")} for st in res[a.variant]["stories"]]
    name = a.name or ("qwen-write-" + ("gold" if a.groups == "gold" else a.variant)) + ("-think" if a.think else "")

    stories = [{"story": n, "articles": [
        {"id": i, "outlet": items[i]["outlet"], "author": items[i]["author"],
         "title": items[i]["title"], "description": items[i]["description"]} for i in ids]}
        for n, ids in enumerate(groups)]
    template = (ROOT / "prompts" / "write.txt").read_text(encoding="utf-8")
    prompt = template.format(language="English", stories=json.dumps(stories, ensure_ascii=False))
    body = {
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": a.max_tokens,
        "temperature": 0.6 if a.think else 0.7, "top_p": 0.95 if a.think else 0.8, "top_k": 20,
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "written", "strict": True, "schema": SCHEMA}},
        "chat_template_kwargs": {"enable_thinking": a.think},
    }
    endpoint = a.url.rstrip("/") + "/v1/chat/completions"
    print(f"{len(groups)} stories, {sum(map(len, groups))} articles, prompt {len(prompt):,} chars; "
          f"sending to {endpoint} ...", flush=True)
    t0 = time.monotonic()
    try:
        resp = post(endpoint, body, timeout=3 * 3600)
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}: {e.read().decode(errors='replace')[:500]}")
        return
    secs = round(time.monotonic() - t0)
    text = resp["choices"][0]["message"].get("content") or ""
    out = ROOT / "out"; out.mkdir(exist_ok=True)
    try:
        written = json.loads(text)
    except Exception as e:
        (out / f"{name}_raw.txt").write_text(text, encoding="utf-8")
        print(f"Not valid JSON after {secs} s ({e}); raw output saved to compare/out/{name}_raw.txt")
        return

    by_n = {w.get("story"): w for w in written if isinstance(w, dict)}
    result = []
    for n, ids in enumerate(groups):
        w = by_n.get(n, {})
        result.append({**meta[n], "headline": w.get("headline", ""), "summary": w.get("summary", ""), "ids": ids,
                       "notes": {x["id"]: x["angle"] for x in w.get("notes", []) if "id" in x}})
    missing = [n for n in range(len(groups)) if n not in by_n]
    path = out / "local_results.json"
    results = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    results[name] = {"seconds": secs, "usage": resp.get("usage"), "stories": result}
    path.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    t = resp.get("timings") or {}
    print(f"Done in {secs // 60} min {secs % 60} s: wrote {len(by_n)}/{len(groups)} stories "
          f"(missing: {missing[:10]}); {t.get('predicted_n', '?')} tokens at "
          f"{round(t.get('predicted_per_second') or 0, 1)} t/s. Saved compare/out/local_results.json")
    print("\nSample:")
    for st in result[:2] + result[len(result) // 2: len(result) // 2 + 2] + result[-1:]:
        print(f"- {st['headline']}\n  {st['summary']}")
        for i in st["ids"][:3]:
            print(f"    · {items[i]['outlet']}: {items[i]['title'][:85]} | note: {st['notes'].get(i, '')}")


if __name__ == "__main__":
    main()
