# seri-api

API layer for the **SERI** project — FastAPI-based endpoints integrating search, tools, and utilities for intelligent retrieval.

This package provides RESTful endpoints for unified search (via `seri-search`), dictionary/math tools (via `seri-tools`), YouTube/Wikipedia specifics, authentication, health checks, and cache management. It uses FastAPI for routing, Pydantic for models, and integrates with `seri-utils`, `seri-db`, `seri-search`, and `seri-tools`.

## Features

- Unified search: Multi-engine aggregation with intent detection
- Specialized endpoints: Dictionary definitions, math solving (expressions/equations/word problems), YouTube videos/channels, Wikipedia articles/summaries/infobox
- Authentication: User registration, login, token management (JWT-based)
- Health & status: System checks and component status
- Cache control: Info, clear, vacuum
- Rate limiting on all endpoints
- CORS, GZIP middleware
- Page content fetching with optional shallow crawling

## Directory Structure

```text
seri-api/
├── __init__.py
├── main.py             # FastAPI app factory and entry point
├── models.py           # Pydantic models (User, Token, etc.)
└── routers/
    ├── __init__.py
    ├── auth.py         # User auth endpoints
    ├── cache.py        # Cache management
    ├── dictionary.py   # Dictionary lookups
    ├── health.py       # Health/status checks
    ├── math.py         # Math solver
    ├── search.py       # Unified search and content fetch
    ├── wikipedia.py    # Wikipedia-specific
    └── youtube.py      # YouTube search/details
```

## Main Modules & Purpose

| File                | Main Responsibility                                                                 | Key Exports / Classes                                 |
|---------------------|--------------------------------------------------------------------------------------|-------------------------------------------------------|
| `main.py`           | Creates and configures FastAPI app; includes routers and middleware                 | `create_app`                                          |
| `models.py`         | Pydantic models for users, tokens, requests/responses                               | `UserCreate`, `TokenCreateRequest`, `SearchResponse`  |
| `routers/auth.py`   | User registration, login, token verify/revoke, account management                   | `/register`, `/login`, `/verify-token`                |
| `routers/cache.py`  | Cache stats, clearing, optimization (VACUUM/ANALYZE)                                | `/cache/info`, `/cache/clear`, `/cache/vacuum`        |
| `routers/dictionary.py` | Word definitions with phonetics/meanings                                        | `/dictionary/{word}`                                  |
| `routers/health.py` | Health check and detailed system status                                             | `/health`, `/status`                                  |
| `routers/math.py`   | Math expressions, equations, calculus, word problems                                | `/math/solve`                                         |
| `routers/search.py` | Unified search, page content fetch with optional crawl                              | `/search`, `/search/post`, `/content/fetch`           |
| `routers/wikipedia.py` | Wikipedia search, articles, summaries, categories, infobox                          | `/wikipedia/search`, `/wikipedia/article/{title}`     |
| `routers/youtube.py`| YouTube video/channel search and details                                            | `/youtube/search`, `/youtube/video-details/{id}`      |

## Quick Examples

### Unified Search (GET)

```bash
curl "http://localhost:8000/api/v1/search?q=quantum+computing&max_results=5"
# Returns: {"query": "...", "total_results": 5, "sources": [...], "results": [SearchResult...]}
```

### Math Solve (POST)

```bash
curl -X POST "http://localhost:8000/api/v1/math/solve?expression=2x+3=7&mode=solve"
# Returns: {"input": "...", "result": "2", "steps": [...]}
```

### Dictionary Definition

```bash
curl "http://localhost:8000/api/v1/dictionary/love"
# Returns: DictionaryResult with meanings, phonetics, etc.
```

### User Registration (POST)

```bash
curl -X POST "http://localhost:8000/api/v1/register" \
  -H "Content-Type: application/json" \
  -d '{"username": "user", "email": "user@example.com", "password": "pass123"}'
```

### Health Check

```bash
curl "http://localhost:8000/api/v1/health"
# Returns: {"status": "healthy", "timestamp": "...", "version": "..."}
```

## Running the API

```bash
uvicorn seri_api.main:app --host 0.0.0.0 --port 8000 --reload
```

## License

Apache License 2.0  
© 2025 Timebom (Shvet Saravade)
