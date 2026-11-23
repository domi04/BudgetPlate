"""BudgetPlate Flask application."""

from __future__ import annotations

from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from catalog import FoodCatalog
from constraints import PlanConstraints
from database import init_db
from optimizer import MealPlanOptimizer

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_ZIP_CODE = "28677"


def create_app() -> Flask:
    app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")
    init_db()

    @app.get("/")
    def index():
        return send_from_directory(STATIC_DIR, "index.html")

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/api/catalog")
    def get_catalog():
        zip_code = (request.args.get("zip") or DEFAULT_ZIP_CODE).strip()
        if not zip_code:
            return jsonify({"error": "Query parameter zip is required."}), 400

        exclusions = _parse_exclusions_param(request.args.get("exclusions", ""))

        try:
            catalog = _load_merged_catalog(zip_code, exclusions)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify(
            {
                "zip_code": zip_code,
                "exclusions": exclusions,
                "merge_report": catalog.merge_report,
                "items": catalog.to_dict_list(),
            }
        )

    @app.post("/api/plan")
    def build_plan():
        if not request.is_json:
            return jsonify({"error": "Request body must be JSON."}), 400

        data = request.get_json(silent=True)
        if data is None:
            return jsonify({"error": "Invalid JSON body."}), 400

        try:
            constraints = PlanConstraints.from_dict(data)
            constraints.validate()
        except (TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

        zip_code = constraints.zip_code or DEFAULT_ZIP_CODE
        try:
            catalog = _load_merged_catalog(zip_code, constraints.exclusions)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        plan = MealPlanOptimizer().optimize(constraints, catalog)
        plan["zip_code_used"] = zip_code
        return jsonify(plan), 200

    return app


def _parse_exclusions_param(raw: str) -> list[str]:
    if not raw or not str(raw).strip():
        return []
    return [part.strip() for part in str(raw).split(",") if part.strip()]


def _load_merged_catalog(zip_code: str, exclusions: list[str]) -> FoodCatalog:
    catalog = FoodCatalog.load_staples()
    catalog.merge_nutrition_and_prices(zip_code, exclusions=exclusions)
    return catalog


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)