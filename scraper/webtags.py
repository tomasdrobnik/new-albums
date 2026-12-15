#!/usr/bin/env python3
"""Genre tags from music databases for items the article lists without a genre.

The article gives genres only for its highlights. For "Also released" and EP items
we look the album up in Deezer, iTunes (Apple Music) and MusicBrainz. A source
counts only when both artist and title match the item ("confirmed"). All sources'
genres are merged, ranked by how many sources agree, and capped at 3.

Stored per album, next to the article's own `tags`:
  "web_tags": ["indie rock", "alternative"],
  "web_src":  {"deezer": ["alternative", "indie rock"], "itunes": ["indie rock"]},
  "web_checked": ["deezer", "itunes", "musicbrainz"]   # sources that answered (match or not)

  python scraper/webtags.py docs/data/archive/*.json   # backfill; re-run retries sources that were down
  python scraper/webtags.py --refresh <file>            # look everything up again
  python scraper/webtags.py --kinds also,ep --dry-run <file>         # print only
"""
import argparse
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "new-albums/1.0 (+https://github.com/tomasdrobnik/new-albums)"
KINDS = ("also", "ep")
MAX_TAGS = 3
VARIOUS = {"ruzni", "various", "variousartists"}
GENERIC = {"alternative", "pop", "rock", "electronic", "dance"}

# source genre label (lowercased) -> canonical tags; anything else: split on "/" and lowercase
GENRE_MAP = {
    "electro": ["electronic"],
    "rap/hip hop": ["hip hop"],
    "hip-hop/rap": ["hip hop"],
    "hip-hop": ["hip hop"],
    "r&b/soul": ["r&b", "soul"],
    "contemporary r&b": ["r&b"],
    "soul & funk": ["soul", "funk"],
    "singer/songwriter": ["singer-songwriter"],
    "singer & songwriter": ["singer-songwriter"],
    "films/games": ["soundtrack"],
    "film scores": ["soundtrack"],
    "christian & gospel": ["gospel"],
    "indie pop/folk": ["indie pop", "indie folk"],
    "rock & roll/rockabilly": ["rock and roll"],
    "techno/house": ["techno", "house"],
    "alternative rock": ["alternative rock"],
    "kids": ["children's music"],
    "children's music": ["children's music"],
    "latin music": ["latin"],
    "african music": ["african"],
    "asian music": ["asian"],
    "brazilian music": ["brazilian"],
    "indian music": ["indian"],
    "music": [],
}


def canon(label: str) -> list[str]:
    s = label.strip().lower()
    if s in GENRE_MAP:
        return GENRE_MAP[s]
    return [p.strip() for p in re.split(r"[/:]", s) if p.strip()]  # "Christmas: Pop" -> christmas, pop


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\s*[\(\[].*?[\)\]]", "", s)  # "(Deluxe)", "[Box 8CD]"
    s = re.sub(r"\s+-\s+(single|ep)$", "", s)  # "Title - EP" on iTunes
    s = s.replace("&", "and")
    return re.sub(r"[^a-z0-9]+", "", s)


def first_artist(s: str) -> str:
    return norm(re.split(r"\s+(?:&|and|feat\.?|ft\.?|x|with)\s+|\s*,\s*", s, flags=re.I)[0])


def artist_ok(src: str, found: str) -> bool:
    s, f = norm(src), norm(found)
    if s in VARIOUS:
        return f in VARIOUS
    if s == f:
        return True
    # "A & B" credited as "A" (or the reverse): the first credited name must match exactly
    fa = first_artist(src)
    return len(fa) > 3 and fa == first_artist(found)


def title_ok(src: str, found: str) -> bool:
    return norm(src) == norm(found) and norm(src) != ""


_last_mb = 0.0


def get(url: str):
    global _last_mb
    if "musicbrainz.org" in url:  # MusicBrainz allows 1 request per second
        time.sleep(max(0.0, 1.1 - (time.time() - _last_mb)))
        _last_mb = time.time()
    tries = 6 if "musicbrainz.org" in url else 4
    for i in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", "Accept-Language": "en"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and i < tries - 1:
                time.sleep(2 + 3 * i)
                continue
            raise


def query(artist: str, title: str) -> str:
    return title if norm(artist) in VARIOUS else f"{artist} {title}"


def deezer(artist, title):
    q = urllib.parse.quote(query(artist, title))
    for it in get(f"https://api.deezer.com/search/album?q={q}&limit=15").get("data", []):
        if artist_ok(artist, it["artist"]["name"]) and title_ok(title, it["title"]):
            al = get(f"https://api.deezer.com/album/{it['id']}")
            return [g["name"] for g in al.get("genres", {}).get("data", [])]
    return None


def itunes(artist, title):
    q = urllib.parse.quote(query(artist, title))
    for country in ("us", "cz"):
        res = get(f"https://itunes.apple.com/search?term={q}&entity=album&limit=25&country={country}")
        for it in res.get("results", []):
            if artist_ok(artist, it["artistName"]) and title_ok(title, it["collectionName"]):
                return [it["primaryGenreName"]]
    return None


def musicbrainz(artist, title):
    q = f'releasegroup:"{title}"' + ("" if norm(artist) in VARIOUS else f' AND artist:"{artist}"')
    res = get("https://musicbrainz.org/ws/2/release-group?fmt=json&limit=5&query=" + urllib.parse.quote(q))
    for rg in res.get("release-groups", []):
        credit = "".join(c["name"] + c.get("joinphrase", "") for c in rg.get("artist-credit", []))
        if artist_ok(artist, credit) and title_ok(title, rg["title"]):
            d = get(f"https://musicbrainz.org/ws/2/release-group/{rg['id']}?inc=genres&fmt=json")
            g = sorted(d.get("genres", []), key=lambda x: -x.get("count", 0))
            return [x["name"] for x in g]  # album-level genres only (often empty for new releases)
    return None


SOURCES = (("deezer", deezer), ("itunes", itunes), ("musicbrainz", musicbrainz))


def lookup(artist: str, title: str, src=None, skip=()) -> tuple[list[str], dict, list[str]]:
    """Returns (top tags, {source: tags}, sources that answered). Sources in `skip` keep their old result."""
    src = dict(src or {})
    answered = list(skip)
    for name, fn in SOURCES:
        if name in skip:
            continue
        try:
            raw = fn(artist, title)
        except Exception as e:  # a source being down must not break the weekly run
            print(f"  {name} failed for {artist} - {title}: {e}", file=sys.stderr)
            continue
        answered.append(name)
        tags: list[str] = []
        for label in raw or []:
            for t in canon(label):
                if t not in tags:
                    tags.append(t)
        if tags:
            src[name] = tags
    # rank: more sources agreeing first, then specific before generic, then source order
    order: list[str] = []
    for tags in src.values():
        order += [t for t in tags if t not in order]
    votes = {t: sum(t in tags for tags in src.values()) for t in order}
    ranked = sorted(order, key=lambda t: (-votes[t], t in GENERIC, order.index(t)))
    return ranked[:MAX_TAGS], src, answered


def enrich(data: dict, kinds=KINDS, log=print, refresh=False) -> int:
    """Fill web_tags. Without refresh, an item already checked by every source is skipped and
    one checked by only some sources (e.g. MusicBrainz was down) is retried for the rest."""
    found = 0
    for a in data["albums"]:
        if a["kind"] not in kinds or a.get("tags"):
            continue
        done = [] if refresh else a.get("web_checked", [])
        if len(done) == len(SOURCES):
            found += bool(a.get("web_tags"))
            continue
        tags, src, answered = lookup(a["artist"], a["title"], None if refresh else a.get("web_src"), done)
        a["web_tags"], a["web_src"], a["web_checked"] = tags, src, answered
        found += bool(tags)
        log(f"  {a['kind']:5} {a['artist']} - {a['title']}: {tags or '-'}  {list(src)}")
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--kinds", default=",".join(KINDS))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--refresh", action="store_true", help="look up every item again, not only gaps")
    args = ap.parse_args()
    for f in args.files:
        p = Path(f)
        data = json.loads(p.read_text(encoding="utf-8"))
        print(p.name)
        n = enrich(data, tuple(args.kinds.split(",")), refresh=args.refresh)
        total = sum(a["kind"] in args.kinds.split(",") and not a.get("tags") for a in data["albums"])
        print(f"  -> web tags for {n}/{total}")
        if not args.dry_run:
            p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    if not args.dry_run:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import scrape

        scrape.write_catalogue()


if __name__ == "__main__":
    main()
