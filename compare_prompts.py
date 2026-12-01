#!/usr/bin/env python3
"""Test only: run prompt/thinking variants on the same articles and save what each returns.

No email, nothing committed. Writes compare/out/input.json and compare/out/results.json
(uploaded as a workflow artifact); score them with compare/score.py.

  INPUT     a saved input (e.g. compare/fixtures/2026-11-24.json); empty = fetch the feeds now
  VARIANTS  comma-separated name:thinking pairs, e.g. "current:medium,v2:high".
            name = "current" (the prompt in news_digest.py) or a file compare/prompts/<name>.txt
            thinking = low | medium | high; "@model" picks another model (default: main);
            prompts named select* return groups only (no writing);
            add "#2" etc. to run the same variant again
            (output varies run to run, so repeats show how much is noise)
"""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import news_digest as nd
from google.genai import types

THINKING = {"low": types.ThinkingLevel.LOW, "medium": types.ThinkingLevel.MEDIUM,
            "high": types.ThinkingLevel.HIGH}


def prompt_for(name: str) -> str:
    if name == "current":
        return nd.PROMPT
    return (Path(__file__).parent / "compare" / "prompts" / f"{name}.txt").read_text(encoding="utf-8")


def main():
    cfg = nd.load_config(os.environ.get("CONFIG_PATH", "config.json"))
    out = Path("compare/out"); out.mkdir(parents=True, exist_ok=True)
    src = os.environ.get("INPUT", "").strip()
    if src:
        data = json.loads(Path(src).read_text(encoding="utf-8"))
        print(f"Input: {src} ({len(data['items'])} items)", file=sys.stderr)
    else:
        items, errors, counts = nd.fetch_items(cfg["feeds"], int(cfg["lookback_hours"]))
        data = {"items": items, "errors": errors, "counts": counts}
        print(f"Fetched {len(items)} items; {len(errors)} feed errors", file=sys.stderr)
    items = data["items"]
    for i, it in enumerate(items):
        it["_i"] = i  # carried into each story's article copies; not sent to Gemini
    (out / "input.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    variants = [v.strip() for v in os.environ.get("VARIANTS", "current:medium").split(",") if v.strip()]

    def run(variant):
        spec, _, model = variant.split("#")[0].partition("@")
        name, _, level = spec.partition(":")
        t0 = time.monotonic()
        try:
            usage = {}
            stories = nd.summarize(items, model or nd.MAIN_MODEL, cfg["summary_language"],
                                   prompt=prompt_for(name), thinking=THINKING[level or "medium"],
                                   schema=nd.Group if name.startswith("select") else None, usage=usage)
        except Exception as exc:
            print(f"{variant}: failed: {exc}", file=sys.stderr)
            return variant, {"error": str(exc)}
        secs = round(time.monotonic() - t0)
        n = sum(len(st["articles"]) for st in stories)
        print(f"{variant}: {len(stories)} stories, {n} articles, {secs} s", file=sys.stderr)
        return variant, {
            "seconds": secs,
            "usage": usage,
            "stories": [{"level": st["level"], "topic": st["topic"], "headline": st["headline"],
                         "summary": st["summary"], "ids": [a["_i"] for a in st["articles"]],
                         "notes": {a["_i"]: a["angle"] for a in st["articles"] if a["angle"]}}
                        for st in stories],
        }

    with ThreadPoolExecutor(max_workers=len(variants)) as pool:
        results = dict(pool.map(run, variants))
    (out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
