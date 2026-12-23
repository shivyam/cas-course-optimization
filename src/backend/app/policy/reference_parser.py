"""Deterministic parsers for McMaster's reference PDFs.

Parses the two web-printed PDFs stored in `src/public/` (or uploaded annually):
  1. Undergraduate Course Management Policy (numeric limits & required components)
  2. Sessional Dates (per-term class dates, recesses, holidays, ban & exam periods)
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime

from app.api.outlines import extract_pdf_text

MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}

MONTH_PATTERN = "|".join(MONTHS.keys())
DATE_TOKEN_PATTERN = (
    rf"(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+)?"
    rf"(?:{MONTH_PATTERN})\s+\d{{1,2}}(?:st|nd|rd|th)?"
    rf"(?:,?\s*20\d{{2}})?"
)
SINGLE_DATE_RE = re.compile(
    rf"(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+)?"
    rf"(?P<month>{MONTH_PATTERN})\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?"
    rf"(?:,?\s*(?P<year>20\d{{2}}))?",
    re.IGNORECASE,
)
DATE_RANGE_RE = re.compile(
    rf"(?P<start>{DATE_TOKEN_PATTERN})\s+(?:to|-|–|—)\s+(?P<end>{DATE_TOKEN_PATTERN})",
    re.IGNORECASE,
)


def _normalize_text(raw: str) -> str:
    """Normalize non-breaking spaces, hyphenated line wraps, and whitespace."""
    text = raw.replace("\xa0", " ").replace("\r\n", "\n")
    # Rejoin words broken across lines with a trailing hyphen (e.g. "fail-\nure").
    text = re.sub(r"-\n([a-z])", r"\1", text)
    return text


def _search_float(pattern: str, text: str, default: float) -> float:
    match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
    if not match:
        return default
    return float(match.group(1))


def _search_int(pattern: str, text: str, default: int) -> int:
    match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
    if not match:
        return default
    token = match.group(1).strip().lower()
    if token.isdigit():
        return int(token)
    return NUMBER_WORDS.get(token, default)


def parse_policy_pdf(
    contents: bytes, source_filename: str = "Undergraduate Course Management Policy.pdf"
) -> dict:
    """Parse McMaster's Undergraduate Course Management Policy PDF into rules."""
    text = _normalize_text(extract_pdf_text(contents))
    collapsed = re.sub(r"\s+", " ", text)

    title_match = re.search(r"Policy Title:\s*([^\n]+)", text)
    approval_match = re.search(r"Date of Most Recent Approval:\s*([^\n]+)", text)

    max_single_weight = _search_float(
        r"value of more than\s+(\d+(?:\.\d+)?)%\s+of the final grade",
        collapsed,
        75.0,
    )
    ban_class_days = _search_int(
        r"Test and Examination Ban period.*?last\s+"
        r"(\d+|one|two|three|four|five|six|seven)\s+days of classes",
        collapsed,
        5,
    )
    ban_weight_limit = _search_float(
        r"tests,\s*quizzes,\s*exams\s+and\s+take-home\s+exams\s+worth\s+more\s+than\s+(\d+(?:\.\d+)?)%",
        collapsed,
        10.0,
    )
    early_feedback_l12 = _search_float(
        r"Level\s+I\s+and\s+Level\s+II\s+courses.*?minimum\s+of\s+(\d+(?:\.\d+)?)%",
        collapsed,
        20.0,
    )
    early_feedback_l3 = _search_float(
        r"Level\s+III\s+courses\s+and\s+above.*?minimum\s+of\s+(\d+(?:\.\d+)?)%",
        collapsed,
        10.0,
    )
    lead_time_weeks = _search_int(
        r"at the very least\s+(\d+|one|two|three|four)\s+weeks?\s+"
        r"before the start of classes",
        collapsed,
        2,
    )

    # Appendix A required components
    appendix_components = [
        {"key": "contact", "label": "Instructor contact information", "required": True},
        {
            "key": "office_hours",
            "label": "Office hours or availability",
            "required": True,
        },
        {"key": "term", "label": "Session and term of the class", "required": True},
        {
            "key": "learning_outcomes",
            "label": "Course and learning objectives",
            "required": True,
        },
        {"key": "materials", "label": "Materials & Fees", "required": True},
        {
            "key": "assessments",
            "label": "Course overview and assessment breakdown",
            "required": True,
        },
        {
            "key": "advisory",
            "label": "Approved Advisory Statements (Appendix B)",
            "required": True,
        },
    ]

    return {
        "policy_title": (
            title_match.group(1).strip()
            if title_match
            else "Undergraduate Course Management Policy"
        ),
        "approved_date": (approval_match.group(1).strip() if approval_match else None),
        "source_filename": source_filename,
        "parsed_at": datetime.now(UTC).isoformat(),
        "rules": {
            "weight_total_percent": 100.0,
            "max_single_weight_percent": max_single_weight,
            "ban_class_days": ban_class_days,
            "ban_weight_limit_percent": ban_weight_limit,
            "early_feedback_level_1_2_percent": early_feedback_l12,
            "early_feedback_level_3_plus_percent": early_feedback_l3,
            "outline_lead_time_weeks": lead_time_weeks,
            "no_due_dates_in_recess": "mid-term recesses" in collapsed.lower(),
            "no_term_work_after_classes_with_final": (
                "on or before the final day of classes" in collapsed.lower()
            ),
            "required_components": appendix_components,
        },
    }


def _resolve_year(month: int, base_year: int, span_two_years: bool) -> int:
    """Resolve calendar year for a month within a term or multi-term span."""
    if not span_two_years:
        return base_year
    # Academic year runs Sept (base_year) -> Aug (base_year + 1).
    return base_year if month >= 9 else base_year + 1


def _parse_single_date(
    text: str, base_year: int, span_two_years: bool = False
) -> str | None:
    match = SINGLE_DATE_RE.search(text)
    if not match:
        return None
    month = MONTHS[match.group("month").lower()]
    day = int(match.group("day"))
    year = (
        int(match.group("year"))
        if match.group("year")
        else _resolve_year(month, base_year, span_two_years)
    )
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _parse_date_ranges(
    text: str, base_year: int, span_two_years: bool = False
) -> list[dict[str, str]]:
    ranges: list[dict[str, str]] = []
    for match in DATE_RANGE_RE.finditer(text):
        start = _parse_single_date(match.group("start"), base_year, span_two_years)
        end = _parse_single_date(match.group("end"), base_year, span_two_years)
        if start and end:
            ranges.append({"start": start, "end": end})
    return ranges


def _extract_item_block(section_text: str, label_pattern: str) -> str | None:
    """Grab the date lines immediately following a sessional-date table item."""
    # Stop at the next known item heading so we don't bleed into the next row.
    stop_labels = (
        r"Enrolment begins|Classes [Bb]egin|Last day for enrolment|"
        r"National Day for Truth|Mid-term [Rr]ecess|Last day for withdrawing|"
        r"Test and Examination Restriction|Good Friday|Classes [Ee]nd|"
        r"Final Examinations|Deferred [Ee]xaminations|Mid-Term Tests Level|"
        r"20\d{2}\s+(?:Fall|Winter|Spring)|20\d{2}-20\d{2}\s+Multi-Term|"
        r"SEARCH|MENU|CONTACT"
    )
    pattern = re.compile(
        rf"(?:{label_pattern})\s*\n(?P<body>.*?)(?=\n(?:{stop_labels})|\Z)",
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(section_text)
    if not match:
        return None
    return re.sub(r"\s+", " ", match.group("body")).strip()


def _parse_term_section(
    section_text: str,
    base_year: int,
    *,
    span_two_years: bool = False,
    deferred_year_offset: int = 0,
) -> dict:
    classes_begin_raw = _extract_item_block(section_text, r"Classes\s+begin")
    drop_add_raw = _extract_item_block(
        section_text, r"Last day for enrolment and course changes(?:\s*\(drop/add\))?"
    )
    withdraw_raw = _extract_item_block(
        section_text,
        r"Last day for withdrawing from courses without failure by default",
    )
    recess_raw = _extract_item_block(section_text, r"Mid-term\s+recess(?:es)?")
    ban_raw = _extract_item_block(section_text, r"Test and Examination Restriction")
    classes_end_raw = _extract_item_block(section_text, r"Classes\s+[Ee]nd")
    final_exams_raw = _extract_item_block(section_text, r"Final\s+Examinations")
    deferred_raw = _extract_item_block(section_text, r"Deferred\s+[Ee]xaminations")

    no_class_days: list[dict[str, str]] = []
    holiday_specs = [
        (
            "National Day for Truth and Reconciliation",
            r"National Day for Truth and Reconciliation"
            r"(?::\s*No\s+classes(?:\s+or\s+tests)?)?",
        ),
        (
            "Good Friday Break",
            r"Good Friday Break(?::\s*No\s+classes(?:\s+or\s+examinations)?)?",
        ),
    ]
    for holiday_name, holiday_pattern in holiday_specs:
        raw = _extract_item_block(section_text, holiday_pattern)
        if raw:
            iso = _parse_single_date(raw, base_year, span_two_years)
            if iso:
                no_class_days.append({"name": holiday_name, "date": iso})

    ban_ranges = (
        _parse_date_ranges(ban_raw, base_year, span_two_years) if ban_raw else []
    )
    exam_ranges = (
        _parse_date_ranges(final_exams_raw, base_year, span_two_years)
        if final_exams_raw
        else []
    )
    deferred_ranges = (
        _parse_date_ranges(
            deferred_raw, base_year + deferred_year_offset, span_two_years
        )
        if deferred_raw
        else []
    )

    return {
        "classes_begin": (
            _parse_single_date(classes_begin_raw, base_year, span_two_years)
            if classes_begin_raw
            else None
        ),
        "drop_add_deadline": (
            _parse_single_date(drop_add_raw, base_year, span_two_years)
            if drop_add_raw
            else None
        ),
        "withdraw_without_failure": (
            _parse_single_date(withdraw_raw, base_year, span_two_years)
            if withdraw_raw
            else None
        ),
        "midterm_recess": (
            _parse_date_ranges(recess_raw, base_year, span_two_years)
            if recess_raw
            else []
        ),
        "no_class_days": no_class_days,
        "test_exam_ban": ban_ranges[0] if ban_ranges else None,
        "classes_end": (
            _parse_single_date(classes_end_raw, base_year, span_two_years)
            if classes_end_raw
            else None
        ),
        "final_exams": exam_ranges[0] if exam_ranges else None,
        "deferred_exams": deferred_ranges[0] if deferred_ranges else None,
    }


def parse_sessional_dates_pdf(
    contents: bytes,
    source_filename: str = "Sessional Dates 2026-2027 - McMaster University.pdf",
) -> dict:
    """Parse McMaster's Sessional Dates PDF into structured per-term ISO dates."""
    text = _normalize_text(extract_pdf_text(contents))

    year_span_match = re.search(r"Sessional Dates\s+(20\d{2}-20\d{2})", text)
    academic_year = year_span_match.group(1) if year_span_match else "unknown"

    terms: dict[str, dict] = {}

    fall_match = re.search(
        r"(20\d{2})\s+Fall Term.*?(?=20\d{2}\s+Winter Term|\Z)",
        text,
        re.DOTALL,
    )
    if fall_match:
        fall_year = int(fall_match.group(1))
        terms[f"Fall {fall_year}"] = _parse_term_section(
            fall_match.group(0),
            fall_year,
            span_two_years=False,
            deferred_year_offset=1,
        )

    winter_match = re.search(
        r"(20\d{2})\s+Winter Term.*?(?=20\d{2}-20\d{2}\s+Multi-Term|\Z)",
        text,
        re.DOTALL,
    )
    if winter_match:
        winter_year = int(winter_match.group(1))
        terms[f"Winter {winter_year}"] = _parse_term_section(
            winter_match.group(0),
            winter_year,
            span_two_years=False,
            deferred_year_offset=0,
        )

    multi_match = re.search(
        r"(20\d{2})-(20\d{2})\s+Multi-Term Courses.*?(?=20\d{2}\s+Spring/Summer|\Z)",
        text,
        re.DOTALL,
    )
    if multi_match:
        start_year = int(multi_match.group(1))
        end_year = int(multi_match.group(2))
        multi_text = multi_match.group(0)
        # Web-printed PDFs can place the Spring/Summer table header before the
        # Multi-Term "Item / Date(s)" table on page 3; slice from that header.
        table_header = re.search(r"Item\s*\n\s*Date\(s\)", multi_text)
        if table_header:
            multi_text = multi_text[table_header.start() :]
        terms[f"Multi-Term {start_year}-{end_year}"] = _parse_term_section(
            multi_text,
            start_year,
            span_two_years=True,
            deferred_year_offset=0,
        )

    return {
        "academic_year": academic_year,
        "source_filename": source_filename,
        "parsed_at": datetime.now(UTC).isoformat(),
        "terms": terms,
    }
