# seri-db

Database layer for the **SERI** project — providing SQLite-based caching, request history, and storage for scraped pages, search results, and dictionary entries.

This package manages persistent storage using SQLAlchemy for ORM operations and includes cache management utilities. It integrates with `seri-utils` for configuration and models.

## Features

- SQLite database with tables for users, requests, cache keys, scraped pages, and dictionary entries
- ORM-based CRUD operations for efficient data handling
- Cache management: clearing SQLite tables, LRU caches, and file-based caches
- Statistics gathering for database size, counts, and cache info
- Vacuum and analyze for database optimization
- Error handling with custom `DatabaseError`

## Directory Structure

```text
seri-db/
├── __init__.py
├── cache_manager.py    # Cache clearing and info utilities
└── sqlite_manager.py   # SQLite ORM manager with tables
```

## Main Modules & Purpose

| File                   | Main Responsibility                                                                 | Key Exports / Classes                                 |
|------------------------|--------------------------------------------------------------------------------------|-------------------------------------------------------|
| `cache_manager.py`     | Manages clearing of all caches (SQLite, LRU, files); provides cache stats           | `CacheManager`, `clear_cache`, `get_cache_info`       |
| `sqlite_manager.py`    | SQLAlchemy-based SQLite manager for tables, queries, inserts, and stats             | `SQLiteManager`, `DatabaseError`                      |

## Database Tables (sqlite_manager.py)

- **users**: User accounts with email, username, password hash, etc.
- **user_requests**: User search requests with query, category, results
- **user_request_links**: Links between users and requests
- **tokens**: User authentication tokens
- **cache_keys**: Generic cache storage with key-value blobs
- **scraped_pages**: Stored web pages with URL, content, metadata
- **dictionary**: Word definitions with structured meanings

## Quick Examples

### SQLite Manager

```python
from seri_db import SQLiteManager

db = SQLiteManager()
session = db._get_session()

# Insert scraped page
db.insert_scraped_page(PageData(url="https://example.com", ...))

# Get scraped page
page = db.get_scraped_page("https://example.com")

# Get stats
stats = db.get_stats()
print(stats["scraped_pages_count"])
```

### Cache Manager

```python
from seri_db import CacheManager, clear_cache, get_cache_info

manager = CacheManager()
stats = manager.clear_all(verbose=True)
print(stats["sqlite"]["cleared_tables"])

# Convenience
clear_cache(verbose=True)
info = get_cache_info()
print(info["sqlite"]["db_size_mb"])
```

## License

Apache License 2.0  
© 2025 Timebom (Shvet Saravade)
