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

from dotenv import load_dotenv

#Global Constants
_SMALL_WORD_COUNT = 2
_MID_WORD_COUNT = 6
_HIGH_WORD_COUNT = 8
_ENTITY_COUNT_NUMBER = 3
_QUERY_MINIMUM_LENGTH_LIMIT = 5
_MAX_RESULT_LIMIT = 50
_HTTP_400_BAD_REQUEST_ERROR = 400
_HTTP_403_FORBIDDEN_ERROR = 403
_HTTP_404_NOT_FOUND_ERROR = 404
_HTTP_429_TOO_MANY_REQUEST_ERROR = 429
_HTTP_500_INTERNAL_SERVER_ERROR = 500
_HTTP_503_SERVICE_UNAVAILABLE_ERROR = 503
_HTTP_504_GATEWAY_TIMEOUT_ERROR = 504
_HTTP_ERROR_CODE = 400
_CONCURRENT_TASKS_NUMBER = 10
_EXTRACT_TEXT_LIMIT = 500_000
_ONE_MB = 1024.0

logger = logging.getLogger(__name__)

# Load .env from project root (two levels up from this file)
env_path = Path(__file__).parents[4] / ".env"
if env_path.exists():
    load_dotenv(env_path)
else:
    logger.warning("No .env file found at expected location: %s", env_path)

@dataclass
class SettingsConfig:
    # project
    project_name: str = os.getenv("PROJECT_NAME","SERI")
    version: str = os.getenv("VERSION", "0.1.0")
    enviroment: str = os.getenv("ENVIRONMENT", "development")
    debug: bool = bool(os.getenv("DEBUG", "True"))

    # server
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))
    workers: int = int(os.getenv("WORKERS", "4"))

    # CORS
    allowed_origins: list[str] = field(
        default_factory=lambda: os.getenv(
            "ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000"
        ).split(",")
    )

    # Core
    user_agent: str = os.getenv(
        "USER_AGENT",
        "SeriBot/1.0 (+https://github.com/timebom) saravadeshvet@gmail.com",
    )
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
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
        str((Path(__file__).parents[4] / "seri_user_data.db").resolve()),
    )
    output_dir: str = os.getenv(
        "OUTPUT_DIR",
        str((Path(__file__).parents[4] / ".seri_cache" / "raw").resolve()),
    )
    cache_dir: str = os.getenv(
        "CACHE_DIR",
        str((Path(__file__).parents[4] / ".seri_cache").resolve())
    )

    # Filters
    allowed_domains: list[str] | None = field(default_factory=list)
    max_pages: int | None = None

    # Common
    cache_ttl_hours: int = int(os.getenv("CACHE_TTL_HOURS", "24"))
    cache_max_size: int = int(os.getenv("CACHE_MAX_SIZE", "1000"))

    # Proxies (optional, validated in scraper classes)
    proxy = ""
    proxies: dict[str, str] | None = field(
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
    youtube_api_key: str | None = os.getenv("YOUTUBE_API_KEY")
    youtube_max_results: int = 10

    # Google API
    google_api_key: str | None = os.getenv("GOOGLE_API_KEY")
    google_cx: str | None = os.getenv("GOOGLE_CX")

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
    wikidata_default_properties: list[str] = field(
        default_factory=lambda: os.getenv(
            "WIKIDATA_DEFAULT_PROPERTIES", "P50,P577,P136"
        ).split(",")
    )

    # extra
    default_max_results: int = int(os.getenv("DEFAULT_MAX_RESULTS", "10"))
    default_timeout: int = int(os.getenv("DEFAULT_TIMEOUT", "30"))

settings = SettingsConfig()
