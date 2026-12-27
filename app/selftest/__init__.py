"""Automated 13-check self-test package for BlinkMaster."""
from app.selftest.arch_check import MAX_LINES_PER_FILE, run_architecture_and_contracts_check
from app.selftest.suite import run_self_test

__all__ = ["MAX_LINES_PER_FILE", "run_architecture_and_contracts_check", "run_self_test"]
