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
from datetime import datetime
from typing import Any

from seri_utils.config import settings
from seri_utils.models import PageData
from sqlalchemy import Column, Integer, String, Text, create_engine, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger(__name__)

Base = declarative_base()


class UserRequest(Base):
    __tablename__ = "user_requests"
    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String, nullable=False)
    query = Column(String, nullable=False)
    data = Column(Text, nullable=False)
    timestamp = Column(Integer, nullable=False)


class CacheKey(Base):
    __tablename__ = "cache_keys"
    id = Column(Integer, primary_key=True, autoincrement=True)
    cache_key = Column(String, unique=True, nullable=False)
    source = Column(String, nullable=False)
    user_query = Column(String, nullable=False)
    datainfo = Column(Text)
    created_at = Column(Integer, nullable=False)
    last_accessed = Column(Integer, nullable=False)


class ScrapedPage(Base):
    __tablename__ = "scraped_pages"
    id = Column(Integer, primary_key=True, autoincrement=True)
    url = Column(String, unique=True, nullable=False)
    title = Column(String)
    html_content = Column(Text)
    plain_text = Column(Text)
    markdown_content = Column(Text)
    json_structure = Column(Text)
    content_hash = Column(String)
    links = Column(Text)
    timestamp = Column(Integer, nullable=False)
    status_code = Column(Integer)
    error_message = Column(Text)


class SQLiteManager:
    """
    Thread-safe SQLite wrapper with clean user query storage using SQLAlchemy.
    """

    def __init__(self, db_path: str | None = "seri_user_data.db"):
        db_path = settings.pages_db_path or db_path
        logger.info(f"Initializing SQLiteManager with path: {db_path}")
        self.engine = create_engine(f"sqlite:///{db_path}", echo=False)
        self.Session = sessionmaker(bind=self.engine)
        Base.metadata.create_all(self.engine)
        logger.info(f"Database initialized at {db_path}")

    def _get_session(self) -> Session:
        return self.Session()

    def save_request(self, source: str, query: str, data: str, **kwargs: Any) -> None:
        """Save request with clean query and full params in cache key."""
        session = self._get_session()
        try:
            current_timestamp = int(datetime.now().timestamp())

            # Save clean user request (upsert on source + query)
            request = UserRequest(
                source=source, query=query, data=data, timestamp=current_timestamp
            )
            session.merge(request)

            # Save full cache key
            cache_key_str = self._build_cache_key(source, query, **kwargs)
            cache_entry = CacheKey(
                cache_key=cache_key_str,
                source=source,
                user_query=query,
                metadata=json.dumps(kwargs) if kwargs else None,
                created_at=current_timestamp,
                last_accessed=current_timestamp,
            )
            session.merge(cache_entry)

            session.commit()
            logger.debug(f"Saved request for {source}: {query}")

        except IntegrityError as e:
            session.rollback()
            raise DatabaseError(f"Integrity error saving request: {e}") from e
        except Exception as e:
            session.rollback()
            raise DatabaseError(f"Failed to save request: {e}") from e
        finally:
            session.close()

    def get_request(self, source: str, query: str, **kwargs: Any) -> str | None:
        """Get cached data using full cache key, update access time."""
        session = self._get_session()
        try:
            cache_key_str = self._build_cache_key(source, query, **kwargs)

            stmt = (
                update(CacheKey)
                .where(CacheKey.cache_key == cache_key_str)
                .values(last_accessed=int(datetime.now().timestamp()))
            )
            result = session.execute(stmt)
            session.commit()

            if result.rowcount == 0:
                return None  # No rows updated = key doesn't exist

            # Get actual data
            stmt = select(UserRequest.data).where(
                UserRequest.source == source, UserRequest.query == query
            )
            return session.execute(stmt).scalar()

        except Exception as e:
            logger.warning(f"Failed to get request: {e}")
            return None
        finally:
            session.close()

    def _build_cache_key(self, source: str, query: str, **kwargs: Any) -> str:
        """Build deterministic cache key with params and daily timestamp."""
        parts = [f"source={source}", f"query={query}"]
        for k, v in sorted(kwargs.items()):
            parts.append(f"{k}={v}")
        daily_ts = datetime.now().strftime("%Y-%m-%d")
        parts.append(f"daily_ts={daily_ts}")
        return "|".join(parts)

    def clear_cache(self, source: str | None = None) -> int:
        """Clear cache entries, optionally by source."""
        session = self._get_session()
        try:
            deleted = 0
            if source:
                stmt = UserRequest.__table__.delete().where(UserRequest.source == source)
                deleted += session.execute(stmt).rowcount

                stmt = CacheKey.__table__.delete().where(CacheKey.source == source)
                deleted += session.execute(stmt).rowcount
            else:
                stmt = UserRequest.__table__.delete()
                deleted += session.execute(stmt).rowcount

                stmt = CacheKey.__table__.delete()
                deleted += session.execute(stmt).rowcount

            session.commit()
            logger.info(f"Cleared {deleted} cache entries")
            return deleted

        except Exception as e:
            session.rollback()
            raise DatabaseError(f"Failed to clear cache: {e}") from e
        finally:
            session.close()

    def save_scraped_page(self, page_data: PageData, error_message: str | None = None) -> None:
        """Save or update scraped page data."""
        session = self._get_session()
        try:
            current_timestamp = int(datetime.now().timestamp())

            page = ScrapedPage(
                url=page_data.url,
                title=page_data.title,
                html_content=page_data.html_content,
                plain_text=page_data.plain_text,
                markdown_content=page_data.markdown_content,
                json_structure=page_data.json_structure,
                content_hash=page_data.content_hash,
                links=page_data.links,
                timestamp=current_timestamp,
                status_code=page_data.status_code,
                error_message=error_message,
            )
            session.merge(page)
            session.commit()
            logger.debug(f"Saved scraped page: {page_data.url}")

        except Exception as e:
            session.rollback()
            raise DatabaseError(f"Failed to save scraped page: {e}") from e
        finally:
            session.close()

    def get_scraped_page(self, url: str) -> dict[str, Any] | None:
        session = self._get_session()
        try:
            stmt = select(ScrapedPage).where(ScrapedPage.url == url)
            page = session.execute(stmt).scalars().first()
            if page:
                return {
                    "id": page.id,
                    "url": page.url,
                    "title": page.title,
                    "html_content": page.html_content,
                    "plain_text": page.plain_text,
                    "markdown_content": page.markdown_content,
                    "json_structure": page.json_structure,
                    "content_hash": page.content_hash,
                    "links": page.links,
                    "timestamp": page.timestamp,
                    "status_code": page.status_code,
                    "error_message": page.error_message,
                }
            return None
        except Exception as e:
            logger.warning(f"Failed to retrieve scraped page: {e}")
            return None
        finally:
            session.close()

    def page_exists(self, url: str) -> bool:
        session = self._get_session()
        try:
            stmt = select(func.count()).select_from(ScrapedPage).where(ScrapedPage.url == url)
            count = session.execute(stmt).scalar()
            return count > 0
        except Exception:
            return False
        finally:
            session.close()

    def vacuum(self) -> None:
        """Run VACUUM and ANALYZE."""
        try:
            with self.engine.connect() as conn:
                conn.execute(func.vacuum())
                conn.execute(func.analyze())
            logger.info("Database optimized (VACUUM + ANALYZE)")
        except Exception as e:
            raise DatabaseError(f"Database optimization failed: {e}") from e

    def get_stats(self) -> dict[str, Any]:
        """Get database statistics."""
        session = self._get_session()
        try:
            stats = {}
            stats["user_requests_count"] = session.execute(
                select(func.count()).select_from(UserRequest)
            ).scalar()
            stats["cache_keys_count"] = session.execute(
                select(func.count()).select_from(CacheKey)
            ).scalar()
            stats["scraped_pages_count"] = session.execute(
                select(func.count()).select_from(ScrapedPage)
            ).scalar()
            # Approximate DB size
            stats["db_size_bytes"] = session.execute(
                select(func.page_count() * func.page_size()).select_from(
                    func.pragma_page_count(), func.pragma_page_size()
                )
            ).scalar()
            return stats
        except Exception as e:
            logger.warning(f"Failed to get stats: {e}")
            return {}
        finally:
            session.close()

    def close(self):
        """Dispose engine."""
        self.engine.dispose()


class DatabaseError(Exception):
    """Raised when database operations fail."""

    pass
