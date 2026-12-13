"""Aggregated v1 API router."""

from fastapi import APIRouter

from app.api.v1.health import router as health_router
from app.api.v1.invoices import router as invoices_router
from app.api.v1.stats import router as stats_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(invoices_router)
api_v1_router.include_router(stats_router)
