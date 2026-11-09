"""Manage personal API tokens. Session cookie only: a token cannot mint,
list or revoke tokens."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.api_tokens.schemas import (
    ApiTokenCreate,
    ApiTokenCreated,
    ApiTokenListResponse,
    ApiTokenRead,
)
from productivity_system.api_tokens.service import (
    TokenLimitReachedError,
    create_api_token,
    delete_api_token,
    get_api_token,
    get_api_tokens,
)
from productivity_system.auth import get_current_user
from productivity_system.auth.models import User
from productivity_system.db import get_session

router = APIRouter(prefix="/api-tokens", tags=["api-tokens"])

DbDep = Annotated[AsyncSession, Depends(get_session)]
UserDep = Annotated[User, Depends(get_current_user)]


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiTokenCreated)
async def create_api_token_endpoint(
    payload: ApiTokenCreate, db: DbDep, current_user: UserDep
) -> ApiTokenCreated:
    try:
        created = await create_api_token(
            db, current_user.id, name=payload.name, scopes=payload.scopes
        )
    except TokenLimitReachedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    read = ApiTokenRead.model_validate(created.row)
    return ApiTokenCreated(**read.model_dump(), token=created.secret)


@router.get("", response_model=ApiTokenListResponse)
async def list_api_tokens_endpoint(db: DbDep, current_user: UserDep) -> ApiTokenListResponse:
    rows = await get_api_tokens(db, current_user.id)
    return ApiTokenListResponse(items=[ApiTokenRead.model_validate(r) for r in rows])


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_api_token_endpoint(
    token_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> Response:
    token = await get_api_token(db, current_user.id, token_id)
    if token is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API token not found")
    await delete_api_token(db, token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
