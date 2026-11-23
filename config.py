"""Application configuration from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATABASE_PATH = BASE_DIR / "budgetplate.db"
STAPLES_CSV_PATH = BASE_DIR / "data" / "staples.csv"


class Config:
    USDA_API_KEY = os.getenv("USDA_API_KEY", "")
    KROGER_CLIENT_ID = os.getenv("KROGER_CLIENT_ID", "")
    KROGER_CLIENT_SECRET = os.getenv("KROGER_CLIENT_SECRET", "")
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(DEFAULT_DATABASE_PATH)))
    STAPLES_CSV_PATH = STAPLES_CSV_PATH