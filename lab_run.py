#!/usr/bin/env python3
"""The lab editions: the morning run's stories rewritten with the candidate prompts, for the Lab app.
A prompt change is read there on real days before it goes live.

It fetches, sorts and groups nothing: it takes the day's run (runs/<date>/ or runs/us-<date>/,
written by editions_run.py), rewrites every story with prompts/editions/next/ (next/us/ for the US)
and publishes to editions-lab/ (editions-lab-us/) in the main editions' format. With no candidate
write.txt there is nothing to try, and it publishes nothing.

    python3 lab_run.py --country ca --qwen http://127.0.0.1:8094 --push
"""
import argparse
import fcntl
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import editions_run as e
import prefilter

ROOT = Path(__file__).resolve().parent
OUT = {"ca": "editions-lab", "us": "editions-lab-us"}


def candidate_prompts(code):
    folder = ROOT / "prompts" / "editions" / "next" / ("us" if code == "us" else "")
    return folder if (folder / "write.txt").exists() else None


def rewrite(items, stories, langs, url, source_first):
    """Every story written again with e.CFG.prompts: in its articles' language first, then translated
    (as editions_run.py --source-first), or in each language directly."""
    for st in stories:
        st["text"], st["names"] = {}, {}
    if source_first and len(langs) > 1:
        src = [e.source_lang(items, st, langs) for st in stories]
        with ThreadPoolExecutor(len(langs)) as pool:
            list(pool.map(lambda lang: e.write(items, [s for s, x in zip(stories, src) if x == lang], lang, url), langs))
        for lang in langs:
            for other in langs:
                todo = [s for s, x in zip(stories, src) if x == other != lang and other in s["text"]]
                if todo:
                    e.write(items, todo, lang, url, source=other)
    else:
        for lang in langs:
            e.write(items, stories, lang, url)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--country", choices=["ca", "us"], default="ca")
    ap.add_argument("--date", help="the run's date (default: today)")
    ap.add_argument("--qwen", metavar="URL", default="http://127.0.0.1:8094")
    ap.add_argument("--push", action="store_true")
    a = ap.parse_args()
    e.configure(a.country)
    prompts = candidate_prompts(a.country)
    if not prompts:
        print("No candidate prompt (prompts/editions/next/): nothing for the lab to try.")
        return
    e.require_qwen(a.qwen)
    date = a.date or datetime.now(e.CFG.tz).strftime("%Y-%m-%d")
    run_dir = ROOT / "runs" / (date if e.CFG.id == "canada" else f"{e.CFG.id}-{date}")
    files = sorted(run_dir.glob("stories-*.json"))
    if not (run_dir / "articles.json").exists() or not files:
        sys.exit(f"No run in {run_dir}: nothing for the lab.")
    t0 = time.monotonic()
    raw = json.loads((run_dir / "articles.json").read_text(encoding="utf-8"))["items"]
    items = [it for it in raw if not prefilter.drop_reason(it, country=e.CFG.id)]  # what the run's ids refer to
    stories = json.loads(files[-1].read_text(encoding="utf-8"))["stories"]
    for st in stories:  # saved as JSON: notes keyed by strings, text as lists
        st["text"] = {lang: (h, s, {int(k): v for k, v in notes.items()}) for lang, (h, s, notes) in st.get("text", {}).items()}
    langs = list(e.CFG.languages)
    regions = json.loads(e.CFG.regions_file.read_text(encoding="utf-8"))["regions"]
    count = {}
    for r in regions:
        for p in r["provinces"]:
            count[p] = count.get(p, 0) + 1
    for r in regions:  # as editions_run.main
        r["whole_province"] = r.get("whole_province") or (len(r["provinces"]) == 1 and count[r["provinces"][0]] == 1)
    print(f"Lab {e.CFG.id} {date}: {len(stories)} stories from {files[-1].name}", flush=True)

    e.CFG.prompts = prompts
    print(f"Rewriting with {prompts.relative_to(ROOT)} ...", flush=True)
    rewrite(items, stories, langs, a.qwen, source_first=len(langs) > 1)
    print(f"  rewritten ({round(time.monotonic() - t0)} s)", flush=True)
    e.CFG.out = ROOT / OUT[a.country]
    note = f"Lab: summaries written with {prompts.relative_to(ROOT)}"
    for lang in langs:
        e.publish(date, items, stories, regions, [lang], len(items), note)
        print(f"Published {e.CFG.out.name}/{date}/{lang} ({round(time.monotonic() - t0)} s)", flush=True)
        if a.push:
            with open(ROOT / ".git" / "lab-push.lock", "w") as lock:  # Canada and the US run side by side
                fcntl.flock(lock, fcntl.LOCK_EX)
                e.git_push(date, lang, "qwen, lab")
    print(f"Qwen: {e.USAGE['local_out']:,} tokens written")


if __name__ == "__main__":
    main()
