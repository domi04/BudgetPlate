"""Validated user goals for meal-plan optimization."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PlanConstraints:
    """Weekly nutrition and budget targets from form or (stretch) LLM JSON."""

    calories: float
    protein_g: float
    budget_usd: float
    exclusions: list[str] = field(default_factory=list)
    zip_code: str = ""
    allowed_foods: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PlanConstraints:
        exclusions_raw = data.get("exclusions", [])
        if isinstance(exclusions_raw, str):
            exclusions = [e.strip() for e in exclusions_raw.split(",") if e.strip()]
        else:
            exclusions = [str(e).strip() for e in exclusions_raw if str(e).strip()]

        allowed_raw = data.get("allowed_foods")
        if allowed_raw is None:
            allowed_foods: list[str] = []
        elif isinstance(allowed_raw, str):
            allowed_foods = [s.strip() for s in allowed_raw.split(",") if s.strip()]
        else:
            allowed_foods = [str(s).strip() for s in allowed_raw if str(s).strip()]

        return cls(
            calories=float(data.get("calories", 0)),
            protein_g=float(data.get("protein_g", 0)),
            budget_usd=float(data.get("budget_usd", 0)),
            exclusions=exclusions,
            zip_code=str(data.get("zip_code", "")).strip(),
            allowed_foods=allowed_foods,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "calories": self.calories,
            "protein_g": self.protein_g,
            "budget_usd": self.budget_usd,
            "exclusions": self.exclusions,
            "zip_code": self.zip_code,
            "allowed_foods": self.allowed_foods,
        }

    def validate(self) -> None:
        if self.calories <= 0:
            raise ValueError("Calories must be greater than zero.")
        if self.protein_g < 0:
            raise ValueError("Protein cannot be negative.")
        if self.budget_usd <= 0:
            raise ValueError("Weekly budget must be greater than zero.")
        if self.protein_g > self.calories:
            raise ValueError("Protein (grams) cannot exceed total calories.")
        if not self.allowed_foods:
            raise ValueError("Select at least one food to include in your plan.")