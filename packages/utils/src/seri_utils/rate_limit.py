"""Rate limiting implementation for API endpoints."""
import time
from collections import defaultdict
from collections.abc import Callable
from functools import wraps

from fastapi import HTTPException, Request


class RateLimiter:
    """Simple in-memory rate limiter (use Redis for production)."""

    def __init__(self, max_requests: int = 60, window: int = 60):
        """
        Initialize rate limiter.

        Args:
            max_requests: Maximum requests per window
            window: Time window in seconds
        """
        self.max_requests = max_requests
        self.window = window
        self.requests = defaultdict(list)

    def is_allowed(self, identifier: str) -> bool:
        """Check if request is allowed for identifier."""
        now = time.time()

        # Clean old requests
        self.requests[identifier] = [
            req_time for req_time in self.requests[identifier]
            if now - req_time < self.window
        ]

        # Check limit
        if len(self.requests[identifier]) >= self.max_requests:
            return False

        # Add current request
        self.requests[identifier].append(now)
        return True

    def limit(self) -> Callable:
        """Decorator for rate limiting endpoints."""
        def decorator(func: Callable) -> Callable:
            @wraps(func)
            async def wrapper(*args, **kwargs):
                # Extract request from kwargs
                request = kwargs.get("request") or next(
                    (arg for arg in args if isinstance(arg, Request)), None
                )

                if request:
                    identifier = request.client.host

                    if not self.is_allowed(identifier):
                        raise HTTPException(
                            status_code=429,
                            detail="Rate limit exceeded. Try again later.",
                        )

                return await func(*args, **kwargs)

            return wrapper
        return decorator
