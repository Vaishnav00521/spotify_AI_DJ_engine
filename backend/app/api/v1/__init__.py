from fastapi import APIRouter

from app.api.v1 import auth, health, lounges, tracks, users

ROUTERS: list[APIRouter] = [
    health.router,
    auth.router,
    users.router,
    tracks.router,
    lounges.router,
]
