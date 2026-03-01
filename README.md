# SERI

**Search Engine Retrieval Intelligence**

A modern, modular, high-performance intelligent search and research platform.

SERI combines powerful multi-engine search, smart intent detection, web scraping, structured tools (dictionary + math solver), rich caching, and beautiful interfaces — all built with clean architecture, async-first design, and legal compliance (robots.txt respect).

---

## Components

| Package          | Purpose                                      | Key Highlights |
|------------------|----------------------------------------------|----------------|
| **seri-utils**   | Shared utilities & foundation                | Config, models, errors, rate limiting, trust tiers |
| **seri-tools**   | Specialized tools                            | Dictionary API + SymPy math/word-problem solver |
| **seri-search**  | Unified intelligent search layer             | Google, DDG, Wikipedia, Wikidata, YouTube + SmartSearch |
| **seri-scraper** | High-performance async web crawler           | curl-cffi + aiohttp, Bloom filter, HTML→Markdown |
| **seri-db**      | SQLite persistence & caching                 | ORM, request history, cache manager |
| **seri-api**     | FastAPI REST backend                         | Unified search, auth, tools, health, rate limiting |
| **seri-cli**     | Beautiful terminal interface                 | Rich UI, export, cache commands, crawling |
| **seri-web**     | Retro-styled SvelteKit frontend              | Real-time search, modes, theme toggle |

---

## Features

- **Smart Search** — Automatic intent detection + multi-source aggregation
- **Rich Results** — Trust scores, source attribution, metadata enrichment
- **Tools** — Dictionary definitions, advanced math solver (equations, calculus, word problems)
- **Scraping** — Fast async crawler with robots.txt compliance and duplicate detection
- **Storage** — SQLite with caching, history, and vacuum optimization
- **Interfaces** — Rich CLI + modern retro web UI
- **Security** — Rate limiting, JWT auth, clean architecture

---

## Quick Start

### 1. Clone & Install

```bash
git clone https://github.com/timebom/qubuzz.git
cd seri
pip install -e ".[all]"        # or install individual packages
uv sync                        # you can use uv or poetry for better results
```

### 2. Run the API

```bash
uvicorn seri_api.main:app --host 0.0.0.0 --port 8000 --reload
```

### 3. Run the Web UI

```bash
cd seri-web
npm install
npm run dev
```

### 4. Use the CLI

```bash
seri search "quantum computing" -t google -n 10
seri smart-search "how old is Elon Musk" --auto-detect
seri cache info
```

---

## Package Documentation

### [seri-utils](seri-utils/README.md)
Shared constants, models, configuration, rate limiting, and utilities.

### [seri-tools](seri-tools/README.md)
Dictionary API client and advanced SymPy-based math solver.

### [seri-search](seri-search/README.md)
Unified search engine layer with SmartSearch orchestrator.

### [seri-scraper](seri-scraper/README.md)
High-performance async crawler with HTML→Markdown conversion.

### [seri-db](seri-db/README.md)
SQLite persistence layer with ORM and cache management.

### [seri-api](seri-api/README.md)
FastAPI backend with all endpoints and authentication.

### [seri-cli](seri-cli/README.md)
Powerful terminal interface with rich output.

### [seri-web](seri-web/README.md)
Retro-styled SvelteKit web frontend.

---

## License

All packages are licensed under the **Apache License 2.0**.

© 2025 **Timebom (Shvet Saravade)**
