# New albums → Spotify playlist

Weekly flow: musicserver.cz "Nové desky" article → JSON (artist, title, genre tags) → checklist page → Spotify playlist with whole albums.

- `scraper/scrape.py` – finds the newest "Nové desky" article, extracts artist / title / genre tags only (no descriptions), writes `docs/data/archive/YYYY-wWW.json`, `index.json`, `tags.json`.
- `scraper/webtags.py` – for "Also released" and EP items (no genre in the article) looks the album up in Deezer, iTunes/Apple Music and MusicBrainz (no API keys). A source counts only when artist and title match exactly; genres from all matching sources are merged, ranked by agreement, max 3, stored as `web_tags` (+ `web_src` per source). Runs automatically in `scrape.py` (`--no-web-tags` to skip); backfill or refresh with `python scraper/webtags.py docs/data/archive/*.json`.
- `.github/workflows/weekly.yml` – runs Wed 15:30 UTC (+ Thu/Fri fallbacks), commits new data. Idempotent.
- Notification: when a new week is stored, the Action emails you (`scraper/notify.py`, SMTP) with a button straight to the page for that week. Needs repo secrets `SMTP_USER` (iCloud address) and `SMTP_PASS` (Apple app-specific password); optional `SMTP_HOST` (default smtp.mail.me.com) and `NOTIFY_TO`. Without the secrets it falls back to a GitHub issue (label `new-week`). Re-send: Run workflow with `notify_week` = e.g. `2026-w42`.
- `docs/index.html` – static page (GitHub Pages). Sections are collapsible (genre highlights open, the rest collapsed). Highlights show the article text, loaded live from musicserver.cz through the r.jina.ai reader in your browser and cached locally; it is not stored in the repo. Favourite tags preselect albums; you tick/untick; "Find on Spotify" matches albums; you review; "Create playlist" builds a private playlist with all tracks of the confirmed albums.

## One-time setup

1. Create a GitHub repo, push this folder, enable Pages: Settings → Pages → Branch `main`, folder `/docs`.
2. Spotify Developer Dashboard → Create app → Web API. Redirect URI = the exact page URL shown at the top of the page (e.g. `https://<user>.github.io/<repo>/`). The app owner needs Spotify Premium.
3. Set `DEFAULT_CLIENT_ID` in `docs/index.html` to your Client ID (or paste it on the page and Save), then Connect Spotify.
4. Actions → weekly-new-albums → Run workflow (first run fills week data; paste an article URL to backfill).

No client secret is used (PKCE). Token and favourite tags live in your browser's localStorage only.

## Local checks

```bash
pip install beautifulsoup4
python tests/test_parse.py
python scraper/scrape.py --dry-run --url "https://musicserver.cz/clanek/79858/nove-desky-38-2026-od-lenny-pres-linkin-park-po-tilla-lindemanna/"
```

## Known limits

- Only ~25 albums per week carry a genre line in the article. Also/EP items get web genres where a database confirms the album (shown as dashed tags, they count for preselect); reissues and unmatched items stay untagged and are never preselected.
- Spotify Development Mode (since Feb 2026): Premium owner, max 5 users, search max 10 results, playlist items endpoints are `/items`. See https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide
- Personal use only. The site footer restricts reuse of its content; article paragraphs for the highlighted albums are stored in docs/data/text/ at the owner's decision (Dec 2026), so Jina is no longer needed.
