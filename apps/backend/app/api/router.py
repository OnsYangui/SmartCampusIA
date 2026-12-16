from fastapi import APIRouter

from app.api.routes import (
    agent,
    applications,
    appointments,
    auth,
    catalog,
    catalog_admin,
    chat,
    documents,
    equivalence_reports,
    equivalences,
    follow_up,
    health,
    interview,
    interview_bank,
    interview_reports,
    me,
    sessions,
    sources,
    stats,
)
from app.core.config import get_settings

api_v1_router = APIRouter(prefix=get_settings().api_v1_prefix)
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(me.router)
api_v1_router.include_router(catalog.router)
api_v1_router.include_router(catalog_admin.router)
api_v1_router.include_router(interview.router)
api_v1_router.include_router(interview_bank.router)
api_v1_router.include_router(interview_reports.router)
api_v1_router.include_router(sessions.router)
api_v1_router.include_router(applications.router)
api_v1_router.include_router(appointments.router)
api_v1_router.include_router(equivalences.router)
api_v1_router.include_router(equivalence_reports.router)
api_v1_router.include_router(follow_up.router)
api_v1_router.include_router(chat.router)
api_v1_router.include_router(chat.stream_router)
api_v1_router.include_router(agent.router)
api_v1_router.include_router(agent.confirmations_router)
api_v1_router.include_router(documents.router)
api_v1_router.include_router(sources.router)
api_v1_router.include_router(stats.router)
