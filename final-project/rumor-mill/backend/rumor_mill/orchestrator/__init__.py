"""The orchestrator: stage control, limits, and the single write path."""

from .run import InvestigationResult, run_investigation

__all__ = ["InvestigationResult", "run_investigation"]
