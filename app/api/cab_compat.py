"""CAB Studio HTTP API over the unified backend (/api/crs, /api/sync, /api/import, /cab/...).

The routes live in topic routers; this module only groups them so the app and tests include one router:
- cab_crs      CR list/detail, folder sync, MOP upload, simulation, report and review export
- cab_jobs     AutoCAB advisory jobs and BO corrections
- cab_reviews  BO decisions, checklist reviews, Check Before, return outbox, shadow report
- cab_ai       LLM opinion, criteria and AI-finding feedback
- cab_brief    pasted GNOC general information and its 5W1H brief
- cab_capabilities  overview, blast radius, scenario review, chat, MCP endpoints, NetChat stub
- cab_static   the /cab/ shell
Shared guards, store accessors and the CR view are in cab_common.
"""
from fastapi import APIRouter

from app.api import cab_ai, cab_brief, cab_capabilities, cab_crs, cab_jobs, cab_kb, cab_reviews, cab_static
from app.api.cab_common import _workspace_root  # noqa: F401  (health endpoint and older imports)
from app.api.cab_crs import get_cr_detail  # noqa: F401

router = APIRouter()
for _module in (cab_crs, cab_jobs, cab_reviews, cab_ai, cab_brief, cab_capabilities, cab_kb, cab_static):
    router.include_router(_module.router)
