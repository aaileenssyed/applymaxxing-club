#!/usr/bin/env python3
"""
CFP Scraper: find open calls for speakers, for anyone.

The six pieces, in order:
  1. FETCH    download public data (no login, no bypassing blocks)
  2. PARSE    read JSON or a Markdown table into Python dictionaries
  3. CLEAN    put every source into the same shape, fix dates
  4. DEDUPE   the same conference often appears in two sources; keep one
  5. STORE    write cfps.json and cfps.csv
  6. DISPLAY  write index.html, one file, with the data inside it

Run it:  python3 scraper.py
Standard library only. Nothing to install.
"""
import csv, json, re, sys, time, urllib.request, urllib.error
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
TODAY = date.today()
UA = {"User-Agent": "CFPScraper/1.0 (personal learning project; ordinary volume)"}
STATUS = {}  # source name -> honest note about what happened

def fetch(url, timeout=25):
    """1. FETCH. One polite request. Returns text, or raises."""
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")

# ---------- 3. CLEAN helpers ----------
def iso(d):
    return d.isoformat() if d else ""

def parse_date(s):
    if not s: return None
    s = str(s).strip().strip("~")
    for fmt in ("%Y-%m-%d", "%d-%B-%Y", "%B %d, %Y", "%d %B %Y"):
        try: return datetime.strptime(s, fmt).date()
        except ValueError: pass
    # "December 31st, 2026"
    s2 = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", s)
    for fmt in ("%B %d, %Y", "%B %d %Y"):
        try: return datetime.strptime(s2, fmt).date()
        except ValueError: pass
    return None

def ms_to_date(ms):
    try: return datetime.fromtimestamp(ms/1000, timezone.utc).date()
    except Exception: return None

PRESETS = {
 "Cybersecurity": r"security|cyber|bsides|def ?con|owasp|hacker|infosec|appsec|devsecops|privacy|ctf",
 "Women in Tech": r"women|woman|girls|female|wicys|anitab|grace hopper|techmakers|diversity|inclusion|underrepresented",
 "Community days and bootcamps": r"bootcamp|community day",  # honest label: NOT checked first-time friendly
 "AI": r"\bai\b|artificial intelligence|machine learning|\bml\b|llm|genai|data science|deep learning|nlp",
 "Community": r"community|open source|foss|meetup|user group|devrel|developer relations|leadership|people|career",
}
def tag_presets(row):
    hay = " ".join([row["name"], row["topics"], row["location"]]).lower()
    return [k for k, pat in PRESETS.items() if re.search(pat, hay)]

def clean(name, deadline, start, end, location, online, topics, link, source):
    row = dict(name=(name or "").strip(), cfp_deadline=iso(deadline),
        event_start=iso(start), event_end=iso(end),
        location=(location or "").strip(), online=bool(online),
        topics=", ".join(sorted({t.strip() for t in topics if t and t.strip()})),
        link=(link or "").strip(), source=source, date_scraped=TODAY.isoformat())
    row["presets"] = tag_presets(row)
    return row

# ---------- Sources. Each returns a list of cleaned rows. ----------
# To add a source: copy one function, fetch, parse, return clean(...) rows,
# then add it to SOURCES at the bottom. That is the whole recipe.

def src_confs_tech():
    """confs.tech data, kept in the open tech-conferences/conference-data repo.
    One JSON file per topic per year. Some topic files do not exist yet; skip them."""
    cats = ("android clojure cpp css data devops dotnet general graphql groovy ios java "
            "javascript leadership networking php product python rust security tech-comm "
            "testing typescript ux golang").split()
    rows, files = [], 0
    for year in (TODAY.year, TODAY.year + 1):
        for c in cats:
            url = f"https://raw.githubusercontent.com/tech-conferences/conference-data/main/conferences/{year}/{c}.json"
            try: data = json.loads(fetch(url)); files += 1
            except Exception: continue
            time.sleep(0.15)  # be polite
            for x in data:
                d = parse_date(x.get("cfpEndDate"))
                if not d: continue
                loc = "Online" if x.get("online") else ", ".join(p for p in [x.get("city"), x.get("country")] if p)
                rows.append(clean(x.get("name"), d, parse_date(x.get("startDate")),
                    parse_date(x.get("endDate")), loc, x.get("online"), [c],
                    x.get("cfpUrl") or x.get("url"), "confs.tech (conference-data)"))
    STATUS["confs.tech"] = f"worked, {files} topic files read"
    return rows

def src_developers_events():
    """developers.events publishes one JSON file with every event and its CFP."""
    data = json.loads(fetch("https://developers.events/all-events.json"))
    rows = []
    for x in data:
        cfp = x.get("cfp") or {}
        d = ms_to_date(cfp.get("untilDate")) or parse_date(cfp.get("until"))
        if not d: continue
        dates = [ms_to_date(m) for m in x.get("date") or []]
        topics = [t.get("value","") for t in x.get("tags") or [] if t.get("key") in ("tech","topic")]
        loc = x.get("location") or ""
        rows.append(clean(x.get("name"), d, dates[0] if dates else None,
            dates[-1] if len(dates) > 1 else None, loc,
            "online" in loc.lower() or "virtual" in loc.lower(), topics,
            cfp.get("link") or x.get("hyperlink"), "developers.events"))
    STATUS["developers.events"] = f"worked, {len(data)} events in the file"
    return rows

def src_kaplan():
    """KaplanOpenSource/dev-call-for-papers: a Markdown table, good for security.
    This shows the other kind of parsing: text, not JSON."""
    text = fetch("https://raw.githubusercontent.com/KaplanOpenSource/dev-call-for-papers/main/README.md")
    rows, year = [], TODAY.year
    for line in text.splitlines():
        m = re.match(r"##\s*(20\d\d)", line)
        if m: year = int(m.group(1)); continue
        if not line.startswith("|") or "---" in line or "Conference |" in line: continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 5: continue
        name = re.sub(r"\[(.*?)\]\(.*?\)", r"\1", cells[0]).strip()
        link_m = re.search(r"\((https?://[^)]+)\)", cells[4]) or re.search(r"\((https?://[^)]+)\)", cells[0])
        dtext = re.sub(r"\[(.*?)\]\(.*?\)", r"\1", cells[4]).strip("~ ")
        d = parse_date(dtext) or parse_date(f"{dtext}, {year}")
        if not name or not d: continue
        rows.append(clean(name, d, None, None, cells[2],
            "virtual" in cells[3].lower() or "online" in cells[3].lower(),
            ["devops",cells[3].lower()], link_m.group(1) if link_m else "",
            "Kaplan dev-call-for-papers"))
    STATUS["Kaplan dev-call-for-papers"] = "worked, Markdown table parsed"
    return rows

SOURCES = [src_confs_tech, src_developers_events, src_kaplan]

# Sources tested on 2026-12-17 and NOT used, honestly:
#  Sessionize: no public list page ( /call-for-papers returns 404). Individual
#    Sessionize calls still arrive here through the datasets above.
#  PaperCall: connection closed without a response.
#  CFP Land: connection closed without a response.
#  CallingAllPapers: JavaScript app, no public API found at the usual paths.
# We do not log in, and we do not work around blocks.

def main():
    all_rows = []
    for fn in SOURCES:
        try:
            got = fn(); print(f"{fn.__name__}: {len(got)} rows with a deadline"); all_rows += got
        except Exception as e:
            STATUS[fn.__name__] = f"failed: {e}"; print(f"{fn.__name__}: FAILED {e}")

    # Drop closed / impossible calls, then 4. DEDUPE
    def sane(r):
        if not r["name"] or not r["cfp_deadline"] or r["cfp_deadline"] < TODAY.isoformat(): return False
        if r["event_start"] and r["cfp_deadline"] > r["event_start"]: return False  # deadline after event
        end = r["event_end"] or r["event_start"]
        if end and end < TODAY.isoformat(): return False  # event already past
        return True
    # Known wrong in the datasets, checked by a human. Add a line when we catch one.
    KNOWN_WRONG = {"bsidessf"}  # dataset said closes 20 Dec 2026; it closed 13 Nov 2026
    def norm0(n): return re.sub(r"[^a-z0-9]", "", re.sub(r"20\d\d", "", n.lower()))
    open_rows = [r for r in all_rows if sane(r) and norm0(r["name"]) not in KNOWN_WRONG]
    def norm(name):  # strip years and punctuation, so "BSides Prague 2027" = "BSides Prague"
        return re.sub(r"[^a-z0-9]", "", re.sub(r"20\d\d", "", name.lower()))
    kept = []
    for r in open_rows:
        score = sum(bool(r[k]) for k in ("event_start","location","topics","link"))
        dup = None
        for k in kept:
            same_link = r["link"] and r["link"].rstrip("/") == k["link"].rstrip("/")
            if same_link or norm(r["name"]) == norm(k["name"]): dup = k; break
        if dup is None:
            r["_score"] = score; kept.append(r)
        else:
            topics = ", ".join(sorted(set(filter(None, (dup["topics"]+", "+r["topics"]).split(", ")))))
            if score > dup["_score"]:
                r["_score"] = score; kept[kept.index(dup)] = r; dup = r
            dup["topics"] = topics; dup["presets"] = tag_presets(dup)
    for r in kept: r.pop("_score", None)
    rows = sorted(kept, key=lambda r: (r["cfp_deadline"], r["name"].lower()))
    # Safety net: never silently publish a shrunken list if a source failed
    prev = HERE/"cfps.json"
    if prev.exists():
        try:
            old_n = json.loads(prev.read_text()).get("count", 0)
            if old_n and len(rows) < old_n * 0.5:
                print(f"STOP: only {len(rows)} rows vs {old_n} last run. Not writing. Check sources."); return
        except Exception: pass

    # 5. STORE
    (HERE/"cfps.json").write_text(json.dumps({"scraped": TODAY.isoformat(),
        "sources": STATUS, "count": len(rows), "cfps": rows}, indent=2))
    with open(HERE/"cfps.csv","w",newline="") as f:
        w = csv.DictWriter(f, fieldnames=["name","cfp_deadline","event_start","event_end",
            "location","online","topics","presets","link","source","date_scraped"])
        w.writeheader()
        for r in rows: w.writerow({**r, "presets": "; ".join(r["presets"])})

    # 6. DISPLAY: one HTML file with the data baked in, so it opens anywhere
    html = (HERE/"template.html").read_text()
    html = html.replace("/*__DATA__*/", json.dumps(rows)).replace("__SCRAPED__", TODAY.isoformat())
    (HERE/"index.html").write_text(html)
    print(f"\nOpen CFPs after dedupe: {len(rows)}")
    for k,v in STATUS.items(): print(f"  {k}: {v}")
    lanes = [r for r in rows if r["presets"]]
    print(f"Matching at least one preset lane: {len(lanes)}")
    for p in PRESETS: print(f"  {p}: {sum(p in r['presets'] for r in rows)}")
    print("\nNext 10 deadlines:")
    for r in rows[:10]: print(f"  {r['cfp_deadline']}  {r['name']}  ({r['location'] or 'location not listed'})")

if __name__ == "__main__":
    main()
