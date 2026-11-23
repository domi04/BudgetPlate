#!/usr/bin/env python3
"""
Build data/staples.csv from data/staple_seeds.csv by validating USDA + Kroger data.

Edit staple_seeds.csv (names, search terms, optional fixed usda_fdc_id), then run:

    python scripts/build_staples.py --zip 28677

Requires USDA_API_KEY, KROGER_CLIENT_ID, and KROGER_CLIENT_SECRET in .env
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database import init_db
from kroger_client import KrogerClient
from units import cost_per_100g, grams_per_count_for_item, parse_package_size
from usda_client import USDAClient

DEFAULT_ZIP = "28677"
SEEDS_PATH = ROOT / "data" / "staple_seeds.csv"
STAPLES_OUT = ROOT / "data" / "staples.csv"
REJECTS_OUT = ROOT / "data" / "staples_rejects.csv"

SEED_FIELDNAMES = [
    "name",
    "usda_search_term",
    "usda_fdc_id",
    "kroger_search_term",
    "category",
    "tags",
]
STAPLES_FIELDNAMES = ["name", "usda_fdc_id", "kroger_search_term", "category", "tags"]
REJECT_FIELDNAMES = [
    "name",
    "usda_search_term",
    "kroger_search_term",
    "category",
    "tags",
    "reason",
]


def _parse_int_cell(value: str) -> int | None:
    text = str(value).strip()
    if not text:
        return None
    return int(float(text))


def load_seeds(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def validate_row(
    row: dict[str, str],
    *,
    usda: USDAClient,
    kroger: KrogerClient,
    location_id: str,
) -> tuple[dict[str, str] | None, str]:
    name = row["name"].strip()
    usda_query = (row.get("usda_search_term") or name).strip()
    kroger_term = (row.get("kroger_search_term") or usda_query).strip()
    category = (row.get("category") or "").strip()
    tags = (row.get("tags") or "").strip()

    fdc_id = _parse_int_cell(row.get("usda_fdc_id", ""))
    if fdc_id is None:
        fdc_id = usda.resolve_fdc_id(usda_query)
        if fdc_id is None:
            return None, "usda_search_no_match"

    nutrients = usda.get_food_nutrients(fdc_id)
    if nutrients is None:
        return None, "usda_nutrients_missing"

    product = kroger.find_product(kroger_term, location_id)
    if product is None:
        return None, "kroger_product_missing"

    size_text = str(product.get("size", ""))
    per_count = grams_per_count_for_item(name, kroger_term)
    package_grams = parse_package_size(size_text, grams_per_count=per_count)
    if package_grams is None:
        return None, f"unparseable_size:{size_text}"

    price = float(product["price_usd"])
    if cost_per_100g(price, package_grams) is None:
        return None, "cost_compute_failed"

    staple = {
        "name": name,
        "usda_fdc_id": str(fdc_id),
        "kroger_search_term": kroger_term,
        "category": category,
        "tags": tags,
    }
    return staple, ""


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build staples.csv from staple_seeds.csv")
    parser.add_argument("--zip", default=DEFAULT_ZIP, help="ZIP for Kroger store lookup")
    parser.add_argument("--seeds", type=Path, default=SEEDS_PATH, help="Input seed CSV")
    parser.add_argument("--out", type=Path, default=STAPLES_OUT, help="Output staples CSV")
    parser.add_argument("--rejects", type=Path, default=REJECTS_OUT, help="Rejected rows CSV")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print results only; do not write staples.csv",
    )
    args = parser.parse_args()

    if not args.seeds.is_file():
        print(f"Seeds file not found: {args.seeds}", file=sys.stderr)
        return 1

    init_db()
    usda = USDAClient()
    kroger = KrogerClient()

    location = kroger.find_location_near_zip(args.zip.strip())
    if location is None:
        print(f"No Kroger/Harris Teeter location near ZIP {args.zip}", file=sys.stderr)
        return 1

    print(f"Store: {location['name']} ({location['city']}, {location['state']})")

    staples: list[dict[str, str]] = []
    rejects: list[dict[str, str]] = []

    for row in load_seeds(args.seeds):
        staple, reason = validate_row(
            row,
            usda=usda,
            kroger=kroger,
            location_id=location["location_id"],
        )
        if staple:
            staples.append(staple)
            print(f"  OK  {staple['name']} (fdc {staple['usda_fdc_id']})")
        else:
            rejects.append(
                {
                    "name": row.get("name", ""),
                    "usda_search_term": row.get("usda_search_term", ""),
                    "kroger_search_term": row.get("kroger_search_term", ""),
                    "category": row.get("category", ""),
                    "tags": row.get("tags", ""),
                    "reason": reason,
                }
            )
            print(f"  SKIP {row.get('name')} — {reason}")

    print(f"\nAccepted: {len(staples)}  Rejected: {len(rejects)}")

    if args.dry_run:
        return 0

    write_csv(args.out, STAPLES_FIELDNAMES, staples)
    write_csv(args.rejects, REJECT_FIELDNAMES, rejects)
    print(f"Wrote {args.out}")
    print(f"Wrote {args.rejects}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())