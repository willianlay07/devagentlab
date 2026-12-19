from fastapi import (
    FastAPI,
    HTTPException,
    Response,
)

from app.api.config import (
    APIConfig,
    PROJECT_ROOT,
    get_api_config,
)

from app.api.project_manager import ProjectManager

from app.api.preview_service import (
    PreviewService,
    PreviewAccessError,
    PreviewUnavailableError,
)


def create_preview_app(
    config: APIConfig | None = None,
) -> FastAPI:

    if config is None:

        config = get_api_config()

    application = FastAPI(
        title="DevAgent Lab Preview",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    project_manager = ProjectManager(
        storage_root=(
            PROJECT_ROOT / config.project_storage_root
        ),
    )

    service = PreviewService(
        config=config,
        project_manager=project_manager,
    )

    application.state.preview_service = service

    @application.middleware("http")
    async def security_headers(
        request,
        call_next,
    ):

        response = await call_next(request)

        response.headers.update(
            service.get_security_headers()
        )

        return response

    @application.get("/health")
    def health_check():

        return {
            "status": "ok",
            "service": "devagent-preview",
        }

    @application.get(
        "/preview/{ticket}/{asset_path:path}"
    )
    def preview_asset(
        ticket: str,
        asset_path: str,
    ) -> Response:

        try:

            content, media_type = service.read_asset(
                ticket=ticket,
                asset_path=asset_path,
            )

        except PreviewAccessError:

            raise HTTPException(
                status_code=404,
                detail="Preview unavailable.",
            ) from None

        except PreviewUnavailableError:

            raise HTTPException(
                status_code=503,
                detail="Preview service is unavailable.",
            ) from None

        headers = {}

        # Allow ticket-authorized static resources,
        # such as fonts and JavaScript modules,
        # to load inside the opaque sandbox origin.
        if media_type != "text/html":

            headers["Access-Control-Allow-Origin"] = "*"

        return Response(
            content=content,
            media_type=media_type,
            headers=headers,
        )

    return application


app = create_preview_app()