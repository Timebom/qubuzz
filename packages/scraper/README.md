# seri-scraper

Scraper layer for the **SERI** project — a high-performance, async web crawler and content processor with legal compliance and efficiency optimizations.

This package provides tools for fetching, parsing, storing, and converting web content, optimized for concurrency, rate limiting, robots.txt adherence, and duplicate detection. It integrates with `seri-utils` and `seri-db` for configuration and storage.

## Features

- Async fetching with curl-cffi (preferred) or aiohttp fallback
- Robots.txt checking (sync/async) with fail-open policy
- Bloom filter for O(1) duplicate URL detection
- HTML to Markdown conversion with clean tables, embeds, boilerplate removal
- Content parsing: title, plain_text, markdown extraction
- Batch storage to SQLite with change detection (skip_unchanged)
- Rate limiting per domain
- Depth-limited crawling (≤5) with connection pooling
- Memory-efficient: LRU caches, memory-mapped DB

## Directory Structure

```text
seri-scraper/
├── __init__.py
├── bloom.py            # BloomFilter for duplicates
├── core.py             # WebScraper async crawler
├── fetch.py            # Async page fetching with sessions
├── html_to_markdown.py # HTML → Markdown converter
├── http_utils.py       # curl_cffi HTTP client + fallbacks
├── parse.py            # Content processing (HTML extraction)
├── robots.py           # robots.txt parser/checker
└── store.py            # Batch page storage to DB
```

## Main Modules & Purpose

| File                    | Main Responsibility                                                                 | Key Exports / Classes                                 |
|-------------------------|--------------------------------------------------------------------------------------|-------------------------------------------------------|
| `bloom.py`              | Probabilistic duplicate detection with exact cache fallback                         | `BloomFilter`                                         |
| `core.py`               | Async web crawler with depth control, queuing, and integration                      | `WebScraper`                                          |
| `fetch.py`              | Async HTTP fetching with rate limiting, sessions (curl/aiohttp)                     | `fetch_page`, `create_aiohttp_session`, `create_curl_session` |
| `html_to_markdown.py`   | Advanced HTML to Markdown with cleaning, embeds, relative URLs                      | `html_to_markdown`                                    |
| `http_utils.py`         | Reusable HTTP clients with browser headers pool and fallbacks                       | `get_with_curl`, `create_curl_session`, `BROWSER_HEADERS_POOL` |
| `parse.py`              | Parse raw bytes to structured data (title, text, markdown)                          | `process_content`                                     |
| `robots.py`             | Sync/async robots.txt checking with caching                                         | `can_fetch`, `acan_fetch`                             |
| `store.py`              | Batch insertion to SQLite with hashing for change detection                         | `PageStorer`                                          |

## Quick Examples

### Web Scraping (Async)

```python
import asyncio
from seri_scraper import WebScraper

async def main():
    scraper = WebScraper()
    urls = []
    async for url in scraper.scrape("https://example.com", max_depth=1, max_pages=5):
        urls.append(url)
    print(urls)  # List of scraped URLs

asyncio.run(main())
```

### Fetch Page

```python
import asyncio
from seri_scraper import fetch_page, create_aiohttp_session

async def main():
    session = await create_aiohttp_session()
    result = await fetch_page(session, "https://example.com")
    if result:
        content, status, final_url, content_type = result
        print(f"Status: {status}, Content length: {len(content)}")

asyncio.run(main())
```

### HTML to Markdown

```python
from seri_scraper import html_to_markdown

md = html_to_markdown("https://example.com")
print(md)  # Converted Markdown string
```

### Robots.txt Check

```python
from seri_scraper import can_fetch

allowed = can_fetch("https://example.com/page")
print(allowed)  # True/False
```

### Bloom Filter

```python
from seri_scraper import BloomFilter

bf = BloomFilter(size=1000000)
bf.add("https://example.com")
print("https://example.com" in bf)  # True
```

## License

Apache License 2.0  
© 2025 Timebom (Shvet Saravade)
