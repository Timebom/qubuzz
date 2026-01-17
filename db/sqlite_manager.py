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

import json
import logging
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, Generator, Optional

logger = logging.getLogger(__name__)

_thread_local = threading.local()


class SQLiteManager:
    """
    Thread-safe SQLite wrapper with clean user query storage.

    Final Design (December 17, 2025):
    - user_requests.query = raw user query only (e.g., "who is Jennie")
    - Full structured cache key stored in cache_keys.cache_key
    - Cache isolation via parameters in cache_keys
    - Daily rotation via timestamp in cache key
    """

    def __init__(self, db_path: str = "seri_user_data.db"):
        self.db_path = db_path
        self._local = _thread_local
        self._create_tables()

    @property
    def conn(self) -> sqlite3.Connection:
        if not hasattr(self._local, "conn"):
            self._local.conn = sqlite3.connect(
                self.db_path, check_same_thread=False, timeout=10.0
            )
            self._local.conn.execute("PRAGMA foreign_keys = ON")
            self._local.conn.execute("PRAGMA journal_mode = WAL")
            self._local.conn.execute("PRAGMA auto_vacuum = INCREMENTAL")
        return self._local.conn

    def _create_tables(self):
        with self._cursor() as cur:
            # Main cache: stores data with clean user query
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS user_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    query TEXT NOT NULL,
                    data TEXT NOT NULL,
                    timestamp INTEGER NOT NULL,
                    UNIQUE(source, query)
                )
                """
            )

            cur.execute("CREATE INDEX IF NOT EXISTS idx_user_requests_timestamp ON user_requests(timestamp)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_user_requests_source ON user_requests(source)")

            # Full cache key tracking with parameters and metadata
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS cache_keys (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cache_key TEXT NOT NULL UNIQUE,
                    source TEXT NOT NULL,
                    user_query TEXT NOT NULL,
                    metadata TEXT,
                    created_at INTEGER NOT NULL,
                    last_accessed INTEGER NOT NULL
                )
                """
            )

            cur.execute("CREATE INDEX IF NOT EXISTS idx_cache_keys_source ON cache_keys(source)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_cache_keys_query ON cache_keys(user_query)")

            # Scraped pages (unchanged)
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS scraped_pages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL UNIQUE,
                    title TEXT,
                    html_content TEXT,
                    plain_text TEXT,
                    markdown_content TEXT,
                    json_structure TEXT,
                    content_hash TEXT,
                    links TEXT,
                    timestamp INTEGER NOT NULL,
                    status_code INTEGER,
                    error_message TEXT
                )
                """
            )

            cur.execute("CREATE INDEX IF NOT EXISTS idx_scraped_pages_url ON scraped_pages(url)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_scraped_pages_hash ON scraped_pages(content_hash)")

    @contextmanager
    def _cursor(self) -> Generator[sqlite3.Cursor, None, None]:
        cur = self.conn.cursor()
        try:
            yield cur
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cur.close()

    # ==================== CACHE KEY BUILDER ====================

    @staticmethod
    def build_cache_key(source: str, query: str, **kwargs) -> str:
        """
        Build full structured cache key.

        Example:
            build_cache_key('google', 'who is Jennie', kind='search', limit=10)
            → 'google|kind=search|limit=10|q=who is Jennie|timestamp=20251217'
        """
        parts = [source]

        # Sorted parameters except q/query/timestamp
        sorted_params = sorted(
            [(k, v) for k, v in kwargs.items() if k not in ('q', 'query', 'timestamp')],
            key=lambda x: x[0]
        )
        for key, value in sorted_params:
            if value is not None:
                parts.append(f"{key}={value}")

        parts.append(f"q={query}")
        timestamp = kwargs.get('timestamp', datetime.now().strftime("%Y%m%d"))
        parts.append(f"timestamp={timestamp}")

        return "|".join(parts)

    # ==================== USER REQUESTS METHODS ====================

    def save_request(self, source: str, query: str, response_data: str, **kwargs) -> None:
        """
        Save request using clean user query in user_requests,
        full structured key in cache_keys.

        Args:
            source: 'google', 'duckduckgo', etc.
            query: Raw user query → stored as-is in user_requests.query
            response_data: JSON string
            **kwargs: kind, limit, region, etc. → used only in full cache key
        """
        try:
            cache_key = self.build_cache_key(source, query, **kwargs)
            current_timestamp = int(time.time())
            metadata = {k: v for k, v in kwargs.items() if k != 'timestamp'}
            metadata_json = json.dumps(metadata) if metadata else None

            with self._cursor() as cur:
                # Save main data with clean query
                cur.execute(
                    """
                    INSERT OR REPLACE INTO user_requests
                    (source, query, data, timestamp)
                    VALUES (?, ?, ?, ?)
                    """,
                    (source, query, response_data, current_timestamp)
                )

                # Save full structured key + metadata
                cur.execute(
                    """
                    INSERT OR REPLACE INTO cache_keys
                    (cache_key, source, user_query, metadata, created_at, last_accessed)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (cache_key, source, query, metadata_json, current_timestamp, current_timestamp)
                )

            logger.debug(f"Cached: {query} → {cache_key[:100]}...")

        except Exception as e:
            raise DatabaseError(f"Failed to save request: {e}") from e

    def get_request(self, source: str, query: str, **kwargs) -> Optional[str]:
        """
        Retrieve cached data using same parameters as save.

        Matches on full structured cache key existence.
        """
        try:
            cache_key = self.build_cache_key(source, query, **kwargs)
            current_timestamp = int(time.time())

            with self._cursor() as cur:
                # Check if this exact parameterized version exists
                cur.execute(
                    "SELECT 1 FROM cache_keys WHERE cache_key = ?",
                    (cache_key,)
                )
                if not cur.fetchone():
                    logger.debug(f"Cache miss (no exact key): {cache_key[:100]}...")
                    return None

                # Update access time + fetch data using clean query
                cur.execute(
                    """
                    UPDATE user_requests SET timestamp = ?
                    WHERE source = ? AND query = ?
                    """,
                    (current_timestamp, source, query)
                )

                cur.execute(
                    """
                    UPDATE cache_keys SET last_accessed = ?
                    WHERE cache_key = ?
                    """,
                    (current_timestamp, cache_key)
                )

                cur.execute(
                    "SELECT data FROM user_requests WHERE source = ? AND query = ?",
                    (source, query)
                )
                row = cur.fetchone()
                if row:
                    logger.debug(f"Cache hit: {cache_key[:100]}...")
                    return row[0]

            return None

        except Exception as e:
            logger.warning(f"Failed to retrieve request: {e}")
            return None

    def is_cache_fresh(self, source: str, query: str, max_age_seconds: int, **kwargs) -> bool:
        """Check if exact parameterized cache exists and is fresh."""
        try:
            cache_key = self.build_cache_key(source, query, **kwargs)
            with self._cursor() as cur:
                cur.execute(
                    "SELECT last_accessed FROM cache_keys WHERE cache_key = ?",
                    (cache_key,)
                )
                row = cur.fetchone()
                if not row:
                    return False
                age = int(time.time()) - row[0]
                return age <= max_age_seconds
        except Exception:
            return False

    # ==================== SCRAPED PAGES METHODS ====================

    def save_scraped_page(
        self,
        url: str,
        title: Optional[str] = None,
        html_content: Optional[str] = None,
        plain_text: Optional[str] = None,
        markdown_content: Optional[str] = None,
        json_structure: Optional[str] = None,
        content_hash: Optional[str] = None,
        links: Optional[str] = None,
        status_code: Optional[int] = None,
        error_message: Optional[str] = None
    ) -> None:
        current_timestamp = int(time.time())
        try:
            with self._cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO scraped_pages
                    (url, title, html_content, plain_text, markdown_content, json_structure,
                     content_hash, links, timestamp, status_code, error_message)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(url) DO UPDATE SET
                        title=excluded.title,
                        html_content=excluded.html_content,
                        plain_text=excluded.plain_text,
                        markdown_content=excluded.markdown_content,
                        json_structure=excluded.json_structure,
                        content_hash=excluded.content_hash,
                        links=excluded.links,
                        timestamp=excluded.timestamp,
                        status_code=excluded.status_code,
                        error_message=excluded.error_message
                    """,
                    (url, title, html_content, plain_text, markdown_content, json_structure,
                     content_hash, links, current_timestamp, status_code, error_message)
                )
            logger.debug(f"Saved scraped page: {url}")
        except Exception as e:
            raise DatabaseError(f"Failed to save scraped page: {e}") from e

    def get_scraped_page(self, url: str) -> Optional[Dict[str, Any]]:
        try:
            with self._cursor() as cur:
                cur.execute(
                    """
                    SELECT id, url, title, html_content, plain_text, markdown_content,
                           json_structure, content_hash, links, timestamp, status_code, error_message
                    FROM scraped_pages WHERE url=?
                    """,
                    (url,)
                )
                row = cur.fetchone()
                if row:
                    return {
                        "id": row[0], "url": row[1], "title": row[2], "html_content": row[3],
                        "plain_text": row[4], "markdown_content": row[5], "json_structure": row[6],
                        "content_hash": row[7], "links": row[8], "timestamp": row[9],
                        "status_code": row[10], "error_message": row[11]
                    }
            return None
        except Exception as e:
            logger.warning(f"Failed to retrieve scraped page: {e}")
            return None

    def page_exists(self, url: str) -> bool:
        try:
            with self._cursor() as cur:
                cur.execute("SELECT 1 FROM scraped_pages WHERE url=? LIMIT 1", (url,))
                return cur.fetchone() is not None
        except Exception:
            return False

    # ==================== UTILITY METHODS ====================

    def vacuum(self) -> None:
        try:
            old_level = self.conn.isolation_level
            self.conn.isolation_level = None
            self.conn.execute("VACUUM")
            self.conn.execute("ANALYZE")
            self.conn.isolation_level = old_level
            logger.info("Database optimized (VACUUM + ANALYZE)")
        except Exception as e:
            raise DatabaseError(f"Database optimization failed: {e}") from e

    def get_stats(self) -> Dict[str, Any]:
        try:
            with self._cursor() as cur:
                stats = {}
                cur.execute("SELECT COUNT(*) FROM user_requests")
                stats["user_requests_count"] = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM cache_keys")
                stats["cache_keys_count"] = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM scraped_pages")
                stats["scraped_pages_count"] = cur.fetchone()[0]
                cur.execute("SELECT page_count * page_size FROM pragma_page_count(), pragma_page_size()")
                stats["db_size_bytes"] = cur.fetchone()[0]
                return stats
        except Exception as e:
            logger.warning(f"Failed to get stats: {e}")
            return {}

    def close(self):
        if hasattr(self._local, "conn"):
            self._local.conn.close()
            del self._local.conn

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

class DatabaseError(Exception):
    """Raised when database operations fail."""
    pass
