"""The part of the library other components build on (ADR 0012).

Learning maps and ticket descriptions create and link materials through these
functions. This module imports no other component, so ``learning`` and
``tickets`` can depend on it without an import cycle.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from fastapi import Request
from sqlalchemy import column, delete, exists, select, table
from sqlalchemy.dialects.postgresql import UUID, insert
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.knowledge.models import (
    Material,
    MaterialOrigin,
    SkillMaterial,
    TicketMaterial,
)
from productivity_system.knowledge.schemas import MaterialFields, SkillMaterialInput
from productivity_system.knowledge.sections import get_material_references

# Just the columns the cleanup below needs: importing learning.models would
# load the learning package, which imports this module (a cycle).
_learning_skills = table(
    "learning_skills",
    column("id", UUID(as_uuid=True)),
    column("learning_goal_id", UUID(as_uuid=True)),
)


def now() -> datetime:
    return datetime.now(UTC)


class KnowledgeNotFoundError(LookupError):
    """A material, ticket or skill named in the request isn't the caller's."""


def get_request_origin(request: Request) -> MaterialOrigin:
    """ChatGPT when the request came with an API token, else the owner.

    Only routes that accept a token through ``require_scope`` reach here,
    and that dependency has already checked the token."""
    if request.headers.get("authorization") is not None:
        return MaterialOrigin.CHATGPT
    return MaterialOrigin.OWNER


async def get_material(
    db: AsyncSession, owner_id: uuid.UUID, material_id: uuid.UUID
) -> Material | None:
    stmt = select(Material).where(Material.id == material_id, Material.owner_id == owner_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_material(
    db: AsyncSession,
    owner_id: uuid.UUID,
    fields: MaterialFields,
    origin: MaterialOrigin,
    *,
    created_for_ticket_id: uuid.UUID | None = None,
    created_for_goal_id: uuid.UUID | None = None,
) -> Material:
    created = now()
    material = Material(
        id=uuid.uuid4(),
        owner_id=owner_id,
        created_for_ticket_id=created_for_ticket_id,
        created_for_goal_id=created_for_goal_id,
        title=fields.title,
        body=fields.body,
        sources=[s.model_dump() for s in fields.sources],
        tags=fields.tags,
        origin=origin,
        body_updated_at=created,
    )
    db.add(material)
    await db.flush()
    await db.refresh(material)
    return material


async def list_skill_materials(db: AsyncSession, skill_id: uuid.UUID) -> list[Material]:
    stmt = (
        select(Material)
        .join(SkillMaterial, SkillMaterial.material_id == Material.id)
        .where(SkillMaterial.learning_skill_id == skill_id)
        .order_by(SkillMaterial.position)
    )
    return list((await db.execute(stmt)).scalars())


async def create_skill_materials(
    db: AsyncSession,
    owner_id: uuid.UUID,
    skill_id: uuid.UUID,
    goal_id: uuid.UUID,
    inputs: Sequence[SkillMaterialInput],
    origin: MaterialOrigin,
) -> list[Material]:
    """Gives a new skill its reading list, in the order given: existing
    materials by id, new ones saved to the library first, as created for the
    goal (so they go when it does)."""
    materials: list[Material] = []
    for item in inputs:
        if item.material_id is not None:
            found = await get_material(db, owner_id, item.material_id)
            if found is None:
                raise KnowledgeNotFoundError(f"Material {item.material_id} not found")
            material = found
        else:
            material = await create_material(
                db, owner_id, item.get_fields(), origin, created_for_goal_id=goal_id
            )
        if any(m.id == material.id for m in materials):
            continue
        db.add(
            SkillMaterial(
                learning_skill_id=skill_id, material_id=material.id, position=len(materials)
            )
        )
        materials.append(material)
    await db.flush()
    return materials


async def delete_materials_created_for_ticket(db: AsyncSession, ticket_id: uuid.UUID) -> None:
    """Call before deleting a ticket: deletes the materials created for it that
    nothing else uses. One also linked to another ticket or to a skill stays;
    the FK then clears what it was created for."""
    in_use = exists().where(
        TicketMaterial.material_id == Material.id, TicketMaterial.ticket_id != ticket_id
    ) | exists().where(SkillMaterial.material_id == Material.id)
    await db.execute(
        delete(Material)
        .where(Material.created_for_ticket_id == ticket_id, ~in_use)
        .execution_options(synchronize_session=False)
    )


async def delete_materials_created_for_goal(db: AsyncSession, goal_id: uuid.UUID) -> None:
    """Call before deleting a learning goal: deletes the materials its map
    created that nothing outside the goal uses (a ticket, another goal's skill)."""
    other_goal = (
        select(SkillMaterial.material_id)
        .join(_learning_skills, _learning_skills.c.id == SkillMaterial.learning_skill_id)
        .where(_learning_skills.c.learning_goal_id != goal_id)
    )
    in_use = exists().where(TicketMaterial.material_id == Material.id) | Material.id.in_(other_goal)
    await db.execute(
        delete(Material)
        .where(Material.created_for_goal_id == goal_id, ~in_use)
        .execution_options(synchronize_session=False)
    )


async def insert_ticket_link(
    db: AsyncSession, ticket_id: uuid.UUID, material_id: uuid.UUID, origin: MaterialOrigin
) -> None:
    await db.execute(
        insert(TicketMaterial)
        .values(ticket_id=ticket_id, material_id=material_id, linked_by=origin)
        .on_conflict_do_nothing()
    )


async def create_referenced_ticket_links(
    db: AsyncSession,
    owner_id: uuid.UUID,
    ticket_id: uuid.UUID,
    markdown: str | None,
    origin: MaterialOrigin,
) -> None:
    """Links every material ``markdown`` references to the ticket. A
    reference to a material that isn't the owner's is left as plain text."""
    referenced = get_material_references(markdown)
    if not referenced:
        return
    owned = (
        await db.execute(
            select(Material.id).where(Material.id.in_(referenced), Material.owner_id == owner_id)
        )
    ).scalars()
    for material_id in owned:
        await insert_ticket_link(db, ticket_id, material_id, origin)
    await db.flush()
