"""Backwards-compatible facade for app.arch."""
from app.arch import PART_BY_LCSC, VERIFIED_LCSC_CATALOG, RequirementBomAdvisor

__all__ = ["PART_BY_LCSC", "RequirementBomAdvisor", "VERIFIED_LCSC_CATALOG"]
