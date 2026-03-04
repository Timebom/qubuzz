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

import asyncio
import hashlib
import logging
from collections import OrderedDict

logger = logging.getLogger(__name__)


class BloomFilter:
    """Ultra-fast probabilistic duplicate detector + small exact cache"""

    def __init__(
        self,
        size: int = 10000000,
        hash_count: int = 3,
        exact_cache_size: int = 10000
    ):
        if size <= 0:
            raise ValueError(f"BloomFilter size must be positive, got {size}")
        if hash_count <= 0:
            raise ValueError(f"BloomFilter hash_count must be positive, got {hash_count}")
        if exact_cache_size < 0:
            raise ValueError(f"BloomFilter exact_cache_size must be non-negative, got {exact_cache_size}")

        self.size = size
        self.hash_count = hash_count
        self.bit_array = [False] * size
        self._exact_cache = OrderedDict()
        self.exact_cache_size = exact_cache_size
        self._lock = asyncio.Lock()

        logger.debug(
            f"BloomFilter initialized: size={size}, hash_count={hash_count}, "
            f"exact_cache_size={exact_cache_size}"
        )

    def _hashes(self, item: str) -> list[int]:
        """Generate hash positions for an item"""
        if not isinstance(item, str):
            raise TypeError(f"BloomFilter requires string items, got {type(item).__name__}")

        try:
            hashes = []
            for i in range(self.hash_count):
                h = hashlib.sha256(f"{item}{i}".encode()).hexdigest()
                hashes.append(int(h, 16) % self.size)
            return hashes
        except Exception as e:
            logger.error(f"Failed to generate hashes for item: {e}")
            raise ValueError(f"Hash generation failed for item: {e}") from e

    async def add(self, item: str):
        """Add an item to the bloom filter and exact cache"""
        if not item:
            logger.warning("Attempted to add empty item to BloomFilter")
            return

        try:
            async with self._lock:
                # Manage exact cache size
                if len(self._exact_cache) >= self.exact_cache_size:
                    self._exact_cache.popitem(last=False)

                self._exact_cache[item] = True

                # Set bloom filter bits
                for pos in self._hashes(item):
                    self.bit_array[pos] = True

            logger.debug(f"Added item to BloomFilter: {item[:50]}...")
        except Exception as e:
            logger.error(f"Failed to add item to BloomFilter: {e}")
            raise RuntimeError(f"BloomFilter add operation failed: {e}") from e

    async def async_contains(self, item: str) -> bool:
        """Check if an item might be in the set (probabilistic)"""
        if not item:
            return False

        try:
            async with self._lock:
                # Fast path: exact cache
                if item in self._exact_cache:
                    return True

                # Probabilistic check
                return all(self.bit_array[pos] for pos in self._hashes(item))
        except Exception as e:
            logger.error(f"Failed to check item in BloomFilter: {e}")
            # Fail-safe: assume not present to avoid blocking crawl
            return False

    def __contains__(self, item: str) -> bool:
        """Synchronous contains check (for compatibility)"""
        if not item:
            return False

        try:
            if item in self._exact_cache:
                return True
            return all(self.bit_array[pos] for pos in self._hashes(item))
        except Exception as e:
            logger.error(f"Synchronous contains check failed: {e}")
            return False

    def stats(self) -> dict:
        """Get bloom filter statistics"""
        bits_set = sum(self.bit_array)
        fill_ratio = bits_set / self.size if self.size > 0 else 0

        return {
            "size": self.size,
            "bits_set": bits_set,
            "fill_ratio": fill_ratio,
            "exact_cache_size": len(self._exact_cache),
            "exact_cache_max": self.exact_cache_size,
        }
