"""File-backed persistence for parsed policy rules and sessional dates.

Stores JSON under `data/policy_reference/` (overrideable via `POLICY_DATA_DIR`).
If no stored JSON exists yet, automatically seeds from the default reference
PDFs in `src/public/` so the app works immediately out of the box and can be
updated annually by uploading new PDFs through the API.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from app.policy.reference_parser import parse_policy_pdf, parse_sessional_dates_pdf

REPO_ROOT = Path(__file__).resolve().parents[4]
PUBLIC_DIR = REPO_ROOT / "src" / "public"
DEFAULT_POLICY_DATA_DIR = REPO_ROOT / "data" / "policy_reference"

DEFAULT_POLICY_PDF = PUBLIC_DIR / "Undergraduate Course Management Policy.pdf"
DEFAULT_SESSIONAL_PDF = (
    PUBLIC_DIR / "Sessional Dates 2026-2027 - McMaster University.pdf"
)


def get_policy_data_dir() -> Path:
    return Path(os.getenv("POLICY_DATA_DIR", str(DEFAULT_POLICY_DATA_DIR)))


def _policy_rules_path() -> Path:
    return get_policy_data_dir() / "policy_rules.json"


def _sessional_dates_path() -> Path:
    return get_policy_data_dir() / "sessional_dates.json"


def save_policy_rules(data: dict) -> dict:
    path = _policy_rules_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def save_sessional_dates(data: dict) -> dict:
    path = _sessional_dates_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def load_policy_rules() -> dict | None:
    path = _policy_rules_path()
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    if DEFAULT_POLICY_PDF.is_file():
        parsed = parse_policy_pdf(
            DEFAULT_POLICY_PDF.read_bytes(), source_filename=DEFAULT_POLICY_PDF.name
        )
        return save_policy_rules(parsed)
    return None


def load_sessional_dates() -> dict | None:
    path = _sessional_dates_path()
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    if DEFAULT_SESSIONAL_PDF.is_file():
        parsed = parse_sessional_dates_pdf(
            DEFAULT_SESSIONAL_PDF.read_bytes(),
            source_filename=DEFAULT_SESSIONAL_PDF.name,
        )
        return save_sessional_dates(parsed)
    return None
