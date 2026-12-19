from fastapi import APIRouter
from app.api.schemas import HealthResponse

router = APIRouter(
    tags=["Health"],
)

@router.get(
    "/health",
    response_model=HealthResponse,
)
def health_check() -> HealthResponse:

    return HealthResponse()