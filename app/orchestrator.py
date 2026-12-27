"""Backwards-compatible facade for app.squad."""
from app.squad import CONFIG_FILE, DEFAULT_ROLES, MAX_TOOL_ROUNDS, ROLE_BY_ID, SquadOrchestrator, load_skills

__all__ = ["CONFIG_FILE", "DEFAULT_ROLES", "MAX_TOOL_ROUNDS", "ROLE_BY_ID", "SquadOrchestrator", "load_skills"]
