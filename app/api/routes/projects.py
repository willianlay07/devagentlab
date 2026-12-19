from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    Request,
    Response,
    status,
)

from app.api.auth import (
    AdminSession,
    get_current_admin,
)

from app.api.project_manager import ProjectManager

from app.api.schemas import (
    ProjectCreateRequest,
    ProjectRecord,
    ProjectRenameRequest,
)

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)


router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
)


def get_project_manager(
    request: Request,
) -> ProjectManager:

    return request.app.state.project_manager


CurrentAdmin = Annotated[
    AdminSession,
    Depends(get_current_admin),
]


ProjectService = Annotated[
    ProjectManager,
    Depends(get_project_manager),
]


@router.post(
    "",
    response_model=ProjectRecord,
    status_code=status.HTTP_201_CREATED,
)
def create_project(
    payload: ProjectCreateRequest,
    session: CurrentAdmin,
    manager: ProjectService,
) -> ProjectRecord:

    return manager.create_project(
        owner=session.username,
        name=payload.name,
        instruction=payload.instruction,
    )


@router.get(
    "",
    response_model=list[ProjectRecord],
)
def list_projects(
    session: CurrentAdmin,
    manager: ProjectService,
) -> list[ProjectRecord]:

    return manager.list_projects(
        owner=session.username,
    )


@router.get(
    "/{project_id}",
    response_model=ProjectRecord,
)
def get_project(
    project_id: str,
    session: CurrentAdmin,
    manager: ProjectService,
) -> ProjectRecord:

    return manager.get_project(
        project_id=project_id,
        owner=session.username,
    )


@router.patch(
    "/{project_id}",
    response_model=ProjectRecord,
)
def rename_project(
    project_id: str,
    payload: ProjectRenameRequest,
    session: CurrentAdmin,
    manager: ProjectService,
) -> ProjectRecord:

    return manager.rename_project(
        project_id=project_id,
        owner=session.username,
        name=payload.name,
    )


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def archive_project(
    project_id: str,
    request: Request,
    session: CurrentAdmin,
    manager: ProjectService,
) -> Response:

    background_manager = (
        request.app.state.background_task_manager
    )

    operation_lock = (
        request.app.state.project_operation_lock
    )

    with operation_lock:

        # Verify ownership first
        manager.get_project(
            project_id=project_id,
            owner=session.username,
        )

        if background_manager.has_active_job(
            project_id
        ):

            raise HTTPException(
                status_code=409,
                detail=(
                    "Cannot archive a project "
                    "with an active job."
                ),
            )

        manager.archive_project(
            project_id=project_id,
            owner=session.username,
        )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
        headers={
            "Cache-Control": "no-store",
        },
    )