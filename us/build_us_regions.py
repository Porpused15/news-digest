#!/usr/bin/env python3
"""US geography for editions: states (and DC) are the province level; the largest metro areas
are regions. Sources: Census Bureau CBSA delineation file (list1_2023.xlsx, July 2023) and
Vintage 2024 population estimates (cbsa-est2024-alldata.csv), both from www2.census.gov.

A metro spanning states (New York, Washington, Philadelphia...) is offered under each of them,
as Ottawa-Gatineau is in Canada. Outside the chosen metros, the state edition is the local
edition: every state gets a "statewide" choice with no region tab of its own (whole_province).

    python3 us/build_us_regions.py [--metros 30]     ->  us/regions.json (keeps verified feeds)
"""
import argparse
import csv
import json
import re
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent
STATES = {  # FIPS -> (USPS, name)
    "01": ("AL", "Alabama"), "02": ("AK", "Alaska"), "04": ("AZ", "Arizona"), "05": ("AR", "Arkansas"),
    "06": ("CA", "California"), "08": ("CO", "Colorado"), "09": ("CT", "Connecticut"), "10": ("DE", "Delaware"),
    "11": ("DC", "District of Columbia"), "12": ("FL", "Florida"), "13": ("GA", "Georgia"), "15": ("HI", "Hawaii"),
    "16": ("ID", "Idaho"), "17": ("IL", "Illinois"), "18": ("IN", "Indiana"), "19": ("IA", "Iowa"),
    "20": ("KS", "Kansas"), "21": ("KY", "Kentucky"), "22": ("LA", "Louisiana"), "23": ("ME", "Maine"),
    "24": ("MD", "Maryland"), "25": ("MA", "Massachusetts"), "26": ("MI", "Michigan"), "27": ("MN", "Minnesota"),
    "28": ("MS", "Mississippi"), "29": ("MO", "Missouri"), "30": ("MT", "Montana"), "31": ("NE", "Nebraska"),
    "32": ("NV", "Nevada"), "33": ("NH", "New Hampshire"), "34": ("NJ", "New Jersey"), "35": ("NM", "New Mexico"),
    "36": ("NY", "New York"), "37": ("NC", "North Carolina"), "38": ("ND", "North Dakota"), "39": ("OH", "Ohio"),
    "40": ("OK", "Oklahoma"), "41": ("OR", "Oregon"), "42": ("PA", "Pennsylvania"), "44": ("RI", "Rhode Island"),
    "45": ("SC", "South Carolina"), "46": ("SD", "South Dakota"), "47": ("TN", "Tennessee"), "48": ("TX", "Texas"),
    "49": ("UT", "Utah"), "50": ("VT", "Vermont"), "51": ("VA", "Virginia"), "53": ("WA", "Washington"),
    "54": ("WV", "West Virginia"), "55": ("WI", "Wisconsin"), "56": ("WY", "Wyoming"),
}
SHORT = {"Washington": "Washington, D.C.", "Riverside": "Inland Empire", "Miami": "South Florida",
         "San Francisco": "Bay Area", "Minneapolis": "Twin Cities", "Tampa": "Tampa Bay",
         "Dallas": "Dallas–Fort Worth"}


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--metros", type=int, default=30)
    a = ap.parse_args()

    pop = {r["CBSA"]: int(r["POPESTIMATE2024"]) for r in csv.DictReader(
        open(HERE / "cbsa-est2024-alldata.csv", encoding="latin-1"))
        if r["LSAD"] == "Metropolitan Statistical Area"}
    counties = {}  # CBSA -> [(state code, county name, county FIPS)]
    titles = {}
    ws = openpyxl.load_workbook(HERE / "list1_2023.xlsx", read_only=True).active
    for row in ws.iter_rows(min_row=4, values_only=True):
        cbsa, _, _, title, kind, _, _, county, _, st_fips, co_fips, _ = row[:12]
        if kind != "Metropolitan Statistical Area" or st_fips not in STATES:
            continue
        titles[cbsa] = title
        counties.setdefault(cbsa, []).append((STATES[st_fips][0], county, st_fips + co_fips))

    top = sorted(pop, key=lambda c: -pop[c])[:a.metros]
    prev = HERE / "regions.json"
    old_feeds = ({r["id"]: r.get("feeds", []) for r in json.loads(prev.read_text())["regions"]}
                 if prev.exists() else {})
    regions = []
    for c in top:
        title = titles[c]
        first = re.split(r"[-,]", title)[0].strip()
        rid = slug(first)
        # in the title's order ("..., NY-NJ"): Census lists the principal state first
        named = title.rsplit(",", 1)[1].strip().split("-")
        states = list(dict.fromkeys(named + [s for s, _, _ in counties[c]]))
        regions.append({"id": rid, "name": title, "short": SHORT.get(first, first), "provinces": states,
                        "cbsa": c, "population": pop[c],
                        "counties": [{"state": s, "name": n, "fips": f} for s, n, f in counties[c]],
                        "feeds": old_feeds.get(rid, [])})
    for st, name in STATES.values():  # the state edition alone, for everywhere outside those metros
        rid = st.lower() + "-statewide"
        regions.append({"id": rid, "name": f"{name} (statewide)", "short": name, "provinces": [st],
                        "whole_province": True, "feeds": old_feeds.get(rid, [])})
    data = {"source": "US Census Bureau: CBSA delineation file (July 2023), Vintage 2024 population estimates",
            "provinces": [{"code": s, "name": n} for s, n in STATES.values()], "regions": regions}
    (HERE / "regions.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    multi = [r["short"] for r in regions[:a.metros] if len(r["provinces"]) > 1]
    print(f"{len(STATES)} states and DC; {a.metros} metro regions covering "
          f"{sum(pop[c] for c in top) / 1e6:.0f}M people; multi-state: {', '.join(multi)}")


if __name__ == "__main__":
    main()
