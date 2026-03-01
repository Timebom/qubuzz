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
from datetime import datetime, timedelta
from typing import Any

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from seri_db import SQLiteManager
from seri_scraper.robots import can_fetch
from seri_utils.config import SettingsConfig
from seri_utils.constant import (
    _HTTP_400_BAD_REQUEST_ERROR,
    _HTTP_403_FORBIDDEN_ERROR,
    _HTTP_404_NOT_FOUND_ERROR,
    _MAX_RESULT_LIMIT,
    _YOUTUBE_VIDEO_ID_LENGTH,
)
from seri_utils.error import APIQuotaExceeded, DatabaseError, ScraperException
from seri_utils.models import SearchData

logger = logging.getLogger(__name__)

YOUTUBE_CATEGORIES = {
    "books": "/m/0bzvm2",  # Books & Literature
    "entertainment": "/m/02jhs",  # Entertainment
    "games": "/m/0bzvm2",  # Gaming (placeholder)
    "history": "/m/03glg",  # History
    "other": None,
}

# Commonly requested parts for videos and channels
VIDEO_PARTS = ["snippet", "contentDetails", "statistics", "status", "player", "topicDetails"]
CHANNEL_PARTS = ["snippet", "contentDetails", "statistics", "brandingSettings", "status"]


class YouTubeSearch:
    """
    Official YouTube Data API v3 wrapper with caching and pagination.
    Uses API key (developerKey) as per search.list/videos.list docs.

    Features:
        - Video search with category filtering
        - Pagination support
        - Infobox metadata retrieval
        - Statistics extraction
        - Automatic caching with TTL
        - Quota exceeded handling
    """

    def __init__(
        self,
        api_key: str | None = None,
        config: SettingsConfig | None = None,
        db: SQLiteManager | None = None,
    ) -> None:
        """
        Initialize YouTube API client.

        Args:
            api_key: YouTube Data API key (optional, uses config if not provided)
            config: SettingsConfig instance
            db: SQLiteManager instance (optional)
        """
        self.config = config or SettingsConfig()
        self.api_key: str | None = api_key or self.config.youtube_api_key

        if not self.api_key:
            logger.warning(
                "YouTube API key missing – search disabled. Use web search + crawl fallback."
            )
            self.youtube = None
        else:
            try:
                # API-key based client (no ADC)
                self.youtube = build(
                    serviceName="youtube",
                    version="v3",
                    developerKey=self.api_key,
                )
            except Exception as e:
                logger.error(f"YouTube API init failed: {e}")
                self.youtube = None
        try:
            self.db = db or SQLiteManager()
        except Exception as e:
            raise DatabaseError(f"Failed to initialize database: {e}") from e

        self._check_robots()

    def _check_robots(self) -> None:
        if not can_fetch("https://en.wikipedia.org", user_agent=self.config.user_agent):
            logger.warning("Wikipedia blocked by robots.txt – proceeding (API calls are allowed)")

    def _is_cache_valid(self, query: str, **kwargs) -> bool:
        """
        Check if cache is valid for given query.

        Args:
            query: Raw user query (e.g., "machine learning tutorials")
            **kwargs: Additional params (kind, category, limit, etc.)
        """
        try:
            cached_data = self.db.get_request("youtube", query, **kwargs)
            if not cached_data:
                return False

            data = json.loads(cached_data)
            cached_at_str = data.get("cached_at")

            if not cached_at_str:
                return False

            cached_at = datetime.fromisoformat(cached_at_str)
            is_valid = (datetime.now() - cached_at) < timedelta(hours=self.config.cache_ttl_hours)

            if is_valid:
                logger.debug(f"Cache HIT: {query[:50]}")
            else:
                logger.debug(f"Cache EXPIRED: {query[:50]}")

            return is_valid

        except Exception as e:
            logger.debug(f"Cache check error: {e}")
            return False

    def _cache_get(self, query: str, **kwargs) -> dict[str, Any] | None:
        """
        Get cached data for query.

        Args:
            query: Raw user query
            **kwargs: Additional params for cache key

        Returns:
            Parsed dict or None
        """
        try:
            cached_data = self.db.get_request("youtube", query, **kwargs)
            if cached_data:
                return json.loads(cached_data)
            return None
        except Exception as e:
            logger.debug(f"Cache retrieval error: {e}")
            return None

    def _cache_save(self, query: str, data: dict[str, Any], user_id: int | None = None, **kwargs) -> None:
        """
        Save data to cache.

        Args:
            query: Raw user query
            data: Data to cache
            **kwargs: Additional params for cache key
        """
        try:
            # Add timestamp to data
            data["cached_at"] = datetime.now().isoformat()

            # SQLiteManager will auto-generate cache_key internally
            self.db.save_request("youtube", query, json.dumps(data), user_id=user_id, **kwargs)
            logger.debug(f"Cached: {query[:50]}")

        except Exception as e:
            logger.warning(f"Failed to save cache: {e}")

    def search(
        self,
        search_data: SearchData,
        page_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Search videos using YouTube Data API search.list endpoint.

        Args:
            search_data: SearchData(
                query: Raw search query (e.g., "machine learning tutorials")
                category: Category filter ("books", "entertainment", "games", "history", "other")
                max_results: Max results per page (1-50, default from config)
                user_id: Whether to store a perticular request to the affiliated user.
            )
            page_token: Pagination token from previous response

        Returns:
            {
                "items": [
                    { "url": ..., "title": ..., "snippet": ..., "id": {...}, "raw": {...} },
                    ...
                ],
                "nextPageToken": "..." or None
            }

        Raises:
            ValueError: If query is empty or max_results is out of range.
            ScraperException: For API errors or request failures.
            APIQuotaExceeded: When quota is exceeded or key is invalid.

        Example:
            >>> yt = YouTubeScraper(api_key="YOUR_KEY")
            >>> results = yt.search(SearchData("python tutorials", max_results=10))
            >>> print(f"Found {len(results['items'])} videos")
        """
        if not isinstance(search_data.query, str) or not search_data.query.strip():
            raise ValueError("query must be a non-empty string")

        if (
            not isinstance(search_data.max_results, int)
            or search_data.max_results <= 0
            or search_data.max_results > _MAX_RESULT_LIMIT
        ):
            raise ValueError("max_results must be an integer between 1 and 50")

        # Cache parameters (SQLiteManager handles key generation)
        cache_params = {
            "kind": "search",
            "category": search_data.category,
            "limit": search_data.max_results,
            "page_token": page_token or "",
        }

        # Check cache with RAW query
        if self._is_cache_valid(search_data.query, **cache_params):
            cached = self._cache_get(search_data.query, **cache_params)
            if cached:
                logger.info(f"[CACHE] YouTube: '{search_data.query}'")
                return cached.get("results", {"items": [], "nextPageToken": None})

        if not self.youtube:
            logger.info("YouTube API unavailable – skipping search.")
            return {"items": [], "nextPageToken": None}

        try:
            request = self.youtube.search().list(
                q=search_data.query,
                type="video",
                part="id,snippet",
                maxResults=search_data.max_results,
                pageToken=page_token,
                topicId=YOUTUBE_CATEGORIES.get(search_data.category.lower()),
            )
            response = request.execute()

            items: list[dict[str, Any]] = []
            for item in response.get("items", []):
                try:
                    vid = item.get("id", {}).get("videoId")
                    if not vid:
                        logger.debug("Skipping item without videoId")
                        continue

                    url = f"https://www.youtube.com/watch?v={vid}"
                    title = item.get("snippet", {}).get("title", "")
                    desc = item.get("snippet", {}).get("description", "")

                    items.append(
                        {
                            "url": url,
                            "title": title,
                            "snippet": desc,
                            "id": {"videoId": vid},
                            "raw": item,
                        }
                    )
                except (KeyError, TypeError) as e:
                    logger.debug(f"Skipping malformed search result: {e}")
                    continue

            result = {
                "items": items,
                "nextPageToken": response.get("nextPageToken"),
            }

            self._cache_save(search_data.query, {"results": result}, user_id=search_data.user_id, **cache_params)
            logger.info(f"YouTube search returned {len(items)} results for: '{search_data.query}'")
            return result

        except HttpError as e:
            status = getattr(e.resp, "status", None)
            reason = getattr(e, "reason", "Unknown")

            if status == _HTTP_403_FORBIDDEN_ERROR:
                # Could be quota exceeded OR permissions issue
                error_details = getattr(e, "error_details", [])
                is_quota = any("quota" in str(detail).lower() for detail in error_details)

                if is_quota or "quota" in reason.lower():
                    logger.error("YouTube API quota exceeded")
                    raise APIQuotaExceeded("YouTube API quota exceeded") from e
                else:
                    logger.error(f"YouTube API permission denied: {reason}")
                    raise APIQuotaExceeded(
                        f"YouTube API key invalid or permission denied: {reason}"
                    ) from e

            elif status == _HTTP_400_BAD_REQUEST_ERROR:
                logger.error(f"YouTube API invalid request: {e}")
                raise ScraperException(f"YouTube API invalid request: {e}") from e
            elif status == _HTTP_404_NOT_FOUND_ERROR:
                logger.error(f"YouTube API endpoint not found: {e}")
                raise ScraperException(f"YouTube API endpoint not found: {e}") from e
            else:
                logger.error(f"YouTube API error ({status}): {e}")
                raise ScraperException(f"YouTube API error ({status}): {e}") from e

        except Exception as e:
            logger.error(f"YouTube search failed: {e}")
            raise ScraperException(f"YouTube search failed: {e}") from e

    def search_all(self, query: str, max_total: int = 20, user_id: int | None = None) -> list[dict[str, Any]]:
        """
        Fetch up to max_total search results by following nextPageToken.

        Args:
            query: Search query string
            max_total: Maximum total results to fetch
            user_id: Whether to store a perticular request to the affiliated user.

        Returns:
            List of video result dicts

        Example:
            >>> yt = YouTubeScraper(api_key="YOUR_KEY")
            >>> all_results = yt.search_all("python tutorials", max_total=50)
        """
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")

        if not isinstance(max_total, int) or max_total <= 0:
            raise ValueError("max_total must be a positive integer")

        all_items: list[dict[str, Any]] = []
        page_token: str | None = None
        fetched = 0

        while fetched < max_total:
            try:
                resp = self.search(
                    SearchData(query=query, max_results=min(50, max_total - fetched), user_id=user_id),
                    page_token=page_token,
                )
            except APIQuotaExceeded:
                logger.error("YouTube search_all stopped: quota exceeded")
                break
            except ScraperException as e:
                logger.error(f"YouTube search_all failed: {e}")
                break

            items = resp.get("items", [])
            if not items:
                logger.debug("No more results from YouTube")
                break

            all_items.extend(items)
            fetched += len(items)
            page_token = resp.get("nextPageToken")

            if not page_token or fetched >= max_total:
                break

        logger.info(f"YouTube search_all fetched {len(all_items)} total results")
        return all_items[:max_total]

    def get_infobox(self, video_id: str, user_id: int | None) -> dict[str, Any] | None:
        """
        Get structured metadata for a video using videos.list.
        Returns a normalized dict, not the raw API response.

        Args:
            video_id: YouTube video ID
            user_id: Whether to store a perticular request to the affiliated user.

        Returns:
            Infobox dict or None if video not found

        Example:
            >>> yt = YouTubeScraper(api_key="YOUR_KEY")
            >>> info = yt.get_infobox("dQw4w9WgXcQ")
            >>> print(info['title'], info['views'])
        """
        if not video_id or not isinstance(video_id, str):
            logger.warning("Invalid video_id provided to get_infobox")
            return None

        # Cache parameters (use video_id as query)
        cache_params = {"kind": "infobox"}

        # Check cache with video_id as query
        if self._is_cache_valid(video_id, **cache_params):
            cached = self._cache_get(video_id, **cache_params)
            if cached:
                logger.info(f"[CACHE] YouTube infobox: {video_id}")
                return cached.get("infobox")

        if not self.youtube:
            logger.debug("YouTube API unavailable for infobox")
            return None

        try:
            resp = (
                self.youtube.videos()
                .list(
                    id=video_id,
                    part="snippet,statistics,contentDetails",
                )
                .execute()
            )

            items = resp.get("items", [])
            if not items:
                logger.debug(f"Video not found: {video_id}")
                return None

            item = items[0]

            # Safe extraction with defaults
            snippet = item.get("snippet", {})
            statistics = item.get("statistics", {})
            content_details = item.get("contentDetails", {})

            infobox = {
                "video_id": video_id,
                "title": snippet.get("title", ""),
                "description": snippet.get("description", "")[:500],
                "channel": snippet.get("channelTitle", ""),
                "published_at": snippet.get("publishedAt", ""),
                "duration": content_details.get("duration", ""),
                "views": int(statistics.get("viewCount", 0)),
                "likes": int(statistics.get("likeCount", 0)),
                "comments": int(statistics.get("commentCount", 0)),
            }

            # Save to cache with video_id as query
            self._cache_save(video_id, {"infobox": infobox}, user_id=user_id, **cache_params)
            return infobox

        except HttpError as e:
            status = getattr(e.resp, "status", None)
            if status == _HTTP_403_FORBIDDEN_ERROR:
                logger.error(f"YouTube API permission denied for video {video_id}")
            elif status == _HTTP_404_NOT_FOUND_ERROR:
                logger.debug(f"Video not found: {video_id}")
            else:
                logger.error(f"YouTube infobox failed ({status}): {e}")
            return None
        except (KeyError, IndexError, ValueError, TypeError) as e:
            logger.error(f"YouTube infobox data extraction failed for {video_id}: {e}")
            return None
        except Exception as e:
            logger.error(f"YouTube infobox failed for {video_id}: {e}")
            return None

    def extract_properties(self, video_id: str, properties: list[str], user_id: int | None = None) -> dict[str, Any]:
        """
        Extract specific statistics properties (e.g. ['viewCount', 'likeCount']).

        Args:
            video_id: YouTube video ID
            properties: List of property names to extract
            user_id: Whether to store a perticular request to the affiliated user.

        Returns:
            Dict with requested properties and their values

        Example:
            >>> yt = YouTubeScraper(api_key="YOUR_KEY")
            >>> stats = yt.extract_properties("dQw4w9WgXcQ", ["viewCount", "likeCount"])
            >>> print(stats)
        """
        if not video_id or not isinstance(video_id, str):
            logger.warning("Invalid video_id provided to extract_properties")
            return {}

        if not properties:
            return {}

        # Cache parameters (use video_id as query, properties in params)
        cache_params = {
            "kind": "properties",
            "properties": "|".join(sorted(properties)),  # Sort for consistent cache keys
        }

        # Check cache with video_id as query
        if self._is_cache_valid(video_id, **cache_params):
            cached = self._cache_get(video_id, **cache_params)
            if cached:
                logger.info(f"[CACHE] YouTube properties: {video_id}")
                return cached.get("properties", {})

        if not self.youtube:
            logger.debug("YouTube API unavailable for properties")
            return {}

        try:
            resp = (
                self.youtube.videos()
                .list(
                    id=video_id,
                    part="statistics",
                )
                .execute()
            )

            items = resp.get("items", [])
            if not items:
                logger.debug(f"Video not found for properties: {video_id}")
                return {}

            stats = items[0].get("statistics", {})
            result = {p: stats.get(p) for p in properties if p in stats}

            # Save to cache with video_id as query
            self._cache_save(video_id, {"properties": result}, user_id=user_id, **cache_params)
            return result

        except HttpError as e:
            status = getattr(e.resp, "status", None)
            logger.error(f"YouTube stats fetch failed ({status}): {e}")
            return {}
        except (KeyError, IndexError) as e:
            logger.error(f"YouTube stats extraction failed for {video_id}: {e}")
            return {}
        except Exception as e:
            logger.error(f"YouTube stats fetch failed for {video_id}: {e}")
            return {}

    def get_video_details(
        self,
        video_id: str,
        parts: list[str] | None = None,
        user_id: int | None = None
    ) -> dict[str, Any] | None:
        """
        Retrieve detailed information about a YouTube video.

        Args:
            video_id: YouTube video ID (11 characters)
            parts: List of parts to request (subset of VIDEO_PARTS).
                   If None, fetches commonly used parts.
            user_id: Whether to store a perticular request to the affiliated user.

        Returns:
            Normalized video details dictionary or None if not found/error

        Raises:
            ScraperException: On general API failures
            APIQuotaExceeded: On quota/permission issues

        Example:
            >>> yt.get_video_details("dQw4w9WgXcQ", parts=["snippet", "statistics"])
        """
        if (
            not video_id
            or not isinstance(video_id, str)
            or len(video_id) != _YOUTUBE_VIDEO_ID_LENGTH
        ):
            logger.warning(f"Invalid video_id format: {video_id}")
            return None

        # Default to useful parts if not specified
        if parts is None:
            parts = ["snippet", "contentDetails", "statistics"]

        # Normalize and validate parts
        requested_parts = [p for p in parts if p in VIDEO_PARTS]
        if not requested_parts:
            logger.warning("No valid video parts requested")
            return None

        part_str = ",".join(requested_parts)

        cache_params = {
            "kind": "video_details",
            "parts": part_str,
        }

        if self._is_cache_valid(video_id, **cache_params):
            cached = self._cache_get(video_id, **cache_params)
            if cached:
                logger.info(f"[CACHE] YouTube video details: {video_id}")
                return cached.get("details")

        if not self.youtube:
            logger.debug("YouTube API unavailable for video details")
            return None

        try:
            response = (
                self.youtube.videos()
                .list(
                    id=video_id,
                    part=part_str,
                )
                .execute()
            )

            items = response.get("items", [])
            if not items:
                logger.debug(f"Video not found: {video_id}")
                return None

            video = items[0]

            # Build normalized result
            details: dict[str, Any] = {"video_id": video_id}

            if "snippet" in video:
                snip = video["snippet"]
                details.update(
                    {
                        "title": snip.get("title", ""),
                        "description": snip.get("description", ""),
                        "channel_id": snip.get("channelId", ""),
                        "channel_title": snip.get("channelTitle", ""),
                        "published_at": snip.get("publishedAt", ""),
                        "tags": snip.get("tags", []),
                        "category_id": snip.get("categoryId", ""),
                        "live_broadcast_content": snip.get("liveBroadcastContent", "none"),
                    }
                )

            if "contentDetails" in video:
                cd = video["contentDetails"]
                details.update(
                    {
                        "duration": cd.get("duration", ""),
                        "dimension": cd.get("dimension", ""),
                        "definition": cd.get("definition", ""),
                        "caption": cd.get("caption", "false") == "true",
                        "licensed_content": cd.get("licensedContent", False),
                    }
                )

            if "statistics" in video:
                stats = video["statistics"]
                details.update(
                    {
                        "view_count": int(stats.get("viewCount", 0)),
                        "like_count": int(stats.get("likeCount", 0)),
                        "comment_count": int(stats.get("commentCount", 0)),
                        "favorite_count": int(stats.get("favoriteCount", 0)),
                    }
                )

            if "status" in video:
                status = video["status"]
                details["privacy_status"] = status.get("privacyStatus", "unlisted")

            self._cache_save(video_id, {"details": details}, user_id=user_id, **cache_params)
            logger.info(f"YouTube video details fetched: {video_id}")
            return details

        except HttpError as e:
            status = getattr(e.resp, "status", None)
            if (
                status in (_HTTP_403_FORBIDDEN_ERROR, _HTTP_400_BAD_REQUEST_ERROR)
                and "quota" in str(e).lower()
            ):
                raise APIQuotaExceeded("YouTube API quota exceeded") from e
            logger.error(f"YouTube video details failed ({status}): {e}")
            raise ScraperException(f"YouTube video details failed: {e}") from e

        except Exception as e:
            logger.error(f"YouTube video details error for {video_id}: {e}")
            raise ScraperException(f"YouTube video details error: {e}") from e

    def get_channel_info(
        self,
        channel_id: str | None = None,
        for_username: str | None = None,
        parts: list[str] | None = None,
        user_id: int | None = None
    ) -> dict[str, Any] | None:
        """
        Retrieve information about a YouTube channel.

        Provide either channel_id or for_username (not both).

        Args:
            channel_id: YouTube channel ID (starts with UC...)
            for_username: YouTube username/handle (@handle or legacy username)
            parts: List of parts to request (subset of CHANNEL_PARTS).
                   If None, fetches commonly used parts.
            user_id: Whether to store a perticular request to the affiliated user.

        Returns:
            Normalized channel info dictionary or None if not found/error

        Example:
            >>> yt.get_channel_info(for_username="MrBeast")
            >>> yt.get_channel_info(channel_id="UCX6OQ3DkcsbYNE6H8uQQuVA")
        """
        if bool(channel_id) == bool(for_username):
            raise ValueError("Exactly one of channel_id or for_username must be provided")

        identifier = channel_id if channel_id else for_username
        cache_key = f"channel:{identifier}"

        if parts is None:
            parts = ["snippet", "statistics", "brandingSettings"]

        requested_parts = [p for p in parts if p in CHANNEL_PARTS]
        if not requested_parts:
            logger.warning("No valid channel parts requested")
            return None

        part_str = ",".join(requested_parts)

        cache_params = {
            "kind": "channel_info",
            "parts": part_str,
        }

        if self._is_cache_valid(cache_key, **cache_params):
            cached = self._cache_get(cache_key, **cache_params)
            if cached:
                logger.info(f"[CACHE] YouTube channel info: {identifier}")
                return cached.get("channel")

        if not self.youtube:
            logger.debug("YouTube API unavailable for channel info")
            return None

        try:
            request_kwargs = {"part": part_str}

            if channel_id:
                request_kwargs["id"] = channel_id
            else:
                request_kwargs["forUsername"] = for_username if for_username else ""

            response = self.youtube.channels().list(**request_kwargs).execute()

            items = response.get("items", [])
            if not items:
                logger.debug(f"Channel not found: {identifier}")
                return None

            channel = items[0]

            info: dict[str, Any] = {
                "channel_id": channel.get("id", ""),
                "title": "",
                "description": "",
                "custom_url": "",
                "published_at": "",
                "subscriber_count": 0,
                "video_count": 0,
                "view_count": 0,
            }

            if "snippet" in channel:
                snip = channel["snippet"]
                info.update(
                    {
                        "title": snip.get("title", ""),
                        "description": snip.get("description", ""),
                        "custom_url": snip.get("customUrl", ""),
                        "published_at": snip.get("publishedAt", ""),
                        "country": snip.get("country", ""),
                        "thumbnails": snip.get("thumbnails", {}),
                    }
                )

            if "statistics" in channel:
                stats = channel["statistics"]
                info.update(
                    {
                        "subscriber_count": int(stats.get("subscriberCount", 0)),
                        "video_count": int(stats.get("videoCount", 0)),
                        "view_count": int(stats.get("viewCount", 0)),
                        "hidden_subscriber_count": stats.get("hiddenSubscriberCount", False),
                    }
                )

            if "brandingSettings" in channel:
                branding = channel["brandingSettings"]
                info["banner"] = branding.get("image", {}).get("bannerExternalUrl", "")

            self._cache_save(cache_key, {"channel": info}, user_id=user_id, **cache_params)
            logger.info(f"YouTube channel info fetched: {identifier}")
            return info

        except HttpError as e:
            status = getattr(e.resp, "status", None)
            if (
                status in (_HTTP_403_FORBIDDEN_ERROR, _HTTP_400_BAD_REQUEST_ERROR)
                and "quota" in str(e).lower()
            ):
                raise APIQuotaExceeded("YouTube API quota exceeded") from e
            logger.error(f"YouTube channel info failed ({status}): {e}")
            raise ScraperException(f"YouTube channel info failed: {e}") from e

        except Exception as e:
            logger.error(f"YouTube channel info error for {identifier}: {e}")
            raise ScraperException(f"YouTube channel info error: {e}") from e

    def search_enriched(
        self,
        search_data: SearchData,
        include_infobox: bool = True,
        include_properties: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Convenience: search + attach infobox/properties as needed.

        Args:
            search_data: SearchData(
                query: Search query
                category: Category filter
                max_results: Max results to return
                user_id: Whether to store a perticular request to the affiliated user.
            )
            include_infobox: Whether to fetch infobox data
            include_properties: List of properties to extract

        Returns:
            List of enriched video result dicts

        Example:
            >>> yt = YouTubeScraper(api_key="YOUR_KEY")
            >>> results = yt.search_enriched(
            ...     search_data = SearchData(
            ...        "python tutorials",
            ...         max_results=5,
            ...         include_infobox=True
            ...     ),
            ...     include_properties=["viewCount", "likeCount"]
            ... )
        """
        try:
            resp = self.search(
                SearchData(
                    query=search_data.query,
                    category=search_data.category,
                    max_results=search_data.max_results,
                    user_id=search_data.user_id
                )
            )
        except (ScraperException, APIQuotaExceeded) as e:
            logger.error(f"YouTube search_enriched failed: {e}")
            return []

        results = resp.get("items", [])
        enriched: list[dict[str, Any]] = []

        for r in results:
            try:
                # Safe video_id extraction
                video_id = None
                if r.get("id", {}).get("videoId"):
                    video_id = r["id"]["videoId"]
                elif r.get("raw", {}).get("id", {}).get("videoId"):
                    video_id = r["raw"]["id"]["videoId"]

                item: dict[str, Any] = {
                    "url": r.get("url", ""),
                    "title": r.get("title", ""),
                    "snippet": r.get("snippet", ""),
                }

                if video_id:
                    if include_infobox:
                        infobox = self.get_infobox(video_id, user_id=search_data.user_id)
                        if infobox:
                            item["infobox"] = infobox

                    if include_properties:
                        props = self.extract_properties(video_id, include_properties, user_id=search_data.user_id)
                        if props:
                            item["properties"] = props
                else:
                    logger.debug(f"No video_id found for result: {r.get('title', 'unknown')}")

                enriched.append(item)

            except Exception as e:
                logger.warning(f"Failed to enrich YouTube result: {e}")
                # Still append basic item without enrichment
                enriched.append(
                    {
                        "url": r.get("url", ""),
                        "title": r.get("title", ""),
                        "snippet": r.get("snippet", ""),
                    }
                )

        return enriched

    def search_shorts(self, searchdata: SearchData, pagetoken: str | None = None) -> dict[str, Any]:
        """Search only for YouTube Shorts (duration < 60 seconds).

        Args:
            searchdata: SearchData with query, category, maxresults, user_id
            pagetoken: Pagination token

        Returns:
            Filtered results dict with items, nextPageToken
        """
        # First get all video results
        resp = self.search(searchdata, pagetoken)
        items = resp.get('items', [])

        # Filter for shorts using duration from contentDetails
        shorts_items = []
        for item in items:
            videoid = item.get('id', {}).get('videoId')
            if videoid:
                details = self.get_video_details(videoid, parts=['contentDetails'], user_id=searchdata.user_id)
                duration = details.get('duration', '') if details else ''
                # Parse PTXmYnZs -> total seconds <60 for shorts
                if self._is_short_duration(duration):
                    shorts_items.append(item)

        return {'items': shorts_items, 'nextPageToken': resp.get('nextPageToken')}

    def search_videos(self, searchdata: SearchData, pagetoken: str | None = None) -> dict[str, Any]:
        """Search only for regular YouTube videos (duration >= 60 seconds, excluding shorts).

        Args:
            searchdata: SearchData with query, category, maxresults, user_id
            pagetoken: Pagination token

        Returns:
            Filtered results dict with items, nextPageToken
        """
        # First get all video results
        resp = self.search(searchdata, pagetoken)
        items = resp.get('items', [])

        # Filter for regular videos (not shorts)
        video_items = []
        for item in items:
            videoid = item.get('id', {}).get('videoId')
            if videoid:
                details = self.get_video_details(videoid, parts=['contentDetails'], user_id=searchdata.user_id)
                duration = details.get('duration', '') if details else ''
                # Parse PTXmYnZs -> total seconds >=60
                if not self._is_short_duration(duration):
                    video_items.append(item)

        return {'items': video_items, 'nextPageToken': resp.get('nextPageToken')}

    def _is_short_duration(self, duration: str) -> bool:
        """Helper: Check if ISO 8601 duration is <60 seconds (Shorts).

        Args:
            duration: e.g., 'PT1M30S', 'PT45S'

        Returns:
            True if short (<60s)
        """
        import re
        seconds = 0
        # Parse PT1H2M30S -> total seconds
        if 'H' in duration:
            result = re.search(r'PT(\d+)H', duration)
            hours = int(result.group(1) if result else 0)
            seconds += hours * 3600
        if 'M' in duration:
            result = re.search(r'(?<!H)(\d+)M', duration)
            mins = int(result.group(1) if result else 0)
            seconds += mins * 60
        if 'S' in duration:
            result = re.search(r'(\d+)S', duration)
            secs = int(result.group(1) if result else 0)
            seconds += secs
        return seconds < 60 if seconds != 0 else False
