"""Demo session lifecycle API routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, status

from app.constants import API_V1_PREFIX, ERR_UNAUTHORIZED, HEADER_DEMO_SESSION
from app.dependencies import (
    check_demo_create_rate_limit,
    check_general_rate_limit,
    get_demo_manager,
)
from app.exceptions import AuthenticationError
from app.schemas import DeleteResponse, DemoSessionResponse, DemoStatusResponse
from app.storage.demo_store import DemoSessionManager

router = APIRouter(prefix=f"{API_V1_PREFIX}/demo", tags=["demo"])


@router.post(
    "/session",
    response_model=DemoSessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_demo_create_rate_limit)],
)
async def create_demo_session(
    demo_manager: Annotated[DemoSessionManager, Depends(get_demo_manager)],
) -> DemoSessionResponse:
    """Create isolated RAM demo session."""
    session = await demo_manager.create_session()
    return DemoSessionResponse(
        session_id=session.session_id,
        demo_status=demo_manager.build_status(session),
    )


@router.get(
    "/session",
    response_model=DemoStatusResponse,
    dependencies=[Depends(check_general_rate_limit)],
)
async def get_demo_status(
    demo_manager: Annotated[DemoSessionManager, Depends(get_demo_manager)],
    x_demo_session: Annotated[str | None, Header(alias=HEADER_DEMO_SESSION)] = None,
) -> DemoStatusResponse:
    """Return active demo session status."""
    if x_demo_session is None or not x_demo_session.strip():
        raise AuthenticationError(ERR_UNAUTHORIZED)
    session = await demo_manager.get_session(x_demo_session.strip())
    return demo_manager.build_status(session)


@router.delete(
    "/session",
    response_model=DeleteResponse,
    dependencies=[Depends(check_general_rate_limit)],
)
async def end_demo_session(
    demo_manager: Annotated[DemoSessionManager, Depends(get_demo_manager)],
    x_demo_session: Annotated[str | None, Header(alias=HEADER_DEMO_SESSION)] = None,
) -> DeleteResponse:
    """Discard active demo session."""
    if x_demo_session is None or not x_demo_session.strip():
        raise AuthenticationError(ERR_UNAUTHORIZED)
    await demo_manager.delete_session(x_demo_session.strip())
    return DeleteResponse(deleted=True)
