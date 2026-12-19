from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
)

from app.api.auth import (
    SESSION_COOKIE_NAME,
    AdminAuthService,
    AdminSession,
    get_auth_service,
    get_current_admin,
)

from app.api.schemas import (
    LoginRequest,
    LogoutResponse,
    SessionResponse,
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/login",
    response_model=SessionResponse,
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    auth_service: Annotated[
        AdminAuthService,
        Depends(get_auth_service),
    ],
) -> SessionResponse:

    # Require JSON requests for login
    content_type = (
        request.headers
        .get("content-type", "")
        .split(";", 1)[0]
        .strip()
        .lower()
    )

    if content_type != "application/json":
        raise HTTPException(
            status_code=415,
            detail="Content-Type must be application/json.",
        )

    authenticated = auth_service.verify_credentials(
        username=payload.username,
        password=payload.password.get_secret_value(),
    )

    if not authenticated:
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password.",
        )

    # Revoke any previous session from this browser
    old_session_id = request.cookies.get(
        SESSION_COOKIE_NAME
    )

    auth_service.revoke_session(old_session_id)

    # Create a new authenticated session
    session_id, session = auth_service.create_session()

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_id,
        httponly=True,
        secure=auth_service.config.auth_cookie_secure,
        samesite="strict",
        max_age=(
            auth_service.config.auth_session_ttl_seconds
        ),
        path="/api",
    )

    response.headers["Cache-Control"] = "no-store"

    return SessionResponse(
        username=session.username,
        csrf_token=session.csrf_token,
    )


@router.get(
    "/me",
    response_model=SessionResponse,
)
def get_me(
    session: Annotated[
        AdminSession,
        Depends(get_current_admin),
    ],
) -> SessionResponse:

    return SessionResponse(
        username=session.username,
        csrf_token=session.csrf_token,
    )


@router.post(
    "/logout",
    response_model=LogoutResponse,
)
def logout(
    request: Request,
    response: Response,
    session: Annotated[
        AdminSession,
        Depends(get_current_admin),
    ],
    auth_service: Annotated[
        AdminAuthService,
        Depends(get_auth_service),
    ],
) -> LogoutResponse:

    session_id = request.cookies.get(
        SESSION_COOKIE_NAME
    )

    auth_service.revoke_session(session_id)

    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/api",
        httponly=True,
        secure=auth_service.config.auth_cookie_secure,
        samesite="strict",
    )

    response.headers["Cache-Control"] = "no-store"

    return LogoutResponse()