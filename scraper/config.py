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


import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Load .env from project root (two levels up from this file)
env_path = Path(__file__).parents[1] / ".env"
if env_path.exists():
    load_dotenv(env_path)
else:
    logger.warning("No .env file found at expected location: %s", env_path)

@dataclass
class ScraperConfig:
    # Core
    user_agent: str = os.getenv(
        "USER_AGENT",
        "SeriBot/1.0 (+https://github.com/timebom) saravadeshvet@gmail.com",
    )
    rate_limit_sec: float = float(os.getenv("RATE_LIMIT_SEC", "1.0"))
    timeout: int = int(os.getenv("TIMEOUT", "10"))
    max_depth: int = int(os.getenv("MAX_DEPTH", "2"))
    respect_robots: bool = os.getenv("RESPECT_ROBOTS", "true").lower() == "true"

    batch_write_size: int = int(os.getenv("BATCH_WRITE_SIZE", "50"))
    max_links_per_page: int = int(os.getenv("MAX_LINKS_PER_PAGE","100"))
    bloom_filter_size: int = int(os.getenv("BLOOM_FILTER_SIZE", "100000"))
    max_response_size: int = int(os.getenv("MAX_RESPONSE_SIZE", "10485760"))

    # Storage (make paths relative to project root by default)
    pages_db_path: str = os.getenv(
        "DATABASE_PATH",
        str((Path(__file__).parent.parent / "seri_user_data.db").resolve()),
    )
    output_dir: str = os.getenv(
        "OUTPUT_DIR",
        str((Path(__file__).parent.parent / ".seri_cache" / "raw").resolve()),
    )
    cache_dir: str = os.getenv(
        "CACHE_DIR",
        str((Path(__file__).parent.parent / ".seri_cache").resolve())
    )

    # Filters
    allowed_domains: Optional[List[str]] = field(default_factory=list)
    max_pages: Optional[int] = None

    # Common
    cache_ttl_hours: int = int(os.getenv("CACHE_TTL_HOURS", "24"))

    # Proxies (optional, validated in scraper classes)
    proxy = ""
    proxies: Optional[Dict[str, str]] = field(
        default_factory=lambda: {
            k.lower(): v
            for k, v in {
                "http": os.getenv("HTTP_PROXY"),
                "https": os.getenv("HTTPS_PROXY"),
            }.items()
            if v
        }
    )

    # YouTube
    youtube_api_key: Optional[str] = os.getenv("YOUTUBE_API_KEY")
    youtube_max_results: int = 10

    # Google API
    google_api_key: Optional[str] = os.getenv("GOOGLE_API_KEY")
    google_cx: Optional[str] = os.getenv("GOOGLE_CX")

    # Google Scraper
    google_delay_min: float = float(os.getenv("GOOGLE_DELAY_MIN", "1.0"))
    google_delay_jitter: float = float(os.getenv("GOOGLE_DELAY_JITTER", "2.0"))
    google_max_results_per_page: int = int(
        os.getenv("GOOGLE_MAX_RESULTS_PER_PAGE", "10")
    )

    # Wikipedia
    wikipedia_limit: int = int(os.getenv("WIKIPEDIA_LIMIT", "10"))
    wikipedia_include_content: bool = (
        os.getenv("WIKIPEDIA_INCLUDE_CONTENT", "false").lower() == "true"
    )

    # Wikidata
    wikidata_limit: int = int(os.getenv("WIKIDATA_LIMIT", "10"))
    wikidata_include_infobox: bool = (
        os.getenv("WIKIDATA_INCLUDE_INFOBOX", "false").lower() == "true"
    )
    wikidata_include_properties: bool = (
        os.getenv("WIKIDATA_INCLUDE_PROPERTIES", "false").lower() == "true"
    )
    wikidata_default_properties: List[str] = field(
        default_factory=lambda: os.getenv(
            "WIKIDATA_DEFAULT_PROPERTIES", "P50,P577,P136"
        ).split(",")
    )
