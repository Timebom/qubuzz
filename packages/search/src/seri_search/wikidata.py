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

"""
Robust Wikidata SPARQL + MediaWiki API wrapper.

Category-aware search (books, entertainment, games, history, other) with structured
infobox/property enrichment. No direct Wikipedia content fetching - that belongs
in WikipediaScraper or WebScraper.
"""
import json
import logging
import os
import re
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote

import requests
from seri_db import SQLiteManager
from seri_scraper.core import WebScraper
from seri_scraper.robots import can_fetch
from seri_utils.config import SettingsConfig
from seri_utils.constant import (
    _HTTP_404_NOT_FOUND_ERROR,
    _HTTP_429_TOO_MANY_REQUEST_ERROR,
    _HTTP_500_INTERNAL_SERVER_ERROR,
    _MAX_RESULT_LIMIT,
)
from seri_utils.error import (
    APIQuotaExceeded,
    DatabaseError,
    NetworkError,
    ParsingError,
    ScraperException,
)

logger = logging.getLogger(__name__)

WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"


class WikidataSearch:
    """
    High-performance Wikidata client using SPARQL + wbgetentities/wbgetclaims.
    Fully cached, rate-limit aware, and category-boosted.
    """

    # Your current list is great. Make it future-proof:
    COMMON_TYPES = """
    wd:Q35120   # entity
    wd:Q5       # human
    wd:Q571     # book
    wd:Q11424   # film
    wd:Q15416   # TV series
    wd:Q7889    # video game
    wd:Q6256    # country
    wd:Q515     # city
    wd:Q43229   # organization
    wd:Q386724  # work (book, film, etc.)
    wd:Q16521   # taxon (animals/plants)
    wd:Q523     # star
    wd:Q7187    # gene
    wd:Q11173   # chemical compound
    """

    CATEGORY_QIDS: dict[str, str] = {
        # Core entertainment
        "books": "Q571",  # book
        "novel": "Q8261",  # novel (more specific than book)
        "comic": "Q1004",  # comic book / graphic novel
        "manga": "Q8274",  # manga
        "movies": "Q11424",  # film
        "movie": "Q11424",  # alias
        "tv_show": "Q15416",  # television series
        "tv_series": "Q15416",  # alias
        "anime": "Q1107",  # anime (animated series)
        "documentary": "Q93204",  # documentary film
        "games": "Q7889",  # video game
        "board_game": "Q131436",  # board game
        "card_game": "Q142714",  # collectible card game
        "music_album": "Q482994",  # music album
        "song": "Q7366",  # song / single
        "musician": "Q639669",  # musician (performer)
        "band": "Q215380",  # musical ensemble / band
        # People & biography
        "person": "Q5",  # human (fallback for any person)
        "actor": "Q33999",  # actor
        "director": "Q3455803",  # film director
        "writer": "Q36180",  # writer / author
        "scientist": "Q901",  # scientist
        "politician": "Q82955",  # politician
        "athlete": "Q2066131",  # athlete / sports person
        # Knowledge domains
        "history": "Q309",  # history (discipline)
        "philosophy": "Q5891",  # philosophy
        "science": "Q336",  # science (broad)
        "biology": "Q420",  # biology
        "chemistry": "Q2329",  # chemistry
        "physics": "Q413",  # physics
        "mathematics": "Q395",  # mathematics
        "technology": "Q11016",
        # Places & geography
        "country": "Q6256",  # country
        "city": "Q515",  # city
        "building": "Q41176",  # building
        "museum": "Q33506",  # museum
        "university": "Q3918",  # university
        # Organizations & companies
        "company": "Q783794",  # company
        "software": "Q7397",  # software
        "website": "Q35127",  # website
        "brand": "Q431289",  # brand
        # Fallbacks
        "entertainment": "Q17376908",  # broad entertainment
        "art": "Q735",  # work of art
        "award": "Q618779",  # award
        "event": "Q1656682",  # event (cultural, historical)
        "other": "",
    }

    # MASSIVELY EXPANDED PROPERTY_MAP
    PROPERTY_MAP: dict[str, str] = {
        # Core identifiers
        "P31": "instance_of",
        "P279": "subclass_of",
        # Naming & basics
        "P1476": "title_original",
        "P144": "based_on",
        "P364": "original_language",
        # Publishing / Release
        "P577": "publication_date",
        "P291": "place_of_publication",
        "P123": "publisher",
        "P872": "printed_by",
        "P437": "distribution_format",
        # Creators & contributors
        "P50": "author",
        "P58": "screenwriter",
        "P57": "director",
        "P162": "producer",
        "P86": "composer",
        "P175": "performer",
        "P676": "lyrics_by",
        "P6338": "colorist",
        # Work details
        "P136": "genre",
        "P921": "main_subject",
        "P674": "characters",
        "P840": "narrative_location",
        "P2408": "set_in_era",
        # Physical / Technical
        "P1104": "number_of_pages",
        "P2046": "area",
        "P2048": "height",
        "P2049": "width",
        "P2079": "fabrication_method",
        "P186": "made_from_material",
        # Editions & formats
        "P629": "edition_or_translation_of",
        "P747": "has_edition_or_translation",
        # Media & links
        "P18": "image",
        "P154": "logo_image",
        "P41": "flag_image",
        "P94": "coat_of_arms_image",
        "P242": "locator_map_image",
        "P856": "official_website",
        "P953": "full_work_available_at",
        "P724": "internet_archive_id",
        "P1082": "population",
        "P2044": "elevation_above_sea_level",
        # Ratings & reception
        "P444": "review_score",
        "P345": "imdb_id",
        "P1258": "rotten_tomatoes_id",
        "P358": "metacritic_id",
        "P6949": "goodreads_book_id",
        # Awards & recognition
        "P166": "award_received",
        "P1411": "nominated_for",
        "P1686": "for_work",
        # Series & sequencing
        "P179": "part_of_the_series",
        "P490": "series_ordinal",
        "P1545": "series_ordinal_str",
        # Duration
        "P2047": "duration_minutes",
        "P243": "OCLC_number",
        "P957": "ISBN_10",
        "P958": "ISBN_13",
        "P212": "ISBN_hyphenated",
        # Music-specific
        "P2207": "spotify_track_id",
        "P2205": "spotify_album_id",
        "P272": "musicbrainz_release_id",
        "P434": "musicbrainz_artist_id",
        # Games
        "P400": "platform",
        "P178": "developer",
        "P404": "game_mode",
        "P408": "game_engine",
        # People-specific
        "P19": "place_of_birth",
        "P20": "place_of_death",
        "P27": "country_of_citizenship",
        "P106": "occupation",
        "P569": "date_of_birth",
        "P570": "date_of_death",
        "P119": "place_of_burial",
        # Geography & locations
        "P625": "coordinate_location",
        "P17": "country",
        "P36": "capital",
        "P37": "official_language",
        "P38": "currency",
        # Commons & images
        "P373": "commons_category",
        "P935": "commons_gallery",
        # Social Media
        "P2003": "Instagram",
        "P7085": "TikTok",
        "P3579": "Weibo",
        "P8672": "X",
    }

    def __init__(self, config: SettingsConfig | None = None) -> None:
        """Initialize Wikidata API client."""
        self.config = config or SettingsConfig()
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": self.config.user_agent,
                "Accept": "application/json",
            }
        )
        try:
            self.db = SQLiteManager()
        except Exception as e:
            raise DatabaseError(f"Failed to initialize database: {e}") from e
        self._check_robots()
        self.CATEGORY_QIDS = self._load_category_qids() or self.CATEGORY_QIDS
        self.PROPERTY_MAP = self._load_property_map() or self.PROPERTY_MAP

    def _load_category_qids(self) -> dict[str, str] | None:
        """Load category QIDs from JSON file if exists, else use hardcoded."""
        path = self.config.wikidata_categories_file
        if os.path.exists(path):
            try:
                with open(path, 'r') as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    logger.info(f"Loaded category QIDs from {path}")
                    return data
                else:
                    logger.warning(f"Invalid format in {path}, using default categories")
            except Exception as e:
                logger.warning(f"Failed to load {path}: {e}, using default categories")
        else:
            logger.info("No category JSON file found, using hardcoded categories")

    def _load_property_map(self) -> dict[str, str] | None:
        """Load property map from JSON file if exists, else use hardcoded."""
        path = self.config.wikidata_properties_file
        if os.path.exists(path):
            try:
                with open(path, 'r') as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    logger.info(f"Loaded property map from {path}")
                    return data
                else:
                    logger.warning(f"Invalid format in {path}, using default property map")
            except Exception as e:
                logger.warning(f"Failed to load {path}: {e}, using default property map")
        else:
            logger.info("No property JSON file found, using hardcoded property map")

    def _check_robots(self) -> None:
        """Check robots.txt compliance"""
        if not can_fetch("https://www.wikidata.org", user_agent=self.config.user_agent):
            logger.warning("Wikidata blocked by robots.txt - proceeding (API allowed)")

    @staticmethod
    def suggest_category(query: str) -> str:
        """Very lightweight keyword → category suggestion"""
        q = query.lower()
        if any(k in q for k in ["book", "novel", "author", "isbn", "chapter"]):
            return "novel" if "novel" in q else "books"
        if any(k in q for k in ["film", "movie", "director", "actor", "imdb"]):
            return "movies"
        if any(k in q for k in ["series", "season", "episode", "tv show"]):
            return "tv_show"
        if any(k in q for k in ["game", "videogame", "playstation", "xbox", "nintendo"]):
            return "games"
        if any(k in q for k in ["song", "album", "band", "singer", "spotify"]):
            return "music_album" if "album" in q else "song"
        if any(k in q for k in ["born", "died", "age", "biography"]):
            return "person"
        return "other"

    # CACHING
    def _is_cache_valid(self, query: str, **kwargs) -> bool:
        """
        Check if cache is valid for given query.

        Args:
            query: Raw user query (e.g., "Harry Potter")
            **kwargs: Additional params (kind, category, limit, etc.)
        """
        try:
            cached_data = self.db.get_request("wikidata", query, **kwargs)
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
            cached_data = self.db.get_request("wikidata", query, **kwargs)
            if cached_data:
                return json.loads(cached_data)
            return None
        except Exception as e:
            logger.debug(f"Cache retrieval error: {e}")
            return None

    def _cache_save(self, query: str, data: dict[str, Any], **kwargs) -> None:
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
            self.db.save_request("wikidata", query, json.dumps(data), **kwargs)
            logger.debug(f"Cached: {query[:50]}")

        except Exception as e:
            logger.warning(f"Failed to save cache: {e}")

    def _sanitize_sparql_string(self, value: str) -> str:
        """
        Sanitize user input for SPARQL queries to prevent injection.
        Escapes quotes and removes special characters.
        """
        # Remove or escape dangerous characters
        # Remove curly braces that could break SPARQL syntax
        sanitized = value.replace("{", "").replace("}", "")
        # Escape double quotes
        sanitized = sanitized.replace('"', '\\"')
        # Remove SPARQL comment markers
        sanitized = sanitized.replace("#", "")
        # Limit length to prevent DoS
        sanitized = sanitized[:200]
        return sanitized

    # SPARQL SEARCH
    def _sparql_search(self, query: str, category: str, limit: int) -> list[dict[str, Any]]:
        """Execute SPARQL search with injection protection"""
        # Sanitize query to prevent SPARQL injection
        safe_query = self._sanitize_sparql_string(query.lower())

        qid = self.CATEGORY_QIDS.get(category.lower(), "")
        if category.lower() == "other" or not qid:
            # Smart general search - only meaningful entity types
            sparql = f"""
            SELECT ?item ?itemLabel ?itemDescription WHERE {{
              ?item rdfs:label ?itemLabel .
              FILTER(LANG(?itemLabel) = "en")
              FILTER(CONTAINS(LCASE(?itemLabel), "{safe_query}"))
              OPTIONAL {{ ?item schema:description ?itemDescription . FILTER(LANG(?itemDescription) = "en") }}

              ?item wdt:P31 ?type .
              VALUES ?type {{
                wd:Q515     # city → Paris
                wd:Q6256    # country
                wd:Q43229   # organization
                wd:Q5       # human
                wd:Q571     # book
                wd:Q11424   # film
                wd:Q15416   # TV series
                wd:Q7889    # video game
                wd:Q16521   # animal species
                wd:Q318     # galaxy
              }}
            }}
            ORDER BY DESC(?type)
            LIMIT {limit}
            """
        else:
            sparql = f"""
            SELECT ?item ?itemLabel ?itemDescription WHERE {{
              ?item wdt:P31 wd:{qid} .
              ?item rdfs:label ?itemLabel .
              FILTER(LANG(?itemLabel) = "en")
              FILTER(CONTAINS(LCASE(?itemLabel), "{safe_query}"))
              OPTIONAL {{ ?item schema:description ?itemDescription . FILTER(LANG(?itemDescription) = "en") }}
            }} LIMIT {limit}
            """

        try:
            resp = self.session.get(
                WIKIDATA_SPARQL,
                params={"query": sparql, "format": "json"},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
        except requests.Timeout as e:
            logger.error("Wikidata SPARQL query timeout")
            raise NetworkError("Wikidata SPARQL query timeout") from e
        except requests.HTTPError as e:
            if e.response.status_code == _HTTP_429_TOO_MANY_REQUEST_ERROR:
                raise APIQuotaExceeded("Wikidata rate limit exceeded") from e
            elif e.response.status_code == _HTTP_500_INTERNAL_SERVER_ERROR:
                logger.error("Wikidata SPARQL server error (possibly invalid query)")
                raise ScraperException("Wikidata SPARQL server error") from e
            raise
        except requests.RequestException as e:
            logger.error(f"Wikidata SPARQL request failed: {e}")
            raise NetworkError(f"Wikidata SPARQL request failed: {e}") from e

        results = []
        bindings = data.get("results", {}).get("bindings", [])

        for b in bindings:
            try:
                item_uri = b.get("item", {}).get("value", "")
                if not item_uri:
                    continue

                qid = item_uri.split("/")[-1]
                label = b.get("itemLabel", {}).get("value", "")
                desc = b.get("itemDescription", {}).get("value", "")

                if not label:  # Skip items without labels
                    continue

                results.append(
                    {
                        "qid": qid,
                        "title": label,
                        "description": desc,
                        "wikidata_url": f"https://www.wikidata.org/wiki/{qid}",
                        "wikipedia_url": f"https://en.wikipedia.org/wiki/{quote(label.replace(' ', '_'))}",
                        "category": category,
                    }
                )
            except (KeyError, IndexError) as e:
                logger.debug(f"Skipping malformed SPARQL result: {e}")
                continue

        return results

    def search(
        self,
        query: str,
        category: str = "other",
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """
        Category-aware Wikidata search via SPARQL.

        Args:
            query: Search terms (non-empty string)
            category: Category for filtering results
            limit: Max results (1-50)

        Returns:
            List of dicts with qid, title, description, urls, category

        Raises:
            ValueError: Invalid query or limit
            APIQuotaExceeded: Rate limit exceeded
            ScraperException: Search failed

        Example:
            >>> wd = WikidataScraper()
            >>> results = wd.search("Harry Potter", category="books", limit=10)
            >>> print(f"Found {len(results)} results")
        """
        if not query or not query.strip():
            raise ValueError("query must be a non-empty string")
        if not 1 <= limit <= _MAX_RESULT_LIMIT:
            raise ValueError("limit must be 1-50")

        category = category.lower()
        if category not in self.CATEGORY_QIDS:
            logger.warning(f"Unknown category '{category}', using 'other'")
            category = "other"

        # Cache parameters (SQLiteManager handles key generation)
        cache_params = {
            "kind": "search",
            "category": category,
            "limit": limit,
        }

        # Check cache with RAW query
        if self._is_cache_valid(query, **cache_params):
            cached = self._cache_get(query, **cache_params)
            if cached:
                logger.info(f"[CACHE] Wikidata: '{query}' [{category}]")
                return cached.get("results", [])

        try:
            results = self._sparql_search(query, category, limit)

            # Save to cache with RAW query
            self._cache_save(query, {"results": results, "query": query}, **cache_params)
            logger.info(f"[API] Wikidata [{category}] found {len(results)} results for: '{query}'")
            return results

        except APIQuotaExceeded:
            # Re-raise quota errors as-is
            raise
        except requests.HTTPError as e:
            if e.response and e.response.status_code == _HTTP_429_TOO_MANY_REQUEST_ERROR:
                raise APIQuotaExceeded("Wikidata rate limit exceeded") from e
            raise ScraperException(f"Wikidata SPARQL error: {e}") from e
        except ScraperException:
            # Re-raise our own exceptions
            raise
        except Exception as e:
            logger.error(f"Wikidata search failed: {e}")
            raise ScraperException(f"Wikidata search failed: {e}") from e

    # STRUCTURED DATA
    def get_entity(self, qid: str) -> dict[str, Any] | None:
        """
        Fetch full entity via wbgetentities (used for infobox + properties).

        Args:
            qid: Wikidata entity ID (e.g., "Q42")

        Returns:
            Entity dict or None if not found
        """
        if not qid or not isinstance(qid, str):
            raise ValueError("qid must be a non-empty string")

        # Validate QID format
        if not re.match(r"^Q\d+$", qid):
            logger.warning(f"Invalid QID format: {qid}")
            return None

        # Cache parameters (use qid as query)
        cache_params = {"kind": "entity"}

        # Check cache with qid as query
        if self._is_cache_valid(qid, **cache_params):
            cached = self._cache_get(qid, **cache_params)
            if cached:
                logger.info(f"[CACHE] Wikidata entity: {qid}")
                return cached.get("entity")

        params = {
            "action": "wbgetentities",
            "ids": qid,
            "props": "labels|descriptions|claims|sitelinks",
            "languages": "en",
            "format": "json",
        }

        try:
            resp = self.session.get(WIKIDATA_API, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()

            # Check for API errors
            if "error" in data:
                logger.warning(f"Wikidata API error for {qid}: {data['error']}")
                return None

            entity = data.get("entities", {}).get(qid, {})

            if "missing" in entity or not entity:
                logger.debug(f"Entity not found: {qid}")
                return None

            # Save to cache with qid as query
            self._cache_save(qid, {"entity": entity}, **cache_params)
            return entity

        except requests.Timeout as e:
            logger.error(f"Timeout fetching entity {qid}")
            raise NetworkError(f"Timeout fetching entity {qid}") from e
        except requests.HTTPError as e:
            if e.response and e.response.status_code == _HTTP_404_NOT_FOUND_ERROR:
                return None
            logger.error(f"HTTP error fetching entity {qid}: {e}")
            raise NetworkError(f"HTTP error fetching entity {qid}: {e}") from e
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON for entity {qid}: {e}")
            raise ParsingError(f"Invalid JSON for entity {qid}: {e}") from e
        except Exception as e:
            logger.error(f"Failed to fetch entity {qid}: {e}")
            raise ScraperException(f"Failed to fetch entity {qid}: {e}") from e

    def _extract_value(self, claim_list: list[dict]) -> list[Any]:
        """Extract values from Wikidata claims, handling different data types"""
        if not claim_list:
            return []

        values = []
        for claim in claim_list:
            try:
                snak = claim.get("mainsnak", {})
                if snak.get("snaktype") != "value":
                    continue

                datavalue = snak.get("datavalue", {})
                if not datavalue:
                    continue

                dv = datavalue.get("value")
                if dv is None:
                    continue

                if isinstance(dv, dict):
                    # Handle different value types
                    if "id" in dv:  # Entity reference
                        values.append(dv["id"])
                    elif "text" in dv:  # Monolingual text
                        values.append(dv["text"])
                    elif "time" in dv:  # Time value
                        values.append(dv["time"])
                    elif "amount" in dv:  # Quantity
                        values.append(dv["amount"])
                    elif "latitude" in dv and "longitude" in dv:  # Coordinate
                        values.append(f"{dv['latitude']},{dv['longitude']}")
                    else:
                        values.append(str(dv))
                else:
                    values.append(dv)
            except (KeyError, TypeError) as e:
                logger.debug(f"Failed to extract claim value: {e}")
                continue

        return values

    def get_infobox(self, qid: str) -> dict[str, Any] | None:
        """
        Return clean infobox dict (title, description, image, mapped fields).

        Args:
            qid: Wikidata entity ID

        Returns:
            Infobox dict or None if entity not found
        """
        # Cache parameters (use qid as query)
        cache_params = {"kind": "infobox"}

        # Check cache with qid as query
        if self._is_cache_valid(qid, **cache_params):
            cached = self._cache_get(qid, **cache_params)
            if cached:
                logger.info(f"[CACHE] Wikidata infobox: {qid}")
                return cached.get("infobox")

        entity = self.get_entity(qid)
        if not entity:
            return None

        label = entity.get("labels", {}).get("en", {}).get("value", "")
        desc = entity.get("descriptions", {}).get("en", {}).get("value", "")

        infobox: dict[str, Any] = {
            "qid": qid,
            "title": label,
            "description": desc,
            "wikidata_url": f"https://www.wikidata.org/wiki/{qid}",
            "wikipedia_url": f"https://en.wikipedia.org/wiki/{quote(label.replace(' ', '_'))}",
        }

        claims = entity.get("claims", {})
        for pid, field in self.PROPERTY_MAP.items():
            if pid in claims:
                vals = self._extract_value(claims[pid])
                if vals:
                    # Store single value as scalar, multiple as list
                    infobox[field] = vals[0] if len(vals) == 1 else vals
                # Note: Empty vals means property exists but has no value
                # We don't add it to distinguish from "property doesn't exist"

        # Image handling with error checking
        if "P18" in claims:
            try:
                img_claim = claims["P18"][0]
                img_value = img_claim.get("mainsnak", {}).get("datavalue", {}).get("value")
                if img_value:
                    safe_title = quote(f"File:{img_value}".replace(" ", "_"))
                    infobox["image_url"] = (
                        f"https://commons.wikimedia.org/wiki/Special:FilePath/{safe_title}"
                    )
            except (IndexError, KeyError, TypeError) as e:
                logger.debug(f"Failed to extract image for {qid}: {e}")

        # Save to cache with qid as query
        self._cache_save(qid, {"infobox": infobox}, **cache_params)
        return infobox

    def enrich_results(self, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Add infobox data to a list of search results (in-place).

        Args:
            results: List of search results with 'qid' field

        Returns:
            Same list with infobox data added
        """
        for item in results:
            if "infobox" not in item and "qid" in item:
                infobox = self.get_infobox(item["qid"])
                if infobox:
                    # Update item with infobox data
                    item.update(infobox)
        return results

    # CONVENIENCE
    def search_and_crawl(
        self,
        query: str,
        category: str = "other",
        limit: int = 10,
        scraper: WebScraper | None = None,
        max_crawl: int = 5,
    ) -> list[str]:
        """
        Search Wikidata → return best Wikipedia URLs → feed to WebScraper.
        Mirrors WikipediaScraper.search_and_crawl().

        Args:
            query: Search terms
            category: Category for filtering
            limit: Max search results
            scraper: WebScraper instance (creates new if None)
            max_crawl: Max URLs to crawl

        Returns:
            List of successfully crawled URLs
        """
        if scraper is None:
            scraper = WebScraper(self.config)

        try:
            results = self.search(query, category=category, limit=limit)
        except (ScraperException, APIQuotaExceeded) as e:
            logger.error(f"Wikidata search failed: {e}")
            return []

        if not results:
            logger.info(f"No Wikidata results to crawl for query: {query}")
            return []

        urls = [r["wikipedia_url"] for r in results[:max_crawl] if "wikipedia_url" in r]
        crawled = []

        for url in urls:
            try:
                # scrape() returns generator, consume it
                crawl_generator = scraper.scrape(url)
                if not crawl_generator:
                    break
                link = crawl_generator.get('url')

                if isinstance(link, str):
                    crawled.append(link)
            except ValueError as e:
                logger.warning(f"Invalid URL for crawling {url}: {e}")
            except Exception as e:
                logger.warning(f"Failed to crawl {url}: {e}")

        logger.info(f"Successfully crawled {len(crawled)}/{len(urls)} Wikipedia URLs from Wikidata")
        return crawled
