#!/usr/bin/env python3
"""Editions run: today's articles for every edition, sorted, grouped and written by DeepSeek.

  1. Fetch the national and international feeds and every region's feeds (regions/regions.json),
     then drop by code what is never news here (prefilter.py: sports, entertainment, life,
     obituaries, cartoons, letters, opinion, world news with no Canadian mention).
  2. Sort (prompts/editions/classify.txt, batches): keep or drop each article; level
     (international, canada, province, region), province, and every region it concerns.
  3. Group (group.txt): one call per scope (International, Canada, each province with its
     regions); a story is a region story when most of its articles are regional, and then
     goes into every region its articles name (docs/editions.md, decision 1).
  4. Write (write.txt): headline, summary and per-article notes, once per story and language.
  5. Publish into editions/: every level's file for the day, then regions.json, index.json last.

Needs: feedparser (sudo apt install python3-feedparser) and the DeepSeek key, either in the
environment (DEEPSEEK_API_KEY) or in a file only you can read, made once:
    mkdir -p ~/.config/news-digest && install -m 600 /dev/null ~/.config/news-digest/deepseek.key
    read -s k && printf %s "$k" > ~/.config/news-digest/deepseek.key && unset k
    python3 editions_run.py                      # English and French
    python3 editions_run.py --languages en       # English only
    # DeepSeek sorts and groups, the local Qwen (CODE mode) writes:
    python3 editions_run.py --qwen http://127.0.0.1:8090
    # write again with Qwen, reusing an earlier run's articles, sort and groups (no DeepSeek):
    python3 editions_run.py --articles runs/<date>/articles.json --groups runs/<date>/stories.json \\
        --qwen http://127.0.0.1:8090
Working files (articles, sort answers, stories) go to runs/<date>/ for checking.
"""
import argparse
import http.client
import json
import os
import re
import shutil
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import fetching
import prefilter
import sitemap

ROOT = Path(__file__).resolve().parent
API = os.environ.get("DEEPSEEK_API_URL", "https://api.deepseek.com/chat/completions")  # override: tests
MODEL = "deepseek-flash"

COUNTRIES = {"ca": ROOT / "regions", "us": ROOT / "us"}


class Country:
    """One country's settings, from its folder: country.json (editorial settings), regions.json
    (provinces or states, and regions with their feeds) and national.json (national and
    international feeds). Set once by configure() at the start of a run."""

    def __init__(self, folder: Path):
        c = json.loads((folder / "country.json").read_text(encoding="utf-8"))
        geo = json.loads((folder / "regions.json").read_text(encoding="utf-8"))
        self.id = c["id"]                      # the national level's file and the sort's level name
        self.name = c["name"]
        self.out = ROOT / c["out"]
        self.prompts = ROOT / c["prompts"]
        self.tz = ZoneInfo(c["timezone"])
        self.state_word = c["state_word"]      # "province" / "state"
        self.languages = c["languages"]        # code -> the name the writing prompt gets
        self.topics = c["topics"]
        self.topic_names = {lang: dict(zip(self.topics, names)) for lang, names in c["topic_names"].items()}
        self.scope_names = c["scope_names"]
        self.provinces = {p["code"]: p["name"] for p in geo["provinces"]}
        self.regions_file = folder / "regions.json"
        self.national = json.loads((folder / "national.json").read_text(encoding="utf-8"))

    def topic(self, name: str, lang: str) -> str:
        """A topic's name in the edition's language (the sort works with the English names)."""
        return self.topic_names.get(lang, {}).get(name, name)


CFG: Country = None  # set by configure()


def configure(code: str) -> Country:
    global CFG
    CFG = Country(COUNTRIES[code])
    return CFG


USAGE = Counter()
STEP_USAGE: dict[str, Counter] = {}  # per step, filled by deepseek()


# ------------------------------------------------------------------------------ DeepSeek

KEY_FILE = Path(os.environ.get("DEEPSEEK_API_KEY_FILE", Path.home() / ".config" / "news-digest" / "deepseek.key"))
NO_KEY = (f"No DeepSeek key: set DEEPSEEK_API_KEY, or put the key in {KEY_FILE} (mode 600; see the top of "
          f"editions_run.py)")


def api_key() -> str | None:
    """The environment first; else the key file, refused if anyone but its owner can read it.
    A systemd service can pass it as a credential named "deepseek" (LoadCredential=)."""
    if os.environ.get("DEEPSEEK_API_KEY"):
        return os.environ["DEEPSEEK_API_KEY"].strip()
    creds = os.environ.get("CREDENTIALS_DIRECTORY")
    for f in ([Path(creds) / "deepseek"] if creds else []) + [KEY_FILE]:
        if f.is_file():
            if f.stat().st_mode & 0o077 and f == KEY_FILE:
                sys.exit(f"{f} is readable by others: chmod 600 {f}")
            return f.read_text(encoding="utf-8").strip() or None
    return None


def deepseek(prompt: str, effort: str, step: str, max_tokens: int = 32000) -> list:
    """One JSON-mode call; returns the list inside the answer's object. Retries twice. Usage is
    counted per step (sort, group, write) for the cost lines at the end of the run."""
    key = api_key()
    if not key:
        sys.exit(NO_KEY)
    body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens,
            "response_format": {"type": "json_object"}}
    if effort == "none":
        body["thinking"] = {"type": "disabled"}
    else:
        body["thinking"] = {"type": "enabled"}
        body["reasoning_effort"] = effort
    for attempt in range(3):
        try:
            req = urllib.request.Request(API, json.dumps(body).encode(), {"Content-Type": "application/json",
                                                         "Authorization": f"Bearer {key}"})
            with urllib.request.urlopen(req, timeout=900) as r:
                resp = json.loads(r.read())
            u = resp.get("usage") or {}
            for c in (USAGE, STEP_USAGE.setdefault(step, Counter())):
                c["in_miss"] += u.get("prompt_cache_miss_tokens", u.get("prompt_tokens", 0))
                c["in_hit"] += u.get("prompt_cache_hit_tokens", 0)
                c["out"] += u.get("completion_tokens", 0)
                c["reasoning"] += (u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
                c["calls"] += 1
            choice = resp["choices"][0]
            content = choice["message"].get("content")
            if choice.get("finish_reason") == "length":
                body["max_tokens"] *= 2  # the reasoning ran out of room: the next try gets twice as much
            if not content or choice.get("finish_reason") == "length":  # cut off, or no answer at all
                raise ValueError(f"no complete answer (finish_reason {choice.get('finish_reason')}, "
                                 f"{u.get('completion_tokens', 0):,} tokens)")
            data = json.loads(content)
            if isinstance(data, dict):
                data = next((v for v in data.values() if isinstance(v, list)), [])
            return data
        except (OSError, http.client.HTTPException, ValueError, KeyError) as e:  # URLError: OSError; JSON: ValueError
            if isinstance(e, urllib.error.HTTPError) and e.code in (400, 401, 402):
                raise SystemExit(f"DeepSeek refused the request: HTTP {e.code} {e.read()[:300]!r}")
            print(f"  DeepSeek call failed ({e}); {'retrying' if attempt < 2 else 'giving up'}", file=sys.stderr)
            time.sleep(10 * (attempt + 1))
    return []


WRITE_SCHEMA = {"type": "object", "properties": {"stories": {"type": "array", "items": {
    "type": "object", "properties": {
        "story": {"type": "integer"}, "headline": {"type": "string"}, "summary": {"type": "string"},
        "notes": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "integer"}, "angle": {"type": "string"}}, "required": ["id", "angle"]}},
        # optional: the proper names in the text, as written (a prompt that asks for them gets them)
        "names": {"type": "array", "items": {"type": "string"}}},
    "required": ["story", "headline", "summary", "notes"]}}}, "required": ["stories"]}


def qwen(url: str, prompt: str, schema: dict = WRITE_SCHEMA, temperature: float = 0.7) -> list:
    """One call to the local llama-server (thinking off, JSON schema enforced); returns the list
    inside the answer's object. Retries once."""
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": 24000,
            "temperature": temperature, "top_p": 0.8, "top_k": 20,
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True,
                                                                       "schema": schema}},
            "chat_template_kwargs": {"enable_thinking": False}}
    for attempt in range(2):
        try:
            req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=4 * 3600) as r:
                resp = json.loads(r.read())
            USAGE["local_out"] += (resp.get("timings") or {}).get("predicted_n") or 0
            data = json.loads(resp["choices"][0]["message"].get("content") or "{}")
            return next((v for v in data.values() if isinstance(v, list)), [])
        except (OSError, http.client.HTTPException, json.JSONDecodeError, KeyError, AttributeError) as e:
            print(f"  Qwen call failed ({e}); {'retrying' if not attempt else 'giving up'}", file=sys.stderr)
    return []


def require_qwen(url: str):
    """Stop at once when the local server isn't answering (e.g. still in voice mode), rather than
    letting every call fail and writing empty results."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/health", timeout=10):
            return
    except OSError as err:
        sys.exit(f"Qwen isn't answering on {url} ({err}): is the server in news mode (mode-news)?")


MODELS = {"sort": "deepseek", "group": "deepseek"}  # set in main (--sorter, --grouper)
QWEN_URL = {"url": None}  # the local server (--qwen): writing, and sorting/grouping when chosen
GROUP_FAILURES = []  # scopes left ungrouped (one story per article) after every attempt


def sort_schema():
    return {"type": "object", "properties": {"articles": {"type": "array", "items": {
        "type": "object", "properties": {
            "id": {"type": "integer"}, "in": {"type": "boolean"},
            "level": {"type": "string", "enum": ["international", CFG.id, "province", "region", ""]},
            "province": {"type": "string"}, "regions": {"type": "array", "items": {"type": "string"}}},
        "required": ["id", "in", "level", "province", "regions"]}}}, "required": ["articles"]}


def group_schema():
    return {"type": "object", "properties": {"stories": {"type": "array", "items": {
        "type": "object", "properties": {
            "event": {"type": "string"}, "article_ids": {"type": "array", "items": {"type": "integer"}},
            "topic": {"type": "string", "enum": CFG.topics}},
        "required": ["event", "article_ids", "topic"]}}}, "required": ["stories"]}


def ask(prompt: str, step: str, schema: dict, model: str = None) -> list:
    """A sorting or grouping call: DeepSeek (low reasoning) or the local Qwen (schema, low temperature)."""
    if (model or MODELS[step]) == "qwen":
        return qwen(QWEN_URL["url"], prompt, schema, temperature=0.2)
    return deepseek(prompt, "low", step)


def workers(step):
    return QWEN_PARALLEL if MODELS[step] == "qwen" else 6


def cost_estimate() -> str:
    """deepseek-flash list prices (USD per million): input 0.15 (cache hit 0.003), output 0.60;
    double at peak (weekdays 01-04 and 06-10 UTC). An estimate: check the platform's billing."""
    now = datetime.now(timezone.utc)
    peak = now.weekday() < 5 and (1 <= now.hour < 4 or 6 <= now.hour < 10)

    def line(u):
        usd = (u["in_miss"] * 0.15 + u["in_hit"] * 0.003 + u["out"] * 0.60) / 1e6 * (2 if peak else 1)
        reasoning = f" ({u['reasoning']:,} reasoning)" if u["reasoning"] else ""
        return (f"{u['calls']} calls, {u['in_miss'] + u['in_hit']:,} tokens in ({u['in_hit']:,} cached), "
                f"{u['out']:,} out{reasoning}: about ${usd:.3f}")

    steps = "".join(f"\n  {step}: {line(u)}" for step, u in STEP_USAGE.items())
    return line(USAGE) + (" (peak price)" if peak else "") + steps


# ------------------------------------------------------------------------------ Steps

BLOCKED_FILE = ROOT / "blocked_domains.txt"


def blocked_domains() -> set:
    """Outlets that asked to be left out (blocked_domains.txt): one domain per line, # comments."""
    if not BLOCKED_FILE.exists():
        return set()
    lines = (l.split("#", 1)[0].strip().lower() for l in BLOCKED_FILE.read_text(encoding="utf-8").splitlines())
    return {l for l in lines if l}


def is_blocked(url: str, domains: set) -> bool:
    from urllib.parse import urlsplit
    host = (urlsplit(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in domains)


def fetch(regions):
    """Every feed of the regions and the national list, fetched once each. Articles are keyed by
    the feed they came from (its label, e.g. "CBC Toronto"), which gives their region hint; readers
    see the feed's outlet ("CBC News")."""
    blocked = blocked_domains()
    feeds, hint, outlet_of = {}, {}, {}

    def add(f, region=None):
        if blocked and is_blocked(f["url"], blocked):
            return
        label = f.get("feed", f["outlet"])
        specs = feeds.setdefault(label, [])
        if all(fetching.feed_url(x) != f["url"] for x in specs):
            specs.append({k: f[k] for k in ("url", "paths", "skip") if k in f})
        outlet_of[label] = f["outlet"]
        if region:
            hint.setdefault(label, set()).add(region)

    for r in regions:  # regional feeds first: an article both carry keeps its region hint
        for f in r["feeds"]:
            add(f, r["id"])
    for f in CFG.national:
        add(f)
    print(f"Fetching {sum(map(len, feeds.values()))} feeds from {len(feeds)} sources ...", flush=True)
    items, errors, _ = fetching.fetch_items(feeds, 24)
    if blocked:  # their articles carried by another outlet's feed
        before = len(items)
        items = [it for it in items if not is_blocked(it["link"], blocked)]
        if before > len(items):
            print(f"  {before - len(items)} articles from blocked outlets dropped", flush=True)
    for it in items:
        it["feed_regions"] = sorted(hint.get(it["outlet"], ()))
        it["outlet"] = outlet_of.get(it["outlet"], it["outlet"])
        it["also_in"] = sorted({outlet_of.get(o, o) for o in it["also_in"]} - {it["outlet"]})
    return items, errors


def area(r) -> str:
    """What a region covers, from the Census lists in regions.json: a metro's counties (with the
    state when it spans several), a Canadian region's census divisions (the unnamed "Division No."
    ones are left out). The sort looks these up rather than recalling metro boundaries."""
    if r.get("counties"):
        multi = len(r["provinces"]) > 1
        return ", ".join(c["name"] + (f" {c['state']}" if multi else "") for c in r["counties"])
    return ", ".join(d["name"] for d in r.get("census_divisions", []) if not d["name"].startswith("Division No."))


def classify(items, regions, batch):
    # (the US "statewide" choices aren't places to sort into: state-level is the province level)
    region_lines = "\n".join(f"{r['id']}: {r['name']}, {'/'.join(r['provinces'])}" + (f"; {area(r)}" if area(r) else "") for r in regions
                             if not r["id"].endswith("-statewide"))
    template = (CFG.prompts / "classify.txt").read_text(encoding="utf-8")

    def run(chunk_ids):
        arts = [{"id": i, "outlet": items[i]["outlet"], "feed_regions": items[i]["feed_regions"],
                 "title": items[i]["title"], "description": items[i]["description"]} for i in chunk_ids]
        out = ask(template.format(articles=json.dumps(arts, ensure_ascii=False), regions=region_lines), "sort",
                  sort_schema())
        return {d.get("id"): d for d in out if isinstance(d, dict)}

    chunks = [list(range(len(items)))[b:b + batch] for b in range(0, len(items), batch)]
    print(f"Sorting {len(items)} articles in {len(chunks)} batches ...", flush=True)
    answers = {}
    with ThreadPoolExecutor(workers("sort")) as pool:
        for a in pool.map(run, chunks):
            answers.update(a)
    return answers


def place(ans, items, i, regions_by_id):
    """Clean up one sort answer: (level, province, region ids) or None when dropped."""
    a = ans.get(i)
    if not a or a.get("in") is not True:
        return None
    level = a.get("level")
    prov = (a.get("province") or "").upper()
    regs = [r for r in a.get("regions") or [] if r in regions_by_id]
    if level == "region":
        if not regs:  # fall back on the feeds that carried it, within the province
            regs = [r for r in items[i]["feed_regions"] if prov in regions_by_id[r]["provinces"]]
        if prov not in CFG.provinces and regs:
            prov = regions_by_id[regs[0]]["provinces"][0]
        regs = [r for r in regs if prov in regions_by_id[r]["provinces"]]
        if not regs:
            level = "province"
    if level in ("province", "region") and prov not in CFG.provinces:
        level = CFG.id
    if level not in ("international", CFG.id, "province", "region"):
        level = CFG.id
    return level, (prov if level in ("province", "region") else ""), (regs if level == "region" else [])


def group(items, placed, regions_by_id):
    """Stories per scope, in significance order: {scope, files, topic, event, ids}."""
    scopes = {}
    for i, (level, prov, _) in placed.items():
        scopes.setdefault(level if level in ("international", CFG.id) else prov, []).append(i)
    template = (CFG.prompts / "group.txt").read_text(encoding="utf-8")

    def run(scope):
        ids = scopes[scope]
        arts = [{"id": i, "outlet": items[i]["outlet"], "level": placed[i][0], "regions": placed[i][2],
                 "title": items[i]["title"], "description": items[i]["description"]} for i in ids]
        name = CFG.scope_names.get(scope) or f"{CFG.provinces[scope]} ({CFG.state_word} and its regions)"
        prompt = template.format(articles=json.dumps(arts, ensure_ascii=False), scope=name, topics=", ".join(CFG.topics))
        out = ask(prompt, "group", group_schema())
        other = "deepseek" if MODELS["group"] == "qwen" else "qwen"
        if not out and len(ids) > 1 and (QWEN_URL["url"] if other == "qwen" else api_key()):
            # no usable answer even after retrying: the other model groups this scope (the two
            # matched on 98-99% of grouped pairs in the comparison runs)
            print(f"  {scope}: no grouping from {MODELS['group']}; grouping with {other}", flush=True)
            out = ask(prompt, "group", group_schema(), model=other)
        if not out and len(ids) > 1:
            GROUP_FAILURES.append(scope)
            print(f"  WARNING {scope}: not grouped, {len(ids)} articles become single stories", flush=True)
        stories, used = [], set()
        for g in out:
            sids = [i for i in dict.fromkeys(g.get("article_ids") or []) if i in ids and i not in used]
            if sids:
                used.update(sids)
                stories.append({"event": g.get("event", ""), "ids": sids,
                                "topic": g.get("topic") if g.get("topic") in CFG.topics else "Other public interest"})
        stories += [{"event": "", "ids": [i], "topic": "Other public interest"} for i in ids if i not in used]
        for st in stories:
            st["scope"] = scope
            st["files"] = files_for(scope, st["ids"], placed, regions_by_id)
        return stories

    print(f"Grouping {len(placed)} kept articles in {len(scopes)} scopes ...", flush=True)
    with ThreadPoolExecutor(workers("group")) as pool:
        return [st for res in pool.map(run, list(scopes)) for st in res]


def files_for(scope, ids, placed, regions_by_id):
    """Which level files a story goes into. In a province: a region story (most of its articles
    regional) goes into every region they name; a region that is the whole province (PEI, the
    territories) has no file of its own, so its stories go to the province's."""
    if scope in ("international", CFG.id):
        return [scope]
    regional = [i for i in ids if placed[i][0] == "region"]
    if len(regional) * 2 <= len(ids):
        return [scope.lower()]
    regs = list(dict.fromkeys(r for i in regional for r in placed[i][2]))
    files = [r for r in regs if not regions_by_id[r]["whole_province"]]
    return files or [scope.lower()]


MAX_ARTICLES = 6  # links per story; the grouper lists the most informative first


def pick_articles(items, ids):
    """At most MAX_ARTICLES, one per outlet before a second from any outlet, in the grouper's order.
    Done before writing, so the summary only draws on articles the reader can open."""
    first, rest, seen = [], [], set()
    for i in ids:
        (rest if items[i]["outlet"] in seen else first).append(i)
        seen.add(items[i]["outlet"])
    keep = set((first + rest)[:MAX_ARTICLES])
    return [i for i in ids if i in keep]


def fix_slug_titles(items, stories):
    """Torstar's sitemaps have no headlines (sorting used the URL slug): fetch the page's own
    headline for kept articles; drop an article whose headline can't be had, and an empty story."""
    for st in stories:
        for i in list(st["ids"]):
            if items[i].pop("title_from_slug", False):
                title = sitemap.page_title(fetching.polite_get, items[i]["link"])
                if title:
                    items[i]["title"] = title
                else:
                    st["ids"].remove(i)
    return [st for st in stories if st["ids"]]


QWEN_PARALLEL = 4  # writing calls at once on the local server (llama-qwen runs with -np 4 -kvu)
WRITE_CHUNK = 25  # stories per writing call: a long answer drifts (Qwen's 82-story French call slid into English)
# Closed-class words (articles, conjunctions, prepositions, auxiliaries) say which language prose is
# written in; names don't. Lingua's detector weighs names heavily (an English sentence about the
# Coalition Avenir Québec reads 92% French to it), so it only decides text with neither kind.
FUNCTION_WORDS = {
    "en": re.compile(r"\b(the|and|of|to|in|is|was|for|with|that|which|said|would|were|has|have|from|by)\b", re.I),
    "fr": re.compile(r"\b(le|la|les|des|du|une|et|est|pour|dans|qui|aux|au|sur|pas|avec|ont|sont|cette)\b", re.I),
}
_detector = None


def prose_lang(text: str, detector: bool = True) -> str | None:
    """"en" or "fr", or None when the text gives no clear answer (or, without [detector], has no
    function words to go by)."""
    counts = {lang: len(words.findall(text)) for lang, words in FUNCTION_WORDS.items()}
    top, second = sorted(counts.values(), reverse=True)
    if top >= 2 and top >= 2 * second:
        return max(counts, key=counts.get)
    if top or not detector:  # mixed function words, or none and no detector wanted: no clear answer
        return None
    global _detector
    if _detector is None:
        try:
            from lingua import Language, LanguageDetectorBuilder
            _detector = (LanguageDetectorBuilder.from_languages(Language.ENGLISH, Language.FRENCH)
                         .with_minimum_relative_distance(0.25).build())  # unsure: no answer
        except ImportError:  # requirements.txt not installed: say so once
            print("WARNING: lingua-language-detector isn't installed (pip install -r requirements.txt)", flush=True)
            _detector = False
    found = _detector.detect_language_of(text) if _detector and text.strip() else None
    return found.iso_code_639_1.name.lower() if found else None


def wrong_language(lang, headline, summary):
    """A story that came back in the other language (either way). Only on the evidence of function
    words: a headline of names alone ("Plateau-Mont-Royal bans cars on rue Saint-Denis") is no reason
    to throw a story away."""
    found = prose_lang(f"{headline} {summary}", detector=False)
    return found is not None and found != lang


def article_lang(it) -> str:
    """"fr" or "en": the language the article's feed declares (RSS <language>, news:language);
    for a feed that declares none, the language of its title and description (English if unclear)."""
    if it.get("lang") in ("en", "fr"):
        return it["lang"]
    return prose_lang(f"{it['title']} {it.get('description') or ''}") or "en"


def source_lang(items, st, langs) -> str:
    """The language most of a story's articles are in (a tie goes to its first, most informative
    article's), when the editions are written in it; otherwise the first edition language."""
    ls = [article_lang(items[i]) for i in st["ids"]]
    count = Counter(ls)
    best = max(count, key=lambda x: (count[x], x == ls[0]))
    return best if best in langs else langs[0]


def plain(text: str) -> str:
    """Lowercase without accents: "Québec" and "Quebec" are the same name for attestation."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


TEXT_LOCK = threading.Lock()  # languages are written side by side into the same stories
MARKER = re.compile(r"⟦(\d+)⟧")


def masked(names, corpus):
    """The names a translation must carry across unchanged (conservation): those with no attested
    form in the target language, i.e. not found (accents aside) in that language's articles today.
    Longest first, so a name inside a longer one doesn't break it."""
    return sorted((n for n in names if n and plain(n) not in corpus), key=len, reverse=True)


def mask(text, names):
    for k, n in enumerate(names, 1):
        text = text.replace(n, f"⟦{k}⟧")
    return text


def unmask(text, names):
    return MARKER.sub(lambda m: names[int(m.group(1)) - 1] if 0 < int(m.group(1)) <= len(names) else m.group(0), text)


def write(items, stories, lang, qwen_url=None, source=None):
    """Fills st["text"][lang] = (headline, summary, {id: note}). Calls of at most WRITE_CHUNK
    stories from one scope, several at once (the local Qwen: QWEN_PARALLEL). Stories that
    come back missing, unsummarized (with descriptions to go on) or in the wrong language get one more try, in their own smaller calls.
    With source: translate each story's st["text"][source] into lang (translate-<lang>.txt), the
    articles only as a reference for names and terms. Names the writer listed that have no attested
    form in lang are replaced by markers (⟦1⟧...) for the translation and put back after it, the
    "do not translate" mechanism of machine translation: a name the model never sees as text can't
    be swapped for one it thinks it knows."""
    template = (CFG.prompts / (f"translate-{lang}.txt" if source else "write.txt")).read_text(encoding="utf-8")
    corpus = "\n".join(plain(f"{it['title']} {it.get('description') or ''}")
                       for it in items if article_lang(it) == lang) if source else ""

    def chunks(sts):
        by_scope = {}
        for st in sts:
            by_scope.setdefault(st["scope"], []).append(st)
        return [(scope, ss[k:k + WRITE_CHUNK]) for scope, ss in by_scope.items()
                for k in range(0, len(ss), WRITE_CHUNK)]

    def run(job, last_try=False):
        scope, sts = job
        payload = [{"story": n, "articles": [
            {"id": i, "outlet": items[i]["outlet"], "author": items[i]["author"], "title": items[i]["title"],
             "description": items[i]["description"]} for i in st["ids"]]} for n, st in enumerate(sts)]
        keep = [masked(st.get("names", {}).get(source, []), corpus) if source else [] for st in sts]
        if source:
            for p, st, names in zip(payload, sts, keep):
                headline, summary, notes = st["text"][source]
                p.update(headline=mask(headline, names), summary=mask(summary, names),
                         notes=[{"id": int(k), "angle": mask(v, names)} for k, v in notes.items() if v])
        prompt = template.format(stories=json.dumps(payload, ensure_ascii=False), language=CFG.languages[lang],
                                 source_language=CFG.languages.get(source, ""))
        t = time.monotonic()
        out = qwen(qwen_url, prompt) if qwen_url else deepseek(prompt, "none", "write")
        if qwen_url:
            print(f"  {lang}{' from ' + source if source else ''} {scope}: {len(sts)} stories, "
                  f"{round(time.monotonic() - t)} s", flush=True)
        got = {w.get("story"): w for w in out if isinstance(w, dict)}
        for n, st in enumerate(sts):
            w = got.get(n)
            if w and source:
                # every name masked in the source must come back, and nothing else that looks like a marker
                sent = set(MARKER.findall(" ".join(str(v) for v in payload[n].values() if isinstance(v, str)) + " " +
                                          " ".join(x["angle"] for x in payload[n]["notes"])))
                back = " ".join([w.get("headline", ""), w.get("summary", "")] +
                                [x.get("angle", "") for x in w.get("notes") or [] if isinstance(x, dict)])
                if not last_try and (not sent <= set(MARKER.findall(back)) or set(MARKER.findall(back)) - sent):
                    continue
                w = {**w, "headline": unmask(w.get("headline", ""), keep[n]), "summary": unmask(w.get("summary", ""), keep[n]),
                     "notes": [{**x, "angle": unmask(x.get("angle", ""), keep[n])} for x in w.get("notes") or []
                               if isinstance(x, dict)]}
            # an empty summary is fine only when none of the articles has a description (or on the last try)
            bare = last_try or (not st["text"][source][1].strip() if source else
                                not any((items[i]["description"] or "").strip() for i in st["ids"]))
            if w and w.get("headline") and (w.get("summary", "").strip() or bare) \
                    and not wrong_language(lang, w["headline"], w.get("summary", "")):
                notes = {x.get("id"): x.get("angle", "") for x in w.get("notes") or [] if isinstance(x, dict)}
                with TEXT_LOCK:
                    st.setdefault("text", {})[lang] = (w["headline"], w.get("summary", ""), notes)
                    if w.get("names"):  # for translating it: names stay as written unless an article gives them
                        st.setdefault("names", {})[lang] = [n for n in w["names"] if isinstance(n, str)][:40]

    for attempt in range(2):
        todo = [st for st in stories if lang not in st.get("text", {})]
        if not todo:
            break
        if attempt:
            print(f"  {lang}: retrying {len(todo)} stories (missing, unsummarized, wrong language or a name not carried across)", flush=True)
        with ThreadPoolExecutor(QWEN_PARALLEL if qwen_url else 6) as pool:
            list(pool.map(lambda job: run(job, last_try=attempt == 1), chunks(todo)))


def publish(date, items, stories, regions, langs, scanned, note):
    """Every level's file for the day (empty when nothing), regions.json, then index.json."""
    ids = ["international", CFG.id] + [p.lower() for p in CFG.provinces] + \
          [r["id"] for r in regions if not r["whole_province"]]
    names = {"international": "International", CFG.id: CFG.name, **{p.lower(): n for p, n in CFG.provinces.items()},
             **{r["id"]: r["name"] for r in regions}}
    for lang in langs:
        day = CFG.out / date / lang
        day.mkdir(parents=True, exist_ok=True)
        per_file = {fid: [] for fid in ids}
        for st in stories:
            if lang not in st.get("text", {}):
                continue  # not written: left out rather than shown without a headline
            headline, summary, notes = st["text"][lang]
            regs = [f for f in st["files"] if f not in ("international", CFG.id) and f.upper() not in CFG.provinces]
            doc = {"topic": CFG.topic(st["topic"], lang),
                   "headline": headline, "summary": summary,
                   "articles": [{"outlet": items[i]["outlet"], "author": items[i]["author"],
                                 "title": items[i]["title"], "link": items[i]["link"],
                                 "angle": notes.get(i, ""), "also_in": items[i]["also_in"],
                                 "image": items[i].get("image", ""), "image_credit": items[i].get("image_credit", ""),
                                 **({"coverage": cov["articles"][i]} if (cov := st.get("coverage")) and i in cov["articles"] else {})}
                                for i in st["ids"]]}
            if st.get("coverage"):  # the lab's editions (lab_run.py): how the story was covered
                doc["coverage"] = {k: v for k, v in st["coverage"].items() if k != "articles"}
            if regs:
                doc["regions"] = regs
            for f in st["files"]:
                per_file[f].append(doc)
        topic_order = [CFG.topic(t, lang) for t in CFG.topics]
        for fid, sts in per_file.items():
            (day / f"{fid}.json").write_text(json.dumps(
                {"format": 4, "date": date, "edition": fid, "name": names[fid], "scanned": scanned,
                 "topic_order": topic_order, "test": note, "stories": sts}, ensure_ascii=False, indent=1),
                encoding="utf-8")
    (CFG.out / "regions.json").write_text(json.dumps({
        "provinces": [{"code": c, "name": n} for c, n in CFG.provinces.items()],
        "regions": [{"id": r["id"], "name": r["name"], "short": r["short"], "provinces": r["provinces"],
                     "whole_province": r["whole_province"]} for r in regions]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    dates = sorted((p.name for p in CFG.out.iterdir() if p.is_dir()), reverse=True)
    (CFG.out / "index.json").write_text(json.dumps({"dates": dates}, indent=1), encoding="utf-8")  # last


def git_push(date, lang, writer):
    """Commit and push this country's editions (editions/ or editions-us/), so the app has them
    without waiting for anyone. Only the day's files and the lists are added."""
    import subprocess
    folder = CFG.out.name
    cmds = [["git", "add", folder],
            ["git", "commit", "-q", "-m", f"Editions {date} {folder} ({lang}, written by {writer})"],
            ["git", "pull", "-q", "--rebase"], ["git", "push", "-q"]]
    for c in cmds:
        r = subprocess.run(c, cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            print(f"  push failed at '{' '.join(c)}': {(r.stderr or r.stdout).strip()[:300]}", flush=True)
            return False
    print(f"  pushed {folder}/{date}/{lang}", flush=True)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--country", choices=["ca", "us"], default="ca")
    ap.add_argument("--languages", default=None, help="default: en,fr for Canada, en for the US")
    ap.add_argument("--batch", type=int, default=None, help="articles per sorting call (DeepSeek 250, Qwen 40)")
    ap.add_argument("--sorter", choices=["deepseek", "qwen"], default="deepseek",
                    help="who sorts (qwen: the server given by --qwen)")
    ap.add_argument("--grouper", choices=["deepseek", "qwen"], default=None,
                    help="who groups (default: the sorter)")
    ap.add_argument("--sort-only", action="store_true",
                    help="stop after grouping and save sort-<sorter>.json (nothing published); for comparing sorters")
    ap.add_argument("--sample", type=int, help="sort only this many of the articles (the same ones every time "
                    "for the same articles.json); for comparing sorters")
    ap.add_argument("--articles", help="reuse a run's runs/<date>/articles.json instead of fetching")
    ap.add_argument("--groups", help="reuse the sort and groups of a run's runs/<date>/stories*.json "
                    "(no DeepSeek calls before writing)")
    ap.add_argument("--qwen", metavar="URL", help="write with the local Qwen at URL (e.g. http://127.0.0.1:8090) "
                    "instead of DeepSeek")
    ap.add_argument("--source-first", action="store_true",
                    help="write each story in its articles' language, then translate it into the other")
    ap.add_argument("--push", action="store_true", help="commit and push editions/ after each language")
    ap.add_argument("--note", default=None,
                    help='shown in the app\'s banner; "" for none')
    a = ap.parse_args()
    configure(a.country)
    langs = [x.strip() for x in (a.languages or ",".join(CFG.languages)).split(",") if x.strip() in CFG.languages]
    if "qwen" in (a.sorter, a.grouper) and not a.qwen:
        sys.exit("--sorter/--grouper qwen needs --qwen URL")
    a.grouper = a.grouper or a.sorter
    MODELS.update(sort=a.sorter, group=a.grouper)
    QWEN_URL["url"] = a.qwen
    batch = a.batch or (40 if a.sorter == "qwen" else 250)
    deepseek_needed = (not a.groups and "deepseek" in (a.sorter, a.grouper)) or (not a.sort_only and not a.qwen)
    if deepseek_needed and not api_key():
        sys.exit(NO_KEY)

    regions = json.loads(CFG.regions_file.read_text(encoding="utf-8"))["regions"]
    count = Counter(p for r in regions for p in r["provinces"])
    for r in regions:
        # the province's only region, or marked as the state edition itself (US "statewide")
        r["whole_province"] = r.get("whole_province") or (len(r["provinces"]) == 1 and count[r["provinces"][0]] == 1)
    regions_by_id = {r["id"]: r for r in regions}
    date = datetime.now(CFG.tz).strftime("%Y-%m-%d")
    run_dir = ROOT / "runs" / (date if CFG.id == "canada" else f"{CFG.id}-{date}")
    if a.sort_only:  # a comparison keeps its own folder, next to the articles both sorters get
        run_dir = Path(a.articles).parent if a.articles else ROOT / "runs" / f"sorttest-{CFG.id}-{date}"
    run_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()

    if a.articles:
        saved = json.loads(Path(a.articles).read_text(encoding="utf-8"))
        items, errors = saved["items"], saved["errors"]
    else:
        items, errors = fetch(regions)
        (run_dir / "articles.json").write_text(json.dumps({"items": items, "errors": errors}, ensure_ascii=False,
                                                          indent=1), encoding="utf-8")
    print(f"  {len(items)} articles, {len(errors)} feed errors ({round(time.monotonic() - t0)} s)", flush=True)
    # the pre-filter is deterministic, so a reused run (--groups) gets the same article list its ids refer to
    reasons = Counter()
    for it in items:
        r = prefilter.drop_reason(it, country=CFG.id)
        if r:
            reasons[r] += 1
            it["dropped"] = r
    kept_items = [it for it in items if "dropped" not in it]
    print(f"  pre-filter dropped {len(items) - len(kept_items)}: "
          f"{', '.join(f'{k} {n}' for k, n in reasons.most_common(8))}", flush=True)
    (run_dir / "prefiltered.json").write_text(json.dumps(
        [it for it in items if "dropped" in it], ensure_ascii=False, indent=1), encoding="utf-8")
    items = kept_items
    if a.sample and a.sample < len(items):
        import random
        keep = set(random.Random(1).sample(range(len(items)), a.sample))
        items = [it for n, it in enumerate(items) if n in keep]
        print(f"  sample of {len(items)}", flush=True)
    if len(items) < 200 and not a.sample:
        sys.exit("Too few articles: not published.")

    writer = "qwen" if a.qwen else "deepseek"
    if a.groups:
        prev = json.loads(Path(a.groups).read_text(encoding="utf-8"))
        answers, placed = prev["answers"], prev["placed"]
        stories = [{k: v for k, v in st.items() if k != "text"} for st in prev["stories"]]
        print(f"  reusing {len(stories)} stories from {a.groups}", flush=True)
    else:
        answers = classify(items, regions, batch)
        placed = {i: p for i in range(len(items)) if (p := place(answers, items, i, regions_by_id))}
        unanswered = sum(1 for i in range(len(items)) if i not in answers)
        print(f"  kept {len(placed)} ({dict(Counter(p[0] for p in placed.values()))}), {unanswered} unanswered "
              f"({round(time.monotonic() - t0)} s)", flush=True)
        # A failed step must not publish: empty files would replace a good edition.
        if unanswered > len(items) * 0.2:
            sys.exit(f"{unanswered} of {len(items)} articles unanswered by the sort: not published.")
        t_sort = time.monotonic() - t0
        stories = group(items, placed, regions_by_id)
        print(f"  {len(stories)} stories ({round(time.monotonic() - t0)} s)", flush=True)
        if a.sort_only:
            out = run_dir / f"sort-{a.sorter}.json"
            out.write_text(json.dumps(
                {"sorter": a.sorter, "sort_seconds": round(t_sort), "total_seconds": round(time.monotonic() - t0),
                 "answers": {str(k): v for k, v in answers.items()}, "placed": {str(k): v for k, v in placed.items()},
                 "stories": stories, "items": [{"outlet": it["outlet"], "title": it["title"]} for it in items]},
                ensure_ascii=False, indent=1, default=list), encoding="utf-8")
            print(f"Saved {out}")
            print("DeepSeek:", cost_estimate())
            return
    stories = fix_slug_titles(items, stories)
    for st in stories:  # (which files a story goes to was settled on all its articles)
        st["ids"] = pick_articles(items, st["ids"])
    note = a.note if a.note is not None else f"Live test run (sorted by {a.sorter}, grouped by {a.grouper}, written by {writer}), not reviewed"
    day = CFG.out / date
    if day.is_dir():  # keep what this run replaces, for comparison
        dest = run_dir / f"replaced-{datetime.now(CFG.tz).strftime('%H%M%S')}"
        shutil.copytree(day, dest)
        print(f"  previous editions/{date} kept in {dest}", flush=True)

    def finish(lang):
        """Save the stories (for a rerun), check, publish and push one language."""
        with TEXT_LOCK:  # another language may still be being written into the same stories
            saved = json.dumps({"answers": {str(k): v for k, v in answers.items()},
                                "placed": {str(k): v for k, v in placed.items()}, "stories": stories},
                               ensure_ascii=False, indent=1, default=list)
        (run_dir / f"stories-{writer}.json").write_text(saved, encoding="utf-8")
        unwritten = sum(1 for st in stories if lang not in st.get("text", {}))
        if unwritten > len(stories) * 0.2:
            sys.exit(f"{unwritten} of {len(stories)} stories unwritten in {lang}: not published. Rerun with "
                     f"--articles {run_dir / 'articles.json'} --groups {run_dir / f'stories-{writer}.json'}")
        publish(date, items, stories, regions, [lang], len(items), note or None)
        print(f"Published {CFG.out.name}/{date}/{lang} in {round(time.monotonic() - t0)} s ({unwritten} stories unwritten)",
              flush=True)
        if a.push:
            git_push(date, lang, writer)

    if a.source_first and len(langs) > 1:
        # Each story is written first in the language of its articles, then translated into the
        # other (nothing is summarized in one language and translated back into its own). The
        # languages run side by side, so the model's slots stay busy (llama-server queues the rest);
        # the first language is published as soon as its translations are in.
        src = [source_lang(items, st, langs) for st in stories]
        own = {lang: [st for st, x in zip(stories, src) if x == lang] for lang in langs}
        print("Writing " + ", ".join(f"{len(own[lang])} {lang}-source stories in {lang}" for lang in langs) +
              f" with {writer} ...", flush=True)
        with ThreadPoolExecutor(len(langs)) as pool:
            list(pool.map(lambda lang: write(items, own[lang], lang, a.qwen), langs))

        def translate_into(lang):
            for other in langs:
                todo = [st for st in own[other] if other != lang and other in st.get("text", {})]
                if todo:
                    print(f"Translating {len(todo)} stories {other} -> {lang} with {writer} ...", flush=True)
                    write(items, todo, lang, a.qwen, source=other)

        with ThreadPoolExecutor(len(langs)) as pool:
            done = {lang: pool.submit(translate_into, lang) for lang in langs}
            for lang in langs:
                done[lang].result()
                finish(lang)
    else:
        # One language at a time: each is published (and pushed, with --push) as soon as it's
        # written, so the first language is readable while the next is still being written.
        for lang in langs:
            print(f"Writing {lang} with {writer} ...", flush=True)
            write(items, stories, lang, a.qwen)
            finish(lang)
    print("DeepSeek:", cost_estimate())
    if a.qwen:
        print(f"Qwen: {USAGE['local_out']:,} tokens written")


if __name__ == "__main__":
    main()
