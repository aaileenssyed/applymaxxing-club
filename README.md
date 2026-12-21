# Open Calls for Speakers, a small scraper anyone can use

A scraper is a small programme that reads public web pages and data files,
pulls out only the parts we want, and puts them in one clean list.
This one finds open calls for speakers (CFPs). It is not built for one
person: the page has lanes for cybersecurity, women in tech, beginners,
AI, community, and everyone.

## Run it

You need Python 3. Nothing to install, it uses only the standard library.

```bash
cd cfp-scraper
python3 scraper.py
```

Then open `index.html` in any browser. It also writes `cfps.json` and
`cfps.csv`, so you can use the data in a spreadsheet or another tool.

## How it works, in six pieces

1. **Fetch.** Download public data. No login. No working around blocks.
   A few polite requests, with small pauses.
2. **Parse.** Read what came back. Two sources are JSON, which is data
   already in neat labelled boxes. One is a Markdown table, which is
   text we split on the `|` characters. Same idea, different shape.
3. **Clean.** Every source names things differently. We put them all into
   one shape: name, CFP deadline, event dates, location, online or not,
   topics, link, source, date scraped. Dates all become `2027-01-31`.
4. **Dedupe.** The same conference often appears in two sources. We match
   on name plus deadline and keep the copy with the most detail. Honest
   limit: if two sources spell a name differently, like "BSides Prague"
   and "BSides Prague Czechia 2027", both can survive. That is a known
   scraper problem, not a bug you caused.
5. **Store.** Closed calls are dropped. The rest go to JSON and CSV.
6. **Display.** The data is baked into `index.html`, one file, no build
   step. Search, lane chips, online or in person, closing in 14 or 30
   days, topic, and sort all happen in the browser.

A seventh piece, when you want it: **schedule**. Run it weekly so the list
stays fresh. On a Mac or Linux machine that is one cron line. On GitHub it
is a scheduled Action that runs `python3 scraper.py` and commits the files.

## Sources, tested 17 December 2026

Worked, and used:

- **confs.tech data** (the open `tech-conferences/conference-data` repo):
  one JSON file per topic per year.
- **developers.events**: one public JSON file with events and CFP links.
  Many links point to Sessionize, so Sessionize calls arrive this way.
- **KaplanOpenSource/dev-call-for-papers**: a Markdown table, strong on
  DevOps and security.

Tested and not used, honestly:

- **Sessionize**: no public list page. `/call-for-papers` returns 404.
- **PaperCall** and **CFP Land**: the connection closed with no response.
- **CallingAllPapers**: a JavaScript app, no public API found.

We do not log in, and we do not bypass blocks. If a source starts failing,
the scraper says so and keeps going with the others.

Always check the conference's own page before you write a proposal.
Datasets are kept by people, and dates can move.

## Add a source

Copy one `src_...` function in `scraper.py`. Fetch something public, parse
it, return rows made with `clean(...)`, and add your function to `SOURCES`.
That is the whole recipe. Check the site allows it, keep the volume
ordinary, and credit the source in the row.

## Use it or host it for other people

- Share the folder. Anyone can run it and open `index.html`.
- Host it free: put `index.html` on GitHub Pages, Netlify, or any static
  host. There is no server and no database.
- Make it yours: change the lanes in `PRESETS` in `scraper.py` and the
  chips in `template.html`. A design community, a student club, or a
  local meetup scene would each pick different lanes.

## Ideas for version two

- Email or calendar reminders 14 days before a deadline you star.
- A "first-time speaker friendly" score, checked by hand, not guessed.
- More sources, added one at a time and tested, never assumed.
