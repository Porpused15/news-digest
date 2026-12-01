"""Reference answer for compare/fixtures/2026-11-24.json (529 articles), labelled by hand
against the digest rules (GTA/Ontario/Canadian politics and public interest, Canada abroad;
no non-GTA local news, no incidents without wider importance, no sports/entertainment, no
foreign news without a Canadian angle).

CORE: stories that should be in the digest, each with the articles that belong to it. A
version gets credit for a story if it selects any of its articles (identical wire copies may
be dropped), and is penalised for splitting one story across several or merging two.
NEUTRAL: defensible either way (opinion columns, analysis, borderline items). Not scored.
Everything else selected counts as a false positive.
"""

CORE = {
    "Alto high-speed rail land seizure powers": [0, 64, 169],
    "Toronto-area emissions spike": [2, 71, 99],
    "Cancer patients sue Ontario over denied U.S. treatment": [6, 183],
    "Red Seal trades bonus payments": [10, 74],
    "Alberta gas flaring rises as climate measures eased": [12, 334],
    "Ford and Smith: pipeline, internal trade, U.S. deal": [13, 14, 114, 152],
    "Only 944 cannabis pardons; new portal": [15, 140],
    "Meat plant inspections cut, union warns": [16, 166, 275],
    "Pentagon fact sheet criticizes Canada's defence": [17, 37, 75, 118, 131, 159, 167, 271, 328, 421, 472],
    "Bains vs PC carbon tax attack ads": [20, 227],
    "Ottawa ends refugee sponsorship program": [24],
    # Bill C-39, the Building Canada Strong Act: major projects + ending labour disruptions.
    "Bill C-39: committee, strike powers, Indigenous concerns": [23, 29, 126],
    "Lawful-access bill warnings": [25, 124],
    "Canada-India defence and security pacts": [26],
    "Quebec court reinstates oath to the King": [27, 30, 38, 139, 161, 163, 178, 179, 199, 200, 203, 204, 272],
    "Masar Badil listed as terrorist entity": [31, 51, 77],
    "CSIS expands foreign spy presence": [40],
    "MAID and mental illness (Fraser)": [44],
    "Permanent-residency plan and Conservative motion": [45, 54, 130, 150, 273],
    "Stellantis Brampton: Unifor suit and sale talks": [57, 87, 297],
    "Alberta Sovereignty Act motion vs federal hate law": [60, 270],
    "Bank of Canada on inflation": [61, 373, 374],
    "Health Canada seizes peptides from Toronto shop": [65],
    "Project Arrow fighter fleet without Gripen": [73, 174, 218],
    "Privacy commissioner on surveillance pricing": [76, 146],
    "Francique police-shooting inquest": [79, 84, 95, 298],
    "Nurses' burnout and violence": [81, 225],
    "Mortgage delinquencies up 31%": [82, 92],
    "Mississauga hiring freeze": [86, 102],
    "500 Dawes Road tenants seek accountability": [89, 296],
    "Chow replaces city manager; Ford backs her": [91, 294],
    "Ford: ending homelessness 'very challenging'": [93],
    "Toronto new revenue tools (911 fee, parking levy)": [97, 279],
    "Toronto water and waste rates": [98],
    "GTHA ER wait times": [105],
    "Record intimate-partner violence rate": [112],
    "Scarborough shooting; Chow on youth violence": [113, 295],
    "Hwy 407 tolls rise": [115],
    "OSAP career college and OPP referral": [116, 223],
    "Parks Canada cuts": [117],
    "Ottawa on UN Rohingya ruling": [119],
    "Joly: telecoms and sovereignty (Quebecor-Telus)": [120, 173, 311],
    "AI minister's brother's company gets $2.2M": [121],
    "German submarine bidder on European ties": [123],
    "Cadet funding restored": [125, 205, 207],
    "Taiwan trade deal and Chinese coercion": [128],
    "COP31 outcome, Ottawa's reaction": [129],
    "Indigenous unionists / residential school denialism": [145, 202],
    "Drone incursions at military bases": [147],
    "Public Health Agency $331M write-off": [153],
    "Sexual deepfakes; Miller wants bill sped up": [164, 165],
    "Chinese tariffs suspended: Atlantic impact": [168],
    "Canada-Qatar investment agreement": [268],
    "AFN: right to clean water in bill": [269],
    "Dementia care crisis in Ontario": [276],
    "Defence procurement agency threshold": [277],
    "Wrongful convictions commission (Milgaard Law)": [288],
    "Class action over strip searches of children": [289],
    "Bill 155: provincial lands": [226],
    "Ontario blue-box changes": [259],
    "Canada courts members for defence bank": [372],
    "U.S. trade chief: Canada tariff deal close": [151],
    "Cancer patients face drug shortages (pharmacists)": [135],
}

NEUTRAL = {
    1, 39, 7, 72, 219, 301, 11, 32, 33, 34, 36, 41, 42, 46, 48, 50, 52, 53, 55, 59, 66, 181,
    80, 103, 286, 304, 108, 122, 330, 331, 127, 132, 141, 144, 148, 149, 155, 157, 336, 158,
    177, 107, 208, 228, 292, 293, 316, 69, 85, 191, 184, 376, 402, 335, 28, 134, 154, 156,
}
