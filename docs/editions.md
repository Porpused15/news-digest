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

## Parked: United States

Same structure (country, state, region from Census metro areas or county groups), but its own
scope rules (US angle; federal, state, county, city), a stricter incident rule for local TV, the
code pre-filter (larger share there), its own feed and terms check (AP blocks its feeds), and
about 10x Canada's volume: DeepSeek for sorting and writing, roughly $2 a day. Canada first.
