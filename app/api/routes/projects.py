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

from app.managers.export_manager import (
    WebsiteExportManager,
    WebsiteExportError,
)

from app.api.preview_service import (
    WORKSPACE_ID_PATTERN,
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

@router.get(
    "/{project_id}/download",
    response_class=Response,
    responses={
        200: {
            "description": "Website ZIP archive",
            "content": {
                "application/zip": {
                    "schema": {
                        "type": "string",
                        "format": "binary",
                    },
                },
            },
        },
    },
)
def download_project(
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

    preview_service = (
        request.app.state.preview_service
    )

    exporter = WebsiteExportManager()

    with operation_lock:

        # Verify project ownership.
        project = manager.get_project(
            project_id=project_id,
            owner=session.username,
        )

        # Do not export while a job is active.
        if background_manager.has_active_job(
            project_id
        ):
            raise HTTPException(
                status_code=409,
                detail="Project has an active job.",
            )

        # Only successfully generated websites
        # can be downloaded.
        if (
            project.status != "ready"
            or not project.workspace_id
            or not project.latest_task_id
        ):
            raise HTTPException(
                status_code=409,
                detail="Project is not ready for download.",
            )

        # Validate the actual runtime workspace ID.
        if not WORKSPACE_ID_PATTERN.fullmatch(
            project.workspace_id
        ):
            raise HTTPException(
                status_code=409,
                detail="Project workspace is invalid.",
            )

        # Reuse the configured website workspace root.
        workspace_path = (
            preview_service.workspace_root
            / project.workspace_id
        )

        try:

            archive = exporter.build_zip(
                workspace_path
            )

            filename = exporter.build_filename(
                project.name
            )

        except WebsiteExportError as exc:

            raise HTTPException(
                status_code=409,
                detail=str(exc),
            ) from None

        except OSError:

            raise HTTPException(
                status_code=503,
                detail="Website export is unavailable.",
            ) from None

    return Response(
        content=archive,
        media_type="application/zip",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}"'
            ),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )