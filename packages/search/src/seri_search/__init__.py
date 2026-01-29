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
Search Layer for Seri:
    - config.py -> settings for search engines
    - duckduckgo.py -> ddgs wrapper for seri
    - google.py -> google search engine api wrapper for seri
    - wikidata.py -> wikidata api wrapper and sparql for seri
    - wikipedia.py -> wikipedia api wrapper for seri
    - youtube.py -> youtube search api wrapper for seri
"""

from .duckduckgo import DuckDuckGoSearch
from .google import GoogleSearch
from .smart_search import SmartSearch
from .wikidata import WikidataSearch
from .wikipedia import WikipediaSearch
from .youtube import YouTubeSearch

__all__ = [
    "DuckDuckGoSearch",
    "GoogleSearch",
    "WikidataSearch",
    "WikipediaSearch",
    "YouTubeSearch",
    "SmartSearch"
]
