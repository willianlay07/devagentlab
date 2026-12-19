from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.config import APIConfig, get_api_config
from app.api.routes.health import router as health_router

from app.api.auth import AdminAuthService
from app.api.routes.auth import router as auth_router

from fastapi import Request
from fastapi.responses import JSONResponse

from app.api.config import PROJECT_ROOT

from app.api.project_manager import (
    ProjectManager,
    ProjectNotFoundError,
)

from app.api.routes.projects import (
    router as projects_router,
)

import asyncio

from contextlib import asynccontextmanager

from app.api.background_task_manager import (
    BackgroundTaskManager,
)

from app.api.routes.jobs import (
    router as jobs_router,
)

from threading import Lock

from app.api.agent_execution_service import (
    AgentExecutionService,
    RuntimeFactory,
)

from app.api.routes.agent import (
    router as agent_router,
)

from app.api.preview_service import PreviewService

from app.api.routes.preview import (
    router as preview_router,
)

def create_app(
    config: APIConfig | None = None,
    *,
    runtime_factory: RuntimeFactory | None = None,
) -> FastAPI:

    if config is None:
        config = get_api_config()

    @asynccontextmanager
    async def lifespan(application: FastAPI):

        manager = BackgroundTaskManager(
            storage_root=(
                PROJECT_ROOT / config.job_storage_root
            ),
            max_active_jobs=config.job_max_active,
        )

        application.state.background_task_manager = (
            manager
        )

        application.state.agent_execution_service = (
            AgentExecutionService(
                project_manager=(
                    application.state.project_manager
                ),
                background_task_manager=manager,
                operation_lock=(
                    application.state.project_operation_lock
                ),
                runtime_factory=runtime_factory,
            )
        )

        try:

            yield

        finally:

            await asyncio.to_thread(
                manager.shutdown
            )

    application = FastAPI(
        title=config.title,
        version=config.version,
        lifespan=lifespan,
        docs_url="/docs" if config.docs_enabled else None,
        redoc_url="/redoc" if config.docs_enabled else None,
        openapi_url=(
            "/openapi.json"
            if config.docs_enabled
            else None
        ),
    )

    # Initialize authentication service
    application.state.auth_service = AdminAuthService(
        config=config,
    )

    # Initialize project manager
    application.state.project_manager = ProjectManager(
        storage_root=(
            PROJECT_ROOT / config.project_storage_root
        ),
    )

    application.state.preview_service = PreviewService(
        config=config,
        project_manager=(
            application.state.project_manager
        ),
    )

    # Coordinate project submission and archiving
    application.state.project_operation_lock = Lock()

    @application.exception_handler(ProjectNotFoundError)
    async def project_not_found_handler(
        request: Request,
        exc: ProjectNotFoundError,
    ) -> JSONResponse:

        return JSONResponse(
            status_code=404,
            content={
                "detail": "Project not found.",
            },
        )

    # CORS middleware
    application.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_credentials=True,
        allow_methods=[
            "GET",
            "POST",
            "PATCH",
            "DELETE",
            "OPTIONS",
        ],
        allow_headers=[
            "Content-Type",
            "X-CSRF-Token",
        ],
    )

    # API routes
    application.include_router(
        health_router,
        prefix="/api",
    )

    application.include_router(
        auth_router,
        prefix="/api",
    )

    application.include_router(
        projects_router,
        prefix="/api",
    )

    application.include_router(
        jobs_router,
        prefix="/api",
    )

    application.include_router(
        agent_router,
        prefix="/api",
    )

    application.include_router(
        preview_router,
        prefix="/api",
    )

    return application


app = create_app()