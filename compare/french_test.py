#!/usr/bin/env python3
"""French by a general local model (e.g. Gemma 4 12B): each English story, with its articles as
context, written in Canadian French (prompts/editions/translate-fr.txt). Writes it beside Qwen's own
French edition for the same day.

    python3 compare/french_test.py editions/2026-12-04 --files on canada --url http://127.0.0.1:8092

Article descriptions come from the day's run (runs/<date>/articles.json) when it's on this machine.
Output: compare/out/french-<date>.md. Stdlib only.
"""
import argparse
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = {"type": "object", "properties": {"stories": {"type": "array", "items": {
    "type": "object", "properties": {
        "story": {"type": "integer"}, "headline": {"type": "string"}, "summary": {"type": "string"},
        "notes": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "integer"}, "angle": {"type": "string"}}, "required": ["id", "angle"]}}},
    "required": ["story", "headline", "summary", "notes"]}}}, "required": ["stories"]}


RAW = ROOT / "compare" / "out" / "french-raw"


def call(url, prompt, n):
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": 12000, "temperature": 0.3,
            "top_p": 0.95, "top_k": 64, "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "fr", "strict": True, "schema": SCHEMA}}}
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        resp = json.loads(r.read())
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / f"call-{n}.json").write_text(json.dumps(resp, ensure_ascii=False, indent=1), encoding="utf-8")
    msg, choice = resp["choices"][0]["message"], resp["choices"][0]
    tokens = resp.get("usage", {}).get("completion_tokens", 0)
    print(f"  call {n}: {tokens} tokens, finish {choice.get('finish_reason')}, "
          f"answer {len(msg.get('content') or '')} chars, reasoning {len(msg.get('reasoning_content') or '')} chars",
          flush=True)
    try:
        out = json.loads(msg.get("content") or "{}").get("stories", [])
    except ValueError:
        out = []
    return out, tokens


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("day")
    ap.add_argument("--files", nargs="*")
    ap.add_argument("--url", default="http://127.0.0.1:8092")
    ap.add_argument("--chunk", type=int, default=8)
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--limit", type=int, help="only the first N stories")
    a = ap.parse_args()
    day = ROOT / a.day
    names = a.files or sorted(p.stem for p in (day / "en").glob("*.json"))
    run = ROOT / "runs" / day.name / "articles.json"
    desc = {it["link"]: it.get("description", "") for it in json.loads(run.read_text())["items"]} if run.exists() else {}
    print(f"descriptions from {run}" if desc else "no run on this machine: titles only", flush=True)

    stories, seen = [], set()
    for n in names:
        en = json.loads((day / "en" / f"{n}.json").read_text(encoding="utf-8"))["stories"]
        frp = day / "fr" / f"{n}.json"
        fr = json.loads(frp.read_text(encoding="utf-8"))["stories"] if frp.exists() else []
        fr_by = {s["articles"][0]["link"]: s for s in fr if s["articles"]}
        for s in en:
            k = s["articles"][0]["link"] if s["articles"] else s["headline"]
            if k not in seen:
                seen.add(k)
                stories.append((n, s, fr_by.get(k)))

    stories = stories[:a.limit] if a.limit else stories
    template = (ROOT / "prompts" / "editions" / "translate-fr.txt").read_text(encoding="utf-8")
    chunks = [stories[i:i + a.chunk] for i in range(0, len(stories), a.chunk)]

    def run_chunk(job):
        n, chunk = job
        payload = [{"story": j, "headline": s["headline"], "summary": s["summary"],
                    "notes": [{"id": k, "angle": art.get("angle", "")} for k, art in enumerate(s["articles"])],
                    "articles": [{"id": k, "outlet": art["outlet"], "title": art["title"],
                                  "description": desc.get(art["link"], "")} for k, art in enumerate(s["articles"])]}
                   for j, (_, s, _) in enumerate(chunk)]
        prompt = template.format(language="Canadian French", source_language="English", stories=json.dumps(payload, ensure_ascii=False))
        return call(a.url, prompt, n)

    t0 = time.monotonic()
    with ThreadPoolExecutor(a.parallel) as pool:
        results = list(pool.map(run_chunk, enumerate(chunks)))
    seconds = time.monotonic() - t0
    tokens = sum(t for _, t in results)

    md = [f"# Gemma 4 vs Qwen French: {day.name}\n",
          f"{len(stories)} stories in {len(chunks)} calls, {tokens:,} tokens in {seconds:.0f} s "
          f"({tokens / max(seconds, 1):.1f} tokens/s, {a.parallel} at a time)\n"]
    missing = 0
    for chunk, (out, _) in zip(chunks, results):
        got = {w.get("story"): w for w in out if isinstance(w, dict)}
        for j, (n, s, q) in enumerate(chunk):
            g = got.get(j)
            if not g:
                missing += 1
            md.append(f"\n## [{n}] {s['headline']}\n")
            md.append(f"- **Gemma 4:** {g['headline'] if g else '(missing)'}")
            if q: md.append(f"- **Qwen:** {q['headline']}")
            md.append(f"\n**English:** {s['summary']}\n")
            md.append(f"**Gemma 4:** {g['summary'] if g else ''}\n")
            if q: md.append(f"**Qwen:** {q['summary']}\n")
            notes = {x.get("id"): x.get("angle", "") for x in (g or {}).get("notes", []) if isinstance(x, dict)}
            for k, art in enumerate(s["articles"]):
                md.append(f"- {art['outlet']}: {notes.get(k, '')}")
    md.insert(2, f"{missing} stories missing from the answers\n")
    path = ROOT / "compare" / "out" / f"french-{day.name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"{len(stories)} stories, {missing} missing, {tokens:,} tokens in {seconds:.0f} s "
          f"({tokens / max(seconds, 1):.1f} tokens/s)")
    print(f"Saved {path}")


if __name__ == "__main__":
    main()
