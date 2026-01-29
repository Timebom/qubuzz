#Global Constants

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
_ONE_MB = 1024.0
_YOUTUBE_VIDEO_ID_LENGTH = 11

# Pre-compile regex patterns
_ANSI_PATTERN = re.compile(r'\x1b\[[0-9;]*m')
_WHITESPACE_PATTERN = re.compile(r'\s+')
_HIGH_SCORE = 80
_MID_SCORE = 50
TRUST_COLOR_HEX = {
    "high": "#10b981",
    "medium": "#f59e0b",
    "low": "#ef4444"
}

# Domains
TIER_1_DOMAINS = {"arxiv.org", "pubmed.ncbi.nlm.nih.gov", "ncbi.nlm.nih.gov", "nature.com", "sciencedirect.com",
                   "science.org", "pnas.org", "doi.org", "biorxiv.org", "medrxiv.org", "researchgate.net",
                   "who.int", "cdc.gov", "nih.gov", "fda.gov", "esa.int", "nasa.gov", "jstor.org",
                   "ieeexplore.ieee.org", "acm.org", "springer.com", "ssrn.com", "repec.org", "nber.org",
                   "cell.com", "thelancet.com", "wikipedia.org", "wikidata.org", "wikimedia.org",
                   "britannica.com", "loc.gov", "archives.gov", "sec.gov", "federalregister.gov",
                   "congress.gov", "un.org", "europa.eu", "gov.uk", "whitehouse.gov", "plos.org",
                   "mdpi.com", "frontiersin.org", "elifesciences.org", "openaccess.org", "doaj.org", "core.ac.uk"}

TIER_2_DOMAINS = {"nytimes.com", "washingtonpost.com", "theguardian.com", "bbc.com", "bbc.co.uk", "reuters.com",
                   "apnews.com", "npr.org", "wsj.com", "bloomberg.com", "economist.com", "ft.com",
                   "usatoday.com", "time.com", "technologyreview.com", "wired.com", "newscientist.com",
                   "arstechnica.com", "sciencedaily.com", "phys.org", "scientificamerican.com",
                   "spectrum.ieee.org", "stackoverflow.com", "github.com", "gitlab.com", "docs.python.org",
                   "developer.mozilla.org", "w3.org", "ietf.org", "rfc-editor.org"}

TIER_3_DOMAINS = {".edu", ".ac.uk", ".edu.au", ".ac.in", "google.com", "microsoft.com", "apple.com", "ibm.com",
                   "amazon.com", "meta.com", "netflix.com", "nvidia.com", "intel.com", "amd.com", "medium.com",
                   "dev.to", "hackernoon.com", "freecodecamp.org", "kaggle.com", "towardsdatascience.com",
                   "kdnuggets.com", "coursera.org", "edx.org", "khanacademy.org", "udacity.com", "quora.com",
                   "mathoverflow.net", "stackexchange.com"}
