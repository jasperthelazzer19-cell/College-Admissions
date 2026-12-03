"""School-name search that understands abbreviations and nicknames (2026-12-02).

Typing "bc" should give Boston College, "uiuc" Illinois, "nova" Villanova, "wash u"
WashU, and so on. Used by every user-facing school picker (/colleges, /compare,
/deferred). Pure: stdlib only, schools passed in.

    search(q, schools)   -> schools ranked best match first (alias > slug > name prefix
                            > word prefix > initials > substring > state)
    resolve(q, schools)  -> the single best school, or None
    alias_map(schools)   -> {typed_text: slug} for client-side pickers
"""
import re

# typed text -> slug. Lowercase, spaces normalized. Slugs themselves already match,
# so only add entries that differ from the slug.
ALIASES = {
    # Ivies + elites
    "penn": "upenn", "u penn": "upenn", "pennsylvania": "upenn", "wharton": "upenn",
    "u chicago": "uchicago", "chicago": "uchicago", "u of c": "uchicago", "uc": "uchicago",
    "vandy": "vanderbilt", "nd": "notre-dame", "notre dame": "notre-dame",
    "hopkins": "jhu", "johns hopkins": "jhu", "carnegie": "cmu", "carnegie mellon": "cmu",
    "nu": "northwestern", "nw": "northwestern", "gtown": "georgetown", "hoya": "georgetown",
    "dart": "dartmouth", "caltech": "caltech", "cal tech": "caltech",
    "washu": "washu", "wash u": "washu", "wustl": "washu", "washington university": "washu",
    "washington university in st louis": "washu", "wash u st louis": "washu",
    # UCs + CA
    "cal": "ucb", "berkeley": "ucb", "uc berkeley": "ucb", "ucsd": "ucsd", "uc san diego": "ucsd",
    "uci": "uci", "ucsb": "ucsb", "ucsc": "ucsc", "ucd": "ucdavis", "uc davis": "ucdavis",
    "ucr": "ucr", "ucm": "ucmerced", "uc merced": "ucmerced", "slo": "calpoly-slo",
    "cal poly": "calpoly-slo", "cpslo": "calpoly-slo", "cpp": "calpoly-pomona",
    "sdsu": "sdsu", "sjsu": "sjsu", "csulb": "csulb", "long beach": "csulb", "lbsu": "csulb",
    "csula": "csu-la", "cal state la": "csu-la", "csuf": "csu-fullerton", "fullerton": "csu-fullerton",
    "sfsu": "sf-state", "sac state": "sacramento-state", "lmu": "lmu", "loyola marymount": "lmu",
    "scu": "scu", "pepp": "pepperdine", "cmc": "cmc", "mudd": "harvey-mudd", "hmc": "harvey-mudd",
    "oxy": "oxy", "usd": "usd", "usf": "usf-sf", "calarts": "calarts", "art center": "artcenter",
    # big publics
    "michigan": "umich", "u of m": "umich", "umich": "umich", "uva": "uva", "virginia": "uva",
    "unc": "unc", "north carolina": "unc", "chapel hill": "unc", "uw": "uw", "udub": "uw",
    "washington": "uw", "uw seattle": "uw", "wisconsin": "wisc", "uw madison": "wisc",
    "madison": "wisc", "uiuc": "uiuc", "illinois": "uiuc", "u of i": "uiuc", "urbana": "uiuc",
    "ut": "ut-austin", "ut austin": "ut-austin", "texas": "ut-austin", "uta": "ut-arlington",
    "utd": "utd", "ut dallas": "utd", "utsa": "utsa", "utep": "utep", "tamu": "tamu",
    "a&m": "tamu", "a and m": "tamu", "texas a and m": "tamu", "ttu": "texas-tech",
    "umd": "umd", "maryland": "umd", "uf": "uf", "florida": "uf", "fsu": "fsu", "ucf": "ucf",
    "fiu": "fiu", "fau": "fau", "unf": "unf", "fgcu": "florida-gulf-coast", "usf tampa": "usf-tampa",
    "osu": "osu", "ohio state": "osu", "tosu": "osu", "msu": "msu", "michigan state": "msu",
    "psu": "penn-state", "penn st": "penn-state", "iu": "iu", "indiana": "iu", "iub": "iu",
    "asu": "asu", "ua": "arizona", "u of a": "arizona", "uofa": "arizona", "nau": "nau",
    "gt": "gatech", "gtech": "gatech", "georgia tech": "gatech", "uga": "uga", "georgia": "uga",
    "gsu": "gsu", "ksu": "kennesaw-state", "vt": "vt", "virginia tech": "vt", "jmu": "jmu",
    "gmu": "gmu", "vcu": "vcu", "odu": "odu", "wm": "wm", "william and mary": "wm",
    "w&m": "wm", "w and m": "wm", "umn": "umn", "minnesota": "umn", "u of mn": "umn",
    "cu": "cu-boulder", "cu boulder": "cu-boulder", "boulder": "cu-boulder", "colorado": "cu-boulder",
    "csu": "colorado-state", "uo": "uoregon", "oregon": "uoregon", "osu oregon": "oregon-state",
    "wsu": "wsu", "wwu": "wwu", "uconn": "uconn", "connecticut": "uconn", "umass": "umass",
    "umass amherst": "umass", "uml": "umass-lowell", "rutgers": "rutgers", "ru": "rutgers",
    "pitt": "pitt", "pittsburgh": "pitt", "upitt": "pitt", "tcnj": "tcnj", "njit": "njit",
    "ncsu": "ncsu", "nc state": "ncsu", "uncc": "unc-charlotte", "uncw": "uncw", "unca": "unc-asheville",
    "ecu": "ecu", "app": "app-state", "app state": "app-state", "cofc": "col-charleston",
    "usc columbia": "sc", "south carolina": "sc", "uofsc": "sc", "clemson": "clemson",
    "uk": "uky", "kentucky": "uky", "ul": "louisville", "ut knoxville": "utk", "tennessee": "utk",
    "bama": "alabama", "ua tuscaloosa": "alabama", "uab": "uab", "uah": "uah", "lsu": "lsu",
    "ole miss": "ole-miss", "mississippi": "ole-miss", "mizzou": "missou", "missouri": "missou",
    "mst": "missouri-st", "ku": "ku", "kansas": "ku", "k state": "kansas-state",
    "unl": "unl", "nebraska": "unl", "iowa": "uiowa", "isu": "iowa-state", "ilstu": "ilstu",
    "niu": "niu", "neiu": "neiu", "uiowa": "uiowa", "ou": "oklahoma",
    "okstate": "oklahoma-state", "unlv": "unlv", "unr": "unr", "uvm": "uvm", "vermont": "uvm",
    "unh": "unh", "uri": "uri", "umaine": "umaine", "udel": "udel", "delaware": "udel",
    "umbc": "umbc", "towson": "towson", "temple": "temple", "binghamton": "binghamton",
    "bing": "binghamton", "stony brook": "stony-brook", "sbu": "stony-brook",
    "ub": "suny-buffalo", "buffalo": "suny-buffalo", "albany": "suny-albany", "geneseo": "suny-geneseo",
    "baruch": "baruch", "cuny": "baruch", "uh": "uh", "houston": "uh", "unt": "unt",
    "utah": "utah", "byu": "byu", "wvu": "wvu", "uc cincinnati": "cincinnati", "miami oh": "miami-ohio",
    "miami ohio": "miami-ohio", "muoh": "miami-ohio", "bgsu": "bgsu", "ohio u": "ohio-u",
    "wmu": "wmu", "cmu michigan": "central-michigan", "emu": "emich", "wku": "western-kentucky",
    "hawaii": "hawaii", "uh manoa": "hawaii",
    # privates
    "bc": "bc", "boston college": "bc", "bu": "bu", "boston university": "bu",
    "neu": "northeastern", "northeastern": "northeastern", "nova": "villanova", "nyu": "nyu",
    "usc": "usc", "socal": "usc", "southern cal": "usc", "gw": "gwu", "gwu": "gwu",
    "george washington": "gwu", "au": "american", "american": "american", "cwru": "case",
    "case": "case", "case western": "case", "um": "miami", "the u": "miami", "miami": "miami",
    "u miami": "miami", "wake": "wake-forest", "wfu": "wake-forest", "tulane": "tulane",
    "smu": "smu", "tcu": "tcu", "baylor": "baylor", "rpi": "rpi", "wpi": "wpi", "rit": "rit",
    "stevens": "stevens", "olin": "olin", "cooper": "cooper", "iit": "iit", "mines": "mines",
    "colorado school of mines": "mines", "uofr": "rochester", "u of r": "rochester",
    "rochester": "rochester", "slu": "slu", "st louis": "slu", "luc": "loyola-chicago",
    "loyola": "loyola-chicago", "loyola md": "loyola-md", "loyola nola": "loyola-no",
    "sju": "sju", "st joes": "sju", "st johns": "stjohns", "sju ny": "stjohns",
    "fordham": "fordham", "gabelli": "fordham", "babson": "babson", "bentley": "bentley",
    "brandeis": "brandeis", "tufts": "tufts", "emerson": "emerson", "holy cross": "holy-cross",
    "hc": "holy-cross", "pc": "providence", "providence": "providence", "fairfield": "fairfield",
    "qu": "quinnipiac", "hofstra": "hofstra", "pace": "pace", "marist": "marist",
    "syracuse": "syracuse", "cuse": "syracuse", "su": "syracuse", "lehigh": "lehigh",
    "lafayette": "lafayette", "bucknell": "bucknell", "drexel": "drexel", "duq": "duquesne",
    "gonzaga": "gonzaga", "zags": "gonzaga", "seattle u": "seattle-u", "su seattle": "seattle-u",
    "denver": "denver", "du": "denver", "richmond": "richmond", "ur": "richmond",
    "spider": "richmond", "w&l": "wlu", "wlu": "wlu", "washington and lee": "wlu",
    "elon": "elon", "high point": "high-point", "hpu": "high-point", "creighton": "creighton",
    "marquette": "marquette", "depaul": "depaul", "dayton": "dayton", "xavier": "xavier",
    "xula": "xula", "catholic": "catholic", "cua": "catholic", "chapman": "chapman",
    "erau": "embry-riddle", "embry riddle": "embry-riddle", "byu provo": "byu",
    "scad": "scad", "mica": "mica", "risd": "risd", "saic": "saic", "sva": "sva", "fit": "fit",
    "parsons": "parsons", "new school": "parsons", "pratt": "pratt", "berklee": "berklee",
    "juilliard": "juilliard", "msoe": "msoe", "ithaca": "ithaca",
    # LACs
    "swat": "swarthmore", "midd": "middlebury", "wes": "wesleyan", "fandm": "fandm",
    "f&m": "fandm", "f and m": "fandm", "franklin and marshall": "fandm", "mt holyoke": "mt-holyoke",
    "mount holyoke": "mt-holyoke", "mhc": "mt-holyoke", "bmc": "bryn-mawr", "conn": "conn-college",
    "conn coll": "conn-college", "trinity": "trinity-ct", "trinity tx": "trinity-tx",
    "cc": "colorado-college", "hws": "hobart-william-smith", "slc": "sarah-lawrence",
    "sarah lawrence": "sarah-lawrence", "lc": "lewis-clark", "lewis and clark": "lewis-clark",
    "w&m williams": "williams", "wheaton": "wheaton-ma",
    # HBCUs + academies
    "famu": "famu", "ncat": "ncat", "nc a&t": "ncat", "a&t": "ncat", "tsu": "tnstate",
    "jsu": "jackson-state", "pvamu": "pvamu", "cau": "clark-atlanta", "nccu": "nc-central",
    "usma": "west-point", "army": "west-point", "west point": "west-point", "usna": "naval-academy",
    "navy": "naval-academy", "naval academy": "naval-academy", "usafa": "air-force-academy",
    "air force": "air-force-academy", "uscga": "coast-guard-academy", "coast guard": "coast-guard-academy",
}

_STOP = {"of", "the", "at", "and", "in", "&", "-"}


def _norm(s):
    s = (s or "").lower().replace("&", " and ").replace("’", "'")
    s = re.sub(r"[.'()]", "", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _initials(name):
    words = [w for w in _norm(name).split() if w not in _STOP]
    return "".join(w[0] for w in words) if len(words) > 1 else ""


def _norm_aliases():
    return {_norm(k): v for k, v in ALIASES.items()}


_ALIAS_N = _norm_aliases()


def _score(qn, c):
    name = _norm(c.get("name", ""))
    slug = (c.get("slug") or "").lower()
    if _ALIAS_N.get(qn) == slug:
        return 0
    if qn == slug or qn == slug.replace("-", " "):
        return 1
    if name == qn:
        return 1
    if name.startswith(qn):
        return 2
    if len(qn) >= 2 and any(w.startswith(qn) for w in name.split()):
        return 3
    if len(qn) >= 2 and _initials(c.get("name", "")) == qn.replace(" ", ""):
        return 4
    if len(qn) >= 3 and qn in name:
        return 5
    st = _norm(c.get("state", ""))
    if len(qn) >= 3 and st and (st == qn or st.startswith(qn)):
        return 6
    return None


def search(q, schools):
    """Schools matching q, best first. Empty q returns schools unchanged."""
    qn = _norm(q)
    if not qn:
        return list(schools)
    hits = []
    for i, c in enumerate(schools):
        s = _score(qn, c)
        if s is not None:
            hits.append((s, i, c))
    hits.sort(key=lambda t: (t[0], t[1]))
    return [c for _, _, c in hits]


def resolve(q, schools):
    """The single best school for q, or None. Only confident tiers (alias, slug,
    exact/prefix name) so a vague query doesn't silently pick the wrong school."""
    qn = _norm(q)
    if not qn:
        return None
    best = None
    for i, c in enumerate(schools):
        s = _score(qn, c)
        if s is not None and s <= 2 and (best is None or s < best[0]):
            best = (s, c)
    return best[1] if best else None


def alias_map(schools):
    """{normalized typed text: slug} for client-side pickers, only slugs that exist."""
    have = {c["slug"] for c in schools}
    out = {k: v for k, v in _ALIAS_N.items() if v in have}
    for c in schools:
        ini = _initials(c.get("name", ""))
        if ini and len(ini) >= 2 and ini not in out:
            out[ini] = c["slug"]
    return out


def normalize(q):
    return _norm(q)
