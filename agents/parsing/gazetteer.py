"""Place and institution names the deterministic parser recognises. No network.

Two uses:
* contacts: a city or country in the CV header is the candidate's location, so the parser does
  not have to rely on a labelled "Location:" line (most Pakistani CVs write the address bare:
  "House 12, Street 4, G-11/2, Islamabad").
* normalisation: an institution written five ways ("NUST", "NUST SEECS", "National University
  of Sciences & Technology") gets one canonical name, which M9's institution-tier proxy and the
  counterfactual institution swap need.

The lists are deliberately finite and auditable. A name that is not listed is left as written;
it is never guessed.
"""

from __future__ import annotations

import re
import unicodedata

PAKISTAN_CITIES = (
    "Islamabad",
    "Rawalpindi",
    "Lahore",
    "Karachi",
    "Peshawar",
    "Quetta",
    "Multan",
    "Faisalabad",
    "Hyderabad",
    "Sialkot",
    "Gujranwala",
    "Gujrat",
    "Sargodha",
    "Bahawalpur",
    "Sukkur",
    "Larkana",
    "Abbottabad",
    "Mardan",
    "Swat",
    "Mingora",
    "Muzaffarabad",
    "Mirpur",
    "Gilgit",
    "Skardu",
    "Sahiwal",
    "Sheikhupura",
    "Okara",
    "Kasur",
    "Jhelum",
    "Chakwal",
    "Attock",
    "Taxila",
    "Wah Cantt",
    "Haripur",
    "Mansehra",
    "Kohat",
    "Bannu",
    "Dera Ismail Khan",
    "Dera Ghazi Khan",
    "Rahim Yar Khan",
    "Jhang",
    "Chiniot",
    "Mianwali",
    "Khanewal",
    "Vehari",
    "Nawabshah",
    "Mirpurkhas",
    "Jamshoro",
    "Thatta",
    "Gwadar",
    "Turbat",
    "Khuzdar",
    "Chitral",
    "Nowshera",
    "Charsadda",
    "Swabi",
    "Hafizabad",
    "Narowal",
    "Mandi Bahauddin",
    "Toba Tek Singh",
    "Pakpattan",
    "Burewala",
    "Kamoke",
    "Murree",
    "Topi",
)

WORLD_CITIES = (
    "Dubai",
    "Abu Dhabi",
    "Sharjah",
    "Doha",
    "Riyadh",
    "Jeddah",
    "Dammam",
    "Muscat",
    "Kuwait City",
    "Manama",
    "London",
    "Manchester",
    "Birmingham",
    "Glasgow",
    "Edinburgh",
    "Dublin",
    "Berlin",
    "Munich",
    "Hamburg",
    "Frankfurt",
    "Paris",
    "Amsterdam",
    "Rotterdam",
    "Brussels",
    "Zurich",
    "Geneva",
    "Vienna",
    "Stockholm",
    "Oslo",
    "Copenhagen",
    "Helsinki",
    "Madrid",
    "Barcelona",
    "Lisbon",
    "Rome",
    "Milan",
    "Warsaw",
    "Prague",
    "Budapest",
    "Istanbul",
    "Ankara",
    "Moscow",
    "New York",
    "San Francisco",
    "Seattle",
    "Boston",
    "Chicago",
    "Austin",
    "Los Angeles",
    "Toronto",
    "Vancouver",
    "Montreal",
    "Ottawa",
    "Calgary",
    "Sydney",
    "Melbourne",
    "Brisbane",
    "Perth",
    "Auckland",
    "Singapore",
    "Kuala Lumpur",
    "Jakarta",
    "Bangkok",
    "Hong Kong",
    "Shanghai",
    "Beijing",
    "Shenzhen",
    "Tokyo",
    "Seoul",
    "Delhi",
    "New Delhi",
    "Mumbai",
    "Bangalore",
    "Bengaluru",
    "Chennai",
    "Kolkata",
    "Dhaka",
    "Colombo",
    "Kathmandu",
    "Kabul",
    "Tehran",
    "Cairo",
    "Nairobi",
    "Lagos",
    "Johannesburg",
    "Cape Town",
)

COUNTRIES = (
    "Pakistan",
    "United Arab Emirates",
    "UAE",
    "Saudi Arabia",
    "KSA",
    "Qatar",
    "Oman",
    "Kuwait",
    "Bahrain",
    "United Kingdom",
    "UK",
    "England",
    "Scotland",
    "Ireland",
    "Germany",
    "France",
    "Netherlands",
    "Belgium",
    "Switzerland",
    "Austria",
    "Sweden",
    "Norway",
    "Denmark",
    "Finland",
    "Spain",
    "Portugal",
    "Italy",
    "Poland",
    "Czech Republic",
    "Hungary",
    "Turkey",
    "Türkiye",
    "Russia",
    "United States",
    "USA",
    "US",
    "Canada",
    "Australia",
    "New Zealand",
    "Singapore",
    "Malaysia",
    "Indonesia",
    "Thailand",
    "China",
    "Hong Kong",
    "Japan",
    "South Korea",
    "Korea",
    "India",
    "Bangladesh",
    "Sri Lanka",
    "Nepal",
    "Afghanistan",
    "Iran",
    "Egypt",
    "Kenya",
    "Nigeria",
    "South Africa",
)

# Provinces and regions that follow a city in Pakistani addresses ("Mardan, KPK").
REGIONS = (
    "Punjab",
    "Sindh",
    "Khyber Pakhtunkhwa",
    "KPK",
    "KP",
    "Balochistan",
    "Gilgit-Baltistan",
    "GB",
    "Azad Kashmir",
    "AJK",
    "ICT",
    "Islamabad Capital Territory",
)


def _key(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    value = value.replace("&", " and ")
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


_CITY_KEYS = {_key(name): name for name in (*PAKISTAN_CITIES, *WORLD_CITIES)}
_COUNTRY_KEYS = {_key(name): name for name in COUNTRIES}
_REGION_KEYS = {_key(name): name for name in REGIONS}
_PLACE_PATTERN = re.compile(
    r"(?<![A-Za-z])("
    + "|".join(
        sorted(
            (re.escape(n) for n in (*PAKISTAN_CITIES, *WORLD_CITIES, *COUNTRIES)),
            key=len,
            reverse=True,
        )
    )
    + r")(?![A-Za-z])",
    re.IGNORECASE,
)


def city(value: str) -> str | None:
    return _CITY_KEYS.get(_key(value))


def country(value: str) -> str | None:
    return _COUNTRY_KEYS.get(_key(value))


def region(value: str) -> str | None:
    return _REGION_KEYS.get(_key(value))


def is_place(value: str) -> bool:
    return bool(city(value) or country(value) or region(value))


def places_in(text: str) -> list[tuple[int, int, str]]:
    """(start, end, matched text) of every listed city or country in the text."""
    return [(m.start(), m.end(), m.group(0)) for m in _PLACE_PATTERN.finditer(text)]


# ---------- institutions ----------
# Canonical name -> aliases (matched as whole words, case-insensitive, punctuation ignored).
# Campus or school suffixes ("NUST SEECS", "FAST NUCES Lahore") reduce to the institution.
INSTITUTIONS: dict[str, tuple[str, ...]] = {
    "National University of Sciences and Technology": (
        "nust",
        "national university of sciences and technology",
        "national university of science and technology",
        "nust seecs",
        "seecs nust",
    ),
    "Lahore University of Management Sciences": (
        "lums",
        "lahore university of management sciences",
    ),
    "National University of Computer and Emerging Sciences": (
        "fast nuces",
        "nuces",
        "fast nu",
        "fast",
        "fast national university",
        "national university of computer and emerging sciences",
    ),
    "COMSATS University Islamabad": (
        "comsats",
        "comsats university",
        "comsats university islamabad",
        "comsats institute of information technology",
        "ciit",
    ),
    "University of Engineering and Technology Lahore": (
        "uet lahore",
        "uet",
        "university of engineering and technology lahore",
        "university of engineering and technology",
    ),
    "University of Engineering and Technology Taxila": ("uet taxila",),
    "University of Engineering and Technology Peshawar": ("uet peshawar",),
    "Mehran University of Engineering and Technology": (
        "mehran uet",
        "muet",
        "mehran university",
        "mehran university of engineering and technology",
    ),
    "NED University of Engineering and Technology": (
        "ned",
        "ned university",
        "ned uet",
        "ned university of engineering and technology",
    ),
    "Ghulam Ishaq Khan Institute of Engineering Sciences and Technology": (
        "giki",
        "gik institute",
        "ghulam ishaq khan institute",
    ),
    "Pakistan Institute of Engineering and Applied Sciences": ("pieas",),
    "Institute of Business Administration Karachi": (
        "iba",
        "iba karachi",
        "institute of business administration",
    ),
    "Quaid-i-Azam University": ("qau", "quaid i azam university", "quaid e azam university"),
    "University of the Punjab": (
        "pu",
        "punjab university",
        "university of the punjab",
        "university of punjab",
    ),
    "Information Technology University": ("itu", "itu lahore", "information technology university"),
    "Air University": ("air university", "au islamabad"),
    "Bahria University": ("bahria", "bahria university"),
    "International Islamic University Islamabad": ("iiui", "international islamic university"),
    "Shaheed Zulfikar Ali Bhutto Institute of Science and Technology": ("szabist",),
    "University of Karachi": ("ku", "karachi university", "university of karachi"),
    "University of Peshawar": ("university of peshawar", "peshawar university"),
    "University of Balochistan": ("university of balochistan", "balochistan university"),
    "University of Agriculture Faisalabad": (
        "uaf",
        "university of agriculture",
        "university of agriculture faisalabad",
    ),
    "Government College University Lahore": (
        "gcu",
        "gcu lahore",
        "government college university",
        "gc university",
    ),
    "Government College University Faisalabad": ("gcuf", "gcu faisalabad"),
    "Bahauddin Zakariya University": ("bzu", "bahauddin zakariya university"),
    "Islamia University of Bahawalpur": ("iub", "islamia university"),
    "University of Gujrat": ("uog", "university of gujrat"),
    "University of Sargodha": ("uos", "university of sargodha"),
    "Riphah International University": ("riphah", "riphah international university"),
    "University of Management and Technology": ("umt", "university of management and technology"),
    "University of Central Punjab": ("ucp", "university of central punjab"),
    "Forman Christian College": ("fccu", "fcc", "forman christian college"),
    "Habib University": ("habib university",),
    "Aga Khan University": ("aku", "aga khan university"),
    "National College of Arts": ("nca", "national college of arts"),
    "Capital University of Science and Technology": (
        "cust",
        "capital university of science and technology",
    ),
    "Virtual University of Pakistan": ("vu", "virtual university"),
    "Allama Iqbal Open University": ("aiou", "allama iqbal open university"),
    "Hamdard University": ("hamdard university",),
    "Sukkur IBA University": ("sukkur iba", "sukkur iba university"),
    "Pakistan Institute of Development Economics": ("pide",),
    "Lahore School of Economics": ("lse lahore", "lahore school of economics"),
    "University of Glasgow": ("university of glasgow", "glasgow university"),
}

_INSTITUTION_KEYS: dict[str, str] = {}
for _canonical, _aliases in INSTITUTIONS.items():
    _INSTITUTION_KEYS[_key(_canonical)] = _canonical
    for _alias in _aliases:
        _INSTITUTION_KEYS[_key(_alias)] = _canonical
# Two-letter aliases are too ambiguous inside a longer name ("PU" in "PU Lahore" is fine, "ku"
# inside a word is not); they only match the whole value.
_SHORT_ALIASES = {key for key in _INSTITUTION_KEYS if len(key) <= 3}


def canonical_institution(value: str | None) -> str | None:
    """The canonical name of a listed institution, or None when it is not listed.

    The whole value is tried first, then the longest listed alias found inside it as whole words
    ("BS Computer Science, NUST SEECS" -> National University of Sciences and Technology).
    """
    if not value:
        return None
    key = _key(value)
    if key in _INSTITUTION_KEYS:
        return _INSTITUTION_KEYS[key]
    # A trailing city or campus is common: "COMSATS University Islamabad, Wah Campus".
    best: tuple[int, str] | None = None
    padded = f" {key} "
    for alias, canonical in _INSTITUTION_KEYS.items():
        if alias in _SHORT_ALIASES:
            continue
        if f" {alias} " in padded and (best is None or len(alias) > best[0]):
            best = (len(alias), canonical)
    return best[1] if best else None


def find_institution(text: str) -> tuple[int, int, str] | None:
    """(start, end, canonical name) of the longest listed institution alias inside the text.

    For text with no separators, such as a table row read as one line ("MS Data Science ITU
    Lahore 2022 3.71"), where the institution has to be found by name. Aliases of three
    letters or fewer count only when written in capitals ("GCU", "ITU"), so "ku" or "pu" inside
    an ordinary word or sentence never matches.
    """
    if not text:
        return None
    best: tuple[int, int, int, str] | None = None
    for alias, canonical in _INSTITUTION_KEYS.items():
        words = alias.split()
        joined = r"[\s,.-]+".join(
            "(?:and|&)" if word == "and" else re.escape(word) for word in words
        )
        pattern = r"(?<![A-Za-z])" + joined + r"(?![A-Za-z])"
        flags = 0 if alias in _SHORT_ALIASES else re.IGNORECASE
        if alias in _SHORT_ALIASES:
            pattern = r"(?<![A-Za-z])" + re.escape(alias.upper()) + r"(?![A-Za-z])"
        match = re.search(pattern, text, flags)
        if match and (best is None or len(alias) > best[0]):
            best = (len(alias), match.start(), match.end(), canonical)
    return (best[1], best[2], best[3]) if best else None
