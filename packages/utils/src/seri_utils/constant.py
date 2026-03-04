# Global Constants

# Cli
_MAX_DISPLAY_URL = 80
_HIGH_TRUST_SCORE = 100
_MID_TRUST_SCORE = 60
_LOW_TRUST_SCORE = 30
_MIN_SNIPPET_NUMBER = 200

# Smart search
_SMALL_WORD_COUNT = 2
_MID_WORD_COUNT = 6
_HIGH_WORD_COUNT = 8
_ENTITY_COUNT_NUMBER = 3
_QUERY_MINIMUM_LENGTH_LIMIT = 5
_MAX_RESULT_LIMIT = 30
_MAX_SENTENCE_LIMIT = 10

# Http error code
_HTTP_400_BAD_REQUEST_ERROR = 400
_HTTP_403_FORBIDDEN_ERROR = 403
_HTTP_404_NOT_FOUND_ERROR = 404
_HTTP_429_TOO_MANY_REQUEST_ERROR = 429
_HTTP_500_INTERNAL_SERVER_ERROR = 500
_HTTP_503_SERVICE_UNAVAILABLE_ERROR = 503
_HTTP_504_GATEWAY_TIMEOUT_ERROR = 504

# Magic numbers
_CONCURRENT_TASKS_NUMBER = 10
_EXTRACT_TEXT_LIMIT = 500_000
_EXTRACT_MAX_HTML_TEXT_LIMIT = 300_000
_ONE_MB = 1024.0
_MAX_CACHE_SIZE = 1000
_YOUTUBE_VIDEO_ID_LENGTH = 11

# Domains
TIER_1_DOMAINS = {
    "arxiv.org",
    "pubmed.ncbi.nlm.nih.gov",
    "ncbi.nlm.nih.gov",
    "nature.com",
    "sciencedirect.com",
    "science.org",
    "pnas.org",
    "doi.org",
    "biorxiv.org",
    "medrxiv.org",
    "researchgate.net",
    "who.int",
    "cdc.gov",
    "nih.gov",
    "fda.gov",
    "esa.int",
    "nasa.gov",
    "jstor.org",
    "ieeexplore.ieee.org",
    "acm.org",
    "springer.com",
    "ssrn.com",
    "repec.org",
    "nber.org",
    "cell.com",
    "thelancet.com",
    "wikipedia.org",
    "wikidata.org",
    "wikimedia.org",
    "britannica.com",
    "loc.gov",
    "archives.gov",
    "sec.gov",
    "federalregister.gov",
    "congress.gov",
    "un.org",
    "europa.eu",
    "gov.uk",
    "whitehouse.gov",
    "plos.org",
    "mdpi.com",
    "frontiersin.org",
    "elifesciences.org",
    "openaccess.org",
    "doaj.org",
    "core.ac.uk",
}

TIER_2_DOMAINS = {
    "nytimes.com",
    "washingtonpost.com",
    "theguardian.com",
    "bbc.com",
    "bbc.co.uk",
    "reuters.com",
    "apnews.com",
    "npr.org",
    "wsj.com",
    "bloomberg.com",
    "economist.com",
    "ft.com",
    "usatoday.com",
    "time.com",
    "technologyreview.com",
    "wired.com",
    "newscientist.com",
    "arstechnica.com",
    "sciencedaily.com",
    "phys.org",
    "scientificamerican.com",
    "spectrum.ieee.org",
    "stackoverflow.com",
    "github.com",
    "gitlab.com",
    "docs.python.org",
    "developer.mozilla.org",
    "w3.org",
    "ietf.org",
    "rfc-editor.org",
}

TIER_3_DOMAINS = {
    ".edu",
    ".ac.uk",
    ".edu.au",
    ".ac.in",
    "google.com",
    "microsoft.com",
    "apple.com",
    "ibm.com",
    "amazon.com",
    "meta.com",
    "netflix.com",
    "nvidia.com",
    "intel.com",
    "amd.com",
    "medium.com",
    "dev.to",
    "hackernoon.com",
    "freecodecamp.org",
    "kaggle.com",
    "towardsdatascience.com",
    "kdnuggets.com",
    "coursera.org",
    "edx.org",
    "khanacademy.org",
    "udacity.com",
    "quora.com",
    "mathoverflow.net",
    "stackexchange.com",
}

STOP_WORDS = {
    "a", "an", "the", "of", "in", "on", "at", "to", "by", "from",
    "with", "and", "but", "or","that", "this", "it", "its", "is",
    "are", "was", "were", "be", "been", "do", "does", "did",
}

STOP_WORDS_EXTENDED = STOP_WORDS.union({
    'the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'can', 'had', 'her',
    'was', 'one', 'our', 'out', 'day', 'get', 'has', 'him', 'his', 'how', 'its',
    'look', 'man', 'new', 'now', 'old', 'see', 'two', 'way', 'who', 'boy', 'did',
    'let', 'put', 'say', 'she', 'too', 'use', 'what'
})

PREFIXES = [
    r"define\s+",
    r"meaning\s+of\s+",
    r"what\s+is\s+(a\s+|an\s+|the\s+)?",
    r"what\s+does\s+",
    r"who\s+is\s+(a\s+|an\s+|the\s+)?",
    r"means\s+",
    r"tell\s+me\s+(about\s+)?(a\s+|an\s+|the\s+)?",
    r"explain\s+(a\s+|an\s+|the\s+)?",
]

SUFFIXES = [
    r"\s+pronunciation",
    r"\s+audio",
    r"\s+means?",
    r"\s+meaning",
    r"\s+noun",
    r"\s+verb",
    r"\s+definition",
    r"\s+examples?",
]

DICTIONARY_TRIGGERS = {
    "define", "definition", "meaning", "meanings",
    "pronunciation", "pronounce", "spell", "spelling",
    "synonym", "antonym", "example of",
    "means", "how to say", "how to spell", "synonyms", "antonyms",
    "what does it mean", "what does that mean",
}

DICTIONARY_PREFIXES = (
    "what is ", "define ", "meaning of ",
    "what does ", "how do you spell ", "how to pronounce ",
    "spell ", "how to spell ", "how do you say ", "pronounce ",
)

# Strong math-specific words (never appear in non-math context)
MATH_STRONG = {
    "calculate", "integral", "derivative",
    "quotient", "divisor", "factorial", "modulo", 'modulus', "sqrt",
    "squared", "cubed", "coefficient", "equation", "formula",
    "∫", "d/dx", "lim", "Σ", "π",
}

# Weak signals — only meaningful alongside numbers/operators
MATH_WEAK = {
    "sum", "product", "times", "divided by",
    "plus", "minus", "percent", "ratio", "average",
    "total", "area", "perimeter", "volume",
    "speed", "distance", "convert", "solve", "equals"
}

# Word problem indicators (narrative math)
WORD_PROBLEM_SIGNALS = {
    "each", "every", "per", "how much does", "how many are",
    "altogether", "remaining", "left over", "total cost",
    "more than", "less than",
    "costs", "earns", "saves", "spends",
    "at a rate", "for every",
    "miles per", "km per", "hours to",
    "split equally",
}

# Ambiguous words that need stronger context to confirm math
MATH_AMBIGUOUS = {"find", "how much", "how many"}

INFOBOX_PREFIXES = (
    "who is ", "who was ", "who are ",
    "tell me about ", "info on ",
    "about ", "biography of ",
    "overview of ", "profile of ",
)

INFOBOX_ENTITY_TRIGGERS = {
    # Person signals
    "born", "died", "nationality", "occupation", "founded", "inventor",
    "politician", "scientist", "actor", "actress", "musician", "athlete",
    "president", "prime minister", "ceo", "director", "author", "poet",
    # Place signals
    "country", "city", "capital", "continent", "island", "mountain",
    "river", "lake", "region", "province", "state", "located",
    # Tech / concept signals
    "programming language", "framework", "software", "company",
    "organization", "species", "planet", "element", "chemical",
    "album", "film", "movie", "tv show", "series",
}

# Titles / honorifics that strongly imply a named entity
ENTITY_HONORIFICS = {
    "mr", "mrs", "ms", "dr", "prof", "professor", "sir", "lord",
    "president", "senator", "king", "queen", "prince", "princess",
}

# Add an infobox exclusion list — concepts that have Wikipedia pages
# but should never trigger infobox mode
INFOBOX_BLACKLIST = {
    "love", "life", "death", "time", "god", "truth", "beauty",
    "happiness", "freedom", "justice", "evil", "good",
    "war", "peace", "money", "power", "fate", "luck", "art",
}
