"""Demo session lifecycle API routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.constants import API_V1_PREFIX
from app.dependencies import (
    check_demo_create_rate_limit,
    check_general_rate_limit,
    get_demo_manager,
    require_demo_session_id,
)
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
    session_id: Annotated[str, Depends(require_demo_session_id)],
) -> DemoStatusResponse:
    """Return active demo session status."""
    session = await demo_manager.get_session(session_id)
    return demo_manager.build_status(session)


@router.delete(
    "/session",
    response_model=DeleteResponse,
    dependencies=[Depends(check_general_rate_limit)],
)
async def end_demo_session(
    demo_manager: Annotated[DemoSessionManager, Depends(get_demo_manager)],
    session_id: Annotated[str, Depends(require_demo_session_id)],
) -> DeleteResponse:
    """Discard active demo session."""
    await demo_manager.delete_session(session_id)
    return DeleteResponse(deleted=True)
