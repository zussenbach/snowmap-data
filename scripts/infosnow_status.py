#!/usr/bin/env python3
"""Which lifts and pistes are open in Val d'Anniviers, from infosnow (APG|SGA).

infosnow has no data API. Its map pages (about 14 MB, 5 MB gzipped, one per area) carry
every lift's, piste's and place's state in a hover script. This reads the two pages for our
valley (169 = Grimentz - Zinal - Vercorin, 176 = St Luc Chandolin) and writes:

  <out>/latest.json           {"fetched": ms, "updated": {area: "dd.mm.yyyy hh:mm"},
                               "items": [["169:3493", "open"], ...]}
                              the file the Snowmap page reads (state: open, closed, prep, other)
  <out>/log/YYYY-MM-DD.json   the same day with names: {area: {open: [...], closed: [...], prep: [...]}}
                              lifts, pistes and sledge runs only, for the history of each winter

For learning only. One fetch per run.
"""
import argparse
import datetime as dt
import gzip
import html
import json
import os
import re
import sys
import urllib.request

AREAS = {"169": "Grimentz - Zinal - Vercorin", "176": "St Luc Chandolin"}
URL = "https://infosnow.ch/~apgmontagne/?id={id}&lang=en&tab=map-wi"
ITEM = re.compile(r'tipId="(\d+)";(.{0,400}?)showTipState="(\d+)";showTipStateTxt="([^"]*)"', re.S)
NAME = re.compile(r'showTip="([^"]*)"')
NUM = re.compile(r'showTip\+=" &nbsp;&bull;&nbsp;&nbsp;([^"]*)"')
ICON = re.compile(r'showTipIco="(\d+)"')
UPDATED = re.compile(r'(?:Last changes|Mise à jour|Letzte Änderung)[^0-9]*([0-9.]+ [0-9:]+)')
# infosnow icon numbers (the same on both pages): lifts, pistes, sledge runs
LIFT, PISTE, SLED = {"1", "2", "6", "7", "8", "9", "10", "58"}, {"13", "14", "15", "16", "17"}, {"11"}


def fetch(area):
    req = urllib.request.Request(URL.format(id=area), headers={
        "Accept-Encoding": "gzip", "User-Agent": "snowmap-learning/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            data = gzip.decompress(data)
    return data.decode("utf-8", "replace")


def parse(page, area):
    items = {}
    for m in ITEM.finditer(page):
        tid, mid, code, txt = m.groups()
        state = {"1": "open", "3": "closed"}.get(code) or ("prep" if "prep" in txt.lower() else "other")
        name, num, ico = NAME.search(mid), NUM.search(mid), ICON.search(mid)
        kind = ico and ("lift" if ico.group(1) in LIFT else "piste" if ico.group(1) in PISTE
                        else "sled" if ico.group(1) in SLED else "place") or "place"
        items[tid] = {"key": area + ":" + tid, "state": state, "kind": kind,
                      "label": ((num.group(1) + " ") if num and num.group(1) else "") + (html.unescape(name.group(1)).strip() if name else "")}
    upd = UPDATED.search(page)
    return list(items.values()), (upd.group(1) if upd else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/vercorin/lift-status")
    ap.add_argument("--from-raw", help="read <dir>/<area>.html instead of downloading (tests)")
    a = ap.parse_args()
    now = dt.datetime.now(dt.timezone.utc)
    items, updated, log = [], {}, {}
    for area in AREAS:
        page = open(os.path.join(a.from_raw, area + ".html"), encoding="utf-8").read() if a.from_raw else fetch(area)
        its, upd = parse(page, area)
        if not its:
            sys.exit("no items found for area " + area + ": infosnow may have changed its page")
        items += its
        updated[area] = upd
        log[area] = {"name": AREAS[area], "updated": upd}
        for st in ("open", "closed", "prep"):
            log[area][st] = sorted(i["kind"] + ":" + i["label"] for i in its
                                   if i["state"] == st and i["kind"] in ("lift", "piste", "sled"))
    os.makedirs(os.path.join(a.out, "log"), exist_ok=True)
    latest = {"fetched": int(now.timestamp() * 1000), "updated": updated,
              "items": [[i["key"], i["state"]] for i in items]}
    with open(os.path.join(a.out, "latest.json"), "w", encoding="utf-8") as f:
        json.dump(latest, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(a.out, "log", now.strftime("%Y-%m-%d") + ".json"), "w", encoding="utf-8") as f:
        json.dump({"fetched": now.isoformat(timespec="seconds"), "areas": log}, f, ensure_ascii=False, separators=(",", ":"))
    c = {}
    for i in items:
        c[i["state"]] = c.get(i["state"], 0) + 1
    print("items", len(items), c, updated)


if __name__ == "__main__":
    main()
