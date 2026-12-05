"""Reading material routes (ADR 0012).

Token access, so ChatGPT can save and look up material but not curate it:

- ``knowledge:read``: list, search and read materials.
- ``knowledge:write``: save a new material, optionally linked to tickets,
  and edit a material's content (title, body, sources, tags) given the
  ``expected_updated_at`` it read, so it never overwrites the user's edit.
- ``tickets:read``: a ticket's materials (titles and read state, no bodies).

Deleting a material (one, or many with bulk-delete), marking it read or
unread, and linking or unlinking it by hand are cookie-only.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.api_tokens import ApiTokenScope, require_scope
from productivity_system.auth import get_current_user
from productivity_system.auth.models import User
from productivity_system.db import get_session
from productivity_system.knowledge.library import (
    KnowledgeNotFoundError,
    get_material,
    get_request_origin,
)
from productivity_system.knowledge.models import Material, MaterialOrigin
from productivity_system.knowledge.schemas import (
    MaterialBulkDelete,
    MaterialBulkDeleteResult,
    MaterialCreate,
    MaterialListResponse,
    MaterialRead,
    MaterialUpdate,
    ReadFilter,
    TicketMaterialListResponse,
)
from productivity_system.knowledge.service import (
    MaterialChangedError,
    create_material_with_links,
    create_skill_link,
    create_ticket_link,
    delete_material,
    delete_materials,
    delete_skill_link,
    delete_ticket_link,
    get_material_read,
    get_skill_id,
    list_materials,
    list_ticket_materials,
    update_material,
    update_material_read,
)
from productivity_system.tickets.models import Ticket
from productivity_system.tickets.service import get_ticket

DbDep = Annotated[AsyncSession, Depends(get_session)]
UserDep = Annotated[User, Depends(get_current_user)]
ReaderDep = Annotated[User, Depends(require_scope(ApiTokenScope.KNOWLEDGE_READ))]
WriterDep = Annotated[User, Depends(require_scope(ApiTokenScope.KNOWLEDGE_WRITE))]
TicketReaderDep = Annotated[User, Depends(require_scope(ApiTokenScope.TICKETS_READ))]

materials_router = APIRouter(prefix="/materials", tags=["knowledge"])
ticket_materials_router = APIRouter(prefix="/tickets/{ticket_id}/materials", tags=["knowledge"])
skill_materials_router = APIRouter(
    prefix="/learning-skills/{skill_id}/materials", tags=["knowledge"]
)


def _not_found(what: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{what} not found")


async def _require_material(db: AsyncSession, user: User, material_id: uuid.UUID) -> Material:
    material = await get_material(db, user.id, material_id)
    if material is None:
        raise _not_found("Material")
    return material


async def _require_ticket(db: AsyncSession, user: User, ticket_id: uuid.UUID) -> Ticket:
    ticket = await get_ticket(db, user.id, ticket_id)
    if ticket is None:
        raise _not_found("Ticket")
    return ticket


async def _require_skill(db: AsyncSession, user: User, skill_id: uuid.UUID) -> uuid.UUID:
    found = await get_skill_id(db, user.id, skill_id)
    if found is None:
        raise _not_found("Skill")
    return found


@materials_router.get("", response_model=MaterialListResponse)
async def list_materials_endpoint(
    db: DbDep,
    current_user: ReaderDep,
    read: Annotated[ReadFilter | None, Query()] = None,
    tag: Annotated[str | None, Query(max_length=50)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    # A project: the ticket and all its subtasks.
    ticket_id: Annotated[uuid.UUID | None, Query()] = None,
    learning_goal_id: Annotated[uuid.UUID | None, Query()] = None,
    learning_skill_id: Annotated[uuid.UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MaterialListResponse:
    items, total = await list_materials(
        db,
        current_user.id,
        read=read,
        tag=tag,
        query=q.strip() if q and q.strip() else None,
        ticket_id=ticket_id,
        learning_goal_id=learning_goal_id,
        learning_skill_id=learning_skill_id,
        limit=limit,
        offset=offset,
    )
    return MaterialListResponse(items=items, total=total)


@materials_router.post("", response_model=MaterialRead, status_code=status.HTTP_201_CREATED)
async def create_material_endpoint(
    payload: MaterialCreate, request: Request, db: DbDep, current_user: WriterDep
) -> MaterialRead:
    try:
        material = await create_material_with_links(
            db, current_user.id, payload, get_request_origin(request)
        )
    except KnowledgeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return await get_material_read(db, material)


@materials_router.post("/bulk-delete", response_model=MaterialBulkDeleteResult)
async def delete_materials_endpoint(
    payload: MaterialBulkDelete, db: DbDep, current_user: UserDep
) -> MaterialBulkDeleteResult:
    return MaterialBulkDeleteResult(
        deleted=await delete_materials(db, current_user.id, payload.ids)
    )


@materials_router.get("/{material_id}", response_model=MaterialRead)
async def get_material_endpoint(
    material_id: uuid.UUID, db: DbDep, current_user: ReaderDep
) -> MaterialRead:
    return await get_material_read(db, await _require_material(db, current_user, material_id))


@materials_router.patch("/{material_id}", response_model=MaterialRead)
async def update_material_endpoint(
    material_id: uuid.UUID,
    payload: MaterialUpdate,
    request: Request,
    db: DbDep,
    current_user: WriterDep,
) -> MaterialRead:
    material = await _require_material(db, current_user, material_id)
    if (
        get_request_origin(request) is MaterialOrigin.CHATGPT
        and payload.expected_updated_at is None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="expected_updated_at is required: read the material first and pass its "
            "updated_at",
        )
    try:
        material = await update_material(db, material, payload)
    except MaterialChangedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return await get_material_read(db, material)


@materials_router.delete("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_material_endpoint(
    material_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> Response:
    await delete_material(db, await _require_material(db, current_user, material_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@materials_router.put("/{material_id}/read", response_model=MaterialRead)
async def mark_material_read_endpoint(
    material_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> MaterialRead:
    material = await _require_material(db, current_user, material_id)
    return await get_material_read(db, await update_material_read(db, material, is_read=True))


@materials_router.delete("/{material_id}/read", response_model=MaterialRead)
async def mark_material_unread_endpoint(
    material_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> MaterialRead:
    material = await _require_material(db, current_user, material_id)
    return await get_material_read(db, await update_material_read(db, material, is_read=False))


@ticket_materials_router.get("", response_model=TicketMaterialListResponse)
async def list_ticket_materials_endpoint(
    ticket_id: uuid.UUID, db: DbDep, current_user: TicketReaderDep
) -> TicketMaterialListResponse:
    ticket = await _require_ticket(db, current_user, ticket_id)
    return TicketMaterialListResponse(items=await list_ticket_materials(db, ticket))


@ticket_materials_router.put("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
async def link_ticket_material_endpoint(
    ticket_id: uuid.UUID, material_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> Response:
    ticket = await _require_ticket(db, current_user, ticket_id)
    material = await _require_material(db, current_user, material_id)
    await create_ticket_link(db, ticket, material, MaterialOrigin.OWNER)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@ticket_materials_router.delete("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_ticket_material_endpoint(
    ticket_id: uuid.UUID, material_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> Response:
    ticket = await _require_ticket(db, current_user, ticket_id)
    material = await _require_material(db, current_user, material_id)
    await delete_ticket_link(db, ticket, material)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@skill_materials_router.put("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
async def link_skill_material_endpoint(
    skill_id: uuid.UUID, material_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> Response:
    owned_skill_id = await _require_skill(db, current_user, skill_id)
    material = await _require_material(db, current_user, material_id)
    await create_skill_link(db, owned_skill_id, material)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@skill_materials_router.delete("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_skill_material_endpoint(
    skill_id: uuid.UUID, material_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> Response:
    owned_skill_id = await _require_skill(db, current_user, skill_id)
    material = await _require_material(db, current_user, material_id)
    await delete_skill_link(db, owned_skill_id, material)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
