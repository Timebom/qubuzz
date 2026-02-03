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
Shared Utils Layer for Seri:
    - config.py -> shared settings for seri
    - rate_limit.py -> rate limiting for each searches
    - response.py -> formated response for seri
    - utils.py -> shared utils for seri
"""

from . import config, constant, error, models, rate_limit, response, utils
from .config import (
    SettingsConfig,
    settings,
)
from .constant import (
    _CONCURRENT_TASKS_NUMBER,
    _ENTITY_COUNT_NUMBER,
    _EXTRACT_MAX_HTML_TEXT_LIMIT,
    _EXTRACT_TEXT_LIMIT,
    _HIGH_TRUST_SCORE,
    _HIGH_WORD_COUNT,
    _HTTP_400_BAD_REQUEST_ERROR,
    _HTTP_403_FORBIDDEN_ERROR,
    _HTTP_404_NOT_FOUND_ERROR,
    _HTTP_429_TOO_MANY_REQUEST_ERROR,
    _HTTP_500_INTERNAL_SERVER_ERROR,
    _HTTP_503_SERVICE_UNAVAILABLE_ERROR,
    _HTTP_504_GATEWAY_TIMEOUT_ERROR,
    _LOW_TRUST_SCORE,
    _MAX_DISPLAY_URL,
    _MAX_RESULT_LIMIT,
    _MID_TRUST_SCORE,
    _MID_WORD_COUNT,
    _MIN_SNIPPET_NUMBER,
    _ONE_MB,
    _QUERY_MINIMUM_LENGTH_LIMIT,
    _SMALL_WORD_COUNT,
    TIER_1_DOMAINS,
    TIER_2_DOMAINS,
    TIER_3_DOMAINS,
)
from .error import (
    CacheError,
    ConfigurationError,
    ContentExtractionError,
    DatabaseError,
    InvalidURLError,
    NetworkError,
    ParsingError,
    RobotsTxtBlocked,
    ScraperException,
)
from .rate_limit import RateLimiter
from .response import error_response, format_search_results, success_response

__all__ = [
    "_MAX_DISPLAY_URL",
    "_HIGH_TRUST_SCORE",
    "_MID_TRUST_SCORE",
    "_LOW_TRUST_SCORE",
    "_MIN_SNIPPET_NUMBER",
    "_CONCURRENT_TASKS_NUMBER",
    "_ENTITY_COUNT_NUMBER",
    "_EXTRACT_MAX_HTML_TEXT_LIMIT",
    "_EXTRACT_TEXT_LIMIT",
    "_HIGH_WORD_COUNT",
    "_HTTP_400_BAD_REQUEST_ERROR",
    "_HTTP_403_FORBIDDEN_ERROR",
    "_HTTP_404_NOT_FOUND_ERROR",
    "_HTTP_429_TOO_MANY_REQUEST_ERROR",
    "_HTTP_500_INTERNAL_SERVER_ERROR",
    "_HTTP_503_SERVICE_UNAVAILABLE_ERROR",
    "_HTTP_504_GATEWAY_TIMEOUT_ERROR",
    "_MAX_RESULT_LIMIT",
    "_MID_WORD_COUNT",
    "_ONE_MB",
    "_QUERY_MINIMUM_LENGTH_LIMIT",
    "_SMALL_WORD_COUNT",
    "TIER_1_DOMAINS",
    "TIER_2_DOMAINS",
    "TIER_3_DOMAINS",
    "SettingsConfig",
    "settings",
    "CacheError",
    "ConfigurationError",
    "ContentExtractionError",
    "DatabaseError",
    "InvalidURLError",
    "NetworkError",
    "ParsingError",
    "RobotsTxtBlocked",
    "ScraperException",
    "format_search_results",
    "success_response",
    "error_response",
    "RateLimiter",
    "config",
    "error",
    "utils",
    "constant",
    "models",
    "rate_limit",
    "response",
]
