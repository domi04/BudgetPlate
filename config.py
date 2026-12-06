"""Application configuration from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATABASE_PATH = BASE_DIR / "budgetplate.db"
STAPLES_CSV_PATH = BASE_DIR / "data" / "staples.csv"


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name, "")
    if not raw.strip():
        return default
    return float(raw)


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name, "")
    if not raw.strip():
        return default
    return int(raw)


class Config:
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").strip() or "INFO"
    USDA_API_KEY = os.getenv("USDA_API_KEY", "")
    KROGER_CLIENT_ID = os.getenv("KROGER_CLIENT_ID", "")
    KROGER_CLIENT_SECRET = os.getenv("KROGER_CLIENT_SECRET", "")
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(DEFAULT_DATABASE_PATH)))
    STAPLES_CSV_PATH = STAPLES_CSV_PATH
    # Max grams of one staple in a single weekly plan (variety vs feasibility).
    MAX_GRAMS_PER_FOOD_PER_WEEK = _float_env("MAX_GRAMS_PER_FOOD_PER_WEEK", 700.0)
    CATALOG_MERGE_MAX_WORKERS = max(
        1, _int_env("CATALOG_MERGE_MAX_WORKERS", 20)
    )  # 20 concurrent requests to Kroger API to speed up catalog merge
