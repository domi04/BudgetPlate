"""Cost-minimizing weekly grocery plan under nutrition constraints."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.optimize import linprog

from catalog import FoodCatalog, FoodItem
from constraints import PlanConstraints

MAX_GRAMS_PER_FOOD_PER_WEEK = 3500.0
MIN_GRAMS_IN_PLAN = 5.0


class MealPlanOptimizer:
    def optimize(
        self, constraints: PlanConstraints, catalog: FoodCatalog
    ) -> dict[str, Any]:
        """Return a weekly grocery plan minimizing cost under calorie, protein, and budget caps."""
        foods = catalog.available_items()
        base_response: dict[str, Any] = {
            "stub": False,
            "constraints": constraints.to_dict(),
            "merge_report": catalog.merge_report,
            "location": catalog.merge_report.get("location"),
        }

        if not foods:
            return {
                **base_response,
                "feasible": False,
                "message": "No foods available for this ZIP and exclusion list. Try another ZIP or fewer exclusions.",
                "items": [],
                "totals": _empty_totals(),
                "min_budget_message": None,
            }

        result = self._solve(constraints, foods, include_budget=True)
        if result["feasible"]:
            return {**base_response, **result, "min_budget_message": None}

        unconstrained = self._solve(constraints, foods, include_budget=False)
        min_budget_message = None
        if unconstrained["feasible"]:
            min_cost = unconstrained["totals"]["cost_usd"]
            min_budget_message = (
                f"This target needs at least ${min_cost:.2f} per week at current store prices."
            )
            message = (
                f"Targets cannot be met within ${constraints.budget_usd:.2f} per week. "
                f"{min_budget_message}"
            )
        else:
            message = (
                "These calorie and protein targets cannot be met with the available staple foods. "
                "Try lowering protein or calories, or expanding the food catalog."
            )

        return {
            **base_response,
            "feasible": False,
            "message": message,
            "items": [],
            "totals": _empty_totals(),
            "min_budget_message": min_budget_message,
        }

    def _solve(
        self,
        constraints: PlanConstraints,
        foods: list[FoodItem],
        *,
        include_budget: bool,
    ) -> dict[str, Any]:
        n = len(foods)
        cost_per_g = np.array([f.cost_per_100g / 100.0 for f in foods], dtype=float)
        cal_per_g = np.array([f.calories_per_100g / 100.0 for f in foods], dtype=float)
        prot_per_g = np.array([f.protein_g_per_100g / 100.0 for f in foods], dtype=float)

        A_ub = [
            -cal_per_g,
            -prot_per_g,
        ]
        b_ub = [
            -constraints.calories,
            -constraints.protein_g,
        ]
        if include_budget:
            A_ub.append(cost_per_g)
            b_ub.append(constraints.budget_usd)

        bounds = [(0.0, MAX_GRAMS_PER_FOOD_PER_WEEK) for _ in range(n)]
        solution = linprog(
            c=cost_per_g,
            A_ub=np.array(A_ub, dtype=float),
            b_ub=np.array(b_ub, dtype=float),
            bounds=bounds,
            method="highs",
        )

        if not solution.success:
            return {"feasible": False}

        grams = solution.x
        items, totals = _build_items_and_totals(foods, grams)
        return {
            "feasible": True,
            "message": "Weekly plan generated.",
            "items": items,
            "totals": totals,
        }


def _empty_totals() -> dict[str, float]:
    return {"calories": 0.0, "protein_g": 0.0, "cost_usd": 0.0}


def _build_items_and_totals(
    foods: list[FoodItem], grams: np.ndarray
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    items: list[dict[str, Any]] = []
    total_cal = 0.0
    total_prot = 0.0
    total_cost = 0.0

    for food, qty_g in zip(foods, grams, strict=True):
        if qty_g < MIN_GRAMS_IN_PLAN:
            continue
        qty_g = float(qty_g)
        cost = (food.cost_per_100g / 100.0) * qty_g
        calories = (food.calories_per_100g / 100.0) * qty_g
        protein = (food.protein_g_per_100g / 100.0) * qty_g
        items.append(
            {
                "name": food.name,
                "grams": round(qty_g, 1),
                "cost_usd": round(cost, 2),
                "calories": round(calories, 1),
                "protein_g": round(protein, 1),
                "product_description": food.product_description,
                "package_size_text": food.package_size_text,
            }
        )
        total_cal += calories
        total_prot += protein
        total_cost += cost

    totals = {
        "calories": round(total_cal, 1),
        "protein_g": round(total_prot, 1),
        "cost_usd": round(total_cost, 2),
    }
    return items, totals