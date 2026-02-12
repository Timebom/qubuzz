"""
Dictionary lookup endpoints using DictionarySearch.
"""
from fastapi import APIRouter, HTTPException, Query
from seri_tools import DictionarySearch
from seri_utils.models import DictionaryResult
from seri_utils.rate_limit import RateLimiter

router = APIRouter(prefix="/dictionary", tags=["Dictionary"])
rate_limiter = RateLimiter()


@router.get("/{word}", response_model=DictionaryResult)
@rate_limiter.limit()
async def get_definition(
    word: str,
):
    """
    Get dictionary definition, phonetics, and meanings for a word.

    Returns structured data with definitions grouped by part of speech.
    """
    if not word.strip():
        raise HTTPException(status_code=400, detail="Word cannot be empty")

    try:
        dictionary = DictionarySearch()
        result = dictionary.get_definition(word.strip().lower())

        response = DictionaryResult(
            word=result.word,
            phonetics=result.phonetics,
            meanings=result.meanings,
            nouns=result.nouns,
            verbs=result.verbs,
            adjectives=result.adjectives,
            adverbs=result.adverbs,
            other_meanings=result.other_meanings,
            source_url=result.source_url,
            license=result.license
        )

        return response

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Dictionary lookup failed: {str(e)}"
        ) from e


# @router.get("/search", response_model=DictionaryResult)
# @rate_limiter.limit()
# async def search_words(
#     q: str = Query(..., min_length=2, max_length=100),
# ):
#     """
#     Fuzzy / prefix search for words (optional enhancement).
#     Currently just returns exact match — can be extended later.
#     """
#     # For now: redirect to single word lookup
#     return await get_definition(q)
