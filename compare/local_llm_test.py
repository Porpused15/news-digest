#!/usr/bin/env python3
"""Run the digest prompt on a local llama-server (OpenAI-compatible) and save the answer in
the same format as the Gemini tests, so compare/score.py grades both the same way.

Stdlib only. From the repo root, with llama-server running:
    python3 compare/local_llm_test.py                 # http://127.0.0.1:8080, prompt v2, thinking off
    python3 compare/local_llm_test.py --think --name qwen-think
Writes compare/out/local_results.json. Score: python3 compare/score.py compare/out/local_results.json

DeepSeek API (key read from an environment variable, never stored):
    read -s DEEPSEEK_API_KEY && export DEEPSEEK_API_KEY
    python3 compare/local_llm_test.py --deepseek --thinking-effort none
    python3 compare/local_llm_test.py --deepseek --thinking-effort low
    python3 compare/local_llm_test.py --deepseek --prompt select --thinking-effort none   # sorting only

DeepSeek through OpenRouter (same flags, key in OPENROUTER_API_KEY):
    read -s OPENROUTER_API_KEY && export OPENROUTER_API_KEY
    python3 compare/local_llm_test.py --openrouter --prompt select --thinking-effort none
"""
import argparse, json, os, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCHEMA = {"$defs": {"Note": {"properties": {"id": {"title": "Id", "type": "integer"}, "angle": {"title": "Angle", "type": "string"}}, "required": ["id", "angle"], "title": "Note", "type": "object"}, "Story": {"properties": {"article_ids": {"items": {"type": "integer"}, "title": "Article Ids", "type": "array"}, "level": {"enum": ["International", "National", "Ontario", "Greater Toronto Area"], "title": "Level", "type": "string"}, "topic": {"enum": ["Federal politics", "Ontario politics", "Toronto & GTA politics", "Economy & trade", "Housing", "Transit & transportation", "Health", "Education", "Justice & policing", "Environment & energy", "Labour", "Indigenous affairs", "Other public interest"], "title": "Topic", "type": "string"}, "headline": {"title": "Headline", "type": "string"}, "summary": {"title": "Summary", "type": "string"}, "notes": {"items": {"$ref": "#/$defs/Note"}, "title": "Notes", "type": "array"}}, "required": ["article_ids", "level", "topic", "headline", "summary", "notes"], "title": "Story", "type": "object"}}, "items": {"$ref": "#/$defs/Story"}, "type": "array"}  # list[Story] from news_digest.py (pydantic)


DEEPSEEK_FORMAT = """

Return a JSON object of the form {"stories": [{"article_ids": [int, ...], "level": "...", "topic": "...", "headline": "...", "summary": "...", "notes": [{"id": int, "angle": "..."}]}, ...]}. level is one of: International, National, Ontario, Greater Toronto Area. topic is one of: Federal politics, Ontario politics, Toronto & GTA politics, Economy & trade, Housing, Transit & transportation, Health, Education, Justice & policing, Environment & energy, Labour, Indigenous affairs, Other public interest."""

DEEPSEEK_GROUPS_FORMAT = """

Return a JSON object of the form {"stories": [{"article_ids": [int, ...], "level": "...", "topic": "..."}, ...]}. level is one of: International, National, Ontario, Greater Toronto Area. topic is one of: Federal politics, Ontario politics, Toronto & GTA politics, Economy & trade, Housing, Transit & transportation, Health, Education, Justice & policing, Environment & energy, Labour, Indigenous affairs, Other public interest."""


def post(url, body, timeout, key=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--prompt", default="v2", help="file in compare/prompts/")
    ap.add_argument("--input", default=str(ROOT / "fixtures" / "2026-11-24.json"))
    ap.add_argument("--think", action="store_true", help="leave thinking on (default: off)")
    ap.add_argument("--name", default=None, help="label in the results (default qwen-<prompt>[-think])")
    ap.add_argument("--max-tokens", type=int, default=16000)
    ap.add_argument("--deepseek", action="store_true", help="DeepSeek API instead of llama-server")
    ap.add_argument("--openrouter", action="store_true", help="DeepSeek through OpenRouter")
    ap.add_argument("--model", default=None, help="default deepseek-flash (DeepSeek) or "
                    "~deepseek/deepseek-flash-latest (OpenRouter)")
    ap.add_argument("--thinking-effort", default="none", choices=["none", "low", "high", "max"],
                    help="DeepSeek only: none = thinking disabled")
    a = ap.parse_args()
    remote = a.deepseek or a.openrouter
    if remote:
        if a.url == "http://127.0.0.1:8080":
            a.url = "https://openrouter.ai/api/v1" if a.openrouter else "https://api.deepseek.com"
        a.model = a.model or ("~deepseek/deepseek-flash-latest" if a.openrouter else "deepseek-flash")
        name = a.name or f"{'openrouter-' if a.openrouter else ''}deepseek-{a.prompt}-think-{a.thinking_effort}"
    else:
        name = a.name or f"qwen-{a.prompt}" + ("-think" if a.think else "")

    items = json.loads(Path(a.input).read_text(encoding="utf-8"))["items"]
    payload = [{"id": i, "outlet": it["outlet"], "author": it["author"], "title": it["title"],
                "description": it["description"]} for i, it in enumerate(items)]
    template = (ROOT / "prompts" / f"{a.prompt}.txt").read_text(encoding="utf-8")
    prompt = template.format(language="English", articles=json.dumps(payload, ensure_ascii=False))
    body = {
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": a.max_tokens,
        # Qwen's recommended sampling (thinking / non-thinking)
        "temperature": 0.6 if a.think else 0.7, "top_p": 0.95 if a.think else 0.8, "top_k": 20,
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "stories", "strict": True, "schema": SCHEMA}},
        "chat_template_kwargs": {"enable_thinking": a.think},
    }
    key = None
    if remote:
        var = "OPENROUTER_API_KEY" if a.openrouter else "DEEPSEEK_API_KEY"
        key = os.environ.get(var)
        if not key:
            raise SystemExit(f"Set {var} first (read -s {var} && export {var})")
        body = {
            "model": a.model,
            "messages": [{"role": "user", "content": prompt + (DEEPSEEK_GROUPS_FORMAT if a.prompt.startswith("select")
                                                                else DEEPSEEK_FORMAT)}],
            "max_tokens": max(a.max_tokens, 32000),
            "response_format": {"type": "json_object"},  # no JSON-schema mode on DeepSeek
        }
        if a.openrouter:  # OpenRouter's own reasoning switch, passed on to the provider
            body["reasoning"] = ({"enabled": False} if a.thinking_effort == "none"
                                 else {"effort": a.thinking_effort if a.thinking_effort != "max" else "high"})
        elif a.thinking_effort == "none":
            body["thinking"] = {"type": "disabled"}
        else:
            body["thinking"] = {"type": "enabled"}
            body["reasoning_effort"] = a.thinking_effort
    endpoint = a.url.rstrip("/") + ("/chat/completions" if remote else "/v1/chat/completions")
    print(f"{len(items)} articles, prompt {len(prompt):,} chars, thinking {'on' if a.think else 'off'}; "
          f"sending to {endpoint} ...", flush=True)
    t0 = time.monotonic()
    try:
        resp = post(endpoint, body, timeout=3 * 3600, key=key)
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}: {e.read().decode(errors='replace')[:500]}")
        if remote:
            return
        print("Retrying with the older schema form ...", flush=True)
        body["response_format"] = {"type": "json_object", "schema": SCHEMA}
        resp = post(endpoint, body, timeout=3 * 3600)
    secs = round(time.monotonic() - t0)

    text = resp["choices"][0]["message"].get("content") or ""
    out = ROOT / "out"; out.mkdir(exist_ok=True)
    try:
        raw = json.loads(text)
        if isinstance(raw, dict):  # JSON-object mode returns an object: take its list
            raw = next((v for v in raw.values() if isinstance(v, list)), [])
    except Exception as e:
        (out / f"{name}_raw.txt").write_text(text, encoding="utf-8")
        print(f"Not valid JSON after {secs} s ({e}); raw output saved to compare/out/{name}_raw.txt")
        return
    stories, used = [], set()
    for st in raw:  # same clean-up as news_digest.summarize
        ids = [i for i in dict.fromkeys(st.get("article_ids", [])) if 0 <= i < len(items) and i not in used]
        if not ids:
            continue
        used.update(ids)
        stories.append({"level": st.get("level"), "topic": st.get("topic"), "headline": st.get("headline", ""),
                         "summary": st.get("summary", ""), "ids": ids})
    path = out / "local_results.json"
    results = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    results[name] = {"seconds": secs, "usage": resp.get("usage"), "timings": resp.get("timings"),
                     "stories": stories}
    path.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Done in {secs // 60} min {secs % 60} s: {len(stories)} stories. Saved compare/out/local_results.json")
    print("usage:", resp.get("usage"))


if __name__ == "__main__":
    main()
