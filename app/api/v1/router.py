from fastapi import APIRouter

from app.api.v1 import analytics, auth, commerce, events, management, refunds, tickets, venues

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(venues.router)
api_router.include_router(events.router)
api_router.include_router(commerce.router)
api_router.include_router(tickets.router)
api_router.include_router(refunds.router)
api_router.include_router(management.router)
api_router.include_router(analytics.router)
