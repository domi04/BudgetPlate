"""Curated staple foods merged with API nutrition and price data."""

from __future__ import annotations

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from config import Config
from kroger_client import KrogerClient
from units import cost_per_100g, grams_per_count_for_item, parse_package_size
from usda_client import USDAClient

logger = logging.getLogger(__name__)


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
            tags = (
                str(row.get("tags", "")).split(",") if pd.notna(row.get("tags")) else []
            )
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

    @classmethod
    def list_staple_metadata(cls, path: Path | None = None) -> list[dict[str, Any]]:
        """Staple names and tags from CSV only (no external API calls)."""
        catalog = cls.load_staples(path)
        return [
            {
                "name": item.name,
                "category": item.category,
                "tags": item.tags,
            }
            for item in catalog.items
        ]

    @staticmethod
    def normalize_allowed_names(allowed_foods: list[str]) -> list[str]:
        seen: set[str] = set()
        normalized: list[str] = []
        for raw in allowed_foods:
            name = str(raw).strip()
            if not name:
                continue
            key = name.casefold()
            if key in seen:
                continue
            seen.add(key)
            normalized.append(name)
        return normalized

    @staticmethod
    def validate_allowed_foods(
        staple_names: list[str], allowed_foods: list[str]
    ) -> list[str]:
        """Return canonical staple names for each allowed entry; raise if unknown."""
        by_folded = {n.casefold(): n for n in staple_names}
        canonical: list[str] = []
        unknown: list[str] = []
        for name in FoodCatalog.normalize_allowed_names(allowed_foods):
            hit = by_folded.get(name.casefold())
            if hit is None:
                unknown.append(name)
            else:
                canonical.append(hit)
        if unknown:
            sample = ", ".join(unknown[:5])
            suffix = "…" if len(unknown) > 5 else ""
            raise ValueError(f"Unknown food(s) in allowlist: {sample}{suffix}")
        return canonical

    def merge_nutrition_and_prices(
        self,
        zip_code: str,
        *,
        exclusions: list[str] | None = None,
        allowed_foods: list[str] | None = None,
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

        allowed_set: set[str] | None = None
        allowed_canonical: list[str] = []
        if allowed_foods is not None:
            allowed_canonical = self.validate_allowed_foods(
                [item.name for item in self.items], allowed_foods
            )
            allowed_set = {n.casefold() for n in allowed_canonical}

        merge_targets = (
            len(allowed_canonical) if allowed_set is not None else len(self.items)
        )
        logger.info(
            "Merging catalog: %s staples to price (%s total in CSV), zip=%s, exclusions=%s",
            merge_targets,
            len(self.items),
            zip_clean,
            exclusions or [],
        )
        merge_started = time.perf_counter()

        for item in self.items:
            if allowed_set is not None and item.name.casefold() not in allowed_set:
                item.available = False
                item.merge_notes = "Not selected for this plan."

        location = kroger.find_location_near_zip(zip_clean)
        skipped: list[dict[str, str]] = []
        if allowed_set is not None:
            for item in self.items:
                if item.name.casefold() not in allowed_set:
                    skipped.append({"name": item.name, "reason": "not_selected"})
        available_count = 0

        if location is None:
            logger.warning("No Kroger/Harris Teeter store found for zip=%s", zip_clean)
            elapsed = time.perf_counter() - merge_started
            for item in self.items:
                if allowed_set is not None and item.name.casefold() not in allowed_set:
                    continue
                item.available = False
                item.merge_notes = "No Kroger/Harris Teeter store found for ZIP."
                skipped.append({"name": item.name, "reason": "no_store_for_zip"})
            self.merge_report = {
                "location": None,
                "merged_count": len(self.items),
                "available_count": 0,
                "allowed_foods": allowed_canonical if allowed_set is not None else None,
                "merge_target_count": merge_targets,
                "merge_seconds": round(elapsed, 2),
                "merge_workers": 0,
                "skipped": skipped,
            }
            return self.merge_report

        logger.info(
            "Using store %s (%s) location_id=%s",
            location.get("name"),
            location.get("chain"),
            location.get("location_id"),
        )

        location_id = location["location_id"]
        kroger._ensure_token()

        to_merge: list[FoodItem] = []
        for item in self.items:
            if allowed_set is not None and item.name.casefold() not in allowed_set:
                continue
            if _is_excluded(item, exclusion_terms):
                item.available = False
                item.merge_notes = "Excluded by dietary filter."
                skipped.append({"name": item.name, "reason": "excluded"})
                logger.debug("Skipped %s: excluded", item.name)
                continue
            to_merge.append(item)

        workers = min(Config.CATALOG_MERGE_MAX_WORKERS, max(1, len(to_merge)))
        if to_merge:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [
                    pool.submit(
                        _merge_single_item,
                        item,
                        location_id,
                        usda,
                        kroger,
                    )
                    for item in to_merge
                ]
                for future in as_completed(futures):
                    item, skip = future.result()
                    if skip:
                        skipped.append(skip)
                    elif item.available:
                        available_count += 1

        elapsed = time.perf_counter() - merge_started
        self.merge_report = {
            "location": location,
            "merged_count": len(self.items),
            "available_count": available_count,
            "allowed_foods": allowed_canonical if allowed_set is not None else None,
            "merge_target_count": merge_targets,
            "merge_seconds": round(elapsed, 2),
            "merge_workers": workers if to_merge else 0,
            "skipped": skipped,
        }
        logger.info(
            "Catalog merge done in %.1fs (%s workers): %s/%s foods priced, %s skipped",
            elapsed,
            workers if to_merge else 0,
            available_count,
            merge_targets,
            len(skipped),
        )
        return self.merge_report

    def available_items(self) -> list[FoodItem]:
        return [item for item in self.items if item.available]

    def to_dict_list(self) -> list[dict[str, Any]]:
        return [item.to_dict() for item in self.items]


def _merge_single_item(
    item: FoodItem,
    location_id: str,
    usda: USDAClient,
    kroger: KrogerClient,
) -> tuple[FoodItem, dict[str, str] | None]:
    """Fetch USDA + Kroger for one staple (safe to run in a thread pool)."""
    nutrients = usda.get_food_nutrients(item.usda_fdc_id)
    if nutrients is None:
        item.available = False
        item.merge_notes = "USDA nutrition unavailable."
        logger.debug(
            "Skipped %s: usda_missing (fdc_id=%s)", item.name, item.usda_fdc_id
        )
        return item, {"name": item.name, "reason": "usda_missing"}

    item.calories_per_100g = nutrients.get("calories_per_100g")
    item.protein_g_per_100g = nutrients.get("protein_g_per_100g")

    product = kroger.find_product(item.kroger_search_term, location_id)
    if product is None:
        item.available = False
        item.merge_notes = "Kroger product or price not found."
        logger.debug(
            "Skipped %s: kroger_missing (search=%r)",
            item.name,
            item.kroger_search_term,
        )
        return item, {"name": item.name, "reason": "kroger_missing"}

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
        return item, {
            "name": item.name,
            "reason": f"unparseable_size:{item.package_size_text}",
        }

    item.cost_per_100g = cost_per_100g(item.price_usd, item.package_grams)
    if item.cost_per_100g is None:
        item.available = False
        item.merge_notes = "Could not compute cost per 100 g."
        return item, {"name": item.name, "reason": "cost_compute_failed"}

    item.available = True
    item.merge_notes = ""
    logger.debug(
        "Merged %s: $%.2f, cost/100g=$%.4f",
        item.name,
        item.price_usd,
        item.cost_per_100g,
    )
    return item, None


def _is_excluded(item: FoodItem, exclusion_terms: list[str]) -> bool:
    if not exclusion_terms:
        return False

    for term in exclusion_terms:
        if any(tag.casefold() == f"{term}-free" for tag in item.tags):
            continue
        if any(tag.casefold() == term for tag in item.tags):
            return True
        if item.category.casefold() == term:
            return True
        if re.search(rf"\b{re.escape(term)}s?\b", item.name, re.IGNORECASE):
            return True
    return False
