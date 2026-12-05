"""Reading materials: the library, read state and links (ADR 0012).

Rules beyond the schemas:

- Every link joins a material and a ticket or skill of the same owner; a
  material or ticket that isn't the caller's reads as not found.
- A material is "updated" when its body changed after it was last read.
- A ticket sees its own materials and its ancestors' (nearest first), so a
  project's research shows on every subtask without being copied.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.knowledge.library import (
    KnowledgeNotFoundError,
    create_material,
    insert_ticket_link,
    now,
)
from productivity_system.knowledge.models import (
    Material,
    MaterialOrigin,
    SkillMaterial,
    TicketMaterial,
)
from productivity_system.knowledge.schemas import (
    MAX_EXCERPT_CHARS,
    CitingQuestionRead,
    CreatedForRead,
    LinkedSkillRead,
    LinkedTicketRead,
    MaterialCreate,
    MaterialFields,
    MaterialRead,
    MaterialSummary,
    MaterialUpdate,
    ReadFilter,
    ReadState,
    SectionRead,
    SourceRead,
    TicketMaterialRead,
)
from productivity_system.knowledge.sections import get_sections
from productivity_system.learning.models import LearningGoal, LearningSkill, SkillQuestion
from productivity_system.tickets.models import Ticket
from productivity_system.tickets.service import get_ticket_ancestors


def get_read_state(material: Material) -> ReadState:
    if material.read_at is None:
        return "unread"
    if material.read_at < material.body_updated_at:
        return "updated"
    return "read"


def _get_excerpt(body: str | None) -> str | None:
    if not body:
        return None
    if len(body) <= MAX_EXCERPT_CHARS:
        return body
    return body[:MAX_EXCERPT_CHARS].rstrip() + "…"


def _get_sources(material: Material) -> list[SourceRead]:
    return [SourceRead(url=s["url"], title=s.get("title")) for s in material.sources]


def _get_summary(material: Material, ticket_count: int, skill_count: int) -> MaterialSummary:
    return MaterialSummary(
        id=material.id,
        title=material.title,
        excerpt=_get_excerpt(material.body),
        origin=material.origin,
        tags=list(material.tags),
        sources=_get_sources(material),
        read_state=get_read_state(material),
        read_at=material.read_at,
        ticket_count=ticket_count,
        skill_count=skill_count,
        created_at=material.created_at,
        updated_at=material.updated_at,
    )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


_TICKET_COUNT = (
    select(func.count())
    .where(TicketMaterial.material_id == Material.id)
    .correlate(Material)
    .scalar_subquery()
)
_SKILL_COUNT = (
    select(func.count())
    .where(SkillMaterial.material_id == Material.id)
    .correlate(Material)
    .scalar_subquery()
)


async def list_materials(
    db: AsyncSession,
    owner_id: uuid.UUID,
    *,
    read: ReadFilter | None = None,
    tag: str | None = None,
    query: str | None = None,
    ticket_id: uuid.UUID | None = None,
    learning_goal_id: uuid.UUID | None = None,
    learning_skill_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[MaterialSummary], int]:
    """The owner's materials, most recently updated first; a skill's in
    reading order. Returns one page and the total that match.

    ``ticket_id`` is a project: materials linked to that ticket or any of its
    subtasks. ``learning_goal_id`` matches the reading of any of its skills."""
    filters = [Material.owner_id == owner_id]
    if read == "unread":
        filters.append(or_(Material.read_at.is_(None), Material.read_at < Material.body_updated_at))
    elif read == "read":
        filters.append(Material.read_at >= Material.body_updated_at)
    if tag:
        filters.append(Material.tags.contains([tag.strip().lower()]))
    if query:
        pattern = f"%{_escape_like(query)}%"
        filters.append(
            or_(
                Material.title.ilike(pattern, escape="\\"),
                Material.body.ilike(pattern, escape="\\"),
            )
        )

    if ticket_id is not None:
        tree = (
            select(Ticket.id)
            .where(Ticket.id == ticket_id, Ticket.owner_id == owner_id)
            .cte("project_tree", recursive=True)
        )
        tree = tree.union_all(select(Ticket.id).where(Ticket.parent_id == tree.c.id))
        linked = select(TicketMaterial.material_id).where(
            TicketMaterial.ticket_id.in_(select(tree.c.id))
        )
        filters.append(Material.id.in_(linked))
    if learning_goal_id is not None:
        in_goal = (
            select(SkillMaterial.material_id)
            .join(LearningSkill, LearningSkill.id == SkillMaterial.learning_skill_id)
            .where(LearningSkill.learning_goal_id == learning_goal_id)
        )
        filters.append(Material.id.in_(in_goal))

    stmt = select(Material, _TICKET_COUNT, _SKILL_COUNT).where(*filters)
    count = select(func.count()).select_from(Material).where(*filters)
    if learning_skill_id is not None:
        on_skill = and_(
            SkillMaterial.material_id == Material.id,
            SkillMaterial.learning_skill_id == learning_skill_id,
        )
        stmt = stmt.join(SkillMaterial, on_skill).order_by(SkillMaterial.position)
        count = count.join(SkillMaterial, on_skill)
    else:
        stmt = stmt.order_by(Material.updated_at.desc(), Material.id.desc())

    rows = (await db.execute(stmt.limit(limit).offset(offset))).all()
    total = (await db.execute(count)).scalar_one()
    return [_get_summary(m, tickets, skills) for m, tickets, skills in rows], total


async def _get_created_for(db: AsyncSession, material: Material) -> CreatedForRead | None:
    if material.created_for_ticket_id is not None:
        title = await db.scalar(
            select(Ticket.title).where(Ticket.id == material.created_for_ticket_id)
        )
        if title is not None:
            return CreatedForRead(kind="ticket", id=material.created_for_ticket_id, title=title)
    if material.created_for_goal_id is not None:
        title = await db.scalar(
            select(LearningGoal.title).where(LearningGoal.id == material.created_for_goal_id)
        )
        if title is not None:
            return CreatedForRead(kind="goal", id=material.created_for_goal_id, title=title)
    return None


async def get_material_read(db: AsyncSession, material: Material) -> MaterialRead:
    tickets = (
        await db.execute(
            select(Ticket.id, Ticket.title, Ticket.status, TicketMaterial.linked_by)
            .join(TicketMaterial, TicketMaterial.ticket_id == Ticket.id)
            .where(TicketMaterial.material_id == material.id)
            .order_by(TicketMaterial.created_at, Ticket.id)
        )
    ).all()
    skills = (
        await db.execute(
            select(LearningSkill.id, LearningSkill.title, LearningGoal.id, LearningGoal.title)
            .join(SkillMaterial, SkillMaterial.learning_skill_id == LearningSkill.id)
            .join(LearningGoal, LearningGoal.id == LearningSkill.learning_goal_id)
            .where(SkillMaterial.material_id == material.id)
            .order_by(LearningGoal.created_at, LearningSkill.position)
        )
    ).all()
    citations = (
        await db.execute(
            select(SkillQuestion, LearningSkill.title)
            .join(LearningSkill, LearningSkill.id == SkillQuestion.learning_skill_id)
            .join(LearningGoal, LearningGoal.id == LearningSkill.learning_goal_id)
            .where(
                LearningGoal.owner_id == material.owner_id,
                SkillQuestion.citation["material_id"].astext == str(material.id),
            )
            .order_by(LearningSkill.title, SkillQuestion.position)
        )
    ).all()
    summary = _get_summary(material, len(tickets), len(skills))
    return MaterialRead(
        **summary.model_dump(),
        created_for=await _get_created_for(db, material),
        body=material.body,
        body_updated_at=material.body_updated_at,
        sections=[SectionRead(slug=s.slug, title=s.title) for s in get_sections(material.body)],
        tickets=[
            LinkedTicketRead(id=t[0], title=t[1], status=t[2].value, linked_by=t[3])
            for t in tickets
        ],
        skills=[
            LinkedSkillRead(id=s[0], title=s[1], learning_goal_id=s[2], goal_title=s[3])
            for s in skills
        ],
        citations=[
            CitingQuestionRead(
                learning_skill_id=question.learning_skill_id,
                skill_title=skill_title,
                question_number=question.position + 1,
                section=(question.citation or {}).get("section"),
                section_title=(question.citation or {}).get("section_title"),
            )
            for question, skill_title in citations
        ],
    )


async def _check_tickets(
    db: AsyncSession, owner_id: uuid.UUID, ticket_ids: Sequence[uuid.UUID]
) -> None:
    wanted = set(ticket_ids)
    if not wanted:
        return
    owned = set(
        (
            await db.execute(
                select(Ticket.id).where(Ticket.id.in_(wanted), Ticket.owner_id == owner_id)
            )
        ).scalars()
    )
    if owned != wanted:
        raise KnowledgeNotFoundError("Ticket not found")


async def create_material_with_links(
    db: AsyncSession, owner_id: uuid.UUID, payload: MaterialCreate, origin: MaterialOrigin
) -> Material:
    await _check_tickets(db, owner_id, payload.ticket_ids)
    fields = MaterialFields(
        title=payload.title, body=payload.body, sources=payload.sources, tags=payload.tags
    )
    # The first ticket is the one it was saved for: deleting that ticket
    # deletes the material, unless it is used elsewhere by then.
    material = await create_material(
        db,
        owner_id,
        fields,
        origin,
        created_for_ticket_id=payload.ticket_ids[0] if payload.ticket_ids else None,
    )
    for ticket_id in dict.fromkeys(payload.ticket_ids):
        await insert_ticket_link(db, ticket_id, material.id, origin)
    return material


class MaterialChangedError(Exception):
    """The material changed after the caller read it."""


async def update_material(
    db: AsyncSession, material: Material, payload: MaterialUpdate
) -> Material:
    if payload.expected_updated_at is not None and (
        payload.expected_updated_at != material.updated_at
    ):
        raise MaterialChangedError(
            "This material changed since you read it (updated_at "
            f"{material.updated_at.isoformat()}). Read it again and redo the edit on the new "
            "version."
        )
    given = payload.model_fields_set
    if "title" in given and payload.title is not None:
        material.title = payload.title
    if "body" in given and payload.body != material.body:
        material.body = payload.body
        material.body_updated_at = now()
    if "sources" in given and payload.sources is not None:
        material.sources = [s.model_dump() for s in payload.sources]
    if "tags" in given and payload.tags is not None:
        material.tags = payload.tags
    material.updated_at = now()
    await db.flush()
    await db.refresh(material)
    return material


async def delete_material(db: AsyncSession, material: Material) -> None:
    await db.delete(material)
    await db.flush()


async def delete_materials(db: AsyncSession, owner_id: uuid.UUID, ids: Sequence[uuid.UUID]) -> int:
    """Deletes the owner's materials among ids in one statement; returns how
    many. Links go with them (FK CASCADE); citations are snapshots and stay."""
    deleted = await db.scalars(
        delete(Material)
        .where(Material.owner_id == owner_id, Material.id.in_(set(ids)))
        .returning(Material.id)
        .execution_options(synchronize_session=False)
    )
    return len(deleted.all())


async def update_material_read(db: AsyncSession, material: Material, *, is_read: bool) -> Material:
    # Reading isn't an edit, so updated_at (the library's order) stays put.
    material.read_at = now() if is_read else None
    await db.flush()
    await db.refresh(material)
    return material


# Ticket links ---------------------------------------------------------------


async def create_ticket_link(
    db: AsyncSession, ticket: Ticket, material: Material, origin: MaterialOrigin
) -> None:
    await insert_ticket_link(db, ticket.id, material.id, origin)
    await db.flush()


async def delete_ticket_link(db: AsyncSession, ticket: Ticket, material: Material) -> None:
    await db.execute(
        delete(TicketMaterial).where(
            TicketMaterial.ticket_id == ticket.id, TicketMaterial.material_id == material.id
        )
    )
    await db.flush()


async def list_ticket_materials(db: AsyncSession, ticket: Ticket) -> list[TicketMaterialRead]:
    """The ticket's own materials in the order they were linked, then its
    ancestors' that it doesn't hold itself, nearest ancestor first."""
    ancestors = list(reversed(await get_ticket_ancestors(db, ticket)))
    holders = [ticket.id, *(a.id for a in ancestors)]
    titles = {a.id: a.title for a in ancestors}
    rows = (
        await db.execute(
            select(Material, TicketMaterial.ticket_id)
            .join(TicketMaterial, TicketMaterial.material_id == Material.id)
            .where(TicketMaterial.ticket_id.in_(holders), Material.owner_id == ticket.owner_id)
            .order_by(TicketMaterial.created_at, Material.id)
        )
    ).all()
    rank = {holder: index for index, holder in enumerate(holders)}
    nearest: dict[uuid.UUID, tuple[Material, uuid.UUID]] = {}
    for material, holder in sorted(rows, key=lambda row: rank[row[1]]):
        nearest.setdefault(material.id, (material, holder))
    ordered = sorted(nearest.values(), key=lambda pair: rank[pair[1]])
    return [
        TicketMaterialRead(
            id=material.id,
            title=material.title,
            origin=material.origin,
            tags=list(material.tags),
            read_state=get_read_state(material),
            linked_from="ticket" if holder == ticket.id else "ancestor",
            ancestor_ticket_id=None if holder == ticket.id else holder,
            ancestor_title=titles.get(holder),
        )
        for material, holder in ordered
    ]


# Skill links ----------------------------------------------------------------


async def get_skill_id(
    db: AsyncSession, owner_id: uuid.UUID, skill_id: uuid.UUID
) -> uuid.UUID | None:
    """``skill_id`` when the skill is the owner's, else None."""
    stmt = (
        select(LearningSkill.id)
        .join(LearningGoal, LearningGoal.id == LearningSkill.learning_goal_id)
        .where(LearningSkill.id == skill_id, LearningGoal.owner_id == owner_id)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_skill_link(db: AsyncSession, skill_id: uuid.UUID, material: Material) -> None:
    """Appends ``material`` to the skill's reading list (no-op if it's there)."""
    last = (
        await db.execute(
            select(func.max(SkillMaterial.position)).where(
                SkillMaterial.learning_skill_id == skill_id
            )
        )
    ).scalar_one()
    await db.execute(
        insert(SkillMaterial)
        .values(
            learning_skill_id=skill_id,
            material_id=material.id,
            position=0 if last is None else last + 1,
        )
        .on_conflict_do_nothing()
    )
    await db.flush()


async def delete_skill_link(db: AsyncSession, skill_id: uuid.UUID, material: Material) -> None:
    await db.execute(
        delete(SkillMaterial).where(
            SkillMaterial.learning_skill_id == skill_id, SkillMaterial.material_id == material.id
        )
    )
    await db.flush()
