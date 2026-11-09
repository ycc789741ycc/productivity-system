"""What a personal API token may do (ADR 0003).

A token carries an explicit list of these, and a route accepts a token only
when it names one of them through ``require_scope``. Every other route
authenticates by session cookie alone, so a new scope never widens a token's
reach by accident.
"""

from enum import StrEnum


class ApiTokenScope(StrEnum):
    FLASHCARDS_CREATE = "flashcards:create"
    FLASHCARDS_TAGS_READ = "flashcards:tags:read"
