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
    # Read a user's tickets, their history and progress stats (ADR 0007).
    TICKETS_READ = "tickets:read"
    # Create, edit, change the status of and archive tickets. Never delete:
    # DELETE /tickets/{id} stays cookie-only (ADR 0007).
    TICKETS_WRITE = "tickets:write"
