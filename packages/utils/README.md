# seri-utils

Shared utilities layer for the **SERI** project — a modern, modular search/research infrastructure.

This package contains common constants, models, error types, configuration, rate limiting, response formatting, and helper functions used across multiple SERI components (CLI, API, scrapers, smart search, etc.).

## Features

- Centralized constants & domain trust tiers
- Standardized API response formatting
- Custom exception hierarchy for scrapers
- In-memory rate limiter (FastAPI compatible)
- URL normalization, hashing, gzip compression helpers
- Unified `SearchResult` and `QueryIntent` dataclasses
- Dictionary API response shaping
- Math/word-problem result models
- Configuration management via `.env` + dataclasses

## Directory Structure

```text
seri-utils/
├── __init__.py
├── config.py          # SettingsConfig + .env loading
├── constant.py        # Global constants, domain tiers
├── error.py           # Custom scraper exception classes
├── models.py          # SearchResult, QueryIntent, DictionaryResult, Math models…
├── rate_limit.py      # Simple in-memory RateLimiter + FastAPI decorator
├── response.py        # success_response, error_response, format_search_results
└── utils.py           # URL utils, gzip, hashing, text cleaning, cache key builder…
```

## Main Modules & Purpose

| File            | Main Responsibility                                                                 | Key Exports / Classes                                 |
|-----------------|--------------------------------------------------------------------------------------|----------------------------------------------------------------|
| `constant.py`   | All magic numbers, HTTP codes, domain trust tiers (TIER_1, TIER_2, TIER_3)         | `TIER_1_DOMAINS`, `_HIGH_TRUST_SCORE`, `_MAX_RESULT_LIMIT`…   |
| `config.py`     | Pydantic-like settings from environment + sensible defaults                        | `SettingsConfig`, `settings` singleton                        |
| `models.py`     | Core dataclasses used in search & API responses                                     | `SearchResult`, `QueryIntent`, `DictionaryResult`, `MathSolution`… |
| `error.py`      | Consistent exception hierarchy for all scraping & data layers                       | `ScraperException`, `RobotsTxtBlocked`, `ContentExtractionError`… |
| `rate_limit.py` | Lightweight in-memory rate limiter with FastAPI decorator                           | `RateLimiter`                                                 |
| `response.py`   | Standardized JSON success/error wrappers + result formatting                        | `success_response`, `error_response`, `format_search_results` |
| `utils.py`      | General-purpose helpers: URL, hashing, gzip, text cleaning, cache keys             | `normalize_url`, `content_hash`, `gzip_compress`, `CacheKeyBuilder`… |

## Quick Examples

### Settings

```python
from seri_utils import settings

print(settings.user_agent)
# → SeriBot/1.0 (+https://github.com/timebom) saravadeshvet@gmail.com

print(settings.cache_dir)
# → /path/to/project/.seri_cache
```

### Rate Limiting (FastAPI)

```python
from fastapi import FastAPI, Request
from seri_utils.rate_limit import RateLimiter

app = FastAPI()
limiter = RateLimiter(max_requests=60, window=60)

@app.get("/search")
@limiter.limit()
async def search(request: Request, q: str):
    return {"query": q}
```

### Creating a SearchResult

```python
from seri_utils.models import SearchResult, ResultType

result = SearchResult(
    title="Python Documentation",
    url="https://docs.python.org/3/",
    snippet="Official Python language reference…",
    domain="docs.python.org",
    source="google",
    result_type=ResultType.WEB,
    trust_score=85,
)
```

### Error Handling

```python
from seri_utils.error import RobotsTxtBlocked, ContentExtractionError

try:
    # scraping code
except RobotsTxtBlocked as e:
    logger.warning(f"Blocked by robots.txt: {e.url}")
except ContentExtractionError as e:
    logger.error(f"Failed to extract content from {e.url}")
```

## Trust Score Tiers (constant.py)

| Tier | Score Range | Example Domains                                 |
|------|-------------|-------------------------------------------------|
| T1   | ≥ 80–100    | arxiv.org, nature.com, nih.gov, wikipedia.org   |
| T2   | 50–79       | nytimes.com, bbc.com, stackoverflow.com         |
| T3   | < 50        | medium.com, towardsdatascience.com, quora.com   |

## License

Apache License 2.0  
© 2025 Timebom (Shvet Saravade)
