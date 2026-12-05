"""Request and response bodies for reading materials (ADR 0012)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from productivity_system.knowledge.models import MaterialOrigin

MAX_BODY_CHARS = 100_000
MAX_SOURCES = 20
MAX_URL_CHARS = 2000
MAX_TAGS = 20
MAX_TAG_LENGTH = 50
MAX_TICKET_LINKS = 20
MAX_EXCERPT_CHARS = 300
MAX_BULK_DELETE = 100

ReadState = Literal["unread", "read", "updated"]
ReadFilter = Literal["unread", "read"]

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


def _check_url(value: str) -> str:
    value = value.strip()
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("a source must be an http or https URL")
    return value


SourceUrl = Annotated[
    str, StringConstraints(min_length=1, max_length=MAX_URL_CHARS), AfterValidator(_check_url)
]


def _normalize_tags(tags: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for raw in tags:
        tag = raw.strip().lower()
        if not tag:
            raise ValueError("a tag must not be empty")
        if len(tag) > MAX_TAG_LENGTH:
            raise ValueError(f"a tag is at most {MAX_TAG_LENGTH} characters")
        seen[tag] = None
    if len(seen) > MAX_TAGS:
        raise ValueError(f"a material has at most {MAX_TAGS} tags")
    return list(seen)


def _clean_body(body: str | None) -> str | None:
    if body is None:
        return None
    return body.strip() or None


class SourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: SourceUrl
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None


class MaterialFields(BaseModel):
    """What describes a material, whoever writes it."""

    model_config = ConfigDict(extra="forbid")
    title: Title
    body: str | None = Field(default=None, max_length=MAX_BODY_CHARS)
    sources: list[SourceInput] = Field(default_factory=list, max_length=MAX_SOURCES)
    tags: list[str] = Field(default_factory=list)

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: list[str]) -> list[str]:
        return _normalize_tags(value)

    @field_validator("body")
    @classmethod
    def _body(cls, value: str | None) -> str | None:
        return _clean_body(value)


class MaterialCreate(MaterialFields):
    # The first is the ticket it is created for: deleting that ticket deletes
    # the material too, unless something else uses it by then.
    ticket_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_TICKET_LINKS)


class MaterialUpdate(BaseModel):
    """Only the fields given change; ``body: null`` clears the body."""

    model_config = ConfigDict(extra="forbid")
    # The material's updated_at when the caller read it: if it has changed
    # since, the edit is refused (409) instead of overwriting someone else's.
    # Required with an API token, so ChatGPT never clobbers the user's edit.
    expected_updated_at: datetime | None = None
    title: Title | None = None
    body: str | None = Field(default=None, max_length=MAX_BODY_CHARS)
    sources: list[SourceInput] | None = Field(default=None, max_length=MAX_SOURCES)
    tags: list[str] | None = None

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else _normalize_tags(value)

    @field_validator("body")
    @classmethod
    def _body(cls, value: str | None) -> str | None:
        return _clean_body(value)

    @model_validator(mode="after")
    def _check(self) -> MaterialUpdate:
        if not self.model_fields_set - {"expected_updated_at"}:
            raise ValueError("give at least one field to change")
        for field in ("title", "sources", "tags"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be cleared")
        return self


class SkillMaterialInput(BaseModel):
    """A material for a skill in a learning map: an existing one by id, or a
    new one written out (saved to the library like any other)."""

    model_config = ConfigDict(extra="forbid")
    material_id: uuid.UUID | None = None
    title: Title | None = None
    body: str | None = Field(default=None, max_length=MAX_BODY_CHARS)
    sources: list[SourceInput] = Field(default_factory=list, max_length=MAX_SOURCES)
    tags: list[str] = Field(default_factory=list)

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: list[str]) -> list[str]:
        return _normalize_tags(value)

    @field_validator("body")
    @classmethod
    def _body(cls, value: str | None) -> str | None:
        return _clean_body(value)

    @model_validator(mode="after")
    def _check(self) -> SkillMaterialInput:
        if (self.material_id is None) == (self.title is None):
            raise ValueError(
                "give either material_id (an existing material) or a title (a new one)"
            )
        if self.material_id is not None and (self.body or self.sources or self.tags):
            raise ValueError("an existing material is linked as it is: give only material_id")
        return self

    def get_fields(self) -> MaterialFields:
        if self.title is None:
            raise ValueError("an existing material has no fields to save")
        return MaterialFields(
            title=self.title, body=self.body, sources=self.sources, tags=self.tags
        )


class SourceRead(BaseModel):
    url: str
    title: str | None


class MaterialSummary(BaseModel):
    """A material in a list: its body only as a short excerpt."""

    id: uuid.UUID
    title: str
    excerpt: str | None
    origin: MaterialOrigin
    tags: list[str]
    sources: list[SourceRead]
    read_state: ReadState
    read_at: datetime | None
    ticket_count: int
    skill_count: int
    created_at: datetime
    updated_at: datetime


class MaterialListResponse(BaseModel):
    items: list[MaterialSummary]
    total: int


class MaterialBulkDelete(BaseModel):
    """Materials to delete at once: as many as the library shows on a page."""

    model_config = ConfigDict(extra="forbid")
    ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_BULK_DELETE)


class MaterialBulkDeleteResult(BaseModel):
    # Ids that aren't the caller's materials (or are gone) are skipped, not
    # reported: telling them apart would leak another user's ids.
    deleted: int


class SectionRead(BaseModel):
    slug: str
    title: str


class LinkedTicketRead(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    linked_by: MaterialOrigin


class LinkedSkillRead(BaseModel):
    id: uuid.UUID
    title: str
    learning_goal_id: uuid.UUID
    goal_title: str


class CitingQuestionRead(BaseModel):
    """A skill test question that draws on this material."""

    learning_skill_id: uuid.UUID
    skill_title: str
    question_number: int
    section: str | None
    section_title: str | None


class CreatedForRead(BaseModel):
    """The ticket or learning goal a material was created for; it is deleted
    with it unless something else uses it."""

    kind: Literal["ticket", "goal"]
    id: uuid.UUID
    title: str


class MaterialRead(MaterialSummary):
    created_for: CreatedForRead | None
    body: str | None
    body_updated_at: datetime
    sections: list[SectionRead]
    tickets: list[LinkedTicketRead]
    skills: list[LinkedSkillRead]
    citations: list[CitingQuestionRead]


TicketLinkKind = Literal["ticket", "ancestor"]


class TicketMaterialRead(BaseModel):
    """A material as a ticket sees it: linked to it, or to one of its
    ancestors. No body, so a ``tickets:read`` token sees titles only."""

    id: uuid.UUID
    title: str
    origin: MaterialOrigin
    tags: list[str]
    read_state: ReadState
    linked_from: TicketLinkKind
    # Set when linked_from is "ancestor": the nearest ancestor holding it.
    ancestor_ticket_id: uuid.UUID | None
    ancestor_title: str | None


class TicketMaterialListResponse(BaseModel):
    items: list[TicketMaterialRead]


class CitationRead(BaseModel):
    """What a test question draws on, as it was when the test was written."""

    material_id: uuid.UUID
    material_title: str
    section: str | None
    section_title: str | None
    excerpt: str | None
