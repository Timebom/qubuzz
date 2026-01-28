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
DB layer for Seri:
- SQLiteManager -> request cache
- CacheManager -> cache history
"""

# from utils import get_trust_level, sanitize_terminal, trust_color, trust_emoji
from . import utils
from .cache_manager import CacheManager, clear_cache, get_cache_info
from .sqlite_manager import SQLiteManager

__all__ = [
    "SQLiteManager",
    "CacheManager",
    "clear_cache",
    "get_cache_info",
    "utils"
]
