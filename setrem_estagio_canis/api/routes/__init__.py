"""Aggregated domain routers for the Laika web interface."""

from fastapi import APIRouter

from setrem_estagio_canis.api.routes import (
    admin,
    animals,
    dashboard,
    finance,
    foster,
    media,
    public,
    stock,
)

web_router = APIRouter()
web_router.include_router(media.router)
web_router.include_router(public.router)
web_router.include_router(dashboard.router)
web_router.include_router(animals.router)
web_router.include_router(foster.router)
web_router.include_router(stock.router)
web_router.include_router(finance.router)
web_router.include_router(admin.router)

__all__ = ["web_router"]
