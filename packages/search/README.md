# seri-search

Search layer for the **SERI** project — a unified interface for multiple search engines and smart query handling.

This package provides wrappers for Google, DuckDuckGo, Wikipedia, Wikidata, YouTube, and a `SmartSearch` class that intelligently routes queries, detects intent, and aggregates results from various sources. It integrates with `seri-utils`, `seri-db`, `seri-scraper`, and `seri-tools` for caching, scraping, and advanced features like math/dictionary handling.

## Features

- Multi-engine support: Google (API + scraper fallback), DuckDuckGo (ddgs API), Wikipedia (MediaWiki API), Wikidata (SPARQL + wbgetentities), YouTube (Data API v3)
- Category-based boosting: books, entertainment, games, history, other
- Smart query intent detection: question types (who/what/where/when/why/how), math, definitions, recent events
- Result ranking with BM25 + MMR + trust fusion (via `FastRanker`)
- Caching with SQLite (via `seri-db`)
- Pagination, metadata enrichment (infobox, properties, stats)
- Integrated crawling for deep content (via `seri-scraper`)
- Error handling: quota limits, robots.txt checks, network retries

## Directory Structure

```text
seri-search/
├── __init__.py
├── duckduckgo.py      # DDG search with ddgs API
├── fastrank.py        # Fast BM25/MMR/trust ranking
├── google.py          # Google search (API + scraper)
├── smart_search.py    # Intent-aware multi-engine aggregator
├── wikidata.py        # Wikidata SPARQL + entity API
├── wikipedia.py       # Wikipedia MediaWiki API
└── youtube.py         # YouTube Data API v3
```

## Main Modules & Purpose

| File               | Main Responsibility                                                                 | Key Exports / Classes                                 |
|--------------------|--------------------------------------------------------------------------------------|-------------------------------------------------------|
| `duckduckgo.py`    | Privacy-focused search with text/images/videos/news/maps; operators for advanced queries | `DuckDuckGoSearch`, `DuckDuckGoOperators`             |
| `fastrank.py`      | Ultra-fast result ranking using BM25, MMR diversity, and trust scores               | `FastRanker`                                          |
| `google.py`        | Google search with official API fallback to HTML scraper; enriched metadata         | `GoogleSearch`, `GoogleSearchOperators`               |
| `smart_search.py`  | Smart query routing, intent detection, multi-engine aggregation, RAG context building | `SmartSearch`                                         |
| `wikidata.py`      | SPARQL queries for entities; property enrichment; category QIDs                     | `WikidataSearch`                                      |
| `wikipedia.py`     | MediaWiki API for page search/summaries/infobox; category prefixes                  | `WikipediaSearch`                                     |
| `youtube.py`       | Video/channel/playlist search; stats/details; shorts/regular video filtering        | `YouTubeSearch`                                       |

## Quick Examples

### Smart Search (Aggregates Engines)

```python
from seri_search import SmartSearch

ss = SmartSearch()
results = ss.search("What is quantum computing?", max_results=10)

# Results: List[SearchResult] from best sources (e.g., Wikipedia, YouTube, Google)
print(results[0].title)  # e.g., "Quantum computing - Wikipedia"
```

### Google Search

```python
from seri_search import GoogleSearch
from seri_utils.models import SearchData

gs = GoogleSearch()
data = SearchData(query="python tutorial", category="other", max_results=5)
results = gs.search(data)

print(results[0]["title"])  # e.g., "Python Tutorial - W3Schools"
```

### DuckDuckGo Search (Images)

```python
from seri_search import DuckDuckGoSearch

ddg = DuckDuckGoSearch()
results = ddg.search_images("cute puppies", max_results=3)

print(results[0]["image"])  # URL to image
```

### Wikipedia Search

```python
from seri_search import WikipediaSearch

wiki = WikipediaSearch()
results = wiki.search("Albert Einstein", category="history", limit=5)

print(results[0]["title"])  # "Albert Einstein"
```

### Wikidata Search (Enriched)

```python
from seri_search import WikidataSearch

wd = WikidataSearch()
results = wd.search("Paris", category="other", limit=1)
enriched = wd.enrich_results(results)

print(enriched[0]["infobox"]["population"])  # e.g., "2,102,650"
```

### YouTube Search (Videos)

```python
from seri_search import YouTubeSearch

yt = YouTubeSearch()
results = yt.search_videos("machine learning tutorial", max_results=5)

print(results["items"][0]["snippet"]["title"])
```

## Category Support

All engines support category boosting:
- **books**: Literature, novels, authors
- **entertainment**: Movies, TV, music, celebrities
- **games**: Video games, gaming platforms
- **history**: Historical events, figures, timelines
- **other**: General/default

## License

Apache License 2.0  
© 2025 Timebom (Shvet Saravade)
