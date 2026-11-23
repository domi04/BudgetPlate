"""
Stretch goal: convert free-text goals into structured PlanConstraints JSON.

Requires ANTHROPIC_API_KEY in .env when implemented.
"""

from __future__ import annotations

from typing import Any


class LLMConstraintParser:
    def parse(self, text: str) -> dict[str, Any]:
        """Parse natural-language goal into a constraints dict."""
        raise NotImplementedError(
            "LLM goal parsing is a stretch feature and is not implemented yet."
        )