"""Grab this week's shows at the rock clubs (Whisky, Roxy, Viper Room, Dingbatz) and write shows.json.

Runs on GitHub every night (see .github/workflows/shows.yml). The TV downloads
the result over Wi-Fi, so when a club changes its website we fix this file, not the TV.

  python fetch_shows.py            -> writes shows.json
  python fetch_shows.py --debug    -> also saves each page + its data requests to debug/
"""
import json, os, re, sys, datetime as dt
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "shows.json")
DEBUG_DIR = os.path.join(HERE, "debug")
LA = ZoneInfo("America/Los_Angeles")
DAYS_AHEAD = 7

# name = what the TV shows (keep it short).  json = a plain data feed (no browser needed) if the club has one.
VENUES = [
    {"key": "whisky", "name": "Whisky",     "url": "https://www.whiskyagogo.com/calendar/"},
    {"key": "roxy",   "name": "Roxy",       "url": "https://www.theroxy.com/shows",
     "json": "https://aegwebprod.blob.core.windows.net/json/events/81/events.json"},
    # Viper Room's own site refuses GitHub's servers, so use its Songkick listing (has structured event data)
    {"key": "viper",  "name": "Viper Room", "url": "https://www.songkick.com/venues/48-viper-room"},
    # New Jersey
    {"key": "dingbatz", "name": "Dingbatz", "url": "https://www.songkick.com/venues/33708-dingbatz"},
]
# The Rainbow is left out: its site lists no dates (its posters are the Whisky's shows - same owners).


def ascii_text(s, n=80):
    s = (s or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-").replace("&amp;", "&")
    s = re.sub(r"\s+", " ", s).strip()
    s = s.encode("ascii", "ignore").decode()
    return s if len(s) <= n else s[: n - 3].rstrip() + "..."


def render(page, url):
    """Load a page in a real browser (most club sites build their list with JavaScript).
    Returns (html, [(url, json_text), ...]) for every JSON response the page fetched."""
    grabbed = []
    def on_response(r):
        try:
            if "json" in (r.headers.get("content-type") or ""):
                grabbed.append((r.url, r.text()))
        except Exception:
            pass
    page.on("response", on_response)
    try:
        page.goto(url, wait_until="networkidle", timeout=45000)
    except Exception:                       # some sites never go quiet (ads, chat widgets)
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(5000)
    html = page.content()
    page.remove_listener("response", on_response)
    return html, grabbed


# ---------- readers: each returns [{"date": "YYYY-MM-DD", "band": "..."}] ----------

def from_json_ld(html):
    out = []
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            data = json.loads(block)
        except Exception:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            d = stack.pop()
            if isinstance(d, dict):
                if "@graph" in d: stack.extend(d["@graph"])
                t = d.get("@type", "")
                t = " ".join(t) if isinstance(t, list) else t
                if "Event" in t and d.get("startDate") and d.get("name"):
                    out.append({"date": d["startDate"][:10], "band": d["name"]})
            elif isinstance(d, list):
                stack.extend(d)
    return out


def from_ticketweb_plugin(html):
    """WordPress TicketWeb plugin markup (Whisky a Go Go): blocks with tw-name / tw-event-date."""
    out = []
    for block in re.split(r'class="[^"]*tw-section', html)[1:]:
        name = re.search(r'class="[^"]*tw-name[^"]*"[^>]*>(.*?)</', block, re.S)
        date = re.search(r'class="[^"]*tw-event-date[^"]*"[^>]*>(.*?)</', block, re.S)
        if not (name and date):
            continue
        band = re.sub(r"<[^>]+>", " ", name.group(1))
        d = parse_loose_date(re.sub(r"<[^>]+>", " ", date.group(1)))
        if d:
            out.append({"date": d.isoformat(), "band": band})
    return out


MONTHS = {m: i for i, m in enumerate(["jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec"], 1)}
def parse_loose_date(text, today=None):
    """'Fri, December 18, 2026' / 'Dec 18' / '12/18' / '12.18' -> date (year guessed if missing)."""
    today = today or dt.datetime.now(LA).date()
    t = text.lower()
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", t)
    if m:
        mon, day, yr = MONTHS[m.group(1)], int(m.group(2)), m.group(3)
    else:
        m = re.search(r"\b(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2,4}))?\b", t)
        if not m:
            return None
        mon, day, yr = int(m.group(1)), int(m.group(2)), m.group(3)
    try:
        if yr:
            y = int(yr); y = y + 2000 if y < 100 else y
            return dt.date(y, mon, day)
        d = dt.date(today.year, mon, day)
        return d if d >= today - dt.timedelta(days=30) else dt.date(today.year + 1, mon, day)
    except ValueError:
        return None


def from_aeg_feed(text):
    """AEG venues (The Roxy): events.json with title.headlinersText + eventDateTime."""
    out = []
    for e in json.loads(text).get("events", []):
        t = e.get("title") or {}
        band = t.get("headlinersText") or t.get("eventTitleText") or ""
        if e.get("eventDateTime") and band:
            out.append({"date": e["eventDateTime"][:10], "band": band})
    return out


def headliner(band):
    """'VIO-LENCE, The Kaotics, Exterminate' -> 'VIO-LENCE' (the TV only has room for the top name)."""
    band = re.sub(r"\s+@\s+.*$", "", band.strip())          # Songkick adds ' @ Venue'
    return re.split(r",\s+|\s+[/|]\s+|\s+w/\s+|\s+with\s+", band, maxsplit=1)[0]


READERS = [from_json_ld, from_ticketweb_plugin]


def main():
    debug = "--debug" in sys.argv
    from playwright.sync_api import sync_playwright
    today = dt.datetime.now(LA).date()
    end = today + dt.timedelta(days=DAYS_AHEAD - 1)
    shows, status = [], {}
    if debug:
        os.makedirs(DEBUG_DIR, exist_ok=True)

    def add(v, found):
        seen = set()
        for s in found:
            try:
                d = dt.date.fromisoformat(s["date"])
            except ValueError:
                continue
            band = ascii_text(headliner(ascii_text(s["band"], 200)), 48)
            if today <= d <= end and band and (d, band.lower()) not in seen:
                seen.add((d, band.lower()))
                shows.append({"date": d.isoformat(), "venue": v["name"], "band": band})
        status[v["key"]] = f"{len(found)} found, {len(seen)} this week"
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--disable-http2"])   # Viper Room drops HTTP/2 browsers
        page = browser.new_page(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                           "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
        for v in VENUES:
            if v.get("json"):
                try:
                    import urllib.request
                    req = urllib.request.Request(v["json"], headers={"User-Agent": "Mozilla/5.0"})
                    found = from_aeg_feed(urllib.request.urlopen(req, timeout=30).read().decode())
                except Exception as e:
                    found = []
                    status[v["key"] + "_feed"] = f"feed failed: {str(e)[:120]}"
                if found:
                    add(v, found)
                    continue
            try:
                html, grabbed = render(page, v["url"])
            except Exception as e:
                status[v["key"]] = f"load failed: {str(e)[:160]}"
                continue
            if debug:
                open(os.path.join(DEBUG_DIR, f"{v['key']}.html"), "w").write(html)
                with open(os.path.join(DEBUG_DIR, f"{v['key']}_json.txt"), "w") as f:
                    for u, body in grabbed:
                        f.write(f"===== {u}\n{body[:20000]}\n")
            found = []
            for reader in READERS:
                found = reader(html)
                if found:
                    break
            add(v, found)
        browser.close()
    shows.sort(key=lambda s: (s["date"], s["venue"]))
    out = {"updated": dt.datetime.now(LA).strftime("%Y-%m-%d %H:%M"), "from": today.isoformat(),
           "to": end.isoformat(), "shows": shows, "status": status}
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(status, indent=1))
    print(f"{len(shows)} shows this week")


if __name__ == "__main__":
    main()
