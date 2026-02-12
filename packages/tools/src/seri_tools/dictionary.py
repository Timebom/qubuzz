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
Open Dictionary tool using free Dictionary API[](https://dictionaryapi.dev/).
Returns structured DictionaryResult objects, with caching in SQLite.
"""

import json
import logging
from urllib.parse import quote

import requests
from seri_db import SQLiteManager
from seri_utils.config import SettingsConfig
from seri_utils.constant import _HTTP_404_NOT_FOUND_ERROR
from seri_utils.error import NetworkError, ParsingError, ScraperException
from seri_utils.models import DictionaryResult, Meaning

logger = logging.getLogger(__name__)

DICTIONARY_API = "https://api.dictionaryapi.dev/api/v2/entries/en/"


class DictionarySearch:
    """
    Free Dictionary API client with structured output and SQLite caching.
    Uses seri_db's dictionary table with separated part-of-speech columns.
    """

    def __init__(self, config: SettingsConfig | None = None) -> None:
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
            logger.warning(f"Database init failed: {e}. Caching disabled.")
            self.db = None

    @staticmethod
    def _separate_meanings_by_pos(meanings: list[Meaning]) -> dict[str, list[dict]]:
        """Separate meanings by part of speech for database storage."""
        separated = {
            "nouns": [],
            "verbs": [],
            "adjectives": [],
            "adverbs": [],
            "other_meanings": [],
        }

        for meaning in meanings:
            pos = meaning.part_of_speech.lower()
            entry = {
                "partOfSpeech": meaning.part_of_speech,
                "definitions": [
                    {
                        "definition": d.definition,
                        "example": d.example,
                        "synonyms": d.synonyms,
                        "antonyms": d.antonyms,
                    }
                    for d in meaning.definitions
                ],
                "synonyms": meaning.synonyms,
                "antonyms": meaning.antonyms,
            }

            if "noun" in pos:
                separated["nouns"].append(entry)
            elif "verb" in pos:
                separated["verbs"].append(entry)
            elif "adjective" in pos:
                separated["adjectives"].append(entry)
            elif "adverb" in pos:
                separated["adverbs"].append(entry)
            else:
                separated["other_meanings"].append(entry)

        return separated

    def _get_definition_from_db(self, word: str) -> DictionaryResult | None:
        """Try to load definition from the dictionary table."""
        if not self.db:
            return None

        entry = self.db.get_dictionary_entry(word)
        if not entry:
            return None

        try:
            result = DictionaryResult.from_api({
                "word": entry["word"],
                "phonetics": entry.get("phonetics", []),
                "meanings": entry.get("meanings", []),
                "sourceUrls": [entry.get("source_url", "https://dictionaryapi.dev")],
                "license": entry.get("license", {}),
            })

            logger.info(f"[CACHE] Dictionary hit for '{word}' (DB table)")
            return result

        except Exception as e:
            logger.warning(f"Failed to reconstruct DictionaryResult from DB for '{word}': {e}")
            return None

    def _save_to_db(self, word: str, result: DictionaryResult) -> bool:
        """Save the dictionary result to the database."""
        if not self.db:
            return False

        separated = self._separate_meanings_by_pos(result.meanings)

        phonetics_data = [
            {"text": p.text, "audio": p.audio, "source_url": p.source_url, "license": p.license}
            for p in result.phonetics
        ]

        meanings_data = [
            {
                "partOfSpeech": m.part_of_speech,
                "definitions": [
                    {
                        "definition": d.definition,
                        "example": d.example,
                        "synonyms": d.synonyms,
                        "antonyms": d.antonyms,
                    }
                    for d in m.definitions
                ],
                "synonyms": m.synonyms,
                "antonyms": m.antonyms,
            }
            for m in result.meanings
        ]

        success = self.db.save_dictionary_entry(
            word=word,
            phonetics=phonetics_data,
            meanings=meanings_data,
            nouns=separated["nouns"],
            verbs=separated["verbs"],
            adjectives=separated["adjectives"],
            adverbs=separated["adverbs"],
            other_meanings=separated["other_meanings"],
            source_url=result.source_url,
            license_info=result.license,
        )

        if success:
            logger.debug(f"Saved dictionary entry to DB for '{word}'")
        return success

    def get_definition(self, word: str) -> DictionaryResult:
        """
        Fetch dictionary definition for a word.

        1. Check database (fast)
        2. If not found → fetch from API
        3. Save to database
        4. Return structured DictionaryResult
        """
        if not word or not word.strip():
            raise ValueError("Word must be non-empty")

        word = word.strip().lower()

        cached = self._get_definition_from_db(word)
        if cached:
            return cached

        url = f"{DICTIONARY_API}{quote(word)}"

        try:
            resp = self.session.get(url, timeout=10)
            resp.raise_for_status()
            raw_data = resp.json()

            if not isinstance(raw_data, list) or not raw_data:
                raise ScraperException(f"No definition found for '{word}'")

            result = DictionaryResult.from_api(raw_data)

            self._save_to_db(word, result)

            logger.info(f"Dictionary definition fetched & saved for '{word}'")
            return result

        except requests.HTTPError as e:
            if e.response and e.response.status_code == _HTTP_404_NOT_FOUND_ERROR:
                raise ScraperException(f"Word '{word}' not found in dictionary") from e
            raise NetworkError(f"HTTP error while fetching '{word}': {e}") from e
        except requests.Timeout as e:
            raise NetworkError(f"Timeout while fetching '{word}'") from e
        except json.JSONDecodeError as e:
            raise ParsingError(f"Invalid JSON response for '{word}'") from e
        except Exception as e:
            raise ScraperException(f"Unexpected error fetching '{word}': {e}") from e


# if __name__ == "__main__":
#     ds = DictionarySearch()
#     try:
#         result = ds.get_definition("love")
#         print(json.dumps(result.to_dict(), indent=2))
#     except Exception as e:
#         print(f"Error: {e}")
