"""Policy reference upload, retrieval, and deterministic outline check endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.api.outlines import MAX_FILE_SIZE_BYTES
from app.policy.checker import run_policy_checks
from app.policy.highlight_locator import (
    attach_pdf_highlights,
    extract_pdf_text_by_page,
)
from app.policy.reference_parser import parse_policy_pdf, parse_sessional_dates_pdf
from app.policy.reference_store import (
    load_policy_rules,
    load_sessional_dates,
    save_policy_rules,
    save_sessional_dates,
)

router = APIRouter(prefix="/policy", tags=["policy"])

REPO_ROOT = Path(__file__).resolve().parents[4]
HELPER_DIR = REPO_ROOT / "src" / "backend" / "helper"
FRONTEND_DEMO_DIR = REPO_ROOT / "src" / "frontend" / "public" / "demo"


class PolicyCheckRequest(BaseModel):
    """Run deterministic policy checks on either a sample outline or raw JSON."""

    sample_id: str | None = None
    outline: dict | None = None


def _find_matching_demo_pdf(
    sample_id: str | None, outline: dict
) -> tuple[Path | None, str | None]:
    """Locate a viewable demo PDF in `src/frontend/public/demo` for this outline."""
    if not FRONTEND_DEMO_DIR.is_dir():
        return None, None

    course_code = (
        (outline.get("course_information") or {}).get("course_code") or ""
    ).upper()
    filename = (outline.get("course_outline_filename") or "").lower()

    # Exact filename match first.
    if filename:
        exact = FRONTEND_DEMO_DIR / Path(filename).name
        if exact.is_file():
            return exact, f"/demo/{exact.name}"

    # Match COMPSCI 2C03 / 2CO3 outlines to the bundled COMPSCI 2C03 demo PDF.
    normalized_code = course_code.replace(" ", "").replace("2CO3", "2C03")
    if "COMPSCI2C03" in normalized_code or (
        sample_id and "compsci2c" in sample_id.lower()
    ):
        demo_pdf = FRONTEND_DEMO_DIR / "COMPSCI2C03-VincentMaccio_Fall2026.pdf"
        if demo_pdf.is_file():
            return demo_pdf, f"/demo/{demo_pdf.name}"

    return None, None


def _load_sample_outlines() -> dict[str, dict]:
    """Load sample extracted outline JSON files from `src/backend/helper/`."""
    samples: dict[str, dict] = {}
    if not HELPER_DIR.is_dir():
        return samples

    for path in sorted(HELPER_DIR.glob("*.json")):
        if path.name == "outline-text-structure.json":
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and "course_information" in data:
            samples[path.stem] = data
    return samples


async def _read_uploaded_pdf(file: UploadFile) -> tuple[str, bytes]:
    filename = file.filename or "reference.pdf"
    if Path(filename).suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=415,
            detail="Only PDF files are supported for reference documents.",
        )
    contents = await file.read(MAX_FILE_SIZE_BYTES + 1)
    if len(contents) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="Files must be 10 MB or smaller.")
    if not contents.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=400, detail="The uploaded file is not a valid PDF."
        )
    return filename, contents


@router.get("/references")
def get_references() -> dict:
    """Return the currently stored parsed policy rules and sessional dates."""
    return {
        "policy": load_policy_rules(),
        "sessional_dates": load_sessional_dates(),
    }


@router.post("/references/policy-pdf")
async def upload_policy_pdf(file: Annotated[UploadFile, File()]) -> dict:
    """Parse and persist an Undergraduate Course Management Policy PDF."""
    filename, contents = await _read_uploaded_pdf(file)
    try:
        parsed = parse_policy_pdf(contents, source_filename=filename)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return save_policy_rules(parsed)


@router.post("/references/sessional-dates-pdf")
async def upload_sessional_dates_pdf(file: Annotated[UploadFile, File()]) -> dict:
    """Parse and persist a McMaster Sessional Dates PDF."""
    filename, contents = await _read_uploaded_pdf(file)
    try:
        parsed = parse_sessional_dates_pdf(contents, source_filename=filename)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if not parsed.get("terms"):
        raise HTTPException(
            status_code=400,
            detail=(
                "Could not find any Fall, Winter, or Multi-Term sessional dates "
                "in the PDF."
            ),
        )
    return save_sessional_dates(parsed)


@router.get("/sample-outlines")
def list_sample_outlines() -> dict:
    """List extracted outline JSONs available for deterministic policy checks."""
    samples = _load_sample_outlines()
    items = []
    for sample_id, data in samples.items():
        info = data.get("course_information") or {}
        contacts = info.get("contact") or []
        instructor = contacts[0].get("instructor") if contacts else None
        _, pdf_url = _find_matching_demo_pdf(sample_id, data)
        items.append(
            {
                "id": sample_id,
                "course_code": info.get("course_code") or sample_id,
                "course_title": info.get("course_title"),
                "term": info.get("term") or [],
                "instructor": instructor,
                "filename": data.get("course_outline_filename"),
                "pdf_url": pdf_url,
            }
        )
    return {"outlines": items}


@router.post("/check")
def check_outline(payload: PolicyCheckRequest) -> dict:
    """Run all deterministic compliance checks on an outline JSON."""
    outline = payload.outline
    sample_id = payload.sample_id

    if outline is None:
        if not sample_id:
            raise HTTPException(
                status_code=400,
                detail="Provide either `outline` JSON or a valid `sample_id`.",
            )
        samples = _load_sample_outlines()
        if sample_id not in samples:
            raise HTTPException(
                status_code=404, detail=f"Sample outline '{sample_id}' not found."
            )
        outline = samples[sample_id]

    policy_ref = load_policy_rules()
    sessional_dates = load_sessional_dates()
    pdf_path, pdf_url = _find_matching_demo_pdf(sample_id, outline)
    pdf_text_by_page = extract_pdf_text_by_page(pdf_path)

    result = run_policy_checks(
        outline,
        policy_ref,
        sessional_dates,
        pdf_text_by_page=pdf_text_by_page,
    )
    result["checks"] = attach_pdf_highlights(result["checks"], pdf_path)
    result["pdf_url"] = pdf_url
    return result
