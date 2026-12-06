"""BudgetPlate Flask application."""

from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from catalog import FoodCatalog
from constraints import PlanConstraints
from database import delete_saved_plan, get_saved_plan, init_db, list_saved_plans, save_plan
from logging_config import configure_logging
from optimizer import MealPlanOptimizer

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_ZIP_CODE = "28677"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 5000


def _local_app_url(host: str = DEFAULT_HOST, port: int | str = DEFAULT_PORT) -> str:
    """Browser-friendly URL for the running dev server."""
    display_host = host
    if host in ("0.0.0.0", "::", ""):
        display_host = "127.0.0.1"
    return f"http://{display_host}:{port}/"


def log_startup_url() -> None:
    host = os.environ.get("FLASK_RUN_HOST", DEFAULT_HOST)
    port = os.environ.get("FLASK_RUN_PORT", os.environ.get("PORT", str(DEFAULT_PORT)))
    logger.info("BudgetPlate local UI: %s", _local_app_url(host, port))


def _is_serving_process() -> bool:
    """True when this process is the one that will handle HTTP (not the reloader parent)."""
    wrm = os.environ.get("WERKZEUG_RUN_MAIN")
    if wrm == "false":
        return False
    return True


def _should_log_flask_cli_startup() -> bool:
    if not os.environ.get("FLASK_APP"):
        return False
    if not _is_serving_process():
        return False
    return any(arg == "run" for arg in sys.argv)


def create_app() -> Flask:
    configure_logging()
    app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")
    init_db()

    @app.before_request
    def _log_request_start() -> None:
        request.environ["budgetplate_request_started"] = time.perf_counter()
        if request.path.startswith("/api/"):
            logger.info("→ %s %s", request.method, request.path)

    @app.after_request
    def _log_request_end(response):
        if request.path.startswith("/api/"):
            started = request.environ.get("budgetplate_request_started")
            if started is not None:
                ms = (time.perf_counter() - started) * 1000
                logger.info(
                    "← %s %s %s (%.0f ms)",
                    request.method,
                    request.path,
                    response.status_code,
                    ms,
                )
            else:
                logger.info(
                    "← %s %s %s", request.method, request.path, response.status_code
                )
        return response

    @app.get("/")
    def index():
        return send_from_directory(STATIC_DIR, "index.html")

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/api/staples")
    def list_staples():
        return jsonify({"staples": FoodCatalog.list_staple_metadata()})

    @app.get("/api/catalog")
    def get_catalog():
        zip_code = (request.args.get("zip") or DEFAULT_ZIP_CODE).strip()
        if not zip_code:
            return jsonify({"error": "Query parameter zip is required."}), 400

        exclusions = _parse_exclusions_param(request.args.get("exclusions", ""))
        allowed_foods = _parse_allowed_foods_param(request.args.get("allowed_foods", ""))
        logger.info(
            "Catalog request zip=%s exclusions=%s allowed=%s",
            zip_code,
            exclusions or "none",
            len(allowed_foods) if allowed_foods is not None else "all",
        )

        try:
            catalog = _load_merged_catalog(
                zip_code, exclusions, allowed_foods=allowed_foods
            )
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
        logger.info(
            "Plan request zip=%s budget=$%.2f cal=%s protein_g=%s exclusions=%s allowed_foods=%s",
            zip_code,
            constraints.budget_usd,
            constraints.calories,
            constraints.protein_g,
            constraints.exclusions or "none",
            len(constraints.allowed_foods),
        )
        try:
            catalog = _load_merged_catalog(
                zip_code,
                constraints.exclusions,
                allowed_foods=constraints.allowed_foods,
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        plan = MealPlanOptimizer().optimize(constraints, catalog)
        logger.info(
            "Plan result feasible=%s items=%s cost=$%.2f",
            plan.get("feasible"),
            len(plan.get("items") or []),
            (plan.get("totals") or {}).get("cost_usd", 0),
        )
        plan["zip_code_used"] = zip_code
        return jsonify(plan), 200

    @app.get("/api/saved-plans")
    def get_saved_plans():
        return jsonify({"plans": list_saved_plans()})

    @app.post("/api/saved-plans")
    def create_saved_plan():
        if not request.is_json:
            return jsonify({"error": "Request body must be JSON."}), 400

        data = request.get_json(silent=True)
        if data is None:
            return jsonify({"error": "Invalid JSON body."}), 400

        constraints_raw = data.get("constraints")
        plan_raw = data.get("plan")
        if not isinstance(constraints_raw, dict) or not isinstance(plan_raw, dict):
            return jsonify({"error": "Body must include constraints and plan objects."}), 400

        try:
            constraints = PlanConstraints.from_dict(constraints_raw)
            constraints.validate()
        except (TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

        if not plan_raw.get("feasible"):
            return jsonify(
                {"error": "Only a feasible plan can be saved. Adjust goals and rebuild."}
            ), 400

        name = str(data.get("name", "")).strip()
        plan_id = save_plan(constraints.to_dict(), plan_raw, name=name or None)
        logger.info("Saved plan id=%s name=%r", plan_id, name or "Weekly plan")
        record = get_saved_plan(plan_id)
        return jsonify(record), 201

    @app.get("/api/saved-plans/<int:plan_id>")
    def read_saved_plan(plan_id: int):
        try:
            record = get_saved_plan(plan_id)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 500
        if record is None:
            return jsonify({"error": "Saved plan not found."}), 404
        return jsonify(record)

    @app.delete("/api/saved-plans/<int:plan_id>")
    def remove_saved_plan(plan_id: int):
        if not delete_saved_plan(plan_id):
            return jsonify({"error": "Saved plan not found."}), 404
        logger.info("Deleted saved plan id=%s", plan_id)
        return jsonify({"deleted": True, "id": plan_id})

    return app


def _parse_exclusions_param(raw: str) -> list[str]:
    if not raw or not str(raw).strip():
        return []
    return [part.strip() for part in str(raw).split(",") if part.strip()]


def _parse_allowed_foods_param(raw: str) -> list[str] | None:
    if raw is None or not str(raw).strip():
        return None
    return [part.strip() for part in str(raw).split(",") if part.strip()]


def _load_merged_catalog(
    zip_code: str,
    exclusions: list[str],
    *,
    allowed_foods: list[str] | None = None,
) -> FoodCatalog:
    catalog = FoodCatalog.load_staples()
    catalog.merge_nutrition_and_prices(
        zip_code,
        exclusions=exclusions,
        allowed_foods=allowed_foods,
    )
    return catalog


app = create_app()

if _should_log_flask_cli_startup():
    log_startup_url()


if __name__ == "__main__":
    if _is_serving_process():
        log_startup_url()
    app.run(debug=True, host=DEFAULT_HOST, port=DEFAULT_PORT)