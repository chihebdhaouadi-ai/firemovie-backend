"""Answers of a paid source, kept in the database.

The memory cache is gone after every restart, and each question asked again
comes off a monthly allowance. Saved answers outlive restarts, and an old one
stands in while the source refuses to answer.
"""
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from .models import SourceAnswer
from .movie_source import MovieSourceNotConfigured, MovieSourceUnavailable

# How long an old answer stands in before the source is tried again.
RETRY_SECONDS = 60 * 10


def kept(key, seconds, ask):
    """What `ask` answers, asked at most once in `seconds`, which may depend on
    the answer. The answer must be plain JSON: dicts keep only text as keys."""
    def lasts(answer):
        return seconds(answer) if callable(seconds) else seconds

    held = cache.get(key)
    if held is not None:
        return held
    now = timezone.now()
    row = SourceAnswer.objects.filter(key=key).first()
    if row is not None:
        left = lasts(row.answer) - (now - row.asked_at) / timedelta(seconds=1)
        if left > 0:
            cache.set(key, row.answer, left)
            return row.answer
    try:
        answer = ask()
    except (MovieSourceNotConfigured, MovieSourceUnavailable):
        if row is None:
            raise
        cache.set(key, row.answer, RETRY_SECONDS)
        return row.answer
    SourceAnswer.objects.update_or_create(key=key, defaults={'answer': answer, 'asked_at': now})
    cache.set(key, answer, lasts(answer))
    return answer
