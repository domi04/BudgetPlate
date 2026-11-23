"""Curated staple foods merged with API nutrition and price data."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from config import Config
from kroger_client import KrogerClient
from units import cost_per_100g, grams_per_count_for_item, parse_package_size
from usda_client import USDAClient


@dataclass
class FoodItem:
    name: str
    usda_fdc_id: int
    kroger_search_term: str
    category: str = ""
    tags: list[str] = field(default_factory=list)
    calories_per_100g: float | None = None
    protein_g_per_100g: float | None = None
    price_usd: float | None = None
    package_size_text: str = ""
    package_grams: float | None = None
    cost_per_100g: float | None = None
    available: bool = False
    product_description: str = ""
    merge_notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class FoodCatalog:
    def __init__(self) -> None:
        self.items: list[FoodItem] = []
        self.merge_report: dict[str, Any] = {}

    @classmethod
    def load_staples(cls, path: Path | None = None) -> FoodCatalog:
        csv_path = path or Config.STAPLES_CSV_PATH
        catalog = cls()
        if not csv_path.is_file():
            return catalog

        df = pd.read_csv(csv_path)
        for _, row in df.iterrows():
            tags = str(row.get("tags", "")).split(",") if pd.notna(row.get("tags")) else []
            tags = [t.strip() for t in tags if t.strip()]
            catalog.items.append(
                FoodItem(
                    name=str(row["name"]),
                    usda_fdc_id=int(row["usda_fdc_id"]),
                    kroger_search_term=str(row["kroger_search_term"]),
                    category=str(row.get("category", "") or ""),
                    tags=tags,
                )
            )
        return catalog

    def merge_nutrition_and_prices(
        self,
        zip_code: str,
        *,
        exclusions: list[str] | None = None,
        usda_client: USDAClient | None = None,
        kroger_client: KrogerClient | None = None,
    ) -> dict[str, Any]:
        """
        Pull USDA + Kroger data for each staple and enrich FoodItem records in place.

        Returns merge_report with location, counts, and skipped item reasons.
        """
        zip_clean = str(zip_code).strip()
        if not zip_clean:
            raise ValueError("zip_code is required for store pricing.")

        usda = usda_client or USDAClient()
        kroger = kroger_client or KrogerClient()
        exclusion_terms = [e.lower() for e in (exclusions or []) if e.strip()]

        location = kroger.find_location_near_zip(zip_clean)
        skipped: list[dict[str, str]] = []
        available_count = 0

        if location is None:
            self.merge_report = {
                "location": None,
                "merged_count": len(self.items),
                "available_count": 0,
                "skipped": [
                    *[
                        {"name": item.name, "reason": "no_store_for_zip"}
                        for item in self.items
                    ],
                ],
            }
            for item in self.items:
                item.available = False
                item.merge_notes = "No Kroger/Harris Teeter store found for ZIP."
            return self.merge_report

        for item in self.items:
            if _is_excluded(item, exclusion_terms):
                item.available = False
                item.merge_notes = "Excluded by dietary filter."
                skipped.append({"name": item.name, "reason": "excluded"})
                continue

            nutrients = usda.get_food_nutrients(item.usda_fdc_id)
            if nutrients is None:
                item.available = False
                item.merge_notes = "USDA nutrition unavailable."
                skipped.append({"name": item.name, "reason": "usda_missing"})
                continue

            item.calories_per_100g = nutrients.get("calories_per_100g")
            item.protein_g_per_100g = nutrients.get("protein_g_per_100g")

            product = kroger.find_product(item.kroger_search_term, location["location_id"])
            if product is None:
                item.available = False
                item.merge_notes = "Kroger product or price not found."
                skipped.append({"name": item.name, "reason": "kroger_missing"})
                continue

            item.product_description = str(product.get("description", ""))
            item.package_size_text = str(product.get("size", ""))
            item.price_usd = float(product["price_usd"])

            per_count = grams_per_count_for_item(item.name, item.kroger_search_term)
            item.package_grams = parse_package_size(
                item.package_size_text, grams_per_count=per_count
            )
            if item.package_grams is None:
                item.available = False
                item.merge_notes = f"Unparseable package size: {item.package_size_text!r}"
                skipped.append(
                    {"name": item.name, "reason": f"unparseable_size:{item.package_size_text}"}
                )
                continue

            item.cost_per_100g = cost_per_100g(item.price_usd, item.package_grams)
            if item.cost_per_100g is None:
                item.available = False
                item.merge_notes = "Could not compute cost per 100 g."
                skipped.append({"name": item.name, "reason": "cost_compute_failed"})
                continue

            item.available = True
            item.merge_notes = ""
            available_count += 1

        self.merge_report = {
            "location": location,
            "merged_count": len(self.items),
            "available_count": available_count,
            "skipped": skipped,
        }
        return self.merge_report

    def available_items(self) -> list[FoodItem]:
        return [item for item in self.items if item.available]

    def to_dict_list(self) -> list[dict[str, Any]]:
        return [item.to_dict() for item in self.items]


def _is_excluded(item: FoodItem, exclusion_terms: list[str]) -> bool:
    if not exclusion_terms:
        return False

    haystacks = [
        item.name.lower(),
        item.category.lower(),
        " ".join(item.tags).lower(),
    ]
    for term in exclusion_terms:
        for text in haystacks:
            if term in text:
                return True
    return False