"""
Routers for the api service
"""

from . import auth, cache, dictionary, health, math, search, wikipedia, youtube

__all__ = ["cache", "dictionary", "health", "math","search", "wikipedia", "youtube" , "auth"]
