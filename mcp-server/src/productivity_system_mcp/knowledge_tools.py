"""The reading-material tools ChatGPT sees (ADR 0012).

ChatGPT saves what the user researched with it, optionally linked to the
tickets it informs, looks up the library before saving or planning a
learning map so it reuses what is there, and updates a material's content
(title, body, sources, tags) from the version it last read, so it never
overwrites the user's own edit. It never deletes a material, marks one read,
or links one by hand: those stay in the web app, and the backend refuses a
token on those routes.

The limits below mirror the backend's so ChatGPT learns them from the schema;
the backend still validates everything and is the authority.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field

from productivity_system_mcp.audit import ToolCallAudit
from productivity_system_mcp.backend_client import BackendClient, BackendRejectedError
from productivity_system_mcp.ticket_tools import (
    RETRY_READ,
    execute_call,
    get_annotations,
    get_ticket_rejection_message,
)

MAX_BODY_CHARS = 100_000
MAX_SOURCES = 20
MAX_TAGS = 20
MAX_TICKET_LINKS = 20

KNOWLEDGE_INSTRUCTIONS = """\
Reading materials: when the user researches something with you for their \
work or learning, offer to save it with save_material: a title, a Markdown \
body (your summary, organised under ## headings so tests and tickets can \
point at a section), the source URLs you relied on, and tags. Always include \
sources for a summary you wrote, so the user can check it. Pass ticket_ids \
to link it to the tickets it informs. Call search_materials first and reuse \
an existing material instead of saving a near duplicate. To correct or \
extend one (new findings, a fix the user asks for), call get_material, then \
update_material with its updated_at and the whole new body, keeping what \
the user wrote unless they asked to change it.

Visuals: the app shows Markdown tables and ```mermaid diagrams. It does not \
keep images: write a chart or diagram as a Markdown table or a Mermaid \
diagram, never as an image link.

When you build a learning map, give each skill the materials to read before \
its test (existing ones by material_id, new ones written out), and set a \
question's citation to the material and section it draws on.
"""

RETRY_UPDATE = (
    "The edit may or may not have been applied. Call get_material and check before editing again."
)
CHANGED = (
    "The user (or another edit) changed this material since you read it, so nothing was "
    "changed. Call get_material again and redo your edit on the new version, keeping their "
    "changes."
)

RETRY_SAVE = (
    "The material may or may not have been saved. Call search_materials with its title "
    "before saving it again, so you do not save it twice."
)
IMAGE_NOTE = (
    "The body contains image links. The app does not load images, so they show only as "
    "their alt text. Redo a chart or diagram as a Markdown table or a ```mermaid block "
    "and save that instead if it matters."
)
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")

MaterialId = Annotated[uuid.UUID, Field(description="The material's id, from search_materials.")]
Tag = Annotated[str, Field(min_length=1, max_length=50)]


class SourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: Annotated[str, Field(min_length=1, max_length=2000, description="An http(s) URL.")]
    title: Annotated[str, Field(max_length=200)] | None = None


class SavedMaterial(BaseModel):
    material_id: str
    title: str
    sections: list[str] = Field(description="Section slugs, for citations and links.")
    linked_ticket_ids: list[str]
    notes: list[str] = Field(description="Anything the user should know about what was saved.")


async def _execute_knowledge_call[T](
    tool: str, if_unavailable: str, call: Callable[[ToolCallAudit], Awaitable[T]]
) -> T:
    async def guarded(audit: ToolCallAudit) -> T:
        try:
            return await call(audit)
        except BackendRejectedError as exc:
            if exc.status_code == 409 and tool == "update_material":
                raise ToolError(CHANGED) from exc
            if exc.status_code == 404:
                raise ToolError(
                    "No such material or ticket. Use search_materials or list_tickets to find "
                    "the right id."
                ) from exc
            raise ToolError(get_ticket_rejection_message(exc)) from exc

    return await execute_call(tool, if_unavailable, guarded)


def create_knowledge_tools(server: MCPServer, backend: BackendClient) -> None:
    """Register the reading-material tools on ``server``."""

    @server.tool(
        name="search_materials",
        title="Search reading materials",
        annotations=get_annotations("Search reading materials", is_read_only=True),
    )
    async def search_materials(
        query: Annotated[str | None, Field(max_length=200)] = None,
        tag: Tag | None = None,
        read: Literal["unread", "read"] | None = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 25,
    ) -> dict[str, Any]:
        """The user's reading materials, most recently updated first, matched by
        words in the title or body, a tag, or whether the user has read them.
        Each comes with a short excerpt; get_material has the whole text."""
        params: dict[str, Any] = {"limit": limit}
        if query and query.strip():
            params["q"] = query.strip()
        if tag:
            params["tag"] = tag
        if read:
            params["read"] = read

        async def call(audit: ToolCallAudit) -> dict[str, Any]:
            body: dict[str, Any] = await backend.list_materials(params, request_id=audit.trace_id)
            audit.item_count = len(body["items"])
            return body

        return await _execute_knowledge_call("search_materials", RETRY_READ, call)

    @server.tool(
        name="get_material",
        title="Read a material",
        annotations=get_annotations("Read a material", is_read_only=True),
    )
    async def get_material(material_id: MaterialId) -> dict[str, Any]:
        """One material in full: its Markdown body, sections, sources, whether the
        user has read it, and the tickets, skills and test questions using it."""

        async def call(audit: ToolCallAudit) -> dict[str, Any]:
            body: dict[str, Any] = await backend.get_material(
                str(material_id), request_id=audit.trace_id
            )
            audit.item_count = 1
            return body

        return await _execute_knowledge_call("get_material", RETRY_READ, call)

    @server.tool(
        name="save_material",
        title="Save a reading material",
        annotations=get_annotations(
            "Save a reading material", is_read_only=False, is_idempotent=False
        ),
    )
    async def save_material(
        title: Annotated[str, Field(min_length=1, max_length=200)],
        body: Annotated[
            str,
            Field(
                max_length=MAX_BODY_CHARS,
                description=(
                    "Markdown (GitHub flavoured), organised under ## headings. Tables and "
                    "```mermaid diagrams are shown; images are not."
                ),
            ),
        ]
        | None = None,
        sources: Annotated[list[SourceInput], Field(max_length=MAX_SOURCES)] | None = None,
        tags: Annotated[
            list[Tag], Field(max_length=MAX_TAGS, description="Lowercased by the server.")
        ]
        | None = None,
        ticket_ids: Annotated[
            list[uuid.UUID],
            Field(
                max_length=MAX_TICKET_LINKS,
                description=(
                    "Tickets to link it to. The first is the one it is saved for: deleting "
                    "that ticket deletes the material too, unless it is used elsewhere."
                ),
            ),
        ]
        | None = None,
    ) -> SavedMaterial:
        """Save research to the user's library, optionally linked to tickets. It
        shows as unread in the web app. Only call after the user agreed."""
        payload: dict[str, Any] = {"title": title}
        if body is not None:
            payload["body"] = body
        if sources:
            payload["sources"] = [s.model_dump(exclude_none=True) for s in sources]
        if tags:
            payload["tags"] = tags
        if ticket_ids:
            payload["ticket_ids"] = [str(t) for t in ticket_ids]

        async def call(audit: ToolCallAudit) -> SavedMaterial:
            saved = await backend.create_material(payload, request_id=audit.trace_id)
            audit.item_count = 1
            notes = [IMAGE_NOTE] if body and _IMAGE.search(body) else []
            return SavedMaterial(
                material_id=str(saved["id"]),
                title=str(saved["title"]),
                sections=[str(s["slug"]) for s in saved["sections"]],
                linked_ticket_ids=[str(t["id"]) for t in saved["tickets"]],
                notes=notes,
            )

        return await _execute_knowledge_call("save_material", RETRY_SAVE, call)

    @server.tool(
        name="update_material",
        title="Update a reading material",
        annotations=get_annotations("Update a reading material", is_read_only=False),
    )
    async def update_material(
        material_id: MaterialId,
        expected_updated_at: Annotated[
            str,
            Field(
                min_length=1,
                description=(
                    "The material's updated_at from your latest get_material. The edit is "
                    "refused if it changed since, so you never overwrite the user's edit."
                ),
            ),
        ],
        title: Annotated[str, Field(min_length=1, max_length=200)] | None = None,
        body: Annotated[
            str,
            Field(
                max_length=MAX_BODY_CHARS,
                description=(
                    "The whole new Markdown body, replacing the old one: send every section "
                    "you keep, under ## headings. Keep section headings that tests cite."
                ),
            ),
        ]
        | None = None,
        sources: Annotated[
            list[SourceInput],
            Field(max_length=MAX_SOURCES, description="The whole new list, replacing the old."),
        ]
        | None = None,
        tags: Annotated[
            list[Tag],
            Field(max_length=MAX_TAGS, description="The whole new list, replacing the old."),
        ]
        | None = None,
    ) -> SavedMaterial:
        """Change a material's title, body, sources or tags; fields left out stay as
        they are. Call get_material first and pass its updated_at. A changed body shows
        as updated in the web app. Only call after the user agreed to the change."""
        update: dict[str, Any] = {"expected_updated_at": expected_updated_at}
        if title is not None:
            update["title"] = title
        if body is not None:
            update["body"] = body
        if sources is not None:
            update["sources"] = [s.model_dump(exclude_none=True) for s in sources]
        if tags is not None:
            update["tags"] = tags
        if len(update) == 1:
            raise ToolError("Give at least one of title, body, sources or tags to change.")

        async def call(audit: ToolCallAudit) -> SavedMaterial:
            saved = await backend.update_material(
                str(material_id), update, request_id=audit.trace_id
            )
            audit.item_count = 1
            notes = [IMAGE_NOTE] if body and _IMAGE.search(body) else []
            return SavedMaterial(
                material_id=str(saved["id"]),
                title=str(saved["title"]),
                sections=[str(s["slug"]) for s in saved["sections"]],
                linked_ticket_ids=[str(t["id"]) for t in saved["tickets"]],
                notes=notes,
            )

        return await _execute_knowledge_call("update_material", RETRY_UPDATE, call)
