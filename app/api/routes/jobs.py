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

from app.api.background_task_manager import (
    BackgroundTaskManager,
    JobConflictError,
    JobNotFoundError,
)

from app.api.project_manager import ProjectManager

from app.api.routes.projects import (
    get_project_manager,
)

from app.api.schemas import JobRecord


router = APIRouter(
    tags=["Background Jobs"],
)


def get_background_task_manager(
    request: Request,
) -> BackgroundTaskManager:

    return (
        request.app.state.background_task_manager
    )


CurrentAdmin = Annotated[
    AdminSession,
    Depends(get_current_admin),
]


BackgroundService = Annotated[
    BackgroundTaskManager,
    Depends(get_background_task_manager),
]


ProjectService = Annotated[
    ProjectManager,
    Depends(get_project_manager),
]


@router.get(
    "/jobs/{job_id}",
    response_model=JobRecord,
)
def get_job(
    job_id: str,
    session: CurrentAdmin,
    manager: BackgroundService,
) -> JobRecord:

    try:

        return manager.get_job(
            job_id=job_id,
            owner=session.username,
        )

    except JobNotFoundError:

        raise HTTPException(
            status_code=404,
            detail="Job not found.",
        )


@router.get(
    "/projects/{project_id}/jobs",
    response_model=list[JobRecord],
)
def list_project_jobs(
    project_id: str,
    session: CurrentAdmin,
    manager: BackgroundService,
    project_manager: ProjectService,
) -> list[JobRecord]:

    # Verify project ownership
    project_manager.get_project(
        project_id=project_id,
        owner=session.username,
    )

    return manager.list_jobs(
        project_id=project_id,
        owner=session.username,
    )


@router.post(
    "/jobs/{job_id}/cancel",
    response_model=JobRecord,
)
def cancel_job(
    job_id: str,
    session: CurrentAdmin,
    manager: BackgroundService,
) -> JobRecord:

    try:

        return manager.cancel_job(
            job_id=job_id,
            owner=session.username,
        )

    except JobNotFoundError:

        raise HTTPException(
            status_code=404,
            detail="Job not found.",
        )

    except JobConflictError as exc:

        raise HTTPException(
            status_code=409,
            detail=str(exc),
        )