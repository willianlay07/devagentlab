from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    status,
)

from app.api.auth import (
    AdminSession,
    get_current_admin,
)

from app.api.agent_execution_service import (
    AgentExecutionService,
)

from app.api.background_task_manager import (
    JobCapacityError,
    JobConflictError,
    JobUnavailableError,
)

from app.api.schemas import (
    JobRecord,
    WebsiteModifyRequest,
)


router = APIRouter(
    prefix="/projects",
    tags=["Agent Execution"],
)


def get_agent_execution_service(
    request: Request,
) -> AgentExecutionService:

    return request.app.state.agent_execution_service


CurrentAdmin = Annotated[
    AdminSession,
    Depends(get_current_admin),
]


AgentService = Annotated[
    AgentExecutionService,
    Depends(get_agent_execution_service),
]


def handle_submission_error(
    exc: Exception,
) -> HTTPException:

    if isinstance(exc, JobConflictError):

        return HTTPException(
            status_code=409,
            detail=str(exc),
        )

    if isinstance(exc, JobCapacityError):

        return HTTPException(
            status_code=429,
            detail="Background task queue is full.",
        )

    return HTTPException(
        status_code=503,
        detail="Background worker is unavailable.",
    )


@router.post(
    "/{project_id}/generate",
    response_model=JobRecord,
    status_code=status.HTTP_202_ACCEPTED,
)
def generate_website(
    project_id: str,
    session: CurrentAdmin,
    service: AgentService,
) -> JobRecord:

    try:

        return service.submit_generation(
            project_id=project_id,
            owner=session.username,
        )

    except (
        JobConflictError,
        JobCapacityError,
        JobUnavailableError,
    ) as exc:

        raise handle_submission_error(exc) from None


@router.post(
    "/{project_id}/modify",
    response_model=JobRecord,
    status_code=status.HTTP_202_ACCEPTED,
)
def modify_website(
    project_id: str,
    payload: WebsiteModifyRequest,
    session: CurrentAdmin,
    service: AgentService,
) -> JobRecord:

    try:

        return service.submit_modification(
            project_id=project_id,
            owner=session.username,
            instruction=payload.instruction,
        )

    except (
        JobConflictError,
        JobCapacityError,
        JobUnavailableError,
    ) as exc:

        raise handle_submission_error(exc) from None