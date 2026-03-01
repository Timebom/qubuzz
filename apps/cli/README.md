# seri-cli

Command-line interface for the **SERI** project — a powerful, beautiful, and intelligent research & data collection tool.

`seri-cli` brings all SERI capabilities (multi-engine search, smart intent detection, Wikipedia/Wikidata/YouTube, dictionary, math solver, web crawling, and cache management) directly into your terminal with rich formatting, fast performance, and multiple export formats.

## Features

- Unified search across Google, DuckDuckGo, Wikipedia, Wikidata, and YouTube
- **Smart Search** with automatic query intent detection (`--auto-detect`)
- Rich, color-coded terminal output using **Rich** (trust scores, emojis, panels)
- Multiple output formats: **rich** (default), `json`, `jsonl`
- Export results to file (`--save results.json`)
- Built-in web crawling (`--crawl` + `--depth`)
- Cache management: `clear`, `info`, `vacuum`
- Fast, clean, and highly configurable

## Commands

| Command              | Description                                      | Example |
|----------------------|--------------------------------------------------|--------|
| `search`             | Classic search with engine selection             | `seri search "quantum computing" -t google` |
| `smart-search`       | Intelligent multi-source search with auto-detection | `seri smart-search "how to bake sourdough" --auto-detect` |
| `cache`              | Manage SERI caches                               | `seri cache clear`, `seri cache info`, `seri cache vacuum` |

## Quick Examples

```bash
# Basic search
seri search "Python 3.13 new features" -t google -n 8

# Smart search with intent detection
seri smart-search "Who is Jennie Kim" --auto-detect

# Search images or videos
seri search "cute corgi puppies" --images
seri search "machine learning tutorial" --videos

# Export results
seri search "best laptops 2025" --save results.json

# Crawl top results
seri search "SERI project" --crawl --depth 1

# Cache management
seri cache info
seri cache clear
seri cache vacuum
```

## Output Formats

- **`rich`** (default) — Beautiful panels, trust scores, colors, emojis
- **`json`** — Full structured output
- **`jsonl`** — One result per line (great for piping)

## Options (most useful)

- `-n, --num INT` → Number of results (default: 5)
- `-t, --type` → `google`, `ddg`, `wiki`, `wikidata`, `videos`, `crawl`
- `--auto-detect` → Enable smart intent analysis
- `--legacy` → Use simple text output (no Rich)
- `--save FILE` → Save results to file
- `--crawl --depth N` → Crawl top results
- `--trust N` → Filter by minimum trust score

## Installation & Usage

```bash
# Install
pip install -e .   # or python -m pip install -e .

# Run
seri --help
seri search "your query here"
```

## License

Apache License 2.0  
© 2025 Timebom (Shvet Saravade)
