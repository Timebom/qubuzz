"""
Improved HTML → Markdown converter
Features:
- Clean tables (pipe style when possible)
- Normalized headings (avoid too many #)
- Code block language detection
- Relative → absolute URLs
- Boilerplate reduction
- YouTube / common embed handling
"""

import asyncio
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from markdownify import markdownify
from seri_utils import SettingsConfig, settings

from seri_scraper.fetch import create_aiohttp_session, fetch_page
from seri_scraper.http_utils import async_create_curl_session


# Global session (created once, reused)
async def get_or_create_session(config: SettingsConfig = settings):
    _session = None

    try:
        _session = await async_create_curl_session(config)
        print("Using curl-cffi session")
    except RuntimeError:
        _session = await create_aiohttp_session(config)
        print("Using aiohttp session (curl-cffi not available)")

    return _session

async def fetch_html_async(url: str, config: SettingsConfig = settings) -> str | None:
    """Fetch HTML content using fetch_page from fetch.py"""
    if not url.startswith(("http://", "https://")):
        return None

    session = await get_or_create_session(config)

    result = await fetch_page(
        session=session,
        url=url,
        config=config or SettingsConfig()
    )

    if result is None:
        return None

    content_bytes, status, final_url, content_type = result

    if "text/html" not in content_type.lower():
        print(f"Warning: content-type is not HTML: {content_type}")
        return None

    try:
        return content_bytes.decode("utf-8", errors="replace")
    except Exception as e:
        print(f"Decode error: {e}")
        return None

# Main function
def html_to_markdown(
    source: str,
    base_url: str | None = None,
    max_heading_level: int = 4,
    prefer_content_only: bool = True,   # try to skip nav/footer/sidebar
) -> str:
    """
    Convert HTML (string or URL) → clean, readable Markdown
    """
    if source.startswith(("http://", "https://")):
        # Async fetch → sync wrapper
        try:
            html = asyncio.run(fetch_html_async(source, settings))
        except RuntimeError as e:
            if "asyncio.run() cannot be called from a running event loop" in str(e):
                # If already inside an event loop (e.g. Jupyter, FastAPI), use current loop
                loop = asyncio.get_running_loop()
                html = loop.run_until_complete(fetch_html_async(source, settings))
            else:
                raise
        if not html:
            return f"<!-- Failed to fetch HTML from {source} -->"
    else:
        # Assume it's already HTML string
        html = source

    soup = _clean_soup(html, prefer_content_only=prefer_content_only)

    if base_url is None and source.startswith(("http://", "https://")):
        base_url = source.rstrip("/") + "/"

    # Core conversion
    md = markdownify(
        str(soup),
        heading_style="ATX",
        bullets="-",
        strip=["script", "style", "noscript", "iframe", "form"],
        autolinks=True,
    )

    # Post-processing pipeline
    md = _normalize_headings(md, max_level=max_heading_level)
    md = _improve_tables(md)
    md = _normalize_code_blocks(md)
    md = _absolutize_links_and_images(md, base_url)
    md = _handle_common_embeds(md)
    md = _clean_whitespace_and_boilerplate(md)

    return md.strip()

# helper functions

def _clean_soup(html: str, prefer_content_only: bool = True) -> BeautifulSoup:
    soup = BeautifulSoup(html, "lxml")

    # Remove junk tags
    for tag in soup(["script", "style", "noscript", "iframe", "form", "input", "svg"]):
        tag.decompose()

    if prefer_content_only:
        # Heuristic: keep largest text-heavy container
        candidates = soup.find_all(["article", "main", "div"], class_=re.compile(r"(content|post|article|entry|body)"))
        if candidates:
            best = max(candidates, key=lambda el: len(el.get_text(strip=True)))
            soup = BeautifulSoup(str(best), "lxml")

    return soup


def _normalize_headings(md: str, max_level: int = 4) -> str:
    lines = []
    base_shift = 0

    for line in md.splitlines():
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            content = line.lstrip("# ").strip()
            if content:
                if base_shift == 0 and level > 1:
                    base_shift = level - 1
                new_level = max(1, level - base_shift)
                new_level = min(new_level, max_level)
                lines.append("#" * new_level + " " + content)
            else:
                lines.append(line)
        else:
            lines.append(line)

    return "\n".join(lines)


def _improve_tables(md: str) -> str:
    def fmt_table_block(match):
        block = match.group(0).strip()
        rows = [r.strip() for r in block.splitlines() if r.strip()]
        if len(rows) < 2:
            return block

        # Very rough cell splitting — improves many cases
        cells_per_row = [len(re.findall(r'(?<!\\)\|', r)) + 1 for r in rows]
        if len(set(cells_per_row)) != 1:
            return block  # inconsistent → keep original

        header = rows[0]
        sep = "|".join(["---"] * (cells_per_row[0]))
        return f"{header}\n{sep}\n" + "\n".join(rows[1:])

    # Find pipe-like blocks after markdownify
    md = re.sub(
        r'(?m)^\|.*\|\s*\n(?:\|.*\|\s*\n)+',
        fmt_table_block,
        md
    )
    return md


def _normalize_code_blocks(md: str) -> str:
    def guess_lang_from_content(content: str) -> str:
        first = content.split("\n", 1)[0].lower().strip()
        hints = {
            "import ": "python",
            "function ": "javascript", "const ": "javascript", "let ": "javascript",
            "class ": "python", "def ": "python",
            "#!": "bash", "npm ": "bash", "yarn ": "bash",
            "<!doctype": "html", "<html": "html",
        }
        for k, v in hints.items():
            if k in first:
                return v
        return ""

    def repl(m):
        lang = m.group(1).strip().lower()
        code = m.group(2).strip()
        if not lang:
            lang = guess_lang_from_content(code)
        return f"```{lang}\n{code}\n```"

    # Handle both ``` and ```lang patterns
    md = re.sub(r"```(\S*?)?\s*\n(.*?)\n```", repl, md, flags=re.DOTALL | re.MULTILINE)
    return md


def _absolutize_links_and_images(md: str, base_url: str | None) -> str:
    if not base_url:
        return md

    def repl_link(m):
        text, url = m.groups()
        if "://" in url or url.startswith(("#", "mailto:", "tel:", "data:")):
            return m.group(0)
        return f"[{text}]({urljoin(base_url, url)})"

    def repl_img(m):
        alt, src = m.groups()
        if "://" in src or src.startswith(("data:", "#")):
            return m.group(0)
        return f"![{alt}]({urljoin(base_url, src)})"

    md = re.sub(r'\[([^\]]*)\]\(([^)]+)\)', repl_link, md)
    md = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)', repl_img, md)
    return md


def _handle_common_embeds(md: str) -> str:
    # YouTube
    md = re.sub(
        r'(https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)([\w\-]+))',
        r'[YouTube: \1](https://www.youtube.com/watch?v=\2)  <!-- embed -->',
        md
    )
    # Twitter/X post link
    md = re.sub(
        r'(https?://(?:x\.com|twitter\.com)/\w+/status/\d+)',
        r'[X post]( \1 )  <!-- embed -->',
        md
    )
    return md


def _clean_whitespace_and_boilerplate(md: str) -> str:
    # Collapse many blank lines
    md = re.sub(r'\n{3,}', '\n\n', md)

    # Remove trailing/leading spaces per line
    md = "\n".join(line.rstrip() for line in md.splitlines())

    # Common noisy footer-like patterns (very rough)
    lines = md.splitlines()
    filtered = []
    skip_patterns = [
        r"^(share|posted on|tags:|category:|author:|read (more|next)|comments?\s*$)",
        r"^\s*[\-\*•]+\s*(facebook|twitter|linkedin|email|print|whatsapp)",
    ]
    for line in lines:
        stripped = line.strip().lower()
        if any(re.search(p, stripped) for p in skip_patterns):
            continue
        filtered.append(line)

    md = "\n".join(filtered)

    return md.strip()


def main():
    import sys
    if len(sys.argv) < 2:
        print("Usage: python html_to_markdown.py <url-or-file> [output.md]")
        sys.exit(1)

    source = sys.argv[1]
    out_file = sys.argv[2] if len(sys.argv) > 2 else None

    md = html_to_markdown(source)
    if out_file:
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"Saved to: {out_file}")
    else:
        print(md)


if __name__ == "__main__":
    main()
