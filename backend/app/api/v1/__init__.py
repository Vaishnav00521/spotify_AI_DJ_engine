from fastapi import APIRouter

from app.api.v1 import auth, health, tracks

ROUTERS: list[APIRouter] = [
    health.router,
    auth.router,
    tracks.router,
]
