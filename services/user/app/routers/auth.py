from fastapi import APIRouter, status

from app.deps import ServiceDep
from app.schemas import LoginRequest, RefreshRequest, RegisterRequest, TokenResponse

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, service: ServiceDep):
    return await service.register(body)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, service: ServiceDep):
    return await service.login(body)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, service: ServiceDep):
    return await service.refresh(body.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshRequest, service: ServiceDep):
    await service.logout(body.refresh_token)
