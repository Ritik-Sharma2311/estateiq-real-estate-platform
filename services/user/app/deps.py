from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.service import UserService


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessionmaker() as session:
        yield session


def get_service(request: Request, session: Annotated[AsyncSession, Depends(get_session)]) -> UserService:
    return UserService(session, request.app.state.settings, request.app.state.redis)


ServiceDep = Annotated[UserService, Depends(get_service)]
