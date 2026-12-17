from fastapi import APIRouter

from app.api.v1 import admin, ai, analytics, auth, health, lounges, recommendations, tracks, users

ROUTERS: list[APIRouter] = [
    health.router,
    auth.router,
    users.router,
    tracks.router,
    admin.router,
    lounges.router,
    ai.router,
    analytics.router,
    recommendations.router,
]
