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

logger = logging.getLogger(__name__)

# Compute root once
PROJECT_ROOT = Path(__file__).parents[4]

# Load .env from project root
env_path = PROJECT_ROOT / ".env"
if env_path.exists():
    load_dotenv(env_path)
    logger.debug(f"Loaded .env from: {env_path}")
else:
    logger.warning(f"No .env file found at: {env_path}")


@dataclass
class SettingsConfig:
    # Project & Server
    project_name: str = os.getenv("PROJECT_NAME", "SERI")
    version: str = os.getenv("VERSION", "0.1.0")
    environment: str = os.getenv("ENVIRONMENT", "development")
    debug: bool = os.getenv("DEBUG", "True").lower() == "true"

    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))
    workers: int = int(os.getenv("WORKERS", "4"))
    allowed_origins: list[str] = field(
        default_factory=lambda: os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:5173").split(',')
    )

    # Storage – always relative to PROJECT_ROOT
    pages_db_path: str = str(PROJECT_ROOT / os.getenv("DATABASE_PATH", "seri_user_data.db"))
    cache_dir: str = str(PROJECT_ROOT / os.getenv("CACHE_DIR", ".seri_cache"))
    output_dir: str = str(PROJECT_ROOT / os.getenv("OUTPUT_DIR", ".seri_cache/raw"))

    # Core scraper settings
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
    max_links_per_page: int = int(os.getenv("MAX_LINKS_PER_PAGE", "100"))
    bloom_filter_size: int = int(os.getenv("BLOOM_FILTER_SIZE", "100000"))
    max_response_size: int = int(os.getenv("MAX_RESPONSE_SIZE", "10485760"))

    # Other settings (unchanged)
    allowed_domains: list[str] | None = field(default_factory=list)
    max_pages: int | None = None

    cache_ttl_hours: int = int(os.getenv("CACHE_TTL_HOURS", "24"))
    cache_max_size: int = int(os.getenv("CACHE_MAX_SIZE", "1000"))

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

    # Security
    secret_key: str = os.getenv("SECRET_KEY", "change-me-in-production")
    encryption_key: str | None = os.getenv("ENCRYPTION_KEY")
    jwt_secret: str = os.getenv("JWT_SECRET", "SOME-SECRET-KEY")
    access_token_expire_minutes: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
    algorithm: str = os.getenv("ALGORITHM", "HS256")

    # YouTube, Google, Wikipedia, Wikidata...
    youtube_api_key: str | None = os.getenv("YOUTUBE_API_KEY")
    youtube_max_results: int = 10

    google_api_key: str | None = os.getenv("GOOGLE_API_KEY")
    google_cx: str | None = os.getenv("GOOGLE_CX")
    gemini_api_key: str | None = os.getenv("GEMINI_API_KEY")

    google_delay_min: float = float(os.getenv("GOOGLE_DELAY_MIN", "1.0"))
    google_delay_jitter: float = float(os.getenv("GOOGLE_DELAY_JITTER", "2.0"))
    google_max_results_per_page: int = int(os.getenv("GOOGLE_MAX_RESULTS_PER_PAGE", "10"))

    wikipedia_limit: int = int(os.getenv("WIKIPEDIA_LIMIT", "10"))
    wikipedia_include_content: bool = os.getenv("WIKIPEDIA_INCLUDE_CONTENT", "false").lower() == "true"

    wikidata_limit: int = int(os.getenv("WIKIDATA_LIMIT", "10"))
    wikidata_include_infobox: bool = os.getenv("WIKIDATA_INCLUDE_INFOBOX", "false").lower() == "true"
    wikidata_include_properties: bool = os.getenv("WIKIDATA_INCLUDE_PROPERTIES", "false").lower() == "true"
    wikidata_default_properties: list[str] = field(
        default_factory=lambda: os.getenv("WIKIDATA_DEFAULT_PROPERTIES", "P50,P577,P136").split(",")
    )
    wikidata_properties_file: str = str(PROJECT_ROOT / os.getenv("WIKIDATA_PROPERTIES_FILE", "wikidata_properties.json"))
    wikidata_categories_file: str = str(PROJECT_ROOT / os.getenv("WIKIDATA_CATEGORIES_FILE", "wikidata_categories.json"))

    default_max_results: int = int(os.getenv("DEFAULT_MAX_RESULTS", "10"))
    default_timeout: int = int(os.getenv("DEFAULT_TIMEOUT", "30"))


settings = SettingsConfig()


# Optional: helpful debug on startup
if settings.debug:
    logger.info(f"Project root:     {PROJECT_ROOT}")
    logger.info(f"Database path:    {settings.pages_db_path}")
    logger.info(f"Cache directory:  {settings.cache_dir}")
    logger.info(f"Output directory: {settings.output_dir}")
    logger.info(f"WikiData Properties file: {settings.wikidata_properties_file}")
    logger.info(f"WikiData Categories file: {settings.wikidata_categories_file}")
