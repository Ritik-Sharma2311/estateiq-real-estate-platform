import uuid
from typing import Annotated

from estateiq_common.security import CurrentUser, current_user, require_roles
from fastapi import APIRouter, Depends, Query, status

from app.deps import ServiceDep
from app.schemas import (
    AdminUserCreate,
    AdminUserUpdate,
    FavoriteOut,
    ProfileUpdate,
    UserOut,
    UserPage,
    UserStats,
)

router = APIRouter(prefix="/api/v1", tags=["users"])
Admin = Annotated[CurrentUser, Depends(require_roles("ADMIN"))]
Me = Annotated[CurrentUser, Depends(current_user)]


@router.get("/users/me", response_model=UserOut)
async def me(service: ServiceDep, user: Me):
    return await service.get_me(user.id)


@router.patch("/users/me", response_model=UserOut)
async def update_me(body: ProfileUpdate, service: ServiceDep, user: Me):
    return await service.update_profile(user.id, body)


@router.get("/favorites", response_model=list[FavoriteOut])
async def list_favorites(service: ServiceDep, user: Me):
    return await service.list_favorites(user.id)


@router.put("/favorites/{property_id}", response_model=FavoriteOut)
async def add_favorite(property_id: uuid.UUID, service: ServiceDep, user: Me):
    return await service.add_favorite(user.id, property_id)


@router.delete("/favorites/{property_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_favorite(property_id: uuid.UUID, service: ServiceDep, user: Me):
    await service.remove_favorite(user.id, property_id)


@router.get("/admin/users", response_model=UserPage)
async def list_users(
    service: ServiceDep,
    _: Admin,
    q: Annotated[str | None, Query(max_length=100)] = None,
    role: Annotated[str | None, Query(pattern="^(CONSUMER|AGENT|ADMIN)$")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return await service.list_users(q, role, page, page_size)


@router.get("/admin/users/stats", response_model=UserStats)
async def user_stats(service: ServiceDep, _: Admin):
    return await service.stats()


@router.post("/admin/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(body: AdminUserCreate, service: ServiceDep, _: Admin):
    return await service.admin_create(body)


@router.patch("/admin/users/{user_id}", response_model=UserOut)
async def update_user(user_id: uuid.UUID, body: AdminUserUpdate, service: ServiceDep, actor: Admin):
    return await service.admin_update(actor.id, user_id, body)
