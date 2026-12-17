from fastapi import APIRouter

from app.api.v1 import auth, health

ROUTERS: list[APIRouter] = [
    health.router,
    auth.router,
]
