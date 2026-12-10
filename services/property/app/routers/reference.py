from fastapi import APIRouter

from app.deps import ServiceDep
from app.schemas import AmenityOut, LocalityOut

router = APIRouter(prefix="/api/v1", tags=["reference"])


@router.get("/localities", response_model=list[LocalityOut])
async def localities(service: ServiceDep):
    return await service.repo.list_localities()


@router.get("/amenities", response_model=list[AmenityOut])
async def amenities(service: ServiceDep):
    return await service.repo.list_amenities()
