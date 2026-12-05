#!/usr/bin/env python3
"""Another local model writing the English edition: the same stories a day's run grouped
(runs/<date>/stories-qwen.json), written again with the production write step and prompt by the
model at --url, then shown beside what Qwen wrote that morning.

    python3 compare/english_test.py runs/2026-12-04 --scopes ON canada --url http://127.0.0.1:8092

Output: compare/out/english-<run folder>.md, with the time and tokens. Nothing is published.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import editions_run as e  # noqa: E402
import prefilter  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path, help="a run folder, e.g. runs/2026-12-04")
    ap.add_argument("--scopes", nargs="*", help="which scopes (canada, international, ON, ...); default all")
    ap.add_argument("--url", default="http://127.0.0.1:8092")
    ap.add_argument("--country", default="ca")
    ap.add_argument("--tag", default="", help="added to the output name, e.g. 26b")
    a = ap.parse_args()
    e.configure(a.country)
    run = a.run
    items = [it for it in json.loads((run / "articles.json").read_text(encoding="utf-8"))["items"]
             if not prefilter.drop_reason(it, country=e.CFG.id)]  # what the run's ids refer to
    saved = json.loads((run / "stories-qwen.json").read_text(encoding="utf-8"))["stories"]
    chosen = [st for st in saved if not a.scopes or st["scope"] in a.scopes]
    stories = [{k: v for k, v in st.items() if k != "text"} for st in chosen]
    print(f"{len(stories)} stories from {run}", flush=True)

    t0 = time.monotonic()
    e.write(items, stories, "en", a.url)
    seconds = time.monotonic() - t0
    tokens = e.USAGE["local_out"]

    md = [f"# Local model vs Qwen, English: {run.name}\n",
          f"{len(stories)} stories, {tokens:,} tokens in {seconds:.0f} s ({tokens / max(seconds, 1):.1f} tokens/s), "
          f"{sum('en' not in st.get('text', {}) for st in stories)} unwritten, "
          f"{sum(not st.get('text', {}).get('en', ('', 'x'))[1] for st in stories)} with no summary\n"]
    for st, q in zip(stories, chosen):
        new = st.get("text", {}).get("en")
        old = q.get("text", {}).get("en")
        md.append(f"\n## [{st['scope']}] " + "; ".join(items[i]["title"][:90] for i in st["ids"][:2]) + "\n")
        md.append(f"- **Model:** {new[0] if new else '(unwritten)'}")
        md.append(f"- **Qwen:** {old[0] if old else ''}\n")
        md.append(f"**Model:** {new[1] if new else ''}\n")
        md.append(f"**Qwen:** {old[1] if old else ''}\n")
        notes_new = (new or [None, None, {}])[2] or {}
        notes_old = (old or [None, None, {}])[2] or {}
        for i in st["ids"]:
            md.append(f"- {items[i]['outlet']}: {notes_new.get(i) or notes_new.get(str(i), '')} "
                      f"| Qwen: {notes_old.get(i) or notes_old.get(str(i), '')}")
    path = ROOT / "compare" / "out" / f"english-{run.name}{'-' + a.tag if a.tag else ''}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(md[1].strip())
    print(f"Saved {path}")


if __name__ == "__main__":
    main()
