from fastapi import APIRouter

from app.api.v1 import health

ROUTERS: list[APIRouter] = [
    health.router,
]
