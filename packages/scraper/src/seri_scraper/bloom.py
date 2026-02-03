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
from collections import OrderedDict


class BloomFilter:
    """Ultra-fast probabilistic duplicate detector + small exact cache"""

    def __init__(
        self,
        size: int = 1000000,
        hash_count: int = 3,
        exact_cache_size: int = 10000
    ):
        self.size = size
        self.hash_count = hash_count
        self.bit_array = [False] * size
        self._exact_cache = OrderedDict()
        self.exact_cache_size = exact_cache_size
        self._lock = asyncio.Lock()

    def _hashes(self, item: str) -> list[int]:
        hashes = []
        for i in range(self.hash_count):
            h = hashlib.sha256(f"{item}{i}".encode()).hexdigest()
            hashes.append(int(h, 16) % self.size)
        return hashes

    async def add(self, item: str):
        async with self._lock:
            if len(self._exact_cache) >= self.exact_cache_size:
                self._exact_cache.popitem(last=False)
            self._exact_cache[item] = True
            for pos in self._hashes(item):
                self.bit_array[pos] = True

    async def async_contains(self, item: str) -> bool:
        async with self._lock:
            if item in self._exact_cache:
                return True
            return all(self.bit_array[pos] for pos in self._hashes(item))
