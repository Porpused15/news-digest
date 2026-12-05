#!/usr/bin/env python3
"""TranslateGemma test: translates an English edition's headlines, summaries and article notes to
Canadian French, and writes them beside Qwen's own French edition for the same day, when there
is one.

    python3 compare/translate_test.py editions/2026-12-04 --files on canada --url http://127.0.0.1:8091

Output: compare/out/translate-<date>.md (and the timing at the end of the run). Stdlib only.
Each field is its own call in TranslateGemma's prompt format, sent as a raw Gemma turn to
llama-server's /completion, so no chat template is involved.
"""
import argparse
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# TranslateGemma's recommended prompt (Ollama's model page): two blank lines before the text.
PROMPT = ("You are a professional English (en) to French (fr-CA) translator. Your goal is to accurately "
          "convey the meaning and nuances of the original English text while adhering to French grammar, "
          "vocabulary, and cultural sensitivities.\n"
          "Produce only the French translation, without any additional explanations or commentary. "
          "Please translate the following English text into French:\n\n\n{text}")


def translate(url, text):
    prompt = "<start_of_turn>user\n" + PROMPT.format(text=text) + "<end_of_turn>\n<start_of_turn>model\n"
    body = {"prompt": prompt, "n_predict": 1024, "temperature": 0.1, "top_k": 64, "top_p": 0.95,
            "stop": ["<end_of_turn>"], "cache_prompt": True}
    req = urllib.request.Request(url.rstrip("/") + "/completion", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        resp = json.loads(r.read())
    return resp["content"].strip(), resp.get("tokens_predicted", 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("day", help="an edition day folder, e.g. editions/2026-12-04")
    ap.add_argument("--files", nargs="*", help="which files (default: all)")
    ap.add_argument("--url", default="http://127.0.0.1:8091")
    ap.add_argument("--parallel", type=int, default=4)
    a = ap.parse_args()
    day = ROOT / a.day if not Path(a.day).is_absolute() else Path(a.day)
    names = a.files or sorted(p.stem for p in (day / "en").glob("*.json"))

    stories, seen = [], set()
    for n in names:
        en = json.loads((day / "en" / f"{n}.json").read_text(encoding="utf-8"))["stories"]
        fr_path = day / "fr" / f"{n}.json"
        fr = json.loads(fr_path.read_text(encoding="utf-8"))["stories"] if fr_path.exists() else []
        fr_by_link = {s["articles"][0]["link"]: s for s in fr if s["articles"]}
        for s in en:
            k = s["articles"][0]["link"] if s["articles"] else s["headline"]
            if k not in seen:
                seen.add(k)
                stories.append((n, s, fr_by_link.get(k)))

    jobs = []  # (story index, field, text)
    for i, (_, s, _) in enumerate(stories):
        jobs += [(i, "headline", s["headline"]), (i, "summary", s["summary"])]
        jobs += [(i, f"note{j}", a["angle"]) for j, a in enumerate(s["articles"]) if a.get("angle")]
    print(f"{len(stories)} stories, {len(jobs)} texts to translate, {a.parallel} at a time", flush=True)

    t0 = time.monotonic()
    with ThreadPoolExecutor(a.parallel) as pool:
        results = list(pool.map(lambda j: translate(a.url, j[2]), jobs))
    seconds = time.monotonic() - t0
    tokens = sum(n for _, n in results)
    out = {}
    for (i, field, _), (fr, _) in zip(jobs, results):
        out.setdefault(i, {})[field] = fr

    md = [f"# TranslateGemma vs Qwen French: {day.name}\n",
          f"{len(stories)} stories, {len(jobs)} texts, {tokens:,} tokens in {seconds:.0f} s "
          f"({tokens / max(seconds, 1):.1f} tokens/s with {a.parallel} at a time)\n"]
    for i, (n, s, q) in enumerate(stories):
        g = out.get(i, {})
        md.append(f"\n## [{n}] {s['headline']}\n")
        md.append(f"- **TranslateGemma:** {g.get('headline', '')}")
        if q: md.append(f"- **Qwen:** {q['headline']}")
        md.append(f"\n**English:** {s['summary']}\n")
        md.append(f"**TranslateGemma:** {g.get('summary', '')}\n")
        if q: md.append(f"**Qwen:** {q['summary']}\n")
        for j, art in enumerate(s["articles"]):
            if art.get("angle"):
                md.append(f"- {art['outlet']}: {g.get(f'note{j}', '')}")
    path = ROOT / "compare" / "out" / f"translate-{day.name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"{tokens:,} tokens in {seconds:.0f} s ({tokens / max(seconds, 1):.1f} tokens/s)")
    print(f"Saved {path}")


if __name__ == "__main__":
    main()
