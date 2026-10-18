"""Everything a capability needs about one CR, computed lazily once per request: context, inventory, schedule,
blast radius, the BO's confirmed review fields and the LLM caches."""
from __future__ import annotations

from functools import cached_property
from pathlib import Path

from app.advisor.coordination import evaluate_coordination
from app.capabilities import blast_radius, overview, scenario_review
from app.connectors import dcim, schedule
from app.connectors.vipa import VipaMock
from app.context import cr_context
from app.cr import detail as cr_detail
from app.storage.llm_cache import LLMCache


class CRRuntime:
    def __init__(self, cr: dict, locator, repo, db_path: Path):
        self.cr, self.locator, self.repo, self.db_path = cr, locator, repo, Path(db_path)
        self.cr_id = cr["id"]

    @cached_property
    def ctx(self) -> dict:
        return cr_context.build(self.cr, self.locator)

    @cached_property
    def inventory(self) -> dcim.Inventory | None:
        return dcim.inventory()

    @cached_property
    def coordination(self) -> dict | None:
        if not self.inventory:
            return None
        return evaluate_coordination(self.cr_id, schedule.offline_coordination(self.inventory), self.inventory.offline_topology())

    @cached_property
    def blast(self) -> dict | None:
        return blast_radius.analyze(self.cr_id, self.ctx["mops"], self.inventory, self.coordination) if self.inventory else None

    @cached_property
    def review_fields(self) -> dict:
        try:
            return cr_detail.current_state(self.cr_id, self.repo, self.locator)[2].get("fields", {}) or {}
        except (KeyError, ValueError):
            return {}

    @cached_property
    def review_cache(self) -> LLMCache:
        return LLMCache(self.db_path, scenario_review.KIND, scenario_review.PROMPT_VERSION)

    @cached_property
    def vipa(self) -> VipaMock:
        return VipaMock(self.inventory)

    def overview(self) -> dict:
        return overview.build(self.ctx, self.review_fields, self.blast)

    def scenario_review(self) -> dict:
        return scenario_review.review(self.ctx, self.inventory, self.review_cache)
