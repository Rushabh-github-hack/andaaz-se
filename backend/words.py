"""Normalized word lists and constants for Andaaz Se amount and cue checks.

Sources: DESIGN_HACKATHON.md §9.5, §9.9, §12.2 and RESEARCH_ISSUES_1-4.md Appendix D.
Standard library only.
"""

import re
import unicodedata

# Precomposed Devanagari nukta characters -> base characters (used under NFC).
_NUKTA_BASE_MAP = str.maketrans({
    "\u0958": "\u0915",  # क़ -> क
    "\u0959": "\u0916",  # ख़ -> ख
    "\u095a": "\u0917",  # ग़ -> ग
    "\u095b": "\u091c",  # ज़ -> ज
    "\u095c": "\u0921",  # ड़ -> ड
    "\u095d": "\u0922",  # ढ़ -> ढ
    "\u095e": "\u092b",  # फ़ -> फ
    "\u095f": "\u092f",  # य़ -> य
})

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_VULGAR_FRACTIONS = {
    "½": " 1/2 ",
    "¼": " 1/4 ",
    "¾": " 3/4 ",
    "⅓": " 1/3 ",
    "⅔": " 2/3 ",
}


def normalize_text(text: str) -> str:
    """Normalize text for deterministic rule matching without NFKC.

    Follows DESIGN_HACKATHON.md §9.5:
    - Replace vulgar fractions (½ ¼ ¾ ⅓ ⅔) with spaced ASCII fractions.
    - Apply NFC and lowercase (never NFKC).
    - Remove nukta (both combining U+093C and precomposed forms) and invisible joiners.
    - Convert chandrabindu (U+0901) to anusvara (U+0902).
    - Convert Devanagari digits to ASCII 0-9.
    - Remove commas inside numbers (1,000 -> 1000).
    - Split attached digits/letters like 250g -> 250 g (preserving fractions like 1/2).
    - Keep hyphen between digits as range marker; turn hyphen between words into space.
    """
    if not text:
        return ""
    s = text
    for k, v in _VULGAR_FRACTIONS.items():
        s = s.replace(k, v)
    s = unicodedata.normalize("NFC", s).lower()
    s = s.translate(_NUKTA_BASE_MAP)
    s = s.replace("\u093c", "")  # combining nukta
    s = s.replace("\u200c", "").replace("\u200d", "")  # ZWNJ / ZWJ
    s = s.replace("\u0901", "\u0902")  # chandrabindu -> anusvara
    s = s.translate(_DEVANAGARI_DIGITS)
    # Normalize en-dash / em-dash to ASCII hyphen
    s = s.replace("\u2013", "-").replace("\u2014", "-")
    # 1,000 -> 1000
    s = re.sub(r"(?<=\d),(?=\d)", "", s)
    # Strip trailing/leading punctuation except / - . inside numbers
    s = re.sub(r"[,;:!?।\"'()\[\]{}]+", " ", s)
    # Period not between digits -> space
    s = re.sub(r"(?<!\d)\.(?!\d)|(?<=\d)\.(?!\d)|(?<!\d)\.(?=\d)", " ", s)
    # Split 250g -> 250 g (only when digit followed by letter, not / or .)
    s = re.sub(r"(\d)([^\W\d_])", r"\1 \2", s, flags=re.UNICODE)
    # Hyphen between digits stays as " - "; between words becomes space
    s = re.sub(r"(?<!\d)-|-(?!\d)", " ", s)
    s = re.sub(r"(?<=\d)-(?=\d)", " - ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _norm_set(words) -> frozenset[str]:
    return frozenset(normalize_text(w) for w in words if normalize_text(w))


VALID_STATUSES = frozenset({"stated", "approximate", "vague", "ambiguous", "not_stated"})

VALID_REASONS = frozenset({
    "no_unit",
    "no_number",
    "each",
    "limit",
    "option",
    "correction",
    "two_amounts",
    "misheard",
    "unclear",
    "none",
    "verb",
    "time",
    "people",
    "heat",
    "other_use",
})

VALID_SIZES = frozenset({"small", "medium", "large"})

# Numbers 1-99 (Latin & common Devanagari from D1)
_RAW_NUMBERS = {
    "1": "ek one एक",
    "2": "do two दो",
    "3": "teen three तीन",
    "4": "chaar char four चार",
    "5": "paanch panch paach five पांच",
    "6": "chhe chhah chah cheh six छह छः छे",
    "7": "saat sat seven सात",
    "8": "aath ath eight आठ",
    "9": "nau nine नौ",
    "10": "das ten दस",
    "11": "gyarah gyaarah eleven",
    "12": "barah baarah twelve",
    "13": "terah",
    "14": "chaudah",
    "15": "pandrah pandra fifteen पंद्रह",
    "16": "solah",
    "17": "satrah",
    "18": "atharah",
    "19": "unnis",
    "20": "bees twenty",
    "25": "pachees pachis",
    "30": "tees thirty",
    "40": "chaalis chalis forty",
    "50": "pachaas pachas fifty",
    "60": "sixty",
    "70": "sattar",
    "75": "pachhattar",
    "80": "assi",
    "90": "nabbe",
}

_DEVANAGARI_1_TO_99 = [
    "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ", "दस",
    "ग्यारह", "बारह", "तेरह", "चौदह", "पन्द्रह", "सोलह", "सत्रह", "अठारह", "उन्नीस", "बीस",
    "इक्कीस", "बाईस", "तेईस", "चौबीस", "पच्चीस", "छब्बीस", "सत्ताईस", "अट्ठाईस", "उनतीस", "तीस",
    "इकतीस", "बत्तीस", "तैंतीस", "चौंतीस", "पैंतीस", "छत्तीस", "सैंतीस", "अड़तीस", "उनतालीस", "चालीस",
    "इकतालीस", "बयालीस", "तैंतालीस", "चौवालीस", "पैंतालीस", "छियालीस", "सैंतालीस", "अड़तालीस", "उनचास", "पचास",
    "इक्यावन", "बावन", "तिरेपन", "चौवन", "पचपन", "छप्पन", "सत्तावन", "अट्ठावन", "उनसठ", "साठ",
    "इकसठ", "बासठ", "तिरेसठ", "चौंसठ", "पैंसठ", "छियासठ", "सड़सठ", "अड़सठ", "उनहत्तर", "सत्तर",
    "इकहत्तर", "बहत्तर", "तिहत्तर", "चौहत्तर", "पचहत्तर", "छिहत्तर", "सतहत्तर", "अठहत्तर", "उनासी", "अस्सी",
    "इक्यासी", "बयासी", "तिरासी", "चौरासी", "पचासी", "छियासी", "सत्तासी", "अट्ठासी", "नवासी", "नब्बे",
    "इक्यानबे", "बानबे", "तिरानबे", "चौरानबे", "पंचानबे", "छियानबे", "सत्तानबे", "अट्ठानबे", "निन्यानबे",
]

NUMBER_WORDS: dict[str, int] = {}
for _val_str, _words_str in _RAW_NUMBERS.items():
    _val = int(_val_str)
    for _w in _words_str.split():
        NUMBER_WORDS[normalize_text(_w)] = _val
for _idx, _w in enumerate(_DEVANAGARI_1_TO_99, start=1):
    NUMBER_WORDS[normalize_text(_w)] = _idx

HUNDRED_WORDS = _norm_set(["sau", "hundred", "सौ"])

WHOLE_FRACTIONS: dict[str, str] = {}
for _frac, _words_str in {
    "1/2": "aadha adha aadhaa aadhi aadhe half आधा आधी आधे",
    "3/2": "dedh derh deedh डेढ़",
    "5/2": "dhai dhaai adhai ढाई अढ़ाई",
}.items():
    for _w in _words_str.split():
        WHOLE_FRACTIONS[normalize_text(_w)] = _frac

PART_FRACTIONS: dict[str, str] = {}
for _frac, _words_str in {
    "1/3": "tihai third thirds तिहाई",
    "1/4": "chauthai quarter quarters चौथाई",
}.items():
    for _w in _words_str.split():
        PART_FRACTIONS[normalize_text(_w)] = _frac

BEFORE_UNIT_ONLY: dict[str, str] = {}
for _frac, _words_str in {
    "5/4": "sava sawa savaa सवा",
    "3/4": "paune pauna pauni pone paun पौने पौना पौनी पौन",
}.items():
    for _w in _words_str.split():
        BEFORE_UNIT_ONLY[normalize_text(_w)] = _frac

PLUS_NUMBER: dict[str, str] = {}
for _delta, _words_str in {
    "+1/4": "sava sawa savaa सवा",
    "-1/4": "paune pone पौने",
    "+1/2": "saadhe sadhe sade saade sarhe साढ़े",
}.items():
    for _w in _words_str.split():
        PLUS_NUMBER[normalize_text(_w)] = _delta

PAAV_WORDS = _norm_set(["paav", "pav", "pao", "पाव"])
ARTICLE_WORDS = _norm_set(["a", "an"])

ADD_AFTER: dict[str, tuple[str, ...]] = {
    "1/2": (normalize_text("and a half"),),
    "1/4": (normalize_text("and a quarter"),),
    "3/4": (normalize_text("and three quarters"),),
}

HEDGE_PHRASES = _norm_set([
    "lagbhag", "kareeb", "kareeb kareeb", "takreeban", "about", "around",
    "approximately", "roughly", "nearly", "almost", "लगभग", "करीब", "तकरीबन",
    "ke kareeb", "ke aaspaas", "or so", "के करीब", "के आसपास",
    "andaaz se", "andaze se", "andaaze se", "अंदाज से", "अंदाजे से",
])

RANGE_WORDS = _norm_set(["se", "to", "से"])
OR_WORDS = _norm_set(["ya", "or", "या"])

LIMIT_PHRASES = _norm_set([
    "se zyada", "se kam", "se thoda kam", "se thoda zyada", "kam se kam",
    "zyada se zyada", "tak", "at least", "at most", "up to", "more than",
    "less than", "से ज्यादा", "से कम", "से थोड़ा कम", "कम से कम", "तक",
])

CORRECTION_WORDS = _norm_set([
    "nahi", "nahin", "sorry", "matlab", "balki", "oops", "no", "wait",
    "i mean", "नहीं", "सॉरी", "मतलब", "बल्कि",
])

VAGUE_PHRASES = _norm_set([
    "thoda", "thodi", "thode", "thoda sa", "thodi si", "thode se",
    "thoda aur", "aur thoda", "zara sa", "zara si", "bahut saara",
    "bahut sara", "zyada", "kaafi", "kam", "swaad anusaar", "swad anusar",
    "taste ke hisaab se", "jitna chahiye", "zarurat ke hisaab se",
    "ek aadh", "do chaar", "das bees", "some", "a little", "a little bit",
    "little bit", "a bit", "a few", "few", "a lot", "a lot of", "lots of",
    "plenty of", "to taste", "as per taste", "as needed", "as required",
    "थोड़ा", "थोड़ी", "थोड़े", "थोड़ा सा", "थोड़ी सी", "थोड़ा और",
    "जरा सा", "बहुत सारा", "ज्यादा", "काफी", "स्वादानुसार", "स्वाद अनुसार",
    "जरूरत के हिसाब से", "एक आध", "दो चार", "दस बीस",
])

VAGUE_UNLESS_COUNTED = _norm_set([
    "chutki bhar", "mutthi bhar", "a handful", "a handful of",
    "handful", "handful of", "चुटकी भर", "मुट्ठी भर",
])

_RAW_UNITS = {
    "g": ["g", "gm", "gms", "gram", "grams", "ग्राम"],
    "kg": ["kg", "kilo", "kilogram", "किलो", "किलोग्राम"],
    "ml": ["ml", "एमएल", "मिलीलीटर"],
    "l": ["l", "litre", "liter", "litres", "लीटर"],
    "cup": ["cup", "cups", "kap", "कप"],
    "tsp": ["tsp", "teaspoon", "teaspoons", "tea spoon", "टीस्पून", "टी स्पून", "टी स्पून"],
    "tbsp": ["tbsp", "tablespoon", "tablespoons", "table spoon", "टेबलस्पून", "टेबल स्पून"],
    "spoon": ["chammach", "chamach", "chamche", "spoon", "spoons", "चम्मच"],
    "katori": ["katori", "कटोरी"],
    "glass": ["glass", "gilaas", "गिलास"],
    "handful": ["mutthi", "muthi", "handful", "मुट्ठी"],
    "pinch": ["chutki", "pinch", "pinches", "चुटकी"],
    "paav": ["paav", "pav", "pao", "पाव"],
    "inch": ["inch", "inches", "इंच"],
    "clove": ["clove", "cloves", "kaliyan", "kaliyaan", "कली", "कलियां"],
    "dozen": ["dozen", "darjan", "दर्जन"],
}

UNIT_MAP: dict[str, str] = {}
for _code, _aliases in _RAW_UNITS.items():
    for _alias in _aliases:
        UNIT_MAP[normalize_text(_alias)] = _code

VALID_UNITS = frozenset(_RAW_UNITS.keys())

SIZE_MAP: dict[str, str] = {}
for _size_code, _aliases in {
    "small": ["chhota", "chhote", "chhoti", "small", "छोटा", "छोटे", "छोटी"],
    "medium": ["medium", "medium size", "medium sized", "मीडियम", "मध्यम"],
    "large": ["bada", "bade", "badi", "large", "big", "बड़ा", "बड़े", "बड़ी"],
}.items():
    for _alias in _aliases:
        SIZE_MAP[normalize_text(_alias)] = _size_code

DESCRIBING_WORDS = _norm_set([
    "hari", "hare", "hara", "laal", "taaza", "taaze", "fresh", "red", "green",
    "हरी", "हरे", "लाल", "ताजा",
])

VERB_STEMS = _norm_set([
    "daal", "dal", "kar", "rakh", "mila", "chala", "nikaal", "nikal", "de",
    "chhod", "laga", "hata", "bana", "डाल", "कर", "रख", "मिला", "चला",
    "निकाल", "दे", "छोड़", "लगा", "हटा", "बना",
])

TIME_UNITS = _norm_set([
    "second", "seconds", "sec", "minute", "minutes", "min", "ghanta", "ghante",
    "hour", "hours", "din", "day", "days", "der", "time", "while", "seeti",
    "seetiyan", "whistle", "whistles", "सेकंड", "मिनट", "घंटा", "घंटे",
    "दिन", "देर", "सीटी", "सीटियां",
])

PEOPLE_WORDS = _norm_set(["log", "logon", "people", "persons", "servings", "लोग", "लोगों"])

HEAT_WORDS = _norm_set(["aanch", "flame", "heat", "gas", "आंच", "गैस"])

HEAT_LEVEL_WORDS = _norm_set([
    "tez", "dheemi", "halki", "high", "low", "medium", "तेज", "धीमी", "हल्की",
    "मध्यम", "मीडियम",
])

OTHER_USE_AFTER_EK = _norm_set(["baar", "taraf", "dum", "saath", "jaisa", "बार", "तरफ", "दम", "साथ", "जैसा"])
OTHER_USE_PHRASES = _norm_set([
    "saath", "sath", "साथ", "ek ek karke", "ek ek kar ke", "one by one", "एक एक करके",
])
NOT_A_NUMBER_IN_EN = _norm_set(["do", "char", "bees"])
COOKED_STATE_WORDS = _norm_set(["pak", "paka", "pakne", "boil", "boiled", "cooked", "kachcha", "पक", "पका"])
CUT_WORDS = _norm_set(["ka", "ke", "ki", "pieces", "cubes", "long", "thick", "का", "के", "की"])

# V6 cue lists (DESIGN_HACKATHON.md §9.9)
NEGATION_WORDS = _norm_set([
    "mat", "nahi", "nahin", "na", "bina", "don't", "dont", "do not", "not",
    "never", "without", "avoid", "skip", "instead of",
    "मत", "नहीं", "ना", "बिना",
])

CONDITION_WORDS = _norm_set([
    "agar", "warna", "nahi to", "if", "unless", "otherwise",
    "अगर", "वरना", "नहीं तो",
])

OPTION_WORDS = _norm_set(["ya", "chaho to", "or", "optional", "या", "चाहो तो"])

END_POINT_PHRASES = _norm_set(["jab tak", "until", "जब तक"])
