"""Central logging setup for BudgetPlate."""

from __future__ import annotations

import logging
import sys

from config import Config


def configure_logging() -> None:
    level_name = Config.LOG_LEVEL.upper()
    level = getattr(logging, level_name, logging.INFO)

    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stderr,
        force=True,
    )
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("werkzeug").setLevel(
        logging.INFO if level <= logging.DEBUG else logging.WARNING
    )

    logging.getLogger(__name__).debug("Logging configured at level %s", level_name)