#!/usr/bin/env python3
"""Refresh Google Scholar numbers in index.html.

Updates only elements marked in the page:
  data-stat="citations"  total citations
  data-stat="h-index"    h-index
  data-stat="as-of"      month/year of the last successful refresh
  data-cites             per-paper citation counts in the Selected publications list
                         (matched to Scholar entries by title)

If Scholar cannot be fetched (CAPTCHA, HTTP error, unexpected HTML) or the new
values fail sanity checks, the page is left untouched and the script exits 0,
so the site keeps its previous numbers. Standard library only.
"""
import datetime, difflib, html, re, sys, urllib.request

PROFILE = "https://scholar.google.com/citations?user=dYLSAVkAAAAJ&hl=en&cstart=0&pagesize=100"
UA = "ianbed.github.io monthly stats refresh (+https://github.com/ianbed/ianbed.github.io)"


def warn(msg):
    print(f"::warning::{msg}")  # shows as an annotation in the Actions run
    sys.exit(0)


def norm(t):
    t = re.sub(r"<[^>]+>", "", html.unescape(t))
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def fetch():
    req = urllib.request.Request(PROFILE, headers={"User-Agent": UA, "Accept-Language": "en"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
    except Exception as e:  # HTTP 429/403, network errors, ...
        warn(f"Could not fetch Google Scholar ({e}); keeping existing numbers.")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def parse(page):
    stats = re.findall(r'<td class="gsc_rsb_std">(\d+)</td>', page)
    rows = re.findall(r'<tr class="gsc_a_tr">(.*?)</tr>', page, re.S)
    if len(stats) < 4 or not rows:
        warn("Google Scholar returned an unexpected page (likely a CAPTCHA); keeping existing numbers.")
    papers = {}
    for tr in rows:
        t = re.search(r'class="gsc_a_at">(.*?)</a>', tr, re.S)
        c = re.search(r'class="gsc_a_ac gs_ibl">(\d*)<', tr)
        if t:
            papers[norm(t.group(1))] = int(c.group(1)) if c and c.group(1) else 0
    return int(stats[0]), int(stats[2]), papers


def main(path):
    page = open(path, encoding="utf-8").read()
    cites, h, papers = parse(fetch())

    old_c = int(re.search(r'data-stat="citations">(\d+)<', page).group(1))
    old_h = int(re.search(r'data-stat="h-index">(\d+)<', page).group(1))
    # Totals should only grow; a big drop means a partial or wrong page.
    if cites < 0.9 * old_c or h < old_h - 1:
        warn(f"Implausible values (citations {old_c}->{cites}, h-index {old_h}->{h}); keeping existing numbers.")

    new = re.sub(r'(data-stat="citations">)\d+(<)', rf"\g<1>{cites}\2", page)
    new = re.sub(r'(data-stat="h-index">)\d+(<)', rf"\g<1>{h}\2", new)
    month = datetime.datetime.now(datetime.timezone.utc).strftime("%B %Y")
    new = re.sub(r'(data-stat="as-of">)[^<]*(<)', rf"\g<1>{month}\2", new)

    # Per-paper counts: each <li> in the publications list has a DOI link (title) and a data-cites span.
    def li_update(m):
        li = m.group(0)
        t = re.search(r'<a href="https://doi\.org/[^"]+">(.*?)</a>', li, re.S)
        if not t:
            return li
        key = norm(t.group(1))
        best = papers.get(key)
        if best is None:
            close = difflib.get_close_matches(key, papers, n=1, cutoff=0.9)
            best = papers[close[0]] if close else None
        if best is None:
            print(f"No Scholar match for: {key[:70]}")
            return li
        return re.sub(r"(<span data-cites>)\d+(</span>)", rf"\g<1>{best}\2", li)

    new = re.sub(r"<li>(?:(?!</li>).)*?data-cites.*?</li>", li_update, new, flags=re.S)

    if new != page:
        open(path, "w", encoding="utf-8").write(new)
    print(f"citations {old_c} -> {cites}; h-index {old_h} -> {h}; as of {month}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "index.html")
