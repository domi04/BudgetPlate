"""USDA FoodData Central API client."""

from __future__ import annotations

import json
import logging
from typing import Any

import requests

from config import Config
from database import cache_get_fresh, cache_get_stale, cache_set

logger = logging.getLogger(__name__)

USDA_FOOD_URL = "https://api.nal.usda.gov/fdc/v1/food/{fdc_id}"
USDA_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
DEFAULT_CACHE_TTL_SECONDS = 7 * 24 * 60 * 60
SEARCH_CACHE_TTL_SECONDS = 30 * 24 * 60 * 60
DEFAULT_SEARCH_DATA_TYPES = ("Foundation", "SR Legacy")
REQUEST_TIMEOUT_SECONDS = 15

# FDC nutrient IDs (current + legacy SR codes where API still uses them)
_CALORIES_IDS = {1008, 208}
_PROTEIN_IDS = {1003, 203}


class USDAClientError(Exception):
    """USDA client misconfiguration or unrecoverable API failure."""


class USDAClient:
    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = (api_key if api_key is not None else Config.USDA_API_KEY).strip()

    def _cache_key(self, food_id: int | str) -> str:
        return f"usda:food:{food_id}"

    def _search_cache_key(self, query: str) -> str:
        return f"usda:search:{query.strip().lower()}"

    def search_fdc_ids(
        self,
        query: str,
        *,
        page_size: int = 5,
        data_types: tuple[str, ...] = DEFAULT_SEARCH_DATA_TYPES,
    ) -> list[int]:
        """Return FDC IDs from FoodData Central search (Foundation/SR Legacy by default)."""
        if not self.api_key:
            raise USDAClientError("USDA_API_KEY is not set in the environment.")

        q = query.strip()
        if not q:
            return []

        cache_key = self._search_cache_key(q)
        cached = cache_get_fresh(cache_key, SEARCH_CACHE_TTL_SECONDS)
        if cached is not None:
            logger.debug("USDA search cache hit query=%r", q)
            payload = json.loads(cached)
        else:
            logger.info("USDA search GET query=%r", q)
            try:
                response = requests.get(
                    USDA_SEARCH_URL,
                    params={
                        "api_key": self.api_key,
                        "query": q,
                        "pageSize": page_size,
                        "dataType": list(data_types),
                    },
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )
                response.raise_for_status()
            except requests.RequestException as exc:
                logger.warning("USDA search failed for query=%s: %s", q, exc)
                stale = cache_get_stale(cache_key)
                if stale is None:
                    return []
                payload = json.loads(stale)
            else:
                cache_set(cache_key, response.text)
                payload = response.json()
                logger.debug("USDA search cached %s result(s)", len(payload.get("foods", [])))

        ids: list[int] = []
        for food in payload.get("foods", []):
            fdc_id = food.get("fdcId")
            if fdc_id is not None:
                ids.append(int(fdc_id))
        return ids

    def resolve_fdc_id(self, query: str, page_size: int = 5) -> int | None:
        """Pick the first search hit that has usable per-100g nutrients."""
        for fdc_id in self.search_fdc_ids(query, page_size=page_size):
            nutrients = self.get_food_nutrients(fdc_id)
            if nutrients is None:
                continue
            if nutrients["calories_per_100g"] > 0 or nutrients["protein_g_per_100g"] > 0:
                return fdc_id
        return None

    def get_food_nutrients(self, food_id: int | str) -> dict[str, Any] | None:
        """
        Return normalized per-100g nutrition for a FoodData Central ID.

        Keys: fdc_id, description, calories_per_100g, protein_g_per_100g.
        Uses SQLite cache; on failure may return data from an expired cache entry.
        """
        if not self.api_key:
            raise USDAClientError("USDA_API_KEY is not set in the environment.")

        cache_key = self._cache_key(food_id)
        cached = cache_get_fresh(cache_key, DEFAULT_CACHE_TTL_SECONDS)
        if cached is not None:
            logger.debug("USDA food cache hit fdc_id=%s", food_id)
            return self._normalize_nutrients(json.loads(cached), food_id)

        url = USDA_FOOD_URL.format(fdc_id=food_id)
        logger.info("USDA food GET fdc_id=%s", food_id)
        try:
            response = requests.get(
                url,
                params={"api_key": self.api_key},
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            logger.warning("USDA request failed for fdc_id=%s: %s", food_id, exc)
            stale = cache_get_stale(cache_key)
            if stale is not None:
                logger.info("Using stale USDA cache for fdc_id=%s", food_id)
                return self._normalize_nutrients(json.loads(stale), food_id)
            return None

        cache_set(cache_key, response.text)
        logger.debug("USDA food cached fdc_id=%s", food_id)
        return self._normalize_nutrients(response.json(), food_id)

    def _normalize_nutrients(
        self, payload: dict[str, Any], food_id: int | str
    ) -> dict[str, Any] | None:
        calories = self._extract_nutrient(payload, _CALORIES_IDS)
        protein = self._extract_nutrient(payload, _PROTEIN_IDS)

        if calories is None and protein is None:
            return None

        return {
            "fdc_id": int(food_id),
            "description": str(payload.get("description", "")),
            "calories_per_100g": float(calories or 0),
            "protein_g_per_100g": float(protein or 0),
        }

    @staticmethod
    def _extract_nutrient(payload: dict[str, Any], nutrient_ids: set[int]) -> float | None:
        for entry in payload.get("foodNutrients", []):
            nutrient_id = entry.get("nutrientId")
            if nutrient_id is None:
                nutrient = entry.get("nutrient")
                if isinstance(nutrient, dict):
                    nutrient_id = nutrient.get("id") or nutrient.get("number")

            if nutrient_id not in nutrient_ids:
                continue

            amount = entry.get("amount")
            if amount is None:
                amount = entry.get("value")
            if amount is not None:
                return float(amount)

        return None