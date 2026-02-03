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
Scraper Layer for SERI:
    - core.py -> scraper bot
    - robots.py -> maintain legal accountability for scraping
"""
from .core import WebScraper
from .robots import acan_fetch, can_fetch

__all__ = [
    "WebScraper",
    "acan_fetch",
    "can_fetch",
]
