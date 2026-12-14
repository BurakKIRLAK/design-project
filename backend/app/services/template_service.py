"""Account-level shelf template business service."""

from __future__ import annotations

import uuid
from collections.abc import Callable

from app.constants import (
    ERR_DUPLICATE_TEMPLATE,
    ERR_ITEM_NOT_FOUND,
    ERR_TEMPLATE_LIMIT_REACHED,
    ERR_UNAUTHORIZED,
    MAX_TEMPLATES_PER_USER,
)
from app.exceptions import (
    AuthenticationError,
    BoundaryError,
    DuplicateTemplateError,
    ItemNotFoundError,
)
from app.models import ShelfTemplate, ShelfTemplateSpec
from app.schemas import (
    DeleteResponse,
    DemoStatusResponse,
    ShelfTemplateCreate,
    ShelfTemplateListResponse,
    ShelfTemplateResponse,
)
from app.services.store_backends import (
    ActorContext,
    DemoSessionManagerProtocol,
    StoreLockRegistryProtocol,
)
from app.storage.demo_store import DemoSession
from app.storage.template_repository import TemplateRepository


def _default_id_generator() -> str:
    return str(uuid.uuid4())


def _template_to_response(
    template: ShelfTemplate,
    demo_status: DemoStatusResponse | None = None,
) -> ShelfTemplateResponse:
    return ShelfTemplateResponse(
        template_id=template.template_id,
        name=template.name,
        width=template.width,
        height=template.height,
        shape=template.shape,
        shelf_type=template.shelf_type,
        color=template.color,
        icon=template.icon,
        demo_status=demo_status,
    )


class TemplateService:
    """Coordinate shelf template operations for manager and demo."""

    def __init__(
        self,
        template_repo: TemplateRepository,
        demo_manager: DemoSessionManagerProtocol,
        store_locks: StoreLockRegistryProtocol,
        id_generator: Callable[[], str] | None = None,
    ) -> None:
        """Initialize template service."""
        self._template_repo = template_repo
        self._demo_manager = demo_manager
        self._store_locks = store_locks
        self._id_generator = _default_id_generator if id_generator is None else id_generator

    async def list_templates(self, actor: ActorContext) -> ShelfTemplateListResponse:
        """List saved shelf templates for actor."""
        if actor.is_demo:
            templates, demo_status = await self._demo_manager.run_read_op(
                self._require_demo_id(actor),
                lambda session: list(session.templates.values()),
            )
            return ShelfTemplateListResponse(
                templates=[_template_to_response(item) for item in templates],
                demo_status=demo_status,
            )

        owner_id = self._require_owner_id(actor)
        templates = await self._template_repo.list_by_owner(owner_id)
        return ShelfTemplateListResponse(
            templates=[_template_to_response(item) for item in templates],
        )

    async def create_template(
        self,
        actor: ActorContext,
        payload: ShelfTemplateCreate,
    ) -> ShelfTemplateResponse:
        """Create new reusable shelf template."""
        template = ShelfTemplate(
            ShelfTemplateSpec(
                template_id=self._id_generator(),
                name=payload.name,
                width=payload.width,
                height=payload.height,
                shape=payload.shape,
                shelf_type=payload.shelf_type,
                color=payload.color,
                icon=payload.icon,
            )
        )
        if actor.is_demo:

            def _op(session: DemoSession) -> ShelfTemplate:
                if len(session.templates) >= MAX_TEMPLATES_PER_USER:
                    raise BoundaryError(
                        ERR_TEMPLATE_LIMIT_REACHED.format(limit=MAX_TEMPLATES_PER_USER)
                    )
                if any(item.name == template.name for item in session.templates.values()):
                    raise DuplicateTemplateError(ERR_DUPLICATE_TEMPLATE.format(name=template.name))
                session.templates[template.template_id] = template
                return template

            created, demo_status = await self._demo_manager.run_mutating_op(
                self._require_demo_id(actor),
                _op,
            )
            return _template_to_response(created, demo_status=demo_status)

        owner_id = self._require_owner_id(actor)
        async with self._store_locks.for_owner(owner_id):
            created = await self._template_repo.create_template(template, owner_id)
        return _template_to_response(created)

    async def delete_template(self, actor: ActorContext, template_id: str) -> DeleteResponse:
        """Delete shelf template belonging to actor."""
        if actor.is_demo:

            def _op(session: DemoSession) -> None:
                if template_id not in session.templates:
                    raise ItemNotFoundError(
                        ERR_ITEM_NOT_FOUND.format(item="Template", identifier=template_id)
                    )
                del session.templates[template_id]

            _, demo_status = await self._demo_manager.run_mutating_op(
                self._require_demo_id(actor),
                _op,
            )
            return DeleteResponse(deleted=True, demo_status=demo_status)

        owner_id = self._require_owner_id(actor)
        async with self._store_locks.for_owner(owner_id):
            await self._template_repo.delete_template(template_id, owner_id)
        return DeleteResponse(deleted=True)

    def _require_demo_id(self, actor: ActorContext) -> str:
        if not actor.demo_session_id:
            raise AuthenticationError(ERR_UNAUTHORIZED)
        return actor.demo_session_id

    def _require_owner_id(self, actor: ActorContext) -> str:
        if actor.user is None:
            raise AuthenticationError(ERR_UNAUTHORIZED)
        return actor.user.user_id
