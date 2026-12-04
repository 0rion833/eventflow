"""Агрегатор всех API-роутов под /api/v1."""

from fastapi import APIRouter

from app.api.routes import (
    activities,
    analytics,
    auth,
    blocks,
    comments,
    emoji,
    events,
    registrations,
    rooms,
    staff,
    teams,
    users,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(events.router)
api_router.include_router(staff.router)
api_router.include_router(teams.router)
api_router.include_router(comments.router)
api_router.include_router(blocks.router)
api_router.include_router(rooms.router)
api_router.include_router(activities.router)
api_router.include_router(registrations.router)
api_router.include_router(emoji.router)
api_router.include_router(analytics.router)
api_router.include_router(users.router)