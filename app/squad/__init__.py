"""Modular 5-role AI squad orchestration package."""
from app.squad.orchestrator import SquadOrchestrator
from app.squad.roles_and_skills import CONFIG_FILE, DEFAULT_ROLES, MAX_TOOL_ROUNDS, ROLE_BY_ID, load_skills

__all__ = ["CONFIG_FILE", "DEFAULT_ROLES", "MAX_TOOL_ROUNDS", "ROLE_BY_ID", "SquadOrchestrator", "load_skills"]
