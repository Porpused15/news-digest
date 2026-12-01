#!/usr/bin/env python3
"""Recover the complete stories from a local run that was cut off (output token cap), save
them in the scorer's format, and show a sample.

    python3 compare/salvage.py compare/out/qwen-v2_raw.txt [name]
Then: python3 compare/score.py compare/out/local_results.json
"""
import json
import sys
from collections import Counter
from pathlib import Path

raw_path = Path(sys.argv[1])
name = sys.argv[2] if len(sys.argv) > 2 else raw_path.stem.replace("_raw", "") + "-partial"
text = raw_path.read_text(encoding="utf-8")
ROOT = Path(__file__).resolve().parent
items = json.loads((ROOT / "fixtures" / "2026-11-24.json").read_text(encoding="utf-8"))["items"]

# Walk the top-level array object by object; stop at the first one that doesn't parse.
dec = json.JSONDecoder()
pos = text.index("[") + 1
raw = []
while True:
    while pos < len(text) and text[pos] in " \t\r\n,":
        pos += 1
    if pos >= len(text) or text[pos] == "]":
        break
    try:
        obj, pos = dec.raw_decode(text, pos)
    except json.JSONDecodeError:
        break
    raw.append(obj)

stories, used = [], set()
for st in raw:
    ids = [i for i in dict.fromkeys(st.get("article_ids", [])) if 0 <= i < len(items) and i not in used]
    if ids:
        used.update(ids)
        stories.append({"level": st.get("level"), "topic": st.get("topic"),
                        "headline": st.get("headline", ""), "summary": st.get("summary", ""), "ids": ids})

ws = sum(1 for c in text if c in " \n\t")
print(f"{len(raw)} complete stories recovered ({len(stories)} after clean-up) from {len(text):,} chars; "
      f"{ws * 100 // max(len(text), 1)}% of the output was whitespace/indentation")
dupes = [h for h, n in Counter(s["headline"] for s in stories).items() if n > 1]
print(f"repeated headlines: {len(dupes)}", dupes[:3])
print("levels:", dict(Counter(s["level"] for s in stories)))
print("last complete story:", stories[-1]["headline"] if stories else "-")

out = ROOT / "out" / "local_results.json"
out.parent.mkdir(exist_ok=True)
results = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
results[name] = {"seconds": None, "stories": stories, "partial": True}
out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")

print("\nSample (first 3 and 2 from the middle):")
for st in stories[:3] + stories[len(stories) // 2: len(stories) // 2 + 2]:
    print(f"- [{st['level']} / {st['topic']}] {st['headline']}\n  {st['summary']}")
    for i in st["ids"][:3]:
        print(f"    · {items[i]['outlet']}: {items[i]['title'][:90]}")
