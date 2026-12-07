from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

_BACKEND_DIR = Path(__file__).resolve().parents[2]
logger = logging.getLogger(__name__)


def load_company_slugs(config: dict[str, Any]) -> dict[str, list[str]]:
    configured_path = Path(config.get("company_slugs_file", "backend/company_slugs.json"))
    path = configured_path if configured_path.is_absolute() else _BACKEND_DIR / configured_path.name
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Company slug configuration unavailable (%s)", type(exc).__name__)
        return {}
    if not isinstance(data, dict):
        logger.warning("Company slug configuration must be a JSON object.")
        return {}
    return {
        key: [slug for slug in value if isinstance(slug, str) and slug.strip()]
        for key, value in data.items()
        if isinstance(value, list)
    }
