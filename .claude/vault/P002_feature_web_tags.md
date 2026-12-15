# Web genre tags for "Also released" and EP items

**ID:** P002
**Last updated:** 2026-12-15
**Status:** Active

---

## Current Understanding

The article gives genres only for highlights. `scraper/webtags.py` adds genres for `also` and `ep` items from music databases.

- Sources (no API keys): Deezer (`/search/album` + `/album/{id}` genres), iTunes Search API (`primaryGenreName`, countries us + cz), MusicBrainz release-group genres (album level only, 1 req/s)
- "Confirmed" = artist AND title match after normalising (accents, punctuation, `(…)`/`[…]` suffixes, `- EP`/`- Single`); "A & B" may match "A" if first name > 3 chars; "Různí" = Various Artists
- All matching sources merged; ranked by number of agreeing sources, then specific before generic (alternative/pop/rock/electronic/dance), max 3
- Stored as `web_tags` + `web_src` {source: tags}; article `tags` untouched; items with article tags are skipped
- Runs automatically in `scrape.py` before writing (`--no-web-tags` skips); a failing source is logged, never breaks the run
- Backfill: `.venv/bin/python scraper/webtags.py docs/data/archive/*.json` — retries only sources missing from `web_checked`; `--refresh` redoes all; rewrites `tags.json` via `scrape.write_catalogue()`
- Coverage weeks 42–48: 73% (236/322); unmatched = box sets, live archives, local Czech releases, article typos
- Page: dashed chips with source tooltip, note at top of section; they count for preselect and the filter box; favourite matches only if tag contains it

---

## Key Details

- `GENRE_MAP` canonicalises source labels (Electro→electronic, Rap/Hip Hop→hip hop, Films/Games→soundtrack…); others split on "/" and lowercased
- Deezer answers in the IP's language unless `Accept-Language: en` is sent (gave "Alternativní hudba")
- Offline unit test `test_webtags` in `tests/test_parse.py` (matching, canon, ranking)

---

## Gotchas

- MusicBrainz returns 503 under bursts; `get()` throttles to 1.1 s and retries 429/503. New releases rarely have MB genres
- Deezer genres are coarse ("Alternative"), iTunes gives one primary genre — expect generic tags
- Box sets / live archives / typos in the article (e.g. "Skid Rowe") usually stay unmatched
- Discogs and Last.fm need tokens/keys — not used

---

## Related Topics

- See also: P001_architecture.md

---

## History

- 2026-12-15: Backfilled weeks 42–48: 236/322 also/EP items tagged (MB added specific genres to 17); `web_checked` lets re-runs retry only sources that were down
- 2026-12-15: Page favourite match made one-directional (tag must contain favourite, as the help text says); before, fav "indie rock" also matched tag "rock"
- 2026-12-15: Initial documentation — feature built, probe on week 48: ~15/22 also/EP items confirmed

---

**Lines: ~50 / 100 max**
