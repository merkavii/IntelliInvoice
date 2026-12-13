"""Dashboard analytics and summary statistics endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.domain.schemas import DashboardStatsResponse
from app.infrastructure.database.repositories import InvoiceRepository
from app.infrastructure.database.session import get_db

router = APIRouter(prefix="/stats", tags=["Analytics"])


@router.get("", response_model=DashboardStatsResponse, summary="Processing analytics overview")
def get_dashboard_stats(db: Session = Depends(get_db)) -> DashboardStatsResponse:
    repo = InvoiceRepository(db)
    return repo.get_dashboard_stats()
