"""Compatibility façade exposing aggregated web router and dashboard helpers."""

from setrem_estagio_canis.api.routes import web_router as router
from setrem_estagio_canis.core.dashboard import (
    OperationalAlert,
    calculate_metrics,
    get_priority_alerts,
)

__all__ = [
    "OperationalAlert",
    "calculate_metrics",
    "get_priority_alerts",
    "router",
]
