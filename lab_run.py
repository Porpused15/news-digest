#!/usr/bin/env python3
"""The lab editions: the morning run's stories, read again with no deadline, for the Lab app.

It fetches nothing new and sorts or groups nothing: it takes the day's run (runs/<date>/ or
runs/us-<date>/, written by editions_run.py) and
1. rewrites the summaries with the candidate prompts, when prompts/editions/next/ (or next/us/ for the
   US) has a write.txt; otherwise keeps the run's own text;
2. fetches the bodies of the articles in stories with two or more outlets, where the outlets allow it
   (bodies.py; kept in the run folder, never published);
3. measures the reader's own lean once per instrument (decoder.py, the mirror test), then reads how
   each of those stories was covered (coverage.py): per article its lead, the contested
   claims it makes in its own voice, loaded words and sources; per story the facts only one source
   has, the outlets that ran the same text, and the same reading of our own summary;
4. publishes it all to editions-lab/ (editions-lab-us/), in the main editions' format plus "coverage".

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
import profiles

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


def read_coverage(items, stories, url, bodies, workers, decoder=None):
    """st["coverage"] for each story with two or more outlets, one story per call, calls side by side."""
    import coverage
    multi = [st for st in stories if len({items[i]["outlet"] for i in st["ids"]}) >= 2 and st.get("text")]
    print(f"Reading coverage of {len(multi)} stories ...", flush=True)

    def one(st):
        lang = "en" if "en" in st["text"] else next(iter(st["text"]))
        headline, summary, _ = st["text"][lang]
        p = coverage.payload_for(0, items, st, headline, summary, bodies)
        ans = next(iter(coverage.ask(url, [p])), None)
        if ans:
            st["coverage"] = coverage.story_coverage(items, st, p, ans, bodies, decoder)
        return bool(ans)
    t = time.monotonic()
    with ThreadPoolExecutor(workers) as pool:
        done = sum(pool.map(one, multi))
    print(f"  {done} of {len(multi)} read ({round(time.monotonic() - t)} s)", flush=True)


def traits_rows(items, stories, bodies, date, instrument):
    """One row per article read today, for the outlet profiles (profiles.py): counts, not texts.
    "source" is who wrote it: the wire service when the byline says so (a CP story on CityNews is
    CP's), else the outlet; copies of the same text with no wire byline can't be credited to anyone
    and are marked, not profiled. "instrument" is the reading's prompt and model: profiles only add
    up rows read the same way."""
    import coverage
    out = []
    for n, st in enumerate(stories):
        cov = st.get("coverage")
        if not cov:
            continue
        only = [o for f in cov["only"] for o in f["outlets"]]
        copied = {o for g in cov["same"] for o in g}
        for i in st["ids"]:
            t = cov["articles"].get(i)
            if not t:
                continue
            outlet = items[i]["outlet"]
            wire = coverage.wire_of(items[i])
            out.append({"date": date, "scope": st["scope"], "story": n, "outlet": outlet,
                        "source": wire or outlet, "wire": bool(wire),
                        "unattributed_copy": outlet in copied and not wire,
                        "kind": t["kind"], "read": t["read"],
                        "words": len(coverage.text_of(items[i], bodies).split()),
                        "claims": len(t["claims"]), "loaded": len(t["loaded"]),
                        "sources": len(t["sources"]), "primary": sum(s["primary"] for s in t["sources"]),
                        "only": only.count(outlet), "off_lead": coverage.off_lead(t),
                        "left_out": len(t.get("left_out", [])), "shared": t.get("shared", 0),
                        "sides_quoted": t.get("sides_quoted", 0), "sides_of": t.get("sides_of", 0),
                        "headline_off": t.get("headline", "supported") != "supported",
                        "relies": bool(t.get("relies_on")),
                        "tilt": {coverage.actor_key(k): v for k, v in (t.get("tilt") or {}).items()} or None,
                        "tilt_rel": {coverage.actor_key(k): v for k, v in (t.get("tilt_rel") or {}).items()} or None,
                        "instrument": instrument})
    return out


def instrument(url):
    """The reading's identity: the coverage prompt's hash and the model the server has loaded."""
    import coverage
    import hashlib
    import urllib.request
    model = "unknown"
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/v1/models", timeout=10) as r:
            model = json.loads(r.read())["data"][0]["id"]
    except (OSError, KeyError, IndexError, ValueError):
        pass
    prompt = hashlib.sha1(coverage.PROMPT.read_bytes()).hexdigest()[:8]
    return f"{Path(model).name}|prompt {prompt}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--country", choices=["ca", "us"], default="ca")
    ap.add_argument("--date", help="the run's date (default: today)")
    ap.add_argument("--qwen", metavar="URL", default="http://127.0.0.1:8094")
    ap.add_argument("--no-bodies", action="store_true", help="read leads only")
    ap.add_argument("--keep-text", action="store_true", help="don't rewrite, even with candidate prompts")
    ap.add_argument("--workers", type=int, default=e.QWEN_PARALLEL)
    ap.add_argument("--push", action="store_true")
    a = ap.parse_args()
    e.configure(a.country)
    e.require_qwen(a.url if hasattr(a, "url") else a.qwen)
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

    # The bodies are fetched (network) while the summaries are rewritten (the model); the coverage
    # reading needs both.
    bodies = {}
    fetching_bodies = None
    if not a.no_bodies:
        import bodies as fetcher
        path = run_dir / "bodies.json"
        bodies = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        links = list(dict.fromkeys(items[i]["link"] for st in stories
                                   if len({items[j]["outlet"] for j in st["ids"]}) >= 2 for i in st["ids"]))
        print(f"Fetching bodies of {len(links)} articles ...", flush=True)
        fetching_bodies = ThreadPoolExecutor(1).submit(fetcher.fetch, links, bodies)

    prompts = None if a.keep_text else candidate_prompts(a.country)
    if prompts:
        e.CFG.prompts = prompts
        print(f"Rewriting with {prompts.relative_to(ROOT)} ...", flush=True)
        rewrite(items, stories, langs, a.qwen, source_first=len(langs) > 1)
        print(f"  rewritten ({round(time.monotonic() - t0)} s)", flush=True)

    if fetching_bodies:
        result, _ = fetching_bodies.result()
        path.write_text(json.dumps(bodies, ensure_ascii=False), encoding="utf-8")
        print(f"  {sum(v == 'full' for v in result.values())} of {len(result)} full texts "
              f"({round(time.monotonic() - t0)} s)", flush=True)

    import decoder
    inst = instrument(a.qwen)
    dec = decoder.load(a.country, inst) or decoder.run(a.country, a.qwen, inst)  # the reader's own lean, once per instrument
    read_coverage(items, stories, a.qwen, bodies, a.workers, dec)
    (run_dir / "lab-traits.json").write_text(json.dumps(
        {"articles": traits_rows(items, stories, bodies, date, inst)}, ensure_ascii=False), encoding="utf-8")
    (run_dir / "lab-stories.json").write_text(json.dumps({"stories": stories}, ensure_ascii=False, indent=1,
                                                         default=list), encoding="utf-8")
    e.CFG.out = ROOT / OUT[a.country]
    profiles.write(a.country, e.CFG.out)  # the outlets over the last 28 days, with today's rows
    note = ("Lab: " + (f"summaries from {prompts.relative_to(ROOT)}, " if prompts else "") +
            ("coverage read from article bodies where outlets allow it" if bodies else "coverage read from leads"))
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
