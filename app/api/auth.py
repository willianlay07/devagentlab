import secrets

from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import Annotated, Callable

from argon2.exceptions import VerificationError
from fastapi import (
    Depends,
    Header,
    HTTPException,
    Request,
    Response,
)
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from app.api.config import APIConfig


SESSION_COOKIE_NAME = "devagent_session"
PASSWORD_HASHER = PasswordHash.recommended()
MAX_ACTIVE_SESSIONS = 32
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

@dataclass(frozen=True)
class AdminSession:
    username: str
    csrf_token: str
    expires_at: float


class AdminAuthService:
    def __init__(
        self,
        config: APIConfig,
        clock: Callable[[], float] = monotonic,
    ):

        self.config = config
        self._clock = clock

        self._sessions: dict[str, AdminSession] = {}

        self._lock = Lock()

    def verify_credentials(
        self,
        username: str,
        password: str,
    ) -> bool:

        configured_hash = self.config.admin_password_hash

        if configured_hash is None:
            raise HTTPException(
                status_code=503,
                detail="Admin authentication is not configured.",
            )

        try:
            password_valid = PASSWORD_HASHER.verify(
                password,
                configured_hash.get_secret_value(),
            )

        except (
            UnknownHashError,
            ValueError,
            VerificationError,
        ):
            raise HTTPException(
                status_code=503,
                detail="Admin authentication is unavailable.",
            )

        username_valid = (
            username == self.config.admin_username
        )

        return username_valid and password_valid

    def create_session(
        self,
    ) -> tuple[str, AdminSession]:

        session_id = secrets.token_urlsafe(32)

        session = AdminSession(
            username=self.config.admin_username,
            csrf_token=secrets.token_urlsafe(32),
            expires_at=(
                self._clock()
                + self.config.auth_session_ttl_seconds
            ),
        )

        with self._lock:

            now = self._clock()

            # Remove expired sessions
            expired_ids = [
                session_id
                for session_id, existing_session
                in self._sessions.items()
                if existing_session.expires_at <= now
            ]

            for expired_id in expired_ids:
                self._sessions.pop(expired_id, None)

            # Limit active sessions
            if len(self._sessions) >= MAX_ACTIVE_SESSIONS:

                oldest_id = next(iter(self._sessions))

                self._sessions.pop(oldest_id, None)

            self._sessions[session_id] = session

        return session_id, session

    def get_session(
        self,
        session_id: str | None,
    ) -> AdminSession | None:

        if not session_id:
            return None

        with self._lock:

            session = self._sessions.get(session_id)

            if session is None:
                return None

            if session.expires_at <= self._clock():

                self._sessions.pop(session_id, None)

                return None

            return session

    def revoke_session(
        self,
        session_id: str | None,
    ) -> None:

        if not session_id:
            return

        with self._lock:
            self._sessions.pop(session_id, None)


def get_auth_service(
    request: Request,
) -> AdminAuthService:

    return request.app.state.auth_service


def get_current_admin(
    request: Request,
    response: Response,
    auth_service: Annotated[
        AdminAuthService,
        Depends(get_auth_service),
    ],
    csrf_token: Annotated[
        str | None,
        Header(alias="X-CSRF-Token"),
    ] = None,
) -> AdminSession:

    session_id = request.cookies.get(
        SESSION_COOKIE_NAME
    )

    session = auth_service.get_session(session_id)

    if session is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
        )

    # Protect state-changing requests against CSRF
    if request.method not in SAFE_METHODS:

        if not csrf_token or not secrets.compare_digest(
            csrf_token.encode("utf-8"),
            session.csrf_token.encode("utf-8"),
        ):
            raise HTTPException(
                status_code=403,
                detail="Invalid CSRF token.",
            )

    response.headers["Cache-Control"] = "no-store"

    return session