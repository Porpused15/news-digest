#!/usr/bin/env python3
"""Find papers on a question and collect the legally open copies.

Searches OpenAlex (titles, abstracts, full text), keeps metadata for every hit, downloads the open-access
version where OpenAlex knows one (publisher OA, repositories, preprints), and extracts its text so Qwen
can quote from it. Closed papers are listed with their DOIs, nothing more.

    python3 research/papers.py "by-election turnout Canada" --n 25 --since 1990 --out research/papers/byelections

Output in --out: index.json (one record per paper, abstract included), text/<id>.txt for each open copy,
closed.txt (DOI and title of papers with no open copy).
Environment (both optional): OPENALEX_API_KEY, OPENALEX_MAILTO (OpenAlex's polite pool).
"""
import argparse, json, os, re, subprocess, sys, tempfile, time, urllib.parse
from pathlib import Path
import requests

API = "https://api.openalex.org/works"
UA = "news-digest-research/1.0 (personal research; open-access copies only)"
FIELDS = "id,doi,title,publication_year,authorships,primary_location,cited_by_count,open_access,best_oa_location,abstract_inverted_index"


def search(query, n, since):
    params = {"search": query, "per_page": min(n, 200), "select": FIELDS}
    if since: params["filter"] = f"from_publication_date:{since}-01-01"
    if os.environ.get("OPENALEX_API_KEY"): params["api_key"] = os.environ["OPENALEX_API_KEY"]
    if os.environ.get("OPENALEX_MAILTO"): params["mailto"] = os.environ["OPENALEX_MAILTO"]
    r = requests.get(API, params=params, headers={"User-Agent": UA}, timeout=60)
    r.raise_for_status()
    return r.json()["results"][:n]


def abstract(inv):
    """OpenAlex stores abstracts as word -> positions."""
    if not inv: return ""
    words = sorted((p, w) for w, ps in inv.items() for p in ps)
    return " ".join(w for _, w in words)


def record(w):
    loc = w.get("primary_location") or {}
    oa = w.get("best_oa_location") or {}
    return {
        "id": w["id"].rsplit("/", 1)[-1],
        "doi": (w.get("doi") or "").replace("https://doi.org/", ""),
        "title": w.get("title") or "",
        "year": w.get("publication_year"),
        "authors": [a["author"]["display_name"] for a in (w.get("authorships") or [])][:8],
        "venue": ((loc.get("source") or {}).get("display_name")) or "",
        "cited_by": w.get("cited_by_count", 0),
        "oa_status": (w.get("open_access") or {}).get("oa_status"),
        "oa_pdf": oa.get("pdf_url"),
        "oa_page": oa.get("landing_page_url"),
        "abstract": abstract(w.get("abstract_inverted_index")),
        "text_file": None,
    }


def to_text(body, ctype):
    """PDF via pdftotext; HTML by stripping tags (good enough for quoting, not for layout)."""
    if body[:5] == b"%PDF-" or "pdf" in ctype:
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(body); f.flush()
            out = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, timeout=120)
        return out.stdout.decode("utf-8", "replace")
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(body, "html.parser")
    for t in soup(["script", "style", "nav", "header", "footer"]): t.decompose()
    return re.sub(r"\n{3,}", "\n\n", soup.get_text("\n"))


def fetch(rec, textdir):
    for url in (rec["oa_pdf"], rec["oa_page"]):
        if not url: continue
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=60)
            if r.status_code != 200: continue
            text = to_text(r.content, r.headers.get("content-type", ""))
            if len(text) < 8000: continue   # a landing page or paywall stub, not the paper
            p = textdir / f"{rec['id']}.txt"
            p.write_text(f"{rec['title']} ({rec['year']})\nSource: {url}\n\n{text}")
            rec["text_file"] = str(p.relative_to(textdir.parent)); rec["text_url"] = url
            return
        except Exception as e:
            print(f"  {rec['id']}: {url}: {e}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query"); ap.add_argument("--n", type=int, default=25)
    ap.add_argument("--since", type=int); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out); textdir = out / "text"; textdir.mkdir(parents=True, exist_ok=True)
    recs = [record(w) for w in search(a.query, a.n, a.since)]
    for rec in recs:
        if rec["oa_pdf"] or rec["oa_page"]:
            fetch(rec, textdir); time.sleep(1)
    (out / "index.json").write_text(json.dumps({"query": a.query, "since": a.since, "papers": recs}, indent=1, ensure_ascii=False))
    closed = [r for r in recs if not r["text_file"]]
    (out / "closed.txt").write_text("".join(f"{r['doi'] or r['id']}\t{r['year']}\t{r['title']}\n" for r in closed))
    print(f"{len(recs)} papers: {len(recs) - len(closed)} with open text, {len(closed)} closed (listed in closed.txt)")


if __name__ == "__main__":
    main()
