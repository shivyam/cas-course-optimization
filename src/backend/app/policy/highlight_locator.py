"""Locate PDF bounding boxes for policy check source quotes using PyMuPDF."""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf


def extract_pdf_text_by_page(pdf_path: Path | None) -> dict[int, str]:
    """Return 1-indexed `{page_number: extracted_text}` for a local PDF."""
    if pdf_path is None or not pdf_path.is_file():
        return {}
    doc = pymupdf.open(pdf_path)
    try:
        return {idx + 1: page.get_text("text") for idx, page in enumerate(doc)}
    finally:
        doc.close()


def _search_candidates(quote: str) -> list[str]:
    """Build progressively shorter search strings when PDF line-wraps split a quote.

    Avoids short or tail-only fallbacks that could match unrelated words elsewhere
    on the page.
    """
    cleaned = re.sub(r"\s+", " ", quote).strip()
    if not cleaned:
        return []
    candidates = [cleaned]

    # First sentence is often an exact match when the second sentence was
    # paraphrased or differs slightly across outline versions.
    sentence_match = re.match(r"^([^.!?]{12,}[.!?])", cleaned)
    if sentence_match and sentence_match.group(1) != cleaned:
        candidates.append(sentence_match.group(1).strip())

    if len(cleaned) > 72:
        prefix = cleaned[:72].rsplit(" ", 1)[0].strip()
        if len(prefix) >= 12:
            candidates.append(prefix)

    words = cleaned.split()
    if len(words) > 7:
        candidates.append(" ".join(words[:7]))

    seen: set[str] = set()
    unique: list[str] = []
    for c in candidates:
        if len(c) >= 3 and c not in seen:
            seen.add(c)
            unique.append(c)
    return unique


def _merge_line_rects(rects: list[pymupdf.Rect]) -> list[dict[str, float]]:
    """Merge horizontally adjacent/overlapping boxes on the same text line.

    PyMuPDF splits words containing ligatures (e.g. ``ff`` in ``Office``) into
    two overlapping rectangles on the same baseline; merging produces one clean
    highlight box per line segment.
    """
    if not rects:
        return []
    ordered = sorted(rects, key=lambda r: (round(r.y0, 1), r.x0))
    merged: list[list[float]] = []
    for rect in ordered:
        x0, y0, x1, y1 = float(rect.x0), float(rect.y0), float(rect.x1), float(rect.y1)
        if merged:
            prev = merged[-1]
            same_line = abs(prev[1] - y0) <= 3.0 and abs(prev[3] - y1) <= 3.0
            near_x = x0 <= prev[2] + 8.0
            if same_line and near_x:
                prev[0] = min(prev[0], x0)
                prev[1] = min(prev[1], y0)
                prev[2] = max(prev[2], x1)
                prev[3] = max(prev[3], y1)
                continue
        merged.append([x0, y0, x1, y1])

    # Deduplicate identical boxes that can occur when multiple quotes overlap.
    unique: list[dict[str, float]] = []
    seen: set[tuple[float, float, float, float]] = set()
    for x0, y0, x1, y1 in merged:
        key = (round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2))
        if key not in seen:
            seen.add(key)
            unique.append({"x0": key[0], "y0": key[1], "x1": key[2], "y1": key[3]})
    return unique


def attach_pdf_highlights(checks: list[dict], pdf_path: Path | None) -> list[dict]:
    """Attach PDF highlight rectangles (`highlights`, page dimensions) to checks.

    Matches `source_quotes` (or `source_text`) on `source_page` (1-indexed). If
    `pdf_path` is missing or a quote cannot be located, `highlights` stays empty.
    """
    if pdf_path is None or not pdf_path.is_file():
        return [
            {**check, "highlights": check.get("highlights", [])} for check in checks
        ]

    doc = pymupdf.open(pdf_path)
    try:
        enriched: list[dict] = []
        for check in checks:
            existing = check.get("highlights")
            if existing:
                enriched.append(check)
                continue

            page_num = check.get("source_page")
            quotes = [
                q.strip()
                for q in (check.get("source_quotes") or [])
                if isinstance(q, str) and q.strip()
            ]
            if not quotes and check.get("source_text"):
                quotes = [str(check["source_text"]).strip()]

            rects: list[dict[str, float]] = []
            page_width = 612.0
            page_height = 792.0

            if (
                quotes
                and isinstance(page_num, int)
                and 1 <= page_num <= doc.page_count
            ):
                page = doc[page_num - 1]
                page_width = round(float(page.rect.width), 2)
                page_height = round(float(page.rect.height), 2)

                occurrence = check.get("highlight_occurrence")
                raw_found: list[pymupdf.Rect] = []
                for quote in quotes:
                    quote_found: list[pymupdf.Rect] = []
                    for candidate in _search_candidates(quote):
                        quote_found = page.search_for(candidate)
                        if quote_found:
                            break
                    # Fallback for placeholder checks when exact quote wasn't found.
                    if not quote_found and check.get("category") == "placeholders":
                        for marker in ("TBD", "TBA", "?"):
                            if marker.lower() in quote.lower():
                                quote_found.extend(page.search_for(marker))
                    if (
                        isinstance(occurrence, int)
                        and 0 <= occurrence < len(quote_found)
                    ):
                        raw_found.append(quote_found[occurrence])
                    else:
                        raw_found.extend(quote_found[:8])

                rects = _merge_line_rects(raw_found)[:24]

            enriched.append(
                {
                    **check,
                    "highlights": rects,
                    "page_width": page_width,
                    "page_height": page_height,
                }
            )
        return enriched
    finally:
        doc.close()
