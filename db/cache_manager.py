# Copyright 2025 Timebom (Shvet Saravade)

# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

# http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Cache management utilities for SERI.

Handles clearing of:
- SQLite database cache (scraped pages, search results)
- Jinja2 template bytecode cache (.seri_cache/jinja2)
- HTML output files (.seri_cache/html)
- Python LRU caches (@lru_cache decorators)
"""

from __future__ import annotations

import logging
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class CacheManager:
    """Centralized cache management for SERI with unified .seri_cache directory."""

    def __init__(
        self,
        db_path: Optional[Path] = None,
        cache_root: Optional[Path] = None
    ):
        """Initialize cache manager.

        Args:
            db_path: Path to SQLite database file
            cache_root: Root directory for all cache files (.seri_cache)
        """
        self.db_path = db_path or Path(__file__).parent.parent / "seri_user_data.db"

        # Centralized cache directory
        self.cache_root = cache_root or Path.home() / ".seri_cache"
        self.template_cache_dir = self.cache_root / "jinja2"
        self.html_cache_dir = self.cache_root / "html"

        # Ensure cache directories exist
        self._ensure_cache_dirs()
        self.stats: Dict[str, Any] = {}

    def _ensure_cache_dirs(self):
        """Create cache directories if they don't exist."""
        self.cache_root.mkdir(parents=True, exist_ok=True)
        self.template_cache_dir.mkdir(parents=True, exist_ok=True)
        self.html_cache_dir.mkdir(parents=True, exist_ok=True)

    def clear_all(self, verbose: bool = True) -> Dict[str, Any]:
        """Clear all caches (SQLite + Jinja2 + HTML + LRU).

        Args:
            verbose: Print progress messages

        Returns:
            Statistics dictionary with cleared items count
        """
        if verbose:
            logger.info("🧹 Clearing all caches...")

        stats = {
            "sqlite_cleared": False,
            "sqlite_size_before": 0,
            "sqlite_size_after": 0,
            "jinja_files_removed": 0,
            "html_files_removed": 0,
            "lru_caches_cleared": 0,
            "timestamp": datetime.now().isoformat()
        }

        # Clear SQLite cache
        sqlite_stats = self.clear_sqlite_cache(verbose=verbose)
        stats.update(sqlite_stats)

        # Clear Jinja2 cache
        jinja_stats = self.clear_jinja_cache(verbose=verbose)
        stats.update(jinja_stats)

        # Clear HTML cache
        html_stats = self.clear_html_cache(verbose=verbose)
        stats.update(html_stats)

        # Clear LRU caches
        lru_stats = self.clear_lru_caches(verbose=verbose)
        stats.update(lru_stats)

        if verbose:
            logger.info("✓ Cache cleanup complete!")

        self.stats = stats
        return stats

    def clear_sqlite_cache(self, vacuum: bool = True, verbose: bool = True) -> Dict[str, Any]:
        """Clear SQLite database cache and optionally vacuum.

        Args:
            vacuum: Run VACUUM to reclaim space
            verbose: Print progress messages

        Returns:
            Statistics about cleared cache
        """
        stats = {
            "sqlite_cleared": False,
            "sqlite_size_before": 0,
            "sqlite_size_after": 0,
            "rows_deleted": 0
        }

        if not self.db_path.exists():
            if verbose:
                logger.info(f" ℹ️  No SQLite database found at {self.db_path}")
            return stats

        # Get size before
        stats["sqlite_size_before"] = self.db_path.stat().st_size

        try:
            with sqlite3.connect(str(self.db_path)) as conn:
                cursor = conn.cursor()

                # Get table names
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
                tables = [row[0] for row in cursor.fetchall()]

                if verbose:
                    logger.info(f" 📊 Found {len(tables)} tables in database")

                # Delete all rows from cache tables (keep schema)
                total_deleted = 0
                for table in tables:
                    try:
                        cursor.execute(f"SELECT COUNT(*) FROM {table}")
                        row_count = cursor.fetchone()[0]
                        if row_count > 0:
                            cursor.execute(f"DELETE FROM {table}")
                            deleted = cursor.rowcount
                            total_deleted += deleted
                            if verbose:
                                logger.info(f" ✓ Cleared {deleted:,} rows from '{table}'")
                    except sqlite3.Error as e:
                        logger.warning(f" ⚠️  Could not clear table '{table}': {e}")

                conn.commit()
                stats["rows_deleted"] = total_deleted

                # Run VACUUM to reclaim space
                if vacuum:
                    if verbose:
                        logger.info(" 🔧 Running VACUUM to reclaim space...")
                    cursor.execute("VACUUM")
                    # Run ANALYZE for query optimization
                    cursor.execute("ANALYZE")
                    if verbose:
                        logger.info(" ✓ Database optimized")

            # Get size after
            stats["sqlite_size_after"] = self.db_path.stat().st_size
            stats["sqlite_cleared"] = True

            size_reduction = stats["sqlite_size_before"] - stats["sqlite_size_after"]
            if verbose and size_reduction > 0:
                logger.info(f" 💾 Space saved: {self._format_bytes(size_reduction)}")

        except Exception as e:
            logger.error(f" ❌ Failed to clear SQLite cache: {e}")

        return stats

    def clear_jinja_cache(self, verbose: bool = True) -> Dict[str, Any]:
        """Clear Jinja2 template bytecode cache in .seri_cache/jinja2.

        Args:
            verbose: Print progress messages

        Returns:
            Statistics about cleared cache
        """
        stats = {"jinja_files_removed": 0}

        if not self.template_cache_dir.exists():
            if verbose:
                logger.info(f" ℹ️  No Jinja2 cache found at {self.template_cache_dir}")
            return stats

        try:
            # Count cached files
            cache_files = list(self.template_cache_dir.rglob("*"))
            file_count = len([f for f in cache_files if f.is_file()])

            if file_count == 0:
                if verbose:
                    logger.info(" ℹ️  Jinja2 cache is already empty")
                return stats

            # Remove cache directory
            shutil.rmtree(self.template_cache_dir)
            # Recreate empty directory
            self.template_cache_dir.mkdir(parents=True, exist_ok=True)

            stats["jinja_files_removed"] = file_count

            if verbose:
                logger.info(f" ✓ Cleared {file_count} Jinja2 cache files")

        except Exception as e:
            logger.error(f" ❌ Failed to clear Jinja2 cache: {e}")

        return stats

    def clear_html_cache(self, verbose: bool = True) -> Dict[str, Any]:
        """Clear disposable HTML output files in .seri_cache/html.

        Args:
            verbose: Print progress messages

        Returns:
            Statistics about cleared cache
        """
        stats = {"html_files_removed": 0}

        if not self.html_cache_dir.exists():
            if verbose:
                logger.info(f" ℹ️  No HTML cache found at {self.html_cache_dir}")
            return stats

        try:
            # Count HTML files
            html_files = list(self.html_cache_dir.glob("*.html"))
            file_count = len(html_files)

            if file_count == 0:
                if verbose:
                    logger.info(" ℹ️  HTML cache is already empty")
                return stats

            # Remove HTML files
            for html_file in html_files:
                html_file.unlink()

            stats["html_files_removed"] = file_count

            if verbose:
                logger.info(f" ✓ Cleared {file_count} HTML cache files")

        except Exception as e:
            logger.error(f" ❌ Failed to clear HTML cache: {e}")

        return stats

    def clear_lru_caches(self, verbose: bool = True) -> Dict[str, Any]:
        """Clear all @lru_cache decorated functions.

        Args:
            verbose: Print progress messages

        Returns:
            Statistics about cleared caches
        """
        stats = {"lru_caches_cleared": 0}

        try:
            # Import modules with cached functions
            from render import utils

            # List of functions with @lru_cache or @cache
            cached_functions = [
                utils.sanitize_terminal,
                utils.trust_emoji,
                utils.trust_color,
            ]

            cleared_count = 0
            for func in cached_functions:
                if hasattr(func, 'cache_clear'):
                    cache_info = func.cache_info() if hasattr(func, 'cache_info') else None
                    func.cache_clear()
                    cleared_count += 1

                    if verbose and cache_info:
                        logger.info(f" ✓ Cleared cache for '{func.__name__}' "
                                    f"(hits: {cache_info.hits}, misses: {cache_info.misses})")

            stats["lru_caches_cleared"] = cleared_count

            if verbose and cleared_count == 0:
                logger.info(" ℹ️  No LRU caches to clear")

        except Exception as e:
            logger.warning(f" ⚠️  Could not clear some LRU caches: {e}")

        return stats

    def get_cache_info(self) -> Dict[str, Any]:
        """Get information about current cache state.

        Returns:
            Dictionary with cache statistics
        """
        info = {
            "sqlite": {},
            "jinja": {},
            "html": {},
            "lru": {}
        }

        # SQLite info
        if self.db_path.exists():
            info["sqlite"]["path"] = str(self.db_path)
            info["sqlite"]["size"] = self.db_path.stat().st_size
            info["sqlite"]["size_formatted"] = self._format_bytes(info["sqlite"]["size"])

            try:
                with sqlite3.connect(str(self.db_path)) as conn:
                    cursor = conn.cursor()
                    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
                    tables = [row[0] for row in cursor.fetchall()]

                    table_info = {}
                    for table in tables:
                        cursor.execute(f"SELECT COUNT(*) FROM {table}")
                        count = cursor.fetchone()[0]
                        table_info[table] = count

                    info["sqlite"]["tables"] = table_info
                    info["sqlite"]["total_rows"] = sum(table_info.values())

            except Exception as e:
                info["sqlite"]["error"] = str(e)
        else:
            info["sqlite"]["exists"] = False

        # Jinja2 info
        if self.template_cache_dir.exists():
            cache_files = list(self.template_cache_dir.rglob("*"))
            info["jinja"]["path"] = str(self.template_cache_dir)
            info["jinja"]["file_count"] = len([f for f in cache_files if f.is_file()])
            total_size = sum(f.stat().st_size for f in cache_files if f.is_file())
            info["jinja"]["size"] = total_size
            info["jinja"]["size_formatted"] = self._format_bytes(total_size)
        else:
            info["jinja"]["exists"] = False

        # HTML cache info
        if self.html_cache_dir.exists():
            html_files = list(self.html_cache_dir.glob("*.html"))
            info["html"]["path"] = str(self.html_cache_dir)
            info["html"]["file_count"] = len(html_files)
            total_size = sum(f.stat().st_size for f in html_files)
            info["html"]["size"] = total_size
            info["html"]["size_formatted"] = self._format_bytes(total_size)
        else:
            info["html"]["exists"] = False

        # LRU cache info
        try:
            from render import utils

            lru_info = {}
            cached_functions = [
                utils.sanitize_terminal,
                utils.trust_emoji,
                utils.trust_color,
            ]

            for func in cached_functions:
                if hasattr(func, 'cache_info'):
                    cache_data = func.cache_info()
                    lru_info[func.__name__] = {
                        "hits": cache_data.hits,
                        "misses": cache_data.misses,
                        "size": cache_data.currsize,
                        "maxsize": cache_data.maxsize
                    }

            info["lru"] = lru_info

        except Exception as e:
            info["lru"]["error"] = str(e)

        return info

    @staticmethod
    def _format_bytes(bytes_size: int) -> str:
        """Format bytes to human-readable string."""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes_size < 1024.0:
                return f"{bytes_size:.2f} {unit}"
            bytes_size /= 1024.0
        return f"{bytes_size:.2f} TB"


# Convenience functions for direct import
def clear_cache(db_path: Optional[Path] = None, verbose: bool = True) -> Dict[str, Any]:
    """Clear all SERI caches (convenience function).

    Args:
        db_path: Optional custom database path
        verbose: Print progress messages

    Returns:
        Statistics dictionary
    """
    manager = CacheManager(db_path=db_path)
    return manager.clear_all(verbose=verbose)


def get_cache_info(db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Get cache information (convenience function).

    Args:
        db_path: Optional custom database path

    Returns:
        Cache info dictionary
    """
    manager = CacheManager(db_path=db_path)
    return manager.get_cache_info()
