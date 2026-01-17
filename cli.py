# Copyright 2025 Timebom (Shvet Saravade)
# Licensed under the Apache License, Version 2.0

"""
SERI CLI - Intelligent Research & Data Collector

Features:
- Multi-source search (Google, DuckDuckGo, Wikipedia, Wikidata, YouTube)
- Rich terminal output with clean aesthetics
- Export options: JSON, JSONL, HTML
- Trust score filtering and validation
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

# Third-party imports for Rich UI
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.tree import Tree

# Database imports (Retained for cache management commands only)
from db import CacheManager

# Render imports
from render import CLIRenderer, ResultType, SearchResult, WebRenderer

# Scraper imports
from scraper import (
    DuckDuckGoSearch,
    GoogleScraper,
    ScraperConfig,
    SmartSearch,
    WebScraper,
    WikidataScraper,
    WikipediaScraper,
    YouTubeScraper,
)

# ==================== LOGGING & SETUP ====================

console = Console()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger(__name__)


# ==================== DATA CONVERTERS ====================

def convert_to_search_result(raw_result: Dict[str, Any], source: str, result_type: ResultType) -> SearchResult:
    """
    Normalize raw dictionary from scrapers into a standardized SearchResult object.

    Args:
        raw_result: Dictionary returned by the scraper.
        source: Name of the source (e.g., 'google', 'duckduckgo').
        result_type: Type enum (WEB_SEARCH, IMAGE, etc.).
    """
    return SearchResult(
        title=raw_result.get("title", "Untitled"),
        # Handle various URL field names across different APIs
        url=raw_result.get("url") or raw_result.get("wikipedia_url") or raw_result.get("link", ""),
        # Handle various description field names
        snippet=raw_result.get("snippet") or raw_result.get("body") or raw_result.get("description", ""),
        source=source,
        result_type=result_type,
        trust_score=raw_result.get("trust_score", 80),
        metadata=raw_result.get("infobox", {}) or {},
        timestamp=datetime.now()
    )


def convert_results_batch(raw_results: List[Dict], source: str, result_type: ResultType) -> List[SearchResult]:
    """
    Batch convert a list of raw dictionaries to SearchResult objects.
    """
    return [convert_to_search_result(r, source, result_type) for r in raw_results]


# ==================== DISPLAY HELPERS ====================

def print_banner():
    """Display the application banner with Rich formatting."""
    console.print(Panel.fit(
        "[bold cyan]SERI[/bold cyan] - [bold white]Search Engine Retrieval Intelligence[/bold white]\n"
        "[dim]Trusted Research Engine with Multi-Source Search[/dim]\n\n"
        "🔍 Google · 🔍 DuckDuckGo · 📚 Wikipedia · [▶︎] YouTube",
        border_style="cyan",
        padding=(1, 2)
    ))


def print_statistics(results: List[SearchResult], query: str, elapsed_time: float):
    """
    Display summary statistics for the search session.

    Args:
        results: List of search results found.
        query: The search query executed.
        elapsed_time: Time taken in seconds.
    """
    table = Table(show_header=False, box=box.SIMPLE, border_style="dim")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="white")

    table.add_row("Query", f"[bold]{query}[/bold]")
    table.add_row("Results", str(len(results)))
    table.add_row("Time", f"{elapsed_time:.2f}s")

    if results:
        avg_trust = sum(r.trust_score for r in results) / len(results)
        table.add_row("Avg Trust Score", f"{avg_trust:.1f}/100")

    console.print(table)


# ==================== LEGACY OUTPUT FORMATTERS ====================

def print_books_legacy(results: List[dict]):
    """Clean minimalist book formatter for --legacy mode."""
    console.print()
    console.print(f"[bold white]📚 Books[/bold white] [dim]({len(results)} results)[/dim]")
    console.print()

    for i, b in enumerate(results, 1):
        title = b.get("title", "Unknown Title")
        author = b.get("author", "Unknown Author")
        year = b.get("year", "")
        isbn = b.get("isbn", "")
        url = b.get("url", "")

        console.print(f"[cyan]{i}.[/cyan] [bold]{title}[/bold]")

        if year:
            console.print(f"   [dim]{author} · {year}[/dim]")
        else:
            console.print(f"   [dim]{author}[/dim]")

        if isbn:
            console.print(f"   [yellow]ISBN:[/yellow] {isbn}")

        if url:
            console.print(f"   [blue]{url}[/blue]")

        console.print()


def print_media_legacy(results: List[dict], media_type: str):
    """Clean minimalist media formatter for images/videos/news in --legacy mode."""
    icons = {
        "images": "🖼️",
        "videos": "[▶︎]",
        "news": "🗎"
    }
    icon = icons.get(media_type.lower(), "🔍")

    console.print()
    console.print(f"[bold white]{icon} {media_type.capitalize()}[/bold white] [dim]({len(results)} results)[/dim]")
    console.print()

    for i, r in enumerate(results, 1):
        title = r.get("title", "No title")
        url = r.get("url") or r.get("image") or r.get("content", "")

        console.print(f"[cyan]{i}.[/cyan] [bold]{title}[/bold]")

        if url:
            # Truncate long URLs for readability
            display_url = url if len(url) <= 80 else url[:77] + "..."
            console.print(f"   [blue]{display_url}[/blue]")

        # Build metadata string
        metadata_parts = []
        if "duration" in r and r["duration"]:
            metadata_parts.append(f"[yellow]⏱ {r['duration']}[/yellow]")
        if "publisher" in r and r["publisher"]:
            metadata_parts.append(f"[dim]{r['publisher']}[/dim]")
        if "source" in r and r["source"]:
            metadata_parts.append(f"[dim]via {r['source']}[/dim]")
        if "date" in r and r["date"]:
            metadata_parts.append(f"[dim]{r['date']}[/dim]")

        if metadata_parts:
            console.print(f"   {' · '.join(metadata_parts)}")

        console.print()


# ==================== CACHE MANAGEMENT COMMANDS ====================

def handle_cache_command(args):
    """Execute cache management subcommands (clear, info, vacuum)."""
    manager = CacheManager()

    # 1. Clear Cache
    if args.cache_action == "clear":
        console.print("\n[bold cyan]🧹 Clearing SERI Caches[/bold cyan]\n")
        stats = manager.clear_all(verbose=True)

        console.print("\n[bold green]✓ Cache Cleanup Summary[/bold green]")
        table = Table(show_header=False, box=box.ROUNDED, border_style="green")
        table.add_column("Item", style="cyan")
        table.add_column("Result", style="white")

        if stats["sqlite_cleared"]:
            size_saved = stats["sqlite_size_before"] - stats["sqlite_size_after"]
            table.add_row(
                "SQLite Database",
                f"{stats['rows_deleted']:,} rows deleted, {manager._format_bytes(size_saved)} saved"
            )
        else:
            table.add_row("SQLite Database", "[dim]No cache found[/dim]")

        table.add_row("Jinja2 Templates", f"{stats['jinja_files_removed']} files removed")
        table.add_row("LRU Caches", f"{stats['lru_caches_cleared']} functions cleared")
        console.print(table)

    # 2. Cache Info
    elif args.cache_action == "info":
        console.print("\n[bold cyan]📊 SERI Cache Information[/bold cyan]\n")
        info = manager.get_cache_info()

        tree = Tree("💾 [bold]Cache Status[/bold]")

        # SQLite Branch
        if info["sqlite"].get("exists", True):
            sqlite_branch = tree.add(f"[cyan]SQLite Database[/cyan] ({info['sqlite']['size_formatted']})")
            sqlite_branch.add(f"Path: [dim]{info['sqlite']['path']}[/dim]")
            sqlite_branch.add(f"Total rows: {info['sqlite'].get('total_rows', 0):,}")

            if "tables" in info["sqlite"]:
                tables_branch = sqlite_branch.add("Tables:")
                for table_name, row_count in info["sqlite"]["tables"].items():
                    tables_branch.add(f"{table_name}: {row_count:,} rows")
        else:
            tree.add("[dim]SQLite Database: Not found[/dim]")

        # Jinja2 Branch
        if info["jinja"].get("exists", True):
            jinja_branch = tree.add(f"[cyan]Jinja2 Cache[/cyan] ({info['jinja']['size_formatted']})")
            jinja_branch.add(f"Path: [dim]{info['jinja']['path']}[/dim]")
            jinja_branch.add(f"Files: {info['jinja']['file_count']}")
        else:
            tree.add("[dim]Jinja2 Cache: Not found[/dim]")

        # LRU Branch
        if info["lru"]:
            lru_branch = tree.add("[cyan]LRU Caches[/cyan]")
            for func_name, cache_data in info["lru"].items():
                if "error" not in cache_data:
                    lru_branch.add(
                        f"{func_name}: {cache_data['hits']} hits, "
                        f"{cache_data['misses']} misses, "
                        f"{cache_data['size']}/{cache_data['maxsize'] or '∞'} cached"
                    )
        else:
            tree.add("[dim]LRU Caches: None active[/dim]")

        console.print(tree)

    # 3. Optimize DB (Vacuum)
    elif args.cache_action == "vacuum":
        console.print("\n[bold cyan]🔧 Optimizing SQLite Database[/bold cyan]\n")
        stats = manager.clear_sqlite_cache(vacuum=True, verbose=True)

        if stats["sqlite_cleared"]:
            size_saved = stats["sqlite_size_before"] - stats["sqlite_size_after"]
            console.print(f"\n[green]✓ Database optimized! Saved {manager._format_bytes(size_saved)}[/green]")
        else:
            console.print("[yellow]No database found to optimize[/yellow]")


# ==================== MAIN CLI ENTRYPOINT ====================

def main():
    # 1. Define Arguments
    parser = argparse.ArgumentParser(
        description="SERI - Intelligent Research & Data Collector",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Search commands
  %(prog)s search "quantum computing" -t google -n 10
  %(prog)s search "Python" -t wiki --save results.json
  %(prog)s search "AI" -t ddg --videos --legacy
  %(prog)s search "Jennie Kim" -t ddg --images --region us

  # Smart Search commands
  %(prog)s smart-search "quantum computing"
  %(prog)s smart-search "how to bake a cake" --auto-detect
  %(prog)s smart-search "Python tutorials" --auto-detect --youtube --max-results 15

  # Cache commands
  %(prog)s cache clear   # Clear all caches
  %(prog)s cache info    # Show cache statistics
  %(prog)s cache vacuum  # Optimize database
        """
    )

    subparsers = parser.add_subparsers(dest="command", help='Available commands')

    # --- Cache Subparser ---
    cache_parser = subparsers.add_parser("cache", help='Manage SERI caches')
    cache_parser.add_argument(
        'cache_action',
        choices=['clear', 'info', 'vacuum'],
        help='Cache action: clear (delete all), info (show stats), vacuum (optimize DB)'
    )

    # --- Smart Search Subparser ---
    smart_parser = subparsers.add_parser(
        "smart-search",
        help="Run SmartSearch orchestrator with optional intent-based auto-detection."
    )
    smart_parser.add_argument(
        "query",
        type=str,
        help="Search query text.",
    )
    smart_parser.add_argument(
        "--auto-detect",
        action="store_true",
        help="Enable intelligent query analysis (QueryIntent).",
    )
    smart_parser.add_argument(
        "--max-results",
        type=int,
        default=None,
        help="Maximum results to return (auto-adjusted when --auto-detect is enabled).",
    )
    smart_parser.add_argument(
        "--no-pdfs",
        dest="include_pdfs",
        action="store_false",
        help="Disable PDF search (enabled by default or by intent).",
    )
    smart_parser.add_argument(
        "--no-wiki",
        dest="include_wiki",
        action="store_false",
        help="Disable Wikipedia results.",
    )
    smart_parser.add_argument(
        "--youtube",
        dest="include_youtube",
        action="store_true",
        help="Include YouTube results explicitly (or via intent).",
    )
    smart_parser.add_argument(
        "--deep-crawl",
        action="store_true",
        help="Deep crawl top results for full text.",
    )
    smart_parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Suppress banner and statistics.",
    )
    smart_parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Show debug logs.",
    )
    smart_parser.set_defaults(include_pdfs=None, include_wiki=None, include_youtube=None)

    # --- Search Subparser ---
    search_parser = subparsers.add_parser("search", help='Search for information')
    search_parser.add_argument("query", nargs='?', help="Search query or URL")
    search_parser.add_argument(
        "-t", "--type",
        choices=["google", "wiki", "wikidata", "youtube", "crawl", "ddg"],
        default="google",
        help="Search engine/type"
    )
    search_parser.add_argument("-n", "--num", type=int, default=5, help="Number of results")
    search_parser.add_argument(
        "--output",
        choices=["rich", "json", "jsonl", "html"],
        default="rich",
        help="Output format: rich (terminal), json, jsonl, html"
    )
    search_parser.add_argument("--save", type=Path, help="Save results to file")
    search_parser.add_argument("-q", "--quiet", action="store_true", help="Suppress banner and stats")
    search_parser.add_argument("-v", "--verbose", action="store_true", help="Show debug logs")
    search_parser.add_argument(
        "--legacy",
        action="store_true",
        help="Use legacy simple text output instead of Rich renderer"
    )

    # Engine-specific options
    search_parser.add_argument("--region", type=str, default="us", help="Region (us, in, uk, etc.)")
    search_parser.add_argument(
        "--backend",
        choices=["duckduckgo", "google", "brave"],
        default="duckduckgo",
        help="DuckDuckGo backend"
    )
    search_parser.add_argument("--books", action="store_true", help="Search books")
    search_parser.add_argument("--images", action="store_true", help="Search images")
    search_parser.add_argument("--videos", action="store_true", help="Search videos")
    search_parser.add_argument("--news", action="store_true", help="Search news")

    # Advanced options
    search_parser.add_argument("--crawl", action="store_true", help="Crawl top result(s)")
    search_parser.add_argument("--depth", type=int, default=1, help="Crawl depth")
    search_parser.add_argument("--trust", type=int, help="Minimum trust score (0-100)")
    search_parser.add_argument("--pdf-only", action="store_true", help="Only return PDFs")
    search_parser.add_argument("--open", action="store_true", help="Open first result in browser")
    search_parser.add_argument("--no-cache", action="store_true", help="Force fresh results")

    # Wikidata specific
    search_parser.add_argument(
        "--category",
        type=str,
        default="auto",
        help="Wikidata category (person, place, organization, etc.)"
    )

    # Versioning
    parser.add_argument("-v","--version", action="version", version="SERI v0.3.0")

    # 2. Parse Arguments
    args = parser.parse_args()

    results: List[SearchResult] = []
    # 3. Command Routing
    if args.command == 'cache':
        handle_cache_command(args)
        return

    if args.command == 'smart-search':
        if not args.query:
            console.print("[red]Error: Search query is required![/red]")
            console.print("\n[yellow]Usage:[/yellow] seri smart-search [OPTIONS] QUERY")
            console.print("[dim]Example: seri smart-search 'quantum computing' --auto-detect[/dim]")
            sys.exit(1)

        args.query = args.query.strip()
        if not args.query:
            console.print("[red]Error: Query cannot be empty![/red]")
            sys.exit(1)

        # Setup
        if args.verbose:
            logging.getLogger().setLevel(logging.DEBUG)

        config = ScraperConfig()

        if not args.quiet and not hasattr(args, 'quiet'):
            print_banner()

        start_time = datetime.now()

        try:
            with Progress(
                SpinnerColumn(),
                TextColumn("[bold cyan]{task.description}"),
                console=console,
                transient=True
            ) as progress:
                task = progress.add_task("Running SmartSearch...", total=None)

                # Initialize SmartSearch
                searcher = SmartSearch(config=config)

                # Execute search with user options
                smart_results = searcher.search(
                    query=args.query,
                    auto_detect=args.auto_detect,
                    max_results=args.max_results,
                    include_pdfs=args.include_pdfs,
                    include_wiki=args.include_wiki,
                    include_youtube=args.include_youtube,
                    deep_crawl=args.deep_crawl,
                )

                progress.update(task, completed=True)

            # Convert SmartSearch results to CLI SearchResult format
            for sr in smart_results:
                results.append(SearchResult(
                    title=sr.title,
                    url=sr.url,
                    snippet=sr.snippet,
                    source=sr.source,
                    result_type=ResultType.WEB_SEARCH if sr.result_type == "web" else (
                        ResultType.YOUTUBE if sr.result_type == "video" else
                        ResultType.WIKI if sr.result_type == "wiki" else
                        ResultType.WEB_SEARCH
                    ),
                    trust_score=sr.trust_score,
                    metadata={"domain": sr.domain, "published_at": sr.published_at},
                    timestamp=datetime.now()
                ))

            elapsed_time = (datetime.now() - start_time).total_seconds()

            # Display results
            print_statistics(results, args.query, elapsed_time)
            renderer = CLIRenderer()
            renderer.render(results)

            # Show intent info if auto-detect was used
            if args.auto_detect:
                console.print(f"\n[dim]💡 Used auto-detection with {len(smart_results)} results[/dim]")

        except KeyboardInterrupt:
            console.print("\n[yellow]Search cancelled by user[/yellow]")
            sys.exit(0)
        except Exception as e:
            console.print(f"[red]SmartSearch Error: {e}[/red]")
            if args.verbose or (hasattr(args, 'verbose') and args.verbose):
                logger.exception("SmartSearch failed")
            sys.exit(1)

        return

    if args.command == 'search':
        if not args.query:
            console.print("[red]Error: Search query is required![/red]")
            console.print("\n[yellow]Usage:[/yellow] seri search [OPTIONS] QUERY")
            console.print("[dim]Example: seri search 'quantum computing' -t google[/dim]")
            sys.exit(1)

        args.query = args.query.strip()
        if not args.query:
            console.print("[red]Error: Query cannot be empty![/red]")
            sys.exit(1)

    if args.command is None:
        parser.print_help()
        console.print("\n[yellow]💡 Tip: Use 'search' or 'cache' command[/yellow]")
        console.print("   [dim]Example: seri search 'quantum computing' -t google[/dim]")
        sys.exit(0)

    # 4. Execution Setup
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    config = ScraperConfig()

    if not args.quiet and args.output == "rich":
        print_banner()

    start_time = datetime.now()
    raw_results: List[Dict] = []

    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[bold cyan]{task.description}"),
            console=console,
            transient=True,
            speed_estimate_period=1000
        ) as progress:
            task = progress.add_task(f"Searching {args.type}...", total=None)

            # === DUCKDUCKGO SEARCH ===
            if args.type == "ddg":
                ddg = DuckDuckGoSearch(config=config)

                # Book Search
                if args.books:
                    raw_results = ddg.search_books(args.query, backend="auto")
                    if args.legacy and args.output == "rich":
                        print_books_legacy(raw_results)
                    results = convert_results_batch(raw_results, "duckduckgo", ResultType.WEB_SEARCH)

                # Image Search
                elif args.images:
                    raw_results = ddg.search_images(args.query, limit=args.num, region=args.region)
                    if args.legacy and args.output == "rich":
                        print_media_legacy(raw_results, "Images")
                    results = convert_results_batch(raw_results, "duckduckgo", ResultType.WEB_SEARCH)

                # Video Search
                elif args.videos:
                    raw_results = ddg.search_videos(args.query, limit=args.num)
                    if args.legacy and args.output == "rich":
                        print_media_legacy(raw_results, "Videos")
                    results = convert_results_batch(raw_results, "duckduckgo", ResultType.YOUTUBE)

                # News Search
                elif args.news:
                    raw_results = ddg.search_news(args.query, limit=args.num, region=args.region)
                    if args.legacy and args.output == "rich":
                        print_media_legacy(raw_results, "News")
                    results = convert_results_batch(raw_results, "duckduckgo", ResultType.WEB_SEARCH)

                # Regular Text Search
                else:
                    query = f"{args.query} filetype:pdf" if args.pdf_only else args.query
                    raw_results = ddg.search(
                        query=query,
                        limit=args.num,
                        region=args.region,
                        backend=args.backend
                    )
                    results = convert_results_batch(raw_results, "duckduckgo", ResultType.WEB_SEARCH)

            # === GOOGLE SEARCH ===
            elif args.type == "google":
                query = f"{args.query} filetype:pdf" if args.pdf_only else args.query
                scraper = GoogleScraper(config=config)
                raw_results = scraper.search(query, limit=args.num)
                results = convert_results_batch(raw_results, "google", ResultType.WEB_SEARCH)

            # === WIKIPEDIA SEARCH ===
            elif args.type == "wiki":
                scraper = WikipediaScraper(config=config)
                raw_results = scraper.search(args.query, limit=args.num)
                results = convert_results_batch(raw_results, "wikipedia", ResultType.WIKI)

            # === WIKIDATA SEARCH ===
            elif args.type == "wikidata":
                scraper = WikidataScraper(config=config)

                # Category Detection
                if args.category == "auto":
                    category = scraper.suggest_category(args.query)
                    if not args.quiet:
                        console.print(f"[dim]Auto-detected category: {category.upper()}[/dim]")
                else:
                    category = args.category.lower()

                raw_results = scraper.search(args.query, category=category, limit=args.num)
                results = convert_results_batch(raw_results, "wikidata", ResultType.WIKI)

            # === YOUTUBE SEARCH ===
            elif args.type == "youtube":
                scraper = YouTubeScraper(config=config)

                if not scraper.api_key:
                    console.print("[yellow]YouTube API key missing → using DuckDuckGo fallback[/yellow]")
                    ddg = DuckDuckGoSearch(config=config)
                    raw_results = ddg.search_videos(args.query, limit=args.num)
                else:
                    resp = scraper.search(args.query, max_results=args.num)
                    raw_results = resp.get("items", [])

                results = convert_results_batch(raw_results, "youtube", ResultType.YOUTUBE)

            # === DIRECT CRAWL ===
            elif args.type == "crawl":
                if not args.query.startswith("http"):
                    console.print("[red]Error: For --type crawl, provide a full URL[/red]")
                    sys.exit(1)

                web = WebScraper(config=config)
                crawled_urls = list(web.scrape(args.query, max_depth=args.depth))
                console.print(f"\n[green]Crawled {len(crawled_urls)} pages[/green]")
                for url in crawled_urls:
                    console.print(f"  [dim]→ {url}[/dim]")
                sys.exit(0)

            progress.update(task, completed=True)

    except KeyboardInterrupt:
        console.print("\n[yellow]Search cancelled by user[/yellow]")
        sys.exit(0)
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        if args.verbose:
            logger.exception("Search failed")
        sys.exit(1)

    # 5. Filtering & Post-Processing
    if args.trust:
        results = [r for r in results if r.trust_score >= args.trust]
        if not args.quiet:
            console.print(f"[dim]Filtered to {len(results)} results with trust ≥ {args.trust}[/dim]")

    elapsed_time = (datetime.now() - start_time).total_seconds()

    # 6. Render Output

    # Case A: Legacy text output
    if args.legacy and args.output == "rich":
        if not args.quiet:
            print_statistics(results, args.query, elapsed_time)
            # Legacy content already printed during search phase

    # Case B: Rich output (default)
    elif args.output == "rich" and not args.save:
        if not args.quiet:
            print_statistics(results, args.query, elapsed_time)

        renderer = CLIRenderer()
        renderer.render(results)

    # Case C: HTML output
    elif args.output == "html" or (args.save and str(args.save).endswith(".html")):
        renderer = WebRenderer()
        html = renderer.render(results, title=f"SERI: {args.query}")

        if args.save:
            renderer.render_to_file(results, str(args.save), title=f"SERI: {args.query}")
            console.print(f"[green]✓ Saved HTML → {args.save}[/green]")
        else:
            print(html)

    # Case D: JSON output
    elif args.output == "json" or (args.save and str(args.save).endswith(".json")):
        json_data = [r.to_dict() for r in results]
        json_str = json.dumps(json_data, indent=2, ensure_ascii=False)

        if args.save:
            args.save.parent.mkdir(parents=True, exist_ok=True)
            args.save.write_text(json_str, encoding="utf-8")
            console.print(f"[green]✓ Saved JSON → {args.save}[/green]")
        else:
            print(json_str)

    # Case E: JSONL output
    elif args.output == "jsonl" or (args.save and str(args.save).endswith(".jsonl")):
        if args.save:
            args.save.parent.mkdir(parents=True, exist_ok=True)
            with open(args.save, "w", encoding="utf-8") as f:
                for r in results:
                    f.write(json.dumps(r.to_dict(), ensure_ascii=False) + "\n")
            console.print(f"[green]✓ Saved JSONL → {args.save}[/green]")
        else:
            for r in results:
                print(json.dumps(r.to_dict(), ensure_ascii=False))

    # 7. Actions

    # Open first result in browser
    if args.open and results:
        url = results[0].url
        if url:
            webbrowser.open(url)
            console.print(f"[green]✓ Opened in browser: {url}[/green]")

    # Crawl top results recursively
    if args.crawl and results:
        web = WebScraper(config=config)
        urls_to_crawl = [r.url for r in results[:args.num] if r.url.startswith("http")]

        console.print(f"\n[cyan]Crawling top {len(urls_to_crawl)} result(s)...[/cyan]")
        for url in urls_to_crawl:
            console.print(f"\n[dim]→ Crawling: {url}[/dim]")
            try:
                crawled = list(web.scrape(url, max_depth=args.depth))
                console.print(f"  [green]✓ Saved {len(crawled)} pages[/green]")
            except Exception as e:
                console.print(f"  [red]✗ Failed: {e}[/red]")

    if not args.quiet:
        console.print(f"\n[dim]Done in {elapsed_time:.2f}s[/dim]")


if __name__ == "__main__":
    main()
