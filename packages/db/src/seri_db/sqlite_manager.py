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
from sqlalchemy import (
    Boolean,
    Column,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    delete,
    func,
    select,
    text,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import Session, joinedload, relationship, sessionmaker

logger = logging.getLogger(__name__)

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    username = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    salt_b64 = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    timestamp = Column(Integer, nullable=False)

    # Relationship
    requests_link = relationship('UserRequestLink', back_populates="owner", cascade="all, delete-orphan")
    tokens = relationship("Token", back_populates="owner", cascade="all, delete-orphan")

class UserRequest(Base):
    __tablename__ = "user_requests"
    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String, nullable=False)
    query = Column(String, nullable=False)
    data = Column(Text, nullable=False)
    timestamp = Column(Integer, nullable=False)

    # relationship
    user_links = relationship('UserRequestLink', back_populates="requests", cascade="all, delete-orphan")


class UserRequestLink(Base):
    __tablename__ = "user_link_requests"

    request_id = Column(Integer, ForeignKey("user_requests.id", ondelete="CASCADE"), nullable=False, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, primary_key=True)

    # Relationship
    owner = relationship('User', back_populates="requests_link")
    requests = relationship('UserRequest', back_populates="user_links")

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

    summary = relationship("Summarize", back_populates="scraped_page", uselist=False, cascade="all, delete-orphan", lazy="select")


class Dictionary(Base):
    __tablename__ = "dictionary"
    id = Column(Integer, primary_key=True, autoincrement=True)
    word = Column(String, unique=True, nullable=False, index=True)
    phonetics = Column(Text)
    meanings = Column(Text)
    nouns = Column(Text)
    verbs = Column(Text)
    adjectives = Column(Text)
    adverbs = Column(Text)
    other_meanings = Column(Text)
    source_url = Column(String, nullable=True)
    license = Column(Text, nullable=True)
    timestamp = Column(Integer, nullable=False)

class Summarize(Base):
    __tablename__ = "summarize"
    id = Column(Integer, primary_key=True, autoincrement=True)
    scraped_page_id = Column(Integer, ForeignKey("scraped_pages.id", ondelete="CASCADE"), unique=True, nullable=False)
    summarize_markdown = Column(Text, nullable=True)
    key_points = Column(Text, nullable=True)
    timestamp = Column(Integer, nullable=False)

    scraped_page = relationship("ScrapedPage", back_populates="summary")

class Token(Base):
    """
    Token model for storing all created tokens
    One-to-Many relationship with User
    """
    __tablename__ = "tokens"

    id = Column(Integer, primary_key=True, index=True)
    token = Column(String(256), unique=True, index=True, nullable=False)
    token_hash = Column(String(64), unique=True, index=True, nullable=False)  # SHA256 hash of token
    jti = Column(String(32), unique=True, index=True, nullable=False)  # JWT ID
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    token_type = Column(String(20), nullable=False, default="access")  # access, refresh
    is_active = Column(Boolean, default=True, nullable=False)
    is_revoked = Column(Boolean, default=False, nullable=True)
    issued_at = Column(Integer, nullable=False)
    expires_at = Column(Integer, nullable=False)
    revoked_at = Column(Integer, nullable=True)

    owner = relationship("User", back_populates="tokens")

class SQLiteManager:
    """
    Thread-safe SQLite wrapper with clean user query storage using SQLAlchemy.
    """

    def __init__(self, db_path: str | None = None):
        db_path = db_path or settings.pages_db_path
        logger.info(f"Initializing SQLiteManager with path: {db_path}")
        self.engine = create_engine(f"sqlite:///{db_path}", echo=False)
        self.Session = sessionmaker(bind=self.engine)
        Base.metadata.create_all(self.engine)

        self.session = self._get_session()
        logger.info(f"Database initialized at {db_path}")

    def _get_session(self) -> Session:
        return self.Session()

    @staticmethod
    def safe_load(json_str: str | None) -> list:
        return json.loads(json_str) if json_str else []

    def get_database(self):
        """Database dependency for FastAPI"""
        db = self._get_session()
        try:
            yield db
        finally:
            db.close()

    def get_user_request_history(self, user_id: int, limit: int = 50) -> list[dict]:
            """
            Get recent requests for a specific user (FastAPI history endpoint).
            Joins through the link table.
            """
            session = self._get_session()
            try:
                stmt = (
                    select(UserRequest)
                    .join(UserRequestLink)
                    .where(UserRequestLink.user_id == user_id)
                    .order_by(UserRequest.timestamp.desc())
                    .limit(limit)
                )
                logs = session.execute(stmt).scalars().all()

                return [
                    {
                        "id": log.id,
                        "source": log.source,
                        "query": log.query,
                        "data": json.loads(log.data) if log.data else None, # type: ignore
                        "timestamp": log.timestamp
                    }
                    for log in logs
                ]
            except Exception as e:
                logger.warning(f"Failed to fetch user history: {e}")
                return []
            finally:
                session.close()

    def save_request(self, source: str, query: str, data: str, user_id: int | None = None ,**kwargs: Any) -> None:
        """
        Save request with clean query and full params in cache key.
        for linking the users to user_request table we need user_id parameter.
        """
        session = self._get_session()
        try:
            current_timestamp = int(datetime.now().timestamp())

            if user_id is not None:
                user_exists = session.execute(
                    select(User.id).where(User.id == user_id)
                ).scalar_one_or_none()
                if not user_exists:
                    logger.warning(f"save_request called with non-existent user_id={user_id}, skipping link")
                    user_id = None

            # Save clean user request (upsert on source + query)
            request = UserRequest(
                source=source, query=query, data=data, timestamp=current_timestamp
            )
            session.add(request)
            session.flush()

            if user_id is not None:
                link = UserRequestLink(
                    user_id=user_id,
                    request_id=request.id
                )
                session.add(link)

            # Save full cache key
            cache_key_str = self._build_cache_key(source, query, **kwargs)
            cache_entry = CacheKey(
                cache_key=cache_key_str,
                source=source,
                user_query=query,
                datainfo=json.dumps(kwargs) if kwargs else None,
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

    def get_scraped_page_with_summary(self, url: str) -> dict[str, Any] | None:
        session = self._get_session()
        try:
            stmt = select(ScrapedPage).options(joinedload(ScrapedPage.summary)).where(ScrapedPage.url == url)
            page = session.execute(stmt).scalars().first()
            if not page:
                return None
            result = {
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

            if page.summary:
                result["summary"] = {
                    "summarize_markdown": page.summary.summarize_markdown,
                    "key_points": json.loads(page.summary.key_points) if page.summary.key_points else []
                }
            else:
                result["summary"] = None
            return result
        except Exception as e:
            logger.warning(f"Failed to retrieve scraped page: {e}")
            return None
        finally:
            session.close()

    def save_summary(
        self,
        url: str,
        summarize_markdown: str | None,
        key_points: list[str] | str | None = None
    ) -> bool:
        """
        Save or update AI-generated summary for a scraped page identified by URL.

        - Finds the corresponding ScrapedPage by URL
        - Creates or updates the linked Summarize record
        - Stores key_points as JSON string if it's a list

        Returns True if successfully saved/updated, False if page not found or error.
        """
        session = self._get_session()
        try:
            # Find the ScrapedPage by URL
            stmt = select(ScrapedPage).where(ScrapedPage.url == url)
            scraped_page = session.execute(stmt).scalars().first()

            if not scraped_page:
                logger.warning(f"Cannot save summary: No ScrapedPage found for URL {url}")
                return False

            # Prepare key_points as JSON string
            if isinstance(key_points, list):
                key_points_json = json.dumps(key_points, ensure_ascii=False)
            elif isinstance(key_points, str):
                key_points_json = key_points
            else:
                key_points_json = None

            # Create or update the summary record
            # Using merge (upsert) based on scraped_page_id
            current_timestamp = int(datetime.now().timestamp())
            summary = Summarize(
                scraped_page_id=scraped_page.id,
                summarize_markdown=summarize_markdown,
                key_points=key_points_json,
                timestamp=current_timestamp
            )

            session.merge(summary)
            session.commit()

            logger.debug(f"Summary saved/updated for URL: {url} (scraped_page_id={scraped_page.id})")
            return True

        except Exception as e:
            session.rollback()
            logger.error(f"Failed to save summary for {url}: {str(e)}", exc_info=True)
            return False
        finally:
            session.close()

    def get_summary(self, url: str) -> dict[str, Any] | None:
        """
        Retrieve the AI summary for a given URL.

        Returns a dict with:
        {
            "summarize_markdown": str | None,
            "key_points": list[str] | None
        }

        Returns None if no summary exists or page not found.
        """
        session = self._get_session()
        try:
            # Join to get summary via URL
            stmt = select(ScrapedPage).where(ScrapedPage.url == url)
            scraped_entry = session.execute(stmt).scalars().first()

            stmt = (
                select(Summarize)
                .join(ScrapedPage, Summarize.scraped_page_id == ScrapedPage.id)
                .where(ScrapedPage.url == url)
            )
            summary_entry = session.execute(stmt).scalars().first()

            if not summary_entry:
                if scraped_entry:
                    return {
                        "source_markdown": scraped_entry.markdown_content, #type: ignore
                        "summarize_markdown": None,
                        "key_points": None,
                        "timestamp": int(datetime.now().timestamp())
                    }
                return None

            # Parse key_points back to list if possible
            key_points = None
            if summary_entry.key_points: # type: ignore
                try:
                    key_points = json.loads(summary_entry.key_points) # type: ignore
                except json.JSONDecodeError:
                    logger.warning(f"Invalid JSON in key_points for URL {url}")
                    key_points = [summary_entry.key_points]  # fallback to single string as list

            return {
                "source_markdown": scraped_entry.markdown_content if scraped_entry else None, #type: ignore
                "summarize_markdown": summary_entry.summarize_markdown,
                "key_points": key_points,
                "timestamp": summary_entry.timestamp
            }

        except Exception as e:
            logger.warning(f"Failed to retrieve summary for {url}: {str(e)}")
            return None
        finally:
            session.close()

    def save_dictionary_entry(
        self,
        word: str,
        phonetics: list[dict] | None = None,
        meanings: list[dict] | None = None,
        nouns: list[dict] | None = None,
        verbs: list[dict] | None = None,
        adjectives: list[dict] | None = None,
        adverbs: list[dict] | None = None,
        other_meanings: list[dict] | None = None,
        source_url: str | None = None,
        license_info: dict | None = None,
    ) -> bool:
        """
        Save or update a dictionary entry.
        Returns True if saved successfully.
        """
        session = self._get_session()
        try:
            current_timestamp = int(datetime.now().timestamp())

            entry = Dictionary(
                word=word.lower(),
                phonetics=json.dumps(phonetics) if phonetics else None,
                meanings=json.dumps(meanings) if meanings else None,
                nouns=json.dumps(nouns) if nouns else None,
                verbs=json.dumps(verbs) if verbs else None,
                adjectives=json.dumps(adjectives) if adjectives else None,
                adverbs=json.dumps(adverbs) if adverbs else None,
                other_meanings=json.dumps(other_meanings) if other_meanings else None,
                source_url=source_url,
                license=json.dumps(license_info) if license_info else None,
                timestamp=current_timestamp,
            )

            session.merge(entry)
            session.commit()
            logger.debug(f"Saved dictionary entry for word: {word}")
            return True

        except IntegrityError:
            session.rollback()
            logger.warning(f"Duplicate or integrity error for word: {word}")
            return False
        except Exception as e:
            session.rollback()
            logger.error(f"Failed to save dictionary entry '{word}': {e}")
            raise
        finally:
            session.close()

    def get_dictionary_entry(self, word: str) -> dict[str, Any] | None:
        """
        Retrieve dictionary entry for a given word.
        Returns dict with all fields or None if not found.
        """
        session = self._get_session()
        try:
            stmt = select(Dictionary).where(Dictionary.word == word.lower())
            entry = session.execute(stmt).scalars().first()

            if not entry:
                return None

            return {
                "word": entry.word,
                "phonetics": self.safe_load(entry.phonetics), #type: ignore
                "meanings": self.safe_load(entry.meanings), #type: ignore
                "nouns": self.safe_load(entry.nouns), #type: ignore
                "verbs": self.safe_load(entry.verbs), #type: ignore
                "adjectives": self.safe_load(entry.adjectives), #type: ignore
                "adverbs": self.safe_load(entry.adverbs), #type: ignore
                "other_meanings": self.safe_load(entry.other_meanings), #type: ignore
                "source_url": entry.source_url,
                "license": json.loads(entry.license) if entry.license else None, #type: ignore
                "timestamp": entry.timestamp,
            }

        except Exception as e:
            logger.warning(f"Failed to retrieve dictionary entry '{word}': {e}")
            return None
        finally:
            session.close()

    # helper methods
    def has_summary(self, url: str) -> bool:
            """Check if a summary already exists for this URL."""
            session = self._get_session()
            try:
                stmt = (
                    select(func.count())
                    .select_from(Summarize)
                    .join(ScrapedPage)
                    .where(ScrapedPage.url == url)
                )
                count = session.execute(stmt).scalar()
                return bool(count)
            except Exception:
                return False
            finally:
                session.close()

    def delete_summary(self, url: str) -> bool:
        """Delete the summary for a given URL (if exists)."""
        session = self._get_session()
        try:
            stmt = (
                delete(Summarize)
                .where(Summarize.scraped_page_id == ScrapedPage.id)
                .where(ScrapedPage.url == url)
            )
            result = session.execute(stmt)
            deleted = result.rowcount > 0
            session.commit()
            if deleted:
                logger.info(f"Summary deleted for URL: {url}")
            return deleted
        except Exception as e:
            session.rollback()
            logger.error(f"Failed to delete summary for {url}: {str(e)}")
            return False
        finally:
            session.close()

    def dictionary_word_exists(self, word: str) -> bool:
        """Check if a word already exists in the dictionary table."""
        session = self._get_session()
        try:
            stmt = select(func.count()).select_from(Dictionary).where(Dictionary.word == word.lower())
            count = session.execute(stmt).scalar()
            return count > 0 if count else False
        except Exception:
            return False
        finally:
            session.close()

    def clear_dictionary_cache(self, word: str | None = None) -> int:
        """
        Clear dictionary cache entries.
        If word is provided, only that entry is deleted.
        Returns number of deleted rows.
        """
        session = self._get_session()
        try:
            if word:
                stmt = Dictionary.__table__.delete().where(Dictionary.word == word.lower())
            else:
                stmt = Dictionary.__table__.delete()

            deleted = session.execute(stmt).rowcount
            session.commit()
            logger.info(f"Cleared {deleted} dictionary entries")
            return deleted

        except Exception as e:
            session.rollback()
            logger.error(f"Failed to clear dictionary cache: {e}")
            raise
        finally:
            session.close()

    def page_exists(self, url: str) -> bool:
        session = self._get_session()
        try:
            stmt = select(func.count()).select_from(ScrapedPage).where(ScrapedPage.url == url)
            count = session.execute(stmt).scalar()
            return count > 0 if count else False
        except Exception:
            return False
        finally:
            session.close()

    def vacuum(self) -> None:
        """Run VACUUM and ANALYZE."""
        try:
            with self.engine.connect() as conn:
                conn.execute(text("VACUUM"))
                conn.execute(text("ANALYZE"))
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
            stats["dictionary_entries_count"] = session.execute(
                select(func.count()).select_from(Dictionary)
            ).scalar()
            # Approximate DB size
            page_count = session.execute(text("PRAGMA page_count")).scalar()
            page_size = session.execute(text("PRAGMA page_size")).scalar()
            stats["db_size_bytes"] = (page_count or 0) * (page_size or 0)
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

manager = SQLiteManager()
get_db = manager.get_database
