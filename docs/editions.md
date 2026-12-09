# Editions

The read-only app (`android/editions`) shows a reader's edition: International, Canada, their
province, and their region (no region tab where the region is the whole province: PEI and the
territories). Readers pick a province, a region and a summary language. There are no accounts.

## Files

All under one base URL (test: this repo's `editions/` over raw GitHub; production: a host whose
terms allow a product, TBD).

| Path | Contents |
|---|---|
| `index.json` | `{"dates": [...]}`, newest first |
| `regions.json` | `provinces` (`code`, `name`) and `regions` (`id`, `name`, `short`, `provinces`, `whole_province`), from `regions/regions.json` |
| `<date>/<lang>/<id>.json` | one level's stories in one summary language |

`<lang>` is `en` or `fr`. `<id>` is `international`, `canada`, a province code in lower case
(`on`, `qc`, …) or a region id (`toronto`, `ottawa-gatineau`, …).

Level file (format 4):

```json
{"format": 4, "date": "2026-11-24", "edition": "toronto", "name": "Greater Toronto Area",
 "scanned": 529, "topic_order": ["Federal politics", "…"], "test": null,
 "stories": [{"topic": "…", "headline": "…", "summary": "…", "regions": ["toronto", "hamilton-niagara"],
              "articles": [{"outlet": "…", "author": "…", "title": "…", "link": "…", "angle": "…",
                            "also_in": [], "image": "…", "image_credit": "…"}]}]}
```

- `test`: set on test data; the app shows it in a banner so it can't pass for a real edition.
- `regions` (region files only, optional): every region the story belongs to.

## Decisions (Dec 1, 2026)

1. **A story can belong to several regions.** Sorting tags each kept article with every region
   it concerns; the story is grouped and written once, and copied into each of those regions'
   files (with `regions` listing them all). A province or national story is in one file.
2. **A story belongs to one level.** Stories whose articles were tagged at different levels may
   come out split (Ontario and Canada). Accepted for now.
3. **Ottawa–Gatineau** is offered under both Ontario and Quebec; the province tab follows the
   reader's choice. Accepted for now.
4. **Readers choose the summary language** (English or French; default: the phone's language
   if French, else English). Every story is written in both, so each level has a file per
   language. Article titles stay in the outlet's language. The app's own interface is still
   English only.
5. **Publish order:** upload all of a day's level files first and `index.json` last, so a reader
   never opens a date whose files aren't there yet. Every level gets a file every day, empty
   (`"stories": []`) when there's nothing; a missing file therefore means "not published".
6. **Offline:** the app keeps every file it downloads (the last 7 days) and shows the saved copy,
   with a banner, when there's no connection. The morning notification only fires on a real
   download.
7. **Torstar sitemaps have no headlines:** the digest fetches the article page's own headline
   for the articles it keeps; if that fails, the article is dropped (a URL slug isn't shown).
8. **Code pre-filter before the model** (`prefilter.py`): sports, entertainment, arts and life,
   obituaries, horoscopes, cartoons, letters, opinion columns, and world news without a Canadian
   or public-affairs word are dropped by URL section and title. Measured on the Dec 1 run: 141 of
   1,293 articles dropped (11%), 2 of which DeepSeek had kept (a Sudbury HIV-events piece filed
   under arts-life, a Vancouver Sun column). Video sections stay: Radio-Canada files public-affairs
   reports there. Most of the model's other drops (crime incidents, single-company business) are
   judgement calls that path rules can't make safely. Feed categories are used too where a feed
   has them (only Global News does: 48 items on Dec 1, 4 sports items dropped, none lost);
   Radio-Canada, Journal de Québec and CTV send none.

9. **Writing calls hold at most 25 stories.** On Dec 1 Qwen's single 82-story French call for
   Ontario slid into English partway (45 headlines); every other scope was clean. French stories
   that come back in English, and missing ones, are retried once in their own calls.

## United States (test)

`python3 editions_run.py --country us` (English only) writes to `editions-us/`; the app doesn't
read it yet. Built to Canada's size: about 690 articles a day before removing copies.

- **Geography** (`us/build_us_regions.py`, from Census CBSA delineations and 2024 population
  estimates): states and DC are the province level; the 30 largest metros (155M people) are
  regions, ten of them across state lines. Everywhere else the state edition is the local edition
  (a "statewide" choice per state, no region tab).
- **Feeds** (`us/feed_candidates.py`, checked with `regions/check_feeds.py --dir us`): the States
  Newsroom outlet or a state nonprofit (CalMatters, Texas Tribune...) per state; the NPR
  member station's section feeds and local nonprofits per metro; national politics and world
  sections. Excluded: NPR's and PBS's own feeds, Axios, AP, Reuters, and Gannett papers (robots.txt);
  Seattle Times, Denver Post, Orlando Sentinel, San Diego Union-Tribune (robots.txt forbids AI use).
- **Scope** (`prompts/editions/us/`): federal, state and local levels; local news outside the 30
  metros goes to the state edition; a stricter incident rule (single shootings and crashes out).
- Thin so far: 13 metros with one feed (Houston, South Florida, Atlanta, Phoenix, Boston, Inland
  Empire, Denver, Orlando, Charlotte, Baltimore, St. Louis, Portland, Sacramento); New York has
  no state-level feed.

## Countries and feeds

Each country is a folder with the same files: `regions/` for Canada, `us/` for the United States.

- `country.json`: editorial settings. Includes the edition folder, prompts, time zone, languages,
  topics (and their names in other languages), scope names, and the brands table (which turns a
  feed label's first word into the outlet: "CBC Toronto" becomes "CBC News").
- `regions.json`: the geography, generated by `build_regions.py` / `build_us_regions.py`. Holds the
  provinces or states and the regions with their working feeds.
- `national.json`: the national and international feeds.
- `feed_candidates.py`: every candidate feed. **This is the only place feeds are edited.** Then
  `regions/check_feeds.py [--dir us]` tests them all and writes the working ones into
  `regions.json` and `national.json`, plus `feed_report.md`.

A feed in `regions.json` or `national.json` has the outlet readers see, the feed's own label, the
URL, and for some sitemaps a `paths`/`skip` filter: `{"outlet": "Toronto Star", "feed": "Toronto
Star", "url": ".../editorial.xml", "paths": ["/news/gta/"]}`. In the candidates, a plain URL or the
same dict without outlet and feed.

The feed check flags a region as thin when all its feeds together had fewer than 5 articles in the
last 24 hours. That's how Austin's dead feed went unnoticed. robots.txt is read with Protego
(Scrapy's parser). Sitemaps stay with our own `sitemap.py`: ultimate-sitemap-parser fetches a whole
index tree (Torstar's has a child per day, years back), and its parse-from-text drops the
children's dates that the recent-only walk needs.

`editions_run.py --country ca|us` loads the folder into one `Country` settings object (`CFG`).

## Links per story

At most 6 articles per story (`MAX_ARTICLES`), picked after grouping and before writing, so the
summary only draws on articles the reader can open. The grouper lists a story's articles most
informative first (an outlet's own reporting before another outlet's copy); the pick takes one per
outlet in that order, then a second from an outlet only if there are fewer than 6 outlets. Which
files a story goes to is settled on all its articles, before the pick.

## When DeepSeek's answer is cut off

DeepSeek's reasoning counts against `max_tokens`. When it uses it all up (finish_reason
"length"), the answer is empty; that counts as a failed call, and the retry gets twice the room
(32k, 64k, 128k). If a scope still has no grouping after three tries, the local Qwen groups it
(it matched DeepSeek on 98-99% of grouped pairs in the comparison runs). Only if that fails too
does the scope become one story per article, with a WARNING line in the log. (Before this,
an empty answer silently became one story per article: on Dec 3 the Canada tab had 87 single
stories, the Own the Podium news eight times.)

## Outlets that ask to be left out

`blocked_domains.txt`: one domain per line (with a note of who asked and when). The next run
doesn't fetch their feeds and drops their articles wherever else they turn up (subdomains
included).

## Daily run (server)

`systemd/news-editions.timer` starts `news-editions.service` at 10:05 UTC (DeepSeek's off-peak
price starts at 10:00). The service switches the server to NEWS mode (`mode-news`: Qwen4 35B A3B,
`llama-qwen4`, :8094, mainline llama.cpp in ~/llama.cpp-main; the modes are `scripts/modes/mode`),
runs `scripts/daily_editions.sh` as jralf (DeepSeek sorts, Qwen4 groups and writes;
Canada in English and French with `--source-first`: each story is written in the language of its
articles, then translated into the other; then the US in English; each
language is pushed to GitHub as soon as it's written, index last), and switches back to voice
mode afterwards, also after a failure. Logs: `~/editions-logs/<date>-ca.log` and `-us.log`, and
`journalctl -u news-editions`. The server pushes with a deploy key, so edition files are only
ever committed there.

## Lab (second pipeline, second app)

When the morning run succeeds, `news-editions.service` starts `news-lab.service` (`OnSuccess=`),
which switches back to NEWS mode and runs `scripts/lab_editions.sh`: `lab_run.py` for Canada, then
the US. It fetches and sorts nothing: it reads the day's run folder again, with no deadline, and

1. rewrites the summaries with the candidate prompts when `prompts/editions/next/` (`next/us/`) has
   a `write.txt`, so a prompt change is seen on real days before it goes live;
2. fetches the bodies of articles in stories with two or more outlets (`bodies.py`): robots.txt for
   our own user agent decides, a publisher's own statement against AI use is a no, and blocks on AI
   companies' crawlers are only listed. Bodies stay in the run folder, never published;
3. measures the reading model's own lean, once per instrument (prompt and model): `decoder.py`
   reads mirror-image made-up articles (the country's `mirror_actors` in `country.json`, each
   pair in set roles, then swapped) and keeps the offsets in `runs/decoder-<country>.json`. No
   measurement, no direction published;
4. reads how each of those stories was covered (`coverage.py`, `prompts/lab/coverage.txt`): per
   article its kind, lead, contested claims in its own voice, loaded words and sources, the fact
   its lead puts first and how many other sources put the same fact first (framing), and the
   shared facts (carried by two or more other sources) it leaves out (omission), which of the
   story's sides it quotes (only where two or more parties disagree), whether its own text bears
   out its headline, the other outlets it cites as sources (citation chains), and its direction:
   how its choices lean toward each actor (side) in the story, on its own with the reader's lean
   taken off, and relative to the story's other sources; per story the
   facts only one source has, outlets that ran the same text, and our own summary read the same
   way. Recorded, not yet scored: a verdict would be a weighted sum of the traits with a
   threshold, the weights learned from labelled examples, which we don't have yet (`profiles.py`);
5. publishes `editions-lab/` and `editions-lab-us/` in the editions' format, plus `coverage`.

The app has two flavors from one codebase: `standard` (Digest Editions) and `lab` (Digest Lab,
app id `….editions.lab`, blue icon), which reads the lab folders and shows "How it was covered"
in an opened story. What a reader sees is chosen for what they need to weigh the story, not every
trait recorded (`coverage.for_readers`): the voices quoted, each with their role and stake (a party
to the outcome, an official, an independent expert, someone affected) and which outlets quoted
them; the story's sides no outlet heard from; what each outlet led with, only when they differ;
at most three shared facts a fully read article left out; and our own summary's contested claims,
named as whose position they are. Under each article only its kind, a headline its own text doesn't
bear out, whose reporting it rests on, and its lean. The rest (claims, loaded words, single-source
facts) feeds the outlet profiles. Build: `./gradlew assembleStandardRelease` / `assembleLabDebug`; tests:
`./gradlew testStandardDebugUnitTest`. Logs: `~/editions-logs/<date>-lab-ca.log` and `-lab-us.log`,
`journalctl -u news-lab`. Tests of the reading itself: `compare/bias_test.py`, `compare/body_access.py`.
