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

"""
Scraper Error Classes.

Comprehensive exception hierarchy for SERI utils package.
All modules should raise these exceptions for consistent error handling.
"""


class ScraperException(Exception):
    """Base exception for scraper-related errors."""

    def __init__(self, message: str, source: str | None = None, url: str | None = None):
        self.message = message
        self.source = source
        self.url = url
        super().__init__(self.message)

    def __str__(self):
        parts = [self.message]
        if self.source:
            parts.append(f"[source: {self.source}]")
        if self.url:
            parts.append(f"[url: {self.url}]")
        return " ".join(parts)


class APIQuotaExceeded(ScraperException):
    """Raised when an upstream API quota or rate limit is exceeded."""

    pass


class RobotsTxtBlocked(ScraperException):
    """Raised when robots.txt disallows crawling a URL."""

    pass


class InvalidURLError(ScraperException):
    """Raised when a URL is malformed or invalid."""

    pass


class NetworkError(ScraperException):
    """Raised for network-related failures (timeout, connection errors)."""

    pass


class ParsingError(ScraperException):
    """Raised when HTML/JSON/XML parsing fails."""

    pass


class CacheError(ScraperException):
    """Raised when cache operations fail."""

    pass


class DatabaseError(ScraperException):
    """Raised when database operations fail."""

    pass


class ConfigurationError(ScraperException):
    """Raised when configuration is invalid or missing."""

    pass


class ContentExtractionError(ScraperException):
    """Raised when content extraction from a page fails."""

    pass


class UnicodeDecodingError(ScraperException):
    """Raised when Unicode Decoding Fails."""

    pass
