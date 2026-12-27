"""Requirement decomposition, conflict-free pinmux, refiner & verified LCSC BOM package."""
from app.arch.advisor import DOMAIN_LABELS, JLC_EXTENDED_FEEDER_FEE_CNY, RequirementBomAdvisor
from app.arch.lcsc_catalog import CATEGORY_LABELS, PART_BY_LCSC, VERIFIED_LCSC_CATALOG, register_parts_into_catalog, search_lcsc_catalog
from app.arch.lcsc_live_client import refresh_bom_live, search_lcsc_live
from app.arch.llm_refiner import refine_spec
from app.arch.pinmux_planner import (
    audit_pinmux_conflicts,
    plan_conflict_free_pinmux,
    render_board_pinmux_header,
)

__all__ = [
    "CATEGORY_LABELS",
    "DOMAIN_LABELS",
    "JLC_EXTENDED_FEEDER_FEE_CNY",
    "PART_BY_LCSC",
    "RequirementBomAdvisor",
    "VERIFIED_LCSC_CATALOG",
    "audit_pinmux_conflicts",
    "plan_conflict_free_pinmux",
    "refine_spec",
    "refresh_bom_live",
    "register_parts_into_catalog",
    "render_board_pinmux_header",
    "search_lcsc_catalog",
    "search_lcsc_live",
]
