from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from app.api.auth import (
    AdminSession,
    get_current_admin,
)

from app.api.preview_service import (
    PreviewService,
    PreviewNotReadyError,
    PreviewUnavailableError,
)

from app.api.schemas import PreviewURLResponse


router = APIRouter(
    prefix="/projects",
    tags=["Website Preview"],
)


CurrentAdmin = Annotated[
    AdminSession,
    Depends(get_current_admin),
]


@router.post(
    "/{project_id}/preview",
    response_model=PreviewURLResponse,
)
def create_preview(
    project_id: str,
    request: Request,
    session: CurrentAdmin,
) -> PreviewURLResponse:

    service: PreviewService = (
        request.app.state.preview_service
    )

    background_manager = (
        request.app.state.background_task_manager
    )

    project_manager = (
        request.app.state.project_manager
    )

    operation_lock = (
        request.app.state.project_operation_lock
    )

    with operation_lock:

        # Verify ownership before checking active jobs
        project_manager.get_project(
            project_id=project_id,
            owner=session.username,
        )

        if background_manager.has_active_job(
            project_id
        ):
            raise HTTPException(
                status_code=409,
                detail="Project has an active job.",
            )

        try:

            return service.issue_preview(
                project_id=project_id,
                owner=session.username,
            )

        except PreviewNotReadyError as exc:

            raise HTTPException(
                status_code=409,
                detail=str(exc),
            ) from None

        except PreviewUnavailableError:

            raise HTTPException(
                status_code=503,
                detail="Preview service is unavailable.",
            ) from None