"""Parse grocery package sizes and compute grams."""

from __future__ import annotations

import re

_OZ_PATTERN = re.compile(r"^([\d.]+)\s*oz\b", re.IGNORECASE)
_LB_PATTERN = re.compile(r"^([\d.]+)\s*lbs?\b", re.IGNORECASE)
_G_PATTERN = re.compile(r"^([\d.]+)\s*g\b", re.IGNORECASE)
_CT_PATTERN = re.compile(r"^([\d.]+)\s*ct\b", re.IGNORECASE)

OZ_TO_GRAMS = 28.3495
LB_TO_GRAMS = 453.592
DEFAULT_EGG_GRAMS_PER_COUNT = 50.0


def parse_package_size(
    text: str, *, grams_per_count: float | None = None
) -> float | None:
    """
    Convert a size string to total grams.

    Supports oz, lb/lbs, g, and ct (count) when grams_per_count is provided
    (eggs use DEFAULT_EGG_GRAMS_PER_COUNT in the catalog).
    """
    if not text or not str(text).strip():
        return None

    cleaned = str(text).strip()

    match = _OZ_PATTERN.match(cleaned)
    if match:
        return float(match.group(1)) * OZ_TO_GRAMS

    match = _LB_PATTERN.match(cleaned)
    if match:
        return float(match.group(1)) * LB_TO_GRAMS

    match = _G_PATTERN.match(cleaned)
    if match:
        return float(match.group(1))

    match = _CT_PATTERN.match(cleaned)
    if match:
        if grams_per_count is None:
            return None
        return float(match.group(1)) * grams_per_count

    return None


def cost_per_100g(price_usd: float, package_grams: float) -> float | None:
    """Compute dollars per 100 g of package weight."""
    if package_grams <= 0:
        return None
    return (float(price_usd) / float(package_grams)) * 100.0


def grams_per_count_for_item(name: str, kroger_search_term: str) -> float | None:
    """Heuristic grams per count unit for Kroger 'ct' sizes."""
    combined = f"{name} {kroger_search_term}".lower()
    if "egg" in combined:
        return DEFAULT_EGG_GRAMS_PER_COUNT
    return None