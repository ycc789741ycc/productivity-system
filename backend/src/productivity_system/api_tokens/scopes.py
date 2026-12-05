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
    # Read learning goals, their skill maps, tests and attempts (ADR 0009).
    LEARN_READ = "learn:read"
    # Create learning maps (Active at once, ADR 0013), revise one not yet
    # started and replace a skill's questions. Taking a test stays cookie-only.
    LEARN_WRITE = "learn:write"
    # Read the evaluation queue and score open answers by rubric ticks.
    LEARN_EVALUATE = "learn:evaluate"
    # List, search and read reading materials (ADR 0012).
    KNOWLEDGE_READ = "knowledge:read"
    # Save new materials, optionally linked to tickets. Editing, deleting,
    # read state and manual links stay cookie-only.
    KNOWLEDGE_WRITE = "knowledge:write"
