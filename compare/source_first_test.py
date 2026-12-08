#!/usr/bin/env python3
"""Both editions, source language first: each of a run's stories is written in the language of its
articles (write.txt), then translated into the other (translate-<lang>.txt), by the model at --url,
the same way editions_run.py --source-first does. Shown beside the run's own English and French.

    python3 compare/source_first_test.py runs/2026-12-04 --scopes QC canada ON --url http://127.0.0.1:8094 --tag qwen4

Output: compare/out/source-first-<run>-<tag>.md. Nothing is published.
"""
import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import editions_run as e  # noqa: E402
import prefilter  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--scopes", nargs="*")
    ap.add_argument("--url", default="http://127.0.0.1:8094")
    ap.add_argument("--tag", default="")
    ap.add_argument("--prompts", type=Path, help="another prompt folder (write.txt, translate-<lang>.txt)")
    ap.add_argument("--multi-outlet", type=int, metavar="N", help="only the first N stories with two or more outlets")
    ap.add_argument("--save", type=Path, help="also save the stories with their new text (for compare/bias_test.py --stories)")
    a = ap.parse_args()
    e.configure("ca")
    e.require_qwen(a.url if hasattr(a, "url") else a.qwen)
    if a.prompts:
        e.CFG.prompts = a.prompts.resolve()
    langs = list(e.CFG.languages)
    items = [it for it in json.loads((a.run / "articles.json").read_text(encoding="utf-8"))["items"]
             if not prefilter.drop_reason(it, country=e.CFG.id)]
    saved = json.loads(sorted(a.run.glob("stories-*.json"))[-1].read_text(encoding="utf-8"))["stories"]
    chosen = [st for st in saved if not a.scopes or st["scope"] in a.scopes]
    if a.multi_outlet:  # the stories compare/bias_test.py reads: the first N with two or more outlets
        chosen = [st for st in chosen if len({items[i]["outlet"] for i in st["ids"]}) >= 2][:a.multi_outlet]
    stories = [{k: v for k, v in st.items() if k != "text"} for st in chosen]
    src = [e.source_lang(items, st, langs) for st in stories]
    print(f"{len(stories)} stories, source languages {dict(Counter(src))}", flush=True)

    times = {}
    t0 = time.monotonic()
    for lang in langs:
        e.write(items, [st for st, x in zip(stories, src) if x == lang], lang, a.url)
    times["write"] = time.monotonic() - t0
    for lang in langs:
        t = time.monotonic()
        for other in langs:
            todo = [st for st, x in zip(stories, src) if x == other != lang and other in st.get("text", {})]
            if todo:
                e.write(items, todo, lang, a.url, source=other)
        times[f"translate to {lang}"] = time.monotonic() - t
    total = time.monotonic() - t0
    unwritten = {lang: sum(lang not in st.get("text", {}) for st in stories) for lang in langs}
    summary = (f"prompts {e.CFG.prompts.relative_to(ROOT)}; {len(stories)} stories (source {dict(Counter(src))}): {total:.0f} s "
               f"({', '.join(f'{k} {v:.0f} s' for k, v in times.items())}), "
               f"{e.USAGE['local_out']:,} tokens; unwritten {unwritten}")
    print(summary)

    md = [f"# Source language first vs the run: {a.run.name}\n", summary + "\n"]
    order = sorted(range(len(stories)), key=lambda n: (src[n] != "fr", n))  # French-source stories first
    for n in order:
        st, run, s = stories[n], chosen[n], src[n]
        md.append(f"\n## [{st['scope']}] source {s}: " + "; ".join(
            f"{items[i]['outlet']}: {items[i]['title'][:80]}" for i in st["ids"][:3]) + "\n")
        for lang in langs:
            new, old = st.get("text", {}).get(lang), run.get("text", {}).get(lang)
            how = "written" if lang == s else "translated"
            md.append(f"**{lang}, model ({how}):** {new[0] + ' | ' + new[1] if new else '(unwritten)'}\n")
            if new and len(st["ids"]) > 1:  # the notes: what each outlet's article adds
                md += [f"    - {items[i]['outlet']}: {new[2].get(i) or new[2].get(str(i), '')}" for i in st["ids"]]
                md.append("")
            md.append(f"**{lang}, run:** {old[0] + ' | ' + old[1] if old else ''}\n")
    out = ROOT / "compare" / "out" / f"source-first-{a.run.name}{'-' + a.tag if a.tag else ''}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Saved {out}")
    if a.save:
        a.save.write_text(json.dumps({"stories": [{**run, "text": st.get("text", {})} for run, st in zip(chosen, stories)]},
                                     ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Saved {a.save}")


if __name__ == "__main__":
    main()
