# Copyright 2025 Timebom (Shvet Saravade)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import gzip
import hashlib
import logging
import re
from functools import cache
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin as _stdlib_urljoin
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


def gzip_compress(data: str) -> bytes:
    """Compress a UTF-8 string with gzip (level 6 - good speed/size)."""
    buf = BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=6) as f:
        f.write(data.encode("utf-8"))
    return buf.getvalue()


def gzip_decompress(blob: bytes, max_size: int = 10_000_000) -> str:
    """Decompress with 10MB limit to prevent zip bombs"""
    with gzip.GzipFile(fileobj=BytesIO(blob), mode="rb") as f:
        decompressed = f.read(max_size + 1)
        if len(decompressed) > max_size:
            raise ValueError(f"Decompressed data exceeds {max_size} bytes")
        return decompressed.decode("utf-8")


def content_hash(html: str) -> str:
    """SHA-256 hash of the raw HTML (used for change detection)."""
    return hashlib.sha256(html.encode("utf-8")).hexdigest()


def url_to_id(url: str) -> str:
    """Deterministic SHA-256 ID from URL."""
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def normalize_url(url: str) -> str:
    """Remove fragment, trailing slash, lowercase scheme/host."""
    parsed = urlparse(url)
    path = parsed.path.rstrip("/") or "/"
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{path}{query}"


def is_same_domain(url1: str, url2: str) -> bool:
    return urlparse(url1).netloc == urlparse(url2).netloc


def extract_domain(url: str) -> str:
    return urlparse(url).netloc


def save_raw(html: str, url: str, base_dir: Path | str) -> Path:
    base_dir = Path(base_dir)
    base_dir.mkdir(parents=True, exist_ok=True)
    fid = url_to_id(url)
    path = base_dir / f"{fid}.html"
    path.write_text(html, encoding="utf-8")
    return path


def extract_text(soup) -> str:
    """Extract clean, readable text."""
    for tag in soup(["script", "style", "nav", "footer", "aside"]):
        tag.decompose()
    text = soup.get_text(separator=" ", strip=True)
    # Collapse whitespace
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def is_text_html(content_type: str | None) -> bool:
    if not content_type:
        return False
    lowered = content_type.lower()
    return any(ct in lowered for ct in ("text/html", "application/xhtml+xml"))


def join_url(base: str, rel: str | None) -> str:
    """
    Join a relative URL with a base URL and apply normalization consistent
    with normalize_url(). Drops fragments and normalizes scheme/host.
    """
    if not rel or not isinstance(rel, str):
        return ""

    joined = _stdlib_urljoin(base.rstrip("/") + "/", rel.lstrip("/"))
    parsed = urlparse(joined)

    if parsed.scheme not in ("http", "https"):
        return ""

    path = parsed.path.rstrip("/") or "/"
    query = f"?{parsed.query}" if parsed.query else ""

    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{path}{query}"


class CacheKeyBuilder:
    """
    Utility for building consistent cache keys across scrapers.

    Example:
        CacheKeyBuilder.build("duckduckgo", kind="text", q="foo", limit=10)
        -> "duckduckgo|kind=text|limit=10|q=foo"
    """

    @staticmethod
    def build(source: str, **params: object) -> str:
        # Sort parameters to ensure deterministic keys
        sorted_items = sorted(params.items())
        parts = [source]
        for key, value in sorted_items:
            parts.append(f"{key}={value}")
        return "|".join(parts)


# Pre-compile regex patterns
_ANSI_PATTERN = re.compile(r"\x1b\[[0-9;]*m")
_WHITESPACE_PATTERN = re.compile(r"\s+")
_HIGH_SCORE = 80
_MID_SCORE = 50
TRUST_COLOR_HEX = {"high": "#10b981", "medium": "#f59e0b", "low": "#ef4444"}


@cache
def sanitize_terminal(text: str) -> str:
    """Remove ANSI codes and clean text."""
    if not text:
        return ""
    text = _ANSI_PATTERN.sub("", text)
    text = _WHITESPACE_PATTERN.sub(" ", text)
    return text.strip()


@cache
def trust_emoji(score: int) -> str:
    if score >= _HIGH_SCORE:
        return "🟢"
    elif score >= _MID_SCORE:
        return "🟡"
    return "🔴"


@cache
def trust_color(score: int) -> str:
    if score >= _HIGH_SCORE:
        return "green"
    elif score >= _MID_SCORE:
        return "yellow"
    return "red"


def get_trust_level(score: int) -> str:
    return "high" if score >= _HIGH_SCORE else "medium" if score >= _MID_SCORE else "low"
