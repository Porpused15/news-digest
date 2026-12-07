"""US candidate feeds (outlet -> URL) per region, for regions/check_feeds.py --dir us.

State level ("<st>-statewide"): the States Newsroom outlet (39 states; nonprofit statehouse
newsrooms, policy-focused, low volume) or a state nonprofit (CalMatters, Texas Tribune...).
Metros: the NPR member station and one or two local outlets, by the feed each homepage
advertises (RSS autodiscovery, Dec 1 2026) or a politics/local section feed where the main
feed is everything. Not used: Gannett papers (Arizona Republic, Detroit Free Press, Cincinnati
Enquirer: robots.txt disallows), KERA and Atlanta Civic Circle (robots.txt), AP and Reuters.
"""

SN = "https://{}/feed/"
STATES_NEWSROOM = {
    "AL": ("Alabama Reflector", "alabamareflector.com"), "AK": ("Alaska Beacon", "alaskabeacon.com"),
    "AZ": ("Arizona Mirror", "azmirror.com"), "AR": ("Arkansas Advocate", "arkansasadvocate.com"),
    "CO": ("Colorado Newsline", "coloradonewsline.com"), "MT": ("Daily Montanan", "dailymontanan.com"),
    "FL": ("Florida Phoenix", "floridaphoenix.com"), "GA": ("Georgia Recorder", "georgiarecorder.com"),
    "ID": ("Idaho Capital Sun", "idahocapitalsun.com"), "IN": ("Indiana Capital Chronicle", "indianacapitalchronicle.com"),
    "IA": ("Iowa Capital Dispatch", "iowacapitaldispatch.com"), "KS": ("Kansas Reflector", "kansasreflector.com"),
    "KY": ("Kentucky Lantern", "kentuckylantern.com"), "LA": ("Louisiana Illuminator", "lailluminator.com"),
    "ME": ("Maine Morning Star", "mainemorningstar.com"), "MD": ("Maryland Matters", "marylandmatters.org"),
    "MI": ("Michigan Advance", "michiganadvance.com"), "MN": ("Minnesota Reformer", "minnesotareformer.com"),
    "MO": ("Missouri Independent", "missouriindependent.com"), "NC": ("NC Newsline", "ncnewsline.com"),
    "NE": ("Nebraska Examiner", "nebraskaexaminer.com"), "NV": ("Nevada Current", "nevadacurrent.com"),
    "NH": ("New Hampshire Bulletin", "newhampshirebulletin.com"), "NJ": ("New Jersey Monitor", "newjerseymonitor.com"),
    "ND": ("North Dakota Monitor", "northdakotamonitor.com"), "OH": ("Ohio Capital Journal", "ohiocapitaljournal.com"),
    "OK": ("Oklahoma Voice", "oklahomavoice.com"), "OR": ("Oregon Capital Chronicle", "oregoncapitalchronicle.com"),
    "PA": ("Pennsylvania Capital-Star", "penncapital-star.com"), "RI": ("Rhode Island Current", "rhodeislandcurrent.com"),
    "NM": ("Source New Mexico", "sourcenm.com"), "SC": ("SC Daily Gazette", "scdailygazette.com"),
    "SD": ("South Dakota Searchlight", "southdakotasearchlight.com"), "TN": ("Tennessee Lookout", "tennesseelookout.com"),
    "UT": ("Utah News Dispatch", "utahnewsdispatch.com"), "VA": ("Virginia Mercury", "virginiamercury.com"),
    "WA": ("Washington State Standard", "washingtonstatestandard.com"), "WV": ("West Virginia Watch", "westvirginiawatch.com"),
    "WI": ("Wisconsin Examiner", "wisconsinexaminer.com"),
}
STATE_NONPROFITS = {
    "CA": {"CalMatters": "https://calmatters.org/feed/"},
    "CT": {"CT Mirror": "https://ctmirror.org/feed/"},
    "HI": {"Honolulu Civil Beat": "https://www.civilbeat.org/feed/",
           "Hawaii Public Radio": "https://www.hawaiipublicradio.org/local-news.rss",
           "Hawaii News Now": "https://www.hawaiinewsnow.com/arc/outboundfeeds/rss/?outputType=xml",
           "Honolulu Star-Advertiser": "https://www.staradvertiser.com/feed/"},
    "MS": {"Mississippi Today": "https://mississippitoday.org/feed/"},
    # New York has no States Newsroom outlet: its statehouse nonprofits and trade press
    "NY": {"New York Focus": "https://nysfocus.com/feed/", "City & State": "https://www.cityandstateny.com/rss/all/"},
    "TX": {"Texas Tribune": "https://www.texastribune.org/feed/"},
    "DE": {"Spotlight Delaware": "https://spotlightdelaware.org/feed/"},
    "IL": {"Capitol News Illinois": "https://capitolnewsillinois.com/feed/"},
    "MA": {"CommonWealth Beacon": "https://commonwealthbeacon.org/feed/"},
    "VT": {"VTDigger": "https://vtdigger.org/feed/"},
    "WY": {"WyoFile": "https://wyofile.com/feed/"},
    "DC": {"The 51st": "https://51st.news/rss/"},
}

METROS = {
    "new-york": {"Gothamist": "https://gothamist.com/feed", "THE CITY": "https://www.thecity.nyc/feed/"},
    "los-angeles": {"LAist": "https://laist.com/index.atom",
                    "Los Angeles Times": "https://www.latimes.com/california/rss2.0.xml"},
    "chicago": {"Block Club Chicago": "https://blockclubchicago.org/feed/",
                "Chicago Sun-Times": "https://chicago.suntimes.com/rss/index.xml", "WBEZ": "https://www.wbez.org/rss/index.xml"},
    "dallas": {"Fort Worth Report": "https://fortworthreport.org/feed/",
               "Dallas Observer": "https://www.dallasobserver.com/dallas/Rss.xml"},
    "houston": {"Houston Public Media": "https://www.houstonpublicmedia.org/rsslatest.xml",
                "Houston Landing": "https://www.houstonlanding.org/feed/"},
    "miami": {"CBS Miami": "https://www.cbsnews.com/miami/latest/rss/main", "WPLG Local 10": "https://www.local10.com/arc/outboundfeeds/rss/category/news/local/?outputType=xml", "WLRN": "https://www.wlrn.org/local-news.rss", "WLRN (politics)": "https://www.wlrn.org/government-politics.rss"},
    "washington": {"Washington City Paper": "https://washingtoncitypaper.com/feed/", "The 51st": "https://51st.news/rss/"},
    "atlanta": {"WABE": "https://www.wabe.org/feed/",
                "Rough Draft Atlanta": "https://roughdraftatlanta.com/feed/"},
    "philadelphia": {"WHYY": "https://whyy.org/feed/", "Billy Penn": "https://billypenn.com/feed/",
                     "Philadelphia Inquirer": "https://www.inquirer.com/arcio/rss/category/politics/"},
    "phoenix": {"KJZZ": "https://www.kjzz.org/news.rss"},
    "boston": {"WBUR": "https://rss.wbur.org/wbur/rss",
               "Boston Globe": "https://www.bostonglobe.com/arc/outboundfeeds/rss/category/metro/?outputType=xml"},
    "riverside": {"KESQ": "https://kesq.com/feed/", "IECN": "https://www.iecn.com/feed/", "KVCR": "https://www.kvcrnews.org/local-news.rss"},
    "san-francisco": {"KQED": "https://ww2.kqed.org/news/feed/", "San Francisco Standard": "https://sfstandard.com/feed/",
                      "Mission Local": "https://missionlocal.org/feed/", "The Oaklandside": "https://oaklandside.org/feed/"},
    "detroit": {"WDIV ClickOnDetroit": "https://www.clickondetroit.com/arc/outboundfeeds/rss/category/news/local/?outputType=xml", "WXYZ": "https://www.wxyz.com/news/local-news.rss", "BridgeDetroit": "https://www.bridgedetroit.com/feed/", "Outlier Media": "https://outliermedia.org/feed/",
                "WDET": "https://wdet.org/feed/"},
    "seattle": {"KOMO": "https://komonews.com/news/local.rss", "KIRO 7": "https://www.kiro7.com/arc/outboundfeeds/rss/?outputType=xml", "KUOW": "https://www.kuow.org/local.rss", "PubliCola": "https://publicola.com/feed/",
                "Seattle Times": "https://www.seattletimes.com/seattle-news/politics/feed/"},
    "minneapolis": {"MPR News": "https://www.mprnews.org/feed/homepage", "MinnPost": "https://www.minnpost.com/feed/",
                    "Sahan Journal": "https://sahanjournal.com/feed/"},
    "tampa": {"WUSF": "https://www.wusf.org/news.rss", "WUSF (politics)": "https://www.wusf.org/politics.rss",
              "Tampa Bay Times": "https://www.tampabay.com/arc/outboundfeeds/rss/category/news/?outputType=xml"},
    "san-diego": {"KPBS": "https://www.kpbs.org/index.rss", "Voice of San Diego": "https://voiceofsandiego.org/feed/",
                  "San Diego Union-Tribune": "https://www.sandiegouniontribune.com/news/politics/feed/"},
    # Colorado Sun is statewide (its stories go to CO); Denver's own desks:
    "denver": {"Colorado Sun": "https://coloradosun.com/feed/", "Denverite": "https://denverite.com/feed/",
               "CPR News": "https://www.cpr.org/feed/", "Denver Post": "https://www.denverpost.com/news/politics/feed/",
               "Denver Post (local)": "https://www.denverpost.com/news/local-news/feed/"},
    "orlando": {"WKMG News 6": "https://www.clickorlando.com/arc/outboundfeeds/rss/category/news/local/?outputType=xml", "Central Florida Public Media": "https://www.cfpublic.org/politics.rss",
                "Orlando Sentinel": "https://www.orlandosentinel.com/news/politics/feed/"},
    "charlotte": {"WFAE": "https://www.wfae.org/news.rss"},
    "baltimore": {"CBS Baltimore": "https://www.cbsnews.com/baltimore/latest/rss/main", "Baltimore Banner": "https://www.thebaltimorebanner.com/arc/outboundfeeds/rss/", "WYPR": "https://www.wypr.org/news.rss"},
    "st-louis": {"St. Louis Public Radio": "https://www.stlpr.org/news.rss"},
    "san-antonio": {"San Antonio Report": "https://sanantonioreport.org/feed/", "Texas Public Radio": "https://www.tpr.org/government-politics.rss"},
    "austin": {"KUT": "https://www.kut.org/austin.rss", "KUT (politics)": "https://www.kut.org/politics.rss", "KXAN": "https://www.kxan.com/news/local/austin/feed/"},
    "portland": {"OPB": "https://www.opb.org/arc/outboundfeeds/rss/?outputType=xml",
                 "Willamette Week": "https://www.wweek.com/feed/"},
    "sacramento": {"CBS Sacramento": "https://www.cbsnews.com/sacramento/latest/rss/main", "FOX40": "https://fox40.com/news/local-news/feed/", "CapRadio": "https://www.capradio.org/rss/"},
    "pittsburgh": {"CBS Pittsburgh": "https://www.cbsnews.com/pittsburgh/latest/rss/main", "TribLive": "https://triblive.com/feed/", "WESA": "https://www.wesanews.org/politics-government.rss", "PublicSource": "https://www.publicsource.org/feed/"},
    "las-vegas": {"KNPR": "https://knpr.org/local.rss", "KNPR (politics)": "https://knpr.org/politics.rss", "Nevada Independent": "https://thenevadaindependent.com/feed",
                  "Las Vegas Review-Journal": "https://www.reviewjournal.com/news/politics-and-government/feed/"},
    "cincinnati": {"WCPO": "https://www.wcpo.com/news/local-news.rss", "Local 12": "https://local12.com/news/local.rss", "WVXU": "https://www.wvxu.org/local-news.rss", "Signal Ohio": "https://signalohio.org/feed/"},
}

NATIONAL = {
    "NPR": "https://feeds.npr.org/1014/rss.xml",                       # politics
    "NPR (national)": "https://feeds.npr.org/1003/rss.xml",
    "NPR (world)": "https://feeds.npr.org/1004/rss.xml",
    "PBS NewsHour": "https://www.pbs.org/newshour/feeds/rss/politics",
    "PBS NewsHour (world)": "https://www.pbs.org/newshour/feeds/rss/world",
    "Stateline": "https://stateline.org/feed/",
    "ProPublica": "https://feeds.propublica.org/propublica/main",
    "Politico": "https://rss.politico.com/politics-news.xml",
    "The Hill": "https://thehill.com/homenews/feed/",
    "Axios": "https://api.axios.com/feed/",
    "CBS News": "https://www.cbsnews.com/latest/rss/politics",
    "ABC News": "https://abcnews.go.com/abcnews/politicsheadlines",
    "NBC News": "https://feeds.nbcnews.com/nbcnews/public/politics",
    "NBC News (world)": "https://feeds.nbcnews.com/nbcnews/public/world",
    "The New York Times": "https://rss.nytimes.com/services/xml/rss/nyt/Politics.xml",
    "The New York Times (world)": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
    "The Washington Post": "https://feeds.washingtonpost.com/rss/politics",
    "The Washington Post (world)": "https://feeds.washingtonpost.com/rss/world",
    "BBC": "https://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml",
}

C = {"_national": NATIONAL, **METROS}
for st, (name, domain) in STATES_NEWSROOM.items():
    C.setdefault(st.lower() + "-statewide", {})[name] = SN.format(domain)
for st, feeds in STATE_NONPROFITS.items():
    C.setdefault(st.lower() + "-statewide", {}).update(feeds)
