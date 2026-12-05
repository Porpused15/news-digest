#!/usr/bin/env python3
"""Build regions.json: Canada divided into news regions (media markets) for editions.

Every census division (Statistics Canada, Standard Geographical Classification 2021) is
assigned to exactly one region; the build fails if any is missing or assigned twice.
Regions follow the CRTC's local broadcast markets (Numeris-based), with the markets that
list leaves out (London, Kitchener, Windsor, Northern Ontario, Regina, Moncton, ...) added
and the smallest merged into neighbours (Lloydminster -> Edmonton, Rivière-du-Loup ->
Bas-Saint-Laurent, North Bay -> Northern Ontario).

Source: sgc-2021-structure.csv (Statistics Canada, Open Licence).
Run: python3 regions/build_regions.py  ->  regions/regions.json
"""
import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent

# id: (name, provinces, census divisions)
REGIONS = {
    # Newfoundland and Labrador
    "st-johns": ("St. John's & Eastern Newfoundland", ["NL"], [1001, 1002, 1006, 1007, 1008]),
    "western-nl-labrador": ("Corner Brook, Western Newfoundland & Labrador", ["NL"], [1003, 1004, 1005, 1009, 1010, 1011]),
    # Prince Edward Island
    "pei": ("Prince Edward Island", ["PE"], [1101, 1102, 1103]),
    # Nova Scotia
    "halifax": ("Halifax & Mainland Nova Scotia", ["NS"], list(range(1201, 1215))),
    "cape-breton": ("Cape Breton", ["NS"], [1215, 1216, 1217, 1218]),
    # New Brunswick
    "fredericton": ("Fredericton & Western New Brunswick", ["NB"], [1303, 1304, 1310, 1311, 1312, 1313]),
    "saint-john": ("Saint John & Southern New Brunswick", ["NB"], [1301, 1302, 1305]),
    "moncton": ("Moncton & Eastern/Northern New Brunswick", ["NB"], [1306, 1307, 1308, 1309, 1314, 1315]),
    # Quebec
    "bas-saint-laurent-gaspesie": ("Bas-Saint-Laurent & Gaspésie", ["QC"], list(range(2401, 2415))),
    "quebec-city": ("Québec City & Chaudière-Appalaches", ["QC"],
                    [2415, 2416, 2417, 2418, 2419, 2420, 2421, 2422, 2423, 2425, 2426, 2427, 2428, 2429, 2431, 2433, 2434]),
    "sherbrooke": ("Sherbrooke & Eastern Townships", ["QC"], [2430, 2440, 2441, 2442, 2443, 2444, 2445, 2446, 2447, 2448]),
    "trois-rivieres": ("Trois-Rivières, Mauricie & Centre-du-Québec", ["QC"],
                       [2432, 2435, 2436, 2437, 2438, 2439, 2449, 2450, 2451, 2490]),
    "montreal": ("Greater Montréal, Montérégie, Laval, Lanaudière & Laurentides", ["QC"],
                 [2452, 2453, 2454, 2455, 2456, 2457, 2458, 2459, 2460, 2461, 2462, 2463, 2464, 2465, 2466,
                  2467, 2468, 2469, 2470, 2471, 2472, 2473, 2474, 2475, 2476, 2477, 2478, 2479]),
    "abitibi": ("Abitibi-Témiscamingue & Nord-du-Québec", ["QC"], [2485, 2486, 2487, 2488, 2489, 2499]),
    "saguenay": ("Saguenay–Lac-Saint-Jean", ["QC"], [2491, 2492, 2493, 2494]),
    "cote-nord": ("Côte-Nord", ["QC"], [2495, 2496, 2497, 2498]),
    # Ontario (+ Outaouais with Ottawa)
    "ottawa-gatineau": ("Ottawa–Gatineau & Eastern Ontario", ["ON", "QC"],
                        [3501, 3502, 3506, 3507, 3509, 3547, 2480, 2481, 2482, 2483, 2484]),
    "kingston": ("Kingston & Quinte", ["ON"], [3510, 3511, 3512, 3513]),
    "peterborough": ("Peterborough, Kawarthas & Northumberland", ["ON"], [3514, 3515, 3516, 3546]),
    "toronto": ("Greater Toronto Area", ["ON"], [3518, 3519, 3520, 3521, 3524]),
    "hamilton-niagara": ("Hamilton, Niagara & Brant", ["ON"], [3525, 3526, 3528, 3529]),
    "kitchener": ("Kitchener-Waterloo, Guelph & Midwestern Ontario", ["ON"], [3523, 3530, 3531, 3541]),
    "london": ("London & Southwestern Ontario", ["ON"], [3532, 3534, 3538, 3539, 3540]),
    "windsor": ("Windsor-Essex & Chatham-Kent", ["ON"], [3536, 3537]),
    "barrie": ("Barrie, Simcoe, Muskoka & Georgian Bay", ["ON"], [3522, 3542, 3543, 3544, 3549]),
    "northern-ontario": ("Sudbury, North Bay, Timmins & Sault Ste. Marie", ["ON"],
                         [3548, 3551, 3552, 3553, 3554, 3556, 3557]),
    "thunder-bay": ("Thunder Bay & Northwestern Ontario", ["ON"], [3558, 3559, 3560]),
    # Manitoba
    "winnipeg": ("Winnipeg, Interlake & Northern Manitoba", ["MB"],
                 [4601, 4602, 4603, 4609, 4610, 4611, 4612, 4613, 4614, 4618, 4619, 4621, 4622, 4623]),
    "brandon": ("Brandon & Westman", ["MB"], [4604, 4605, 4606, 4607, 4608, 4615, 4616, 4617, 4620]),
    # Saskatchewan
    "regina": ("Regina & Southern Saskatchewan", ["SK"], list(range(4701, 4712))),
    "saskatoon": ("Saskatoon & Northern Saskatchewan", ["SK"], [4712, 4713, 4714, 4715, 4716, 4717, 4718]),
    # Alberta
    "calgary": ("Calgary & Southern Alberta", ["AB"], [4801, 4802, 4803, 4804, 4805, 4806, 4815]),
    "red-deer": ("Red Deer & Central Alberta", ["AB"], [4807, 4808, 4809]),
    "edmonton": ("Edmonton & Northern Alberta", ["AB"], [4810, 4811, 4812, 4813, 4814, 4816, 4817, 4818, 4819]),
    # British Columbia
    "vancouver": ("Metro Vancouver, Fraser Valley & Sea-to-Sky", ["BC"], [5909, 5915, 5927, 5929, 5931]),
    "victoria": ("Victoria & Vancouver Island", ["BC"], [5917, 5919, 5921, 5923, 5924, 5926, 5943]),
    "bc-interior": ("Okanagan, Kamloops & Kootenays", ["BC"], [5901, 5903, 5905, 5907, 5933, 5935, 5937, 5939]),
    "northern-bc": ("Prince George & Northern BC", ["BC"], [5941, 5945, 5947, 5949, 5951, 5953, 5955, 5957, 5959]),
    # Territories
    "yukon": ("Yukon", ["YT"], [6001]),
    "nwt": ("Northwest Territories", ["NT"], [6101, 6102, 6103, 6104, 6105, 6106]),
    "nunavut": ("Nunavut", ["NU"], [6204, 6205, 6208]),
}

# Census subdivision names that aren't places anyone would write about.
NOT_A_PLACE = re.compile(r"Subd\.|Unorganized|^Division No\.|^Region \d|^Unnamed|^Improvement District", re.I)


# east to west, then the territories: the order the app lists them in
PROVINCES = {'NL': 'Newfoundland and Labrador', 'PE': 'Prince Edward Island', 'NS': 'Nova Scotia', 'NB': 'New Brunswick', 'QC': 'Quebec', 'ON': 'Ontario', 'MB': 'Manitoba', 'SK': 'Saskatchewan', 'AB': 'Alberta', 'BC': 'British Columbia', 'YT': 'Yukon', 'NT': 'Northwest Territories', 'NU': 'Nunavut'}


def main():
    rows = list(csv.DictReader(open(HERE / "sgc-2021-structure.csv", encoding="latin-1")))
    cds = {int(r["Code"]): r["Class title"] for r in rows if r["Hierarchical structure"] == "Census division"}
    csds = [(int(r["Code"][:4]), r["Class title"]) for r in rows if r["Hierarchical structure"] == "Census subdivision"]

    seen = {}
    for rid, (_, _, divs) in REGIONS.items():
        for cd in divs:
            if cd not in cds:
                sys.exit(f"{rid}: {cd} is not a 2021 census division")
            if cd in seen:
                sys.exit(f"census division {cd} ({cds[cd]}) is in both {seen[cd]} and {rid}")
            seen[cd] = rid
    missing = sorted(set(cds) - set(seen))
    if missing:
        sys.exit("not assigned to any region: " + ", ".join(f"{cd} {cds[cd]}" for cd in missing))

    # tab label in the app: the name up to its first "," or " &", unless set here
    short_names = {"bas-saint-laurent-gaspesie": "Bas-Saint-Laurent–Gaspésie", "montreal": "Montréal",
                   "toronto": "GTA", "hamilton-niagara": "Hamilton–Niagara",
                   "northern-ontario": "Northeastern Ontario", "vancouver": "Vancouver",
                   "western-nl-labrador": "Western NL & Labrador", "bc-interior": "BC Interior",
                   "northern-bc": "Northern BC"}
    # keep the feeds check_feeds.py verified (rebuilding the map shouldn't drop them)
    prev = HERE / "regions.json"
    old_feeds = ({r["id"]: r.get("feeds", []) for r in json.loads(prev.read_text(encoding="utf-8"))["regions"]}
                 if prev.exists() else {})
    out = []
    for rid, (name, provs, divs) in REGIONS.items():
        places = sorted({n for cd, n in csds if cd in divs and not NOT_A_PLACE.search(n)})
        out.append({"id": rid, "name": name, "short": short_names.get(rid, re.split(r", | & ", name)[0]),
                    "provinces": provs,
                    "census_divisions": [{"code": cd, "name": cds[cd]} for cd in sorted(divs)],
                    "places": places, "feeds": old_feeds.get(rid, [])})
    (HERE / "regions.json").write_text(json.dumps({"source": "Statistics Canada SGC 2021; CRTC local broadcast markets",
                                                  "provinces": [{"code": c, "name": n} for c, n in PROVINCES.items()],
                                                  "regions": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(out)} regions cover all {len(cds)} census divisions; "
          f"{sum(len(r['places']) for r in out)} place names")


if __name__ == "__main__":
    main()
