from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.service import EnquiryService


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessionmaker() as session:
        yield session


def get_service(request: Request, session: Annotated[AsyncSession, Depends(get_session)]) -> EnquiryService:
    return EnquiryService(session, request.app.state.properties)


ServiceDep = Annotated[EnquiryService, Depends(get_service)]
