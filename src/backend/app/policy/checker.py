"""Deterministic McMaster policy & sessional-date checks on extracted outline JSON.

Every check produces a structured result with `status` in:
  - "pass"    : verified compliant against the parsed policy / sessional dates
  - "fail"    : policy or validity violation
  - "warning" : needs human review (e.g. assignment >10% during ban period,
                inferred drop-lowest rule, missing CEAB GA section, or term not
                found in sessional dates)

Both failed/warning checks AND passed checks are returned so the UI can display
everything that was verified alongside the course outline PDF.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

PLACEHOLDER_RE = re.compile(
    r"\b(?:TBD|TBA|T\.B\.D\.|T\.B\.A\.|to\s+be\s+determined|to\s+be\s+announced)\b"
    r"|(?<!\w)\?(?!\w)",
    re.IGNORECASE,
)

EXAM_OR_TEST_TYPES = {
    "test",
    "midterm",
    "midterm_exam",
    "quiz",
    "exam",
    "take_home_exam",
    "take-home exam",
}
FINAL_EXAM_TYPES = {"final_exam", "final", "final exam"}
ASSIGNMENT_TYPES = {"assignment", "lab", "project", "deliverable", "report", "essay"}

NUMBER_WORDS: dict[str, int] = {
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
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
}
_NUM_TOKEN = r"(?:\d+|" + "|".join(NUMBER_WORDS.keys()) + r")"
_KIND_TOKEN = (
    r"(?:assignments?|quizzes?|quiz|labs?|laboratories|tests?|tutorials?|"
    r"homework|homeworks|deliverables?|reports?|essays?|problem\s+sets?|exercises?)"
)

# Patterns for "best 4/5", "best 4 of 5", "top 7 out of 8", etc.
BEST_K_OF_N_RE = re.compile(
    rf"\b(?:best|top|highest)\s+(?P<keep>{_NUM_TOKEN})\s*(?:/|out\s+of|of)\s*"
    rf"(?P<total>{_NUM_TOKEN})(?:\s+(?P<kind>{_KIND_TOKEN}))?\b",
    re.IGNORECASE,
)
# Patterns for "Eight assignments of which the best seven count",
# "5 assignments, best 4 count", "5 quizzes (best 4 of 5)".
N_KIND_BEST_K_RE = re.compile(
    rf"\b(?P<total>{_NUM_TOKEN})\s+(?P<kind>{_KIND_TOKEN})\b[^.\n]{{0,50}}?"
    rf"\b(?:best|top|highest)\s+(?P<keep>{_NUM_TOKEN})\b",
    re.IGNORECASE,
)
# Patterns for "only the best 7 count", "only the seven best grades count".
ONLY_BEST_K_RE = re.compile(
    rf"\bonly\s+(?:the\s+)?(?:(?:best|top|highest)\s+(?P<keep1>{_NUM_TOKEN})|"
    rf"(?P<keep2>{_NUM_TOKEN})\s+(?:best|top|highest))\b"
    rf"(?:\s+(?P<kind>{_KIND_TOKEN}|grades?|scores?|marks?))?\s*(?:will\s+)?count\b",
    re.IGNORECASE,
)
# Patterns for "drop the lowest 1", "drop lowest 2 quizzes", "lowest dropped".
DROP_LOWEST_RE = re.compile(
    rf"\b(?:drop(?:ping|ped)?\s+(?:the\s+)?lowest(?:\s+(?P<drop>{_NUM_TOKEN}))?"
    rf"(?:\s+(?P<kind1>{_KIND_TOKEN}|grades?|scores?|marks?))?|"
    rf"lowest\s+(?:(?P<drop2>{_NUM_TOKEN})\s+)?(?P<kind2>{_KIND_TOKEN}|grades?|scores?)"
    rf"\s+(?:will\s+be\s+|is\s+|are\s+)?dropped)\b",
    re.IGNORECASE,
)


def _parse_num_token(raw: str | None) -> int | None:
    if not raw:
        return None
    cleaned = raw.strip().lower()
    if cleaned.isdigit():
        return int(cleaned)
    return NUMBER_WORDS.get(cleaned)


def _normalize_kind(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip().lower()
    mapping = {
        "assignments": "assignment",
        "assignment": "assignment",
        "homeworks": "assignment",
        "homework": "assignment",
        "problem set": "assignment",
        "problem sets": "assignment",
        "exercises": "assignment",
        "exercise": "assignment",
        "quizzes": "quiz",
        "quiz": "quiz",
        "labs": "lab",
        "lab": "lab",
        "laboratories": "lab",
        "tests": "test",
        "test": "test",
        "tutorials": "tutorial",
        "tutorial": "tutorial",
        "deliverables": "deliverable",
        "deliverable": "deliverable",
        "reports": "report",
        "report": "report",
        "essays": "essay",
        "essay": "essay",
    }
    return mapping.get(cleaned)


def _extract_drop_rules_from_text(text: str) -> list[dict]:
    """Parse explicit best-K-of-N or drop-lowest rules from outline or PDF text."""
    rules: list[dict] = []
    if not text:
        return rules

    for raw_line in text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            continue

        for m in BEST_K_OF_N_RE.finditer(line):
            keep = _parse_num_token(m.group("keep"))
            total = _parse_num_token(m.group("total"))
            if keep and total and 0 < keep < total:
                rules.append(
                    {
                        "keep": keep,
                        "total": total,
                        "drop": total - keep,
                        "kind": _normalize_kind(m.group("kind")),
                        "line": line,
                    }
                )

        for m in N_KIND_BEST_K_RE.finditer(line):
            total = _parse_num_token(m.group("total"))
            keep = _parse_num_token(m.group("keep"))
            if keep and total and 0 < keep < total:
                rules.append(
                    {
                        "keep": keep,
                        "total": total,
                        "drop": total - keep,
                        "kind": _normalize_kind(m.group("kind")),
                        "line": line,
                    }
                )

        for m in ONLY_BEST_K_RE.finditer(line):
            keep = _parse_num_token(m.group("keep1") or m.group("keep2"))
            if keep and keep > 0:
                rules.append(
                    {
                        "keep": keep,
                        "total": None,
                        "drop": None,
                        "kind": _normalize_kind(m.group("kind")),
                        "line": line,
                    }
                )

        for m in DROP_LOWEST_RE.finditer(line):
            drop = _parse_num_token(m.group("drop") or m.group("drop2")) or 1
            if drop > 0:
                rules.append(
                    {
                        "keep": None,
                        "total": None,
                        "drop": drop,
                        "kind": _normalize_kind(m.group("kind1") or m.group("kind2")),
                        "line": line,
                    }
                )

    return rules


def _parse_iso(value: str | None) -> date | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def _in_range(day: date, range_obj: dict | None) -> bool:
    if not range_obj:
        return False
    start = _parse_iso(range_obj.get("start"))
    end = _parse_iso(range_obj.get("end"))
    if start is None or end is None:
        return False
    return start <= day <= end


def _course_level(course_code: str | None) -> int | None:
    """Extract course level digit from a course code, e.g. COMPSCI 2C03 -> 2."""
    if not course_code:
        return None
    match = re.search(r"\b([1-9])[A-Za-z0-9]{2,3}\b", course_code)
    if not match:
        return None
    return int(match.group(1))


def _is_final_exam(assessment: dict) -> bool:
    a_type = (assessment.get("type") or "").strip().lower()
    name = (assessment.get("name") or "").strip().lower()
    return a_type in FINAL_EXAM_TYPES or "final exam" in name


def _is_test_or_exam(assessment: dict) -> bool:
    a_type = (assessment.get("type") or "").strip().lower()
    name = (assessment.get("name") or "").strip().lower()
    if a_type in EXAM_OR_TEST_TYPES:
        return True
    return any(word in name for word in ("midterm", "test", "quiz", "take-home exam"))


def _resolve_term_dates(
    outline_terms: list[str], sessional_dates: dict | None
) -> tuple[str | None, dict | None]:
    """Match the outline's term(s) to a parsed entry in `sessional_dates`."""
    if not sessional_dates:
        return None, None
    terms_map: dict = sessional_dates.get("terms") or {}
    if not terms_map:
        return None, None

    if len(outline_terms) >= 2:
        for key, value in terms_map.items():
            if key.lower().startswith("multi-term"):
                return key, value

    for raw_term in outline_terms:
        cleaned = raw_term.strip().lower()
        for key, value in terms_map.items():
            if key.lower() == cleaned or cleaned in key.lower():
                return key, value

    return None, None


def _unique_quotes(items: list[str | None]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        cleaned = (item or "").strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def _make_check(
    check_id: str,
    category: str,
    title: str,
    status: str,
    message: str,
    *,
    rule_reference: str,
    source_page: int | None = None,
    source_text: str | None = None,
    source_quotes: list[str] | None = None,
    highlight_occurrence: int | None = None,
    field_path: str | None = None,
    marker: str | None = None,
) -> dict:
    quotes = _unique_quotes(source_quotes or ([source_text] if source_text else []))
    primary_text = (
        source_text if source_text is not None else (quotes[0] if quotes else None)
    )
    check = {
        "id": check_id,
        "category": category,
        "title": title,
        "status": status,
        "message": message,
        "rule_reference": rule_reference,
        "source_page": source_page,
        "source_text": primary_text,
        "source_quotes": quotes,
        "field_path": field_path,
        "marker": marker,
    }
    if highlight_occurrence is not None:
        check["highlight_occurrence"] = highlight_occurrence
    return check


def _plural_type(a_type: str, count: int) -> str:
    label = (a_type or "assessment").replace("_", " ").strip().lower() or "assessment"
    if count == 1:
        return label
    if label.endswith("z"):
        return f"{label}zes"
    if label.endswith("s"):
        return label
    return f"{label}s"


def _match_explicit_rule(
    group_type: str,
    total_count: int,
    drop_count: int,
    explicit_rules: list[dict],
) -> dict | None:
    """Return a matching explicit best-K-of-N / drop-lowest rule, if any."""
    keep_count = total_count - drop_count
    norm_type = _normalize_kind(group_type) or group_type.lower()

    for rule in explicit_rules:
        rule_kind = rule.get("kind")
        if rule_kind and rule_kind != norm_type:
            continue
        r_total = rule.get("total")
        r_keep = rule.get("keep")
        r_drop = rule.get("drop")

        if r_total is not None and r_keep is not None:
            if r_total == total_count and r_keep == keep_count:
                return rule
        elif r_keep is not None and r_keep == keep_count:
            return rule
        elif r_drop is not None and r_drop == drop_count:
            return rule
    return None


def _detect_drop_lowest_plan(
    assessments: list[dict],
    expected_total: float,
    raw_total: float,
    explicit_rules: list[dict],
) -> dict | None:
    """Detect whether dropping the lowest item(s) of equal-weight group(s) totals 100%.

    Handles:
      - Explicit per-assessment/group fields (`count_best`, `drop_lowest`) if present
      - Explicit best-K-of-N / drop-lowest wording in `source_text` or PDF text
      - Mathematical equal-weight group inference (e.g. 8 × 7.25% + 49.25% = 107.25%,
        dropping 1 = 100% -> best 7 of 8; or 5 × 10% + 60% = 110% -> best 4 of 5)
    """
    excess = round(raw_total - expected_total, 4)
    if excess <= 0.05:
        return None

    # Group assessments with numeric positive weights by (type, weight_percent).
    grouped: dict[tuple[str, float], list[int]] = defaultdict(list)
    for idx, assessment in enumerate(assessments):
        weight = assessment.get("weight_percent")
        if isinstance(weight, (int, float)) and float(weight) > 0:
            a_type = (assessment.get("type") or "assessment").strip().lower()
            grouped[(a_type, round(float(weight), 4))].append(idx)

    candidates = [
        (a_type, weight, indices)
        for (a_type, weight), indices in grouped.items()
        if len(indices) >= 2
    ]
    if not candidates:
        return None

    # 1. Single-group exact drop match (most common: e.g. best 4/5 or best 7/8).
    single_matches: list[dict] = []
    for a_type, weight, indices in candidates:
        total_n = len(indices)
        # Check optional explicit JSON fields first if present on the items.
        explicit_drop_from_field: int | None = None
        for idx in indices:
            item = assessments[idx]
            if isinstance(item.get("drop_lowest"), int) and item["drop_lowest"] > 0:
                explicit_drop_from_field = item["drop_lowest"]
                break
            count_best = item.get("count_best")
            if isinstance(count_best, int) and 0 < count_best < total_n:
                explicit_drop_from_field = total_n - count_best
                break

        for d in range(1, total_n):
            if abs(d * weight - excess) <= 0.05:
                matched_rule = _match_explicit_rule(a_type, total_n, d, explicit_rules)
                confirmed = matched_rule is not None or (explicit_drop_from_field == d)
                single_matches.append(
                    {
                        "confirmed": confirmed,
                        "groups": [
                            {
                                "type": a_type,
                                "weight": weight,
                                "total": total_n,
                                "keep": total_n - d,
                                "drop": d,
                                "indices": indices,
                                "matched_line": (
                                    matched_rule["line"] if matched_rule else None
                                ),
                            }
                        ],
                        "effective_total": round(raw_total - d * weight, 2),
                    }
                )

    if single_matches:
        # Prefer confirmed matches first, then smallest number of dropped items.
        single_matches.sort(
            key=lambda m: (not m["confirmed"], m["groups"][0]["drop"])
        )
        return single_matches[0]

    # 2. Multi-group exact drop match (e.g. drop 1 quiz AND drop 1 lab), capped to
    #    a small number of groups to keep search instant and deterministic.
    capped = candidates[:4]
    best_multi: dict | None = None

    def backtrack(pos: int, remaining: float, chosen: list[dict]) -> None:
        nonlocal best_multi
        if abs(remaining) <= 0.05 and chosen:
            confirmed = all(g["matched_line"] is not None for g in chosen)
            total_drops = sum(g["drop"] for g in chosen)
            plan = {
                "confirmed": confirmed,
                "groups": list(chosen),
                "effective_total": round(
                    raw_total - sum(g["drop"] * g["weight"] for g in chosen), 2
                ),
            }
            if best_multi is None or (
                (not plan["confirmed"], total_drops)
                < (
                    not best_multi["confirmed"],
                    sum(g["drop"] for g in best_multi["groups"]),
                )
            ):
                best_multi = plan
            return
        if pos >= len(capped) or remaining < -0.05:
            return

        a_type, weight, indices = capped[pos]
        total_n = len(indices)
        # Option: drop 0 from this group
        backtrack(pos + 1, remaining, chosen)
        # Option: drop 1..(total_n - 1) from this group
        for d in range(1, total_n):
            if d * weight > remaining + 0.05:
                break
            matched_rule = _match_explicit_rule(a_type, total_n, d, explicit_rules)
            chosen.append(
                {
                    "type": a_type,
                    "weight": weight,
                    "total": total_n,
                    "keep": total_n - d,
                    "drop": d,
                    "indices": indices,
                    "matched_line": matched_rule["line"] if matched_rule else None,
                }
            )
            backtrack(pos + 1, remaining - d * weight, chosen)
            chosen.pop()

    backtrack(0, excess, [])
    return best_multi


def _weight_quotes_for_page(
    assessments: list[dict],
    page_num: int | None,
    pdf_text_by_page: dict[int, str] | None,
    extra_lines: list[str] | None = None,
) -> list[str]:
    """Collect quotes that actually mention percentages/weights, not bare dates."""
    quotes: list[str] = []
    if extra_lines:
        quotes.extend(extra_lines)

    for assessment in assessments:
        if page_num is not None and assessment.get("source_page") != page_num:
            continue
        text = (assessment.get("source_text") or "").strip()
        if "%" in text or "percent" in text.lower() or "grade" in text.lower():
            quotes.append(text)

    if page_num is not None and pdf_text_by_page and page_num in pdf_text_by_page:
        for raw_line in pdf_text_by_page[page_num].splitlines():
            line = re.sub(r"\s+", " ", raw_line).strip()
            if "%" in line and any(
                kw in line.lower()
                for kw in (
                    "assignment",
                    "exam",
                    "midterm",
                    "quiz",
                    "lab",
                    "project",
                    "deliverable",
                    "final grade",
                    "worth",
                    "best",
                )
            ):
                quotes.append(line)

    # Fall back to assessment quotes only if no percentage-bearing quotes exist.
    if not quotes:
        for assessment in assessments:
            if page_num is None or assessment.get("source_page") == page_num:
                if assessment.get("source_text"):
                    quotes.append(assessment["source_text"])

    return _unique_quotes(quotes)


BULLET_PREFIX_RE = re.compile(r"^[\s▶▸•▪◦*\-–—]+")
SECTION_CONTEXT_HINTS = (
    ("teaching assistants", "Teaching Assistants"),
    ("office hours", "Office hours"),
    ("tutorials", "Tutorials"),
    ("lectures", "Lectures"),
    ("instructor", "Instructor"),
    ("assessments", "Assessments"),
    ("assignments", "Assignments"),
    ("final exam", "Final Exam"),
    ("materials", "Materials & Fees"),
)


def _infer_line_context(lines: list[str], line_idx: int) -> str:
    """Find a nearby heading label above `line_idx` for PDF placeholder findings."""
    for back in range(line_idx - 1, max(-1, line_idx - 8), -1):
        candidate = BULLET_PREFIX_RE.sub("", lines[back]).strip()
        lower = candidate.lower()
        for prefix, label in SECTION_CONTEXT_HINTS:
            if lower.startswith(prefix):
                return label
    return "outline text"


def _check_placeholders(
    outline: dict, pdf_text_by_page: dict[int, str] | None = None
) -> list[dict]:
    """Detect TBD, TBA, '?' placeholders across JSON fields and PDF text."""
    findings: list[dict] = []
    info = outline.get("course_information") or {}
    seen_page_quotes: set[tuple[int | None, str]] = set()

    def scan_text(
        item_id: str,
        label: str,
        text: str | None,
        page: int | None,
        field_path: str,
    ) -> None:
        if not text:
            return
        match = PLACEHOLDER_RE.search(text)
        if match:
            seen_page_quotes.add((page, re.sub(r"\s+", " ", text).strip().lower()))
            findings.append(
                _make_check(
                    f"placeholder-{item_id}",
                    "placeholders",
                    f"Incomplete placeholder in {label}",
                    "fail",
                    f'Found "{match.group(0)}" in {label}: "{text}"',
                    rule_reference="UCMP §4 & Appendix A (Complete outline details)",
                    source_page=page,
                    source_text=text,
                    field_path=field_path,
                    marker=match.group(0),
                )
            )

    for idx, contact in enumerate(info.get("contact") or []):
        scan_text(
            f"contact-{idx}",
            f"Instructor ({contact.get('instructor') or idx + 1})",
            contact.get("source_text"),
            contact.get("source_page"),
            f"course_information.contact[{idx}]",
        )
        oh = contact.get("office_hours")
        if isinstance(oh, dict):
            scan_text(
                f"office-hours-{idx}",
                f"Office hours ({contact.get('instructor') or idx + 1})",
                oh.get("source_text"),
                oh.get("source_page"),
                f"course_information.contact[{idx}].office_hours",
            )

    for s_idx, section in enumerate(info.get("sections") or []):
        sec_name = section.get("section") or f"Section {s_idx + 1}"
        for l_idx, lec in enumerate(section.get("lectures") or []):
            scan_text(
                f"lec-{s_idx}-{l_idx}",
                f"Lecture ({sec_name})",
                lec.get("source_text"),
                lec.get("source_page"),
                f"course_information.sections[{s_idx}].lectures[{l_idx}]",
            )

        for t_idx, tut in enumerate(section.get("tutorials") or []):
            tut_label = tut.get("section") or f"Tutorial {t_idx + 1}"
            scan_text(
                f"tut-{s_idx}-{t_idx}",
                f"Tutorial ({sec_name} {tut_label})",
                tut.get("source_text"),
                tut.get("source_page"),
                f"course_information.sections[{s_idx}].tutorials[{t_idx}]",
            )

        for ta_idx, ta in enumerate(section.get("teaching_assistants") or []):
            if ta.get("has_ta_info") is False:
                findings.append(
                    _make_check(
                        f"ta-info-{s_idx}-{ta_idx}",
                        "placeholders",
                        f"Incomplete TA information ({sec_name})",
                        "fail",
                        f"Teaching assistant entry is incomplete: "
                        f'"{ta.get("source_text", "")}"',
                        rule_reference="UCMP Appendix A (TA Contact Information)",
                        source_page=ta.get("source_page"),
                        source_text=ta.get("source_text"),
                        field_path=f"course_information.sections[{s_idx}].teaching_assistants[{ta_idx}]",
                        marker="TBD",
                    )
                )
            else:
                scan_text(
                    f"ta-{s_idx}-{ta_idx}",
                    f"Teaching Assistant ({sec_name})",
                    ta.get("source_text"),
                    ta.get("source_page"),
                    f"course_information.sections[{s_idx}].teaching_assistants[{ta_idx}]",
                )

    for a_idx, assessment in enumerate(outline.get("assessments") or []):
        scan_text(
            f"assessment-{a_idx}",
            f"Assessment ({assessment.get('name') or a_idx + 1})",
            assessment.get("source_text"),
            assessment.get("source_page"),
            f"assessments[{a_idx}]",
        )
        if not _is_final_exam(assessment) and not assessment.get("date"):
            a_name = assessment.get("name") or f"Assessment {a_idx + 1}"
            findings.append(
                _make_check(
                    f"assessment-tbd-date-{a_idx}",
                    "placeholders",
                    f"Missing due date: {a_name}",
                    "warning",
                    f"{a_name} has no specific due date (null / TBD).",
                    rule_reference="UCMP Appendix A (Assessment Due Dates)",
                    source_page=assessment.get("source_page"),
                    source_text=assessment.get("source_text"),
                    field_path=f"assessments[{a_idx}].date",
                    marker="TBD",
                )
            )

    # Also scan full PDF text so placeholders omitted by LLM extraction are
    # never missed (e.g., standalone "▶? TBD." or "▶TBD." lines).
    if pdf_text_by_page:
        for page_num in sorted(pdf_text_by_page.keys()):
            raw_lines = pdf_text_by_page[page_num].splitlines()
            for line_idx, raw_line in enumerate(raw_lines):
                cleaned = BULLET_PREFIX_RE.sub("", raw_line).strip()
                cleaned = re.sub(r"\s+", " ", cleaned)
                if not cleaned or "http://" in cleaned or "https://" in cleaned:
                    continue
                matches = list(PLACEHOLDER_RE.finditer(cleaned))
                if not matches:
                    continue
                norm_key = cleaned.lower()
                if any(
                    p == page_num and (norm_key in q or q in norm_key)
                    for p, q in seen_page_quotes
                ):
                    continue

                tokens = [m.group(0) for m in matches]
                marker = " ".join(tokens[:2])
                context = _infer_line_context(raw_lines, line_idx)
                occurrence = sum(
                    1 for prev in raw_lines[:line_idx] if norm_key in prev.lower()
                )
                findings.append(
                    _make_check(
                        f"placeholder-pdf-p{page_num}-l{line_idx}",
                        "placeholders",
                        f"Incomplete placeholder in {context}",
                        "fail",
                        f'Found "{marker}" in {context}: "{cleaned}"',
                        rule_reference=(
                            "UCMP §4 & Appendix A (Complete outline details)"
                        ),
                        source_page=page_num,
                        source_text=cleaned,
                        highlight_occurrence=occurrence,
                        field_path=f"pdf.page[{page_num}]",
                        marker=marker,
                    )
                )

    if not findings:
        findings.append(
            _make_check(
                "placeholders-none",
                "placeholders",
                "No TBD / TBA / ? placeholders found",
                "pass",
                "All extracted contacts, sections, tutorials, TAs, and assessments "
                "are free of TBD/TBA/? placeholders.",
                rule_reference="UCMP §4 & Appendix A",
            )
        )

    return findings


def _check_weights(
    outline: dict,
    rules: dict,
    pdf_text_by_page: dict[int, str] | None = None,
) -> tuple[list[dict], dict | None]:
    """Check assessment weight total (100%, including best-K-of-N) and max <= 75%."""
    checks: list[dict] = []
    assessments = outline.get("assessments") or []
    expected_total = float(rules.get("weight_total_percent", 100.0))
    max_single = float(rules.get("max_single_weight_percent", 75.0))
    course_code = (outline.get("course_information") or {}).get("course_code") or ""
    is_capstone = bool(re.search(r"4G06|capstone|thesis", course_code, re.IGNORECASE))

    if not assessments:
        return (
            [
                _make_check(
                    "weights-missing",
                    "weights",
                    "Assessment breakdown present",
                    "fail",
                    "No graded assessments were found in the course outline.",
                    rule_reference="UCMP Appendix A (Course Overview and Assessment)",
                )
            ],
            None,
        )

    assessment_pages = [
        a.get("source_page")
        for a in assessments
        if isinstance(a.get("source_page"), int) and a.get("source_page") > 0
    ]
    primary_page = assessment_pages[0] if assessment_pages else None

    # Gather explicit best-K-of-N / drop-lowest clues from outline JSON & PDF pages.
    text_sources: list[str] = [
        str(a.get("source_text") or "") for a in assessments
    ]
    if isinstance(outline.get("grading_notes"), str):
        text_sources.append(outline["grading_notes"])
    if pdf_text_by_page:
        for p_num in sorted(set(assessment_pages)):
            if p_num in pdf_text_by_page:
                text_sources.append(pdf_text_by_page[p_num])
    explicit_rules = _extract_drop_rules_from_text("\n".join(text_sources))

    missing_weights = [a for a in assessments if a.get("weight_percent") is None]
    weighted_assessments = [
        (idx, a, float(a["weight_percent"]))
        for idx, a in enumerate(assessments)
        if isinstance(a.get("weight_percent"), (int, float))
    ]
    total = round(sum(w for _, _, w in weighted_assessments), 2)
    drop_plan: dict | None = None

    if missing_weights:
        names = ", ".join(a.get("name") or "Unnamed" for a in missing_weights)
        checks.append(
            _make_check(
                "weights-null",
                "weights",
                "All assessments have numeric weights",
                "fail",
                f"Missing percentage weight for: {names}.",
                rule_reference="UCMP Appendix A (Assessment Weights)",
                source_page=missing_weights[0].get("source_page"),
                source_text=missing_weights[0].get("source_text"),
                field_path="assessments",
                marker="Missing %",
            )
        )
    elif abs(total - expected_total) <= 0.05:
        weight_quotes = _weight_quotes_for_page(
            assessments, primary_page, pdf_text_by_page
        )
        checks.append(
            _make_check(
                "weights-total",
                "weights",
                f"Assessment weights total {expected_total:g}%",
                "pass",
                f"All {len(assessments)} assessments sum to {total:g}%.",
                rule_reference="UCMP Appendix A (Assessment Weights)",
                source_page=primary_page,
                source_quotes=weight_quotes,
                field_path="assessments",
            )
        )
    else:
        drop_plan = _detect_drop_lowest_plan(
            assessments, expected_total, total, explicit_rules
        )
        if drop_plan is not None:
            group_summaries = [
                f"best {g['keep']} of {g['total']} "
                f"{_plural_type(g['type'], g['total'])} ({g['weight']:g}% each)"
                for g in drop_plan["groups"]
            ]
            summary_str = " + ".join(group_summaries)
            matched_lines = [
                g["matched_line"]
                for g in drop_plan["groups"]
                if g.get("matched_line")
            ]
            weight_quotes = _weight_quotes_for_page(
                assessments, primary_page, pdf_text_by_page, extra_lines=matched_lines
            )
            if drop_plan["confirmed"]:
                checks.append(
                    _make_check(
                        "weights-total",
                        "weights",
                        f"Assessment weights total {expected_total:g}% ({summary_str})",
                        "pass",
                        f"Raw listed weights sum to {total:g}%, which equals "
                        f"{drop_plan['effective_total']:g}% under the verified "
                        f"{summary_str} rule.",
                        rule_reference="UCMP Appendix A (Assessment Weights)",
                        source_page=primary_page,
                        source_quotes=weight_quotes,
                        field_path="assessments",
                    )
                )
            else:
                checks.append(
                    _make_check(
                        "weights-total",
                        "weights",
                        f"Weights sum to {total:g}% — confirm {summary_str} rule",
                        "warning",
                        f"Extracted weights sum to {total:g}% across "
                        f"{len(assessments)} assessments. Applying {summary_str} "
                        f"yields {drop_plan['effective_total']:g}% — verify this "
                        f"drop-lowest rule in the outline.",
                        rule_reference="UCMP Appendix A (Assessment Weights)",
                        source_page=primary_page,
                        source_quotes=weight_quotes,
                        field_path="assessments",
                        marker=f"{total:g}%",
                    )
                )
        else:
            weight_quotes = _weight_quotes_for_page(
                assessments, primary_page, pdf_text_by_page
            )
            checks.append(
                _make_check(
                    "weights-total",
                    "weights",
                    f"Assessment weights must add up to {expected_total:g}%",
                    "fail",
                    f"Extracted weights across {len(assessments)} assessments sum to "
                    f"{total:g}% instead of {expected_total:g}% (verify drop-lowest or "
                    f"bonus rules if intentional).",
                    rule_reference="UCMP Appendix A (Assessment Weights)",
                    source_page=primary_page,
                    source_quotes=weight_quotes,
                    field_path="assessments",
                    marker=f"{total:g}%",
                )
            )

    over_max = [
        (idx, a, w) for idx, a, w in weighted_assessments if w > max_single
    ]
    if over_max:
        for idx, assessment, weight in over_max:
            a_name = assessment.get("name")
            suffix = " (capstone courses may be exempt)." if is_capstone else "."
            checks.append(
                _make_check(
                    f"weight-max-{idx}",
                    "weights",
                    f"Single assessment exceeds {max_single:g}% max: {a_name}",
                    "warning" if is_capstone else "fail",
                    f"{a_name} is worth {weight:g}%, exceeding the UCMP §13 limit "
                    f"of {max_single:g}% without Chair/Associate Dean approval"
                    + suffix,
                    rule_reference=f"UCMP §13 (Max weight ≤ {max_single:g}%)",
                    source_page=assessment.get("source_page"),
                    source_text=assessment.get("source_text"),
                    field_path=f"assessments[{idx}].weight_percent",
                    marker=f"{weight:g}%",
                )
            )
    elif weighted_assessments:
        _, max_assessment, highest = max(weighted_assessments, key=lambda item: item[2])
        max_page = max_assessment.get("source_page") or primary_page
        max_quote = max_assessment.get("source_text")
        max_name = max_assessment.get("name") or "Assessment"
        has_weight_hint = bool(
            max_quote
            and (
                "%" in max_quote
                or "grade" in max_quote.lower()
                or "exam" in max_quote.lower()
            )
        )
        max_quotes = (
            [max_quote]
            if has_weight_hint and max_quote
            else _weight_quotes_for_page([max_assessment], max_page, pdf_text_by_page)
        )
        checks.append(
            _make_check(
                "weight-max-ok",
                "weights",
                f"No single assessment exceeds {max_single:g}%",
                "pass",
                f"Highest single assessment is {max_name} "
                f"at {highest:g}% (within the {max_single:g}% maximum).",
                rule_reference=f"UCMP §13 (Max single assessment ≤ {max_single:g}%)",
                source_page=max_page,
                source_quotes=max_quotes,
                field_path="assessments",
            )
        )

    return checks, drop_plan


def _quotes_on_page(
    items: list[tuple[int, dict, date]], page_num: int | None
) -> list[str]:
    return _unique_quotes(
        [
            a.get("source_text")
            for _, a, _ in items
            if (page_num is None or a.get("source_page") == page_num)
            and a.get("source_text")
        ]
    )


def _check_dates(
    outline: dict,
    rules: dict,
    term_name: str | None,
    term_dates: dict | None,
    drop_plan: dict | None = None,
) -> list[dict]:
    """Validate dates, term bounds, recess/holidays, exams, ban, and early feedback."""
    checks: list[dict] = []
    assessments = outline.get("assessments") or []
    has_final = any(_is_final_exam(a) for a in assessments)
    ban_limit = float(rules.get("ban_weight_limit_percent", 10.0))

    invalid_dates: list[tuple[int, dict]] = []
    dated_assessments: list[tuple[int, dict, date]] = []

    for idx, assessment in enumerate(assessments):
        raw_date = assessment.get("date")
        if raw_date is None:
            continue
        parsed = _parse_iso(raw_date)
        if parsed is None:
            invalid_dates.append((idx, assessment))
        else:
            dated_assessments.append((idx, assessment, parsed))

    dated_page = (
        dated_assessments[0][1].get("source_page") if dated_assessments else None
    )
    all_dated_quotes = _quotes_on_page(dated_assessments, dated_page)

    if invalid_dates:
        for idx, assessment in invalid_dates:
            checks.append(
                _make_check(
                    f"date-invalid-{idx}",
                    "dates",
                    f"Invalid date format: {assessment.get('name')}",
                    "fail",
                    f'"{assessment.get("date")}" is not a valid YYYY-MM-DD date.',
                    rule_reference="UCMP §12a (Valid assessment due dates)",
                    source_page=assessment.get("source_page"),
                    source_text=assessment.get("source_text"),
                    field_path=f"assessments[{idx}].date",
                    marker="Invalid date",
                )
            )
    elif dated_assessments:
        checks.append(
            _make_check(
                "dates-valid-format",
                "dates",
                "All listed assessment dates are valid calendar dates",
                "pass",
                f"Verified {len(dated_assessments)} assessment dates as ISO dates.",
                rule_reference="UCMP §12a (Valid assessment due dates)",
                source_page=dated_page,
                source_quotes=all_dated_quotes,
                field_path="assessments",
            )
        )

    if not term_dates:
        checks.append(
            _make_check(
                "sessional-term-missing",
                "dates",
                "Sessional dates matched for course term",
                "warning",
                "Could not match the outline term to stored Sessional Dates. "
                "Upload the matching year's Sessional Dates PDF to validate ranges.",
                rule_reference="McMaster Sessional Dates",
            )
        )
        return checks

    classes_begin = _parse_iso(term_dates.get("classes_begin"))
    classes_end = _parse_iso(term_dates.get("classes_end"))
    withdraw_date = _parse_iso(term_dates.get("withdraw_without_failure"))
    final_exams = term_dates.get("final_exams")
    test_exam_ban = term_dates.get("test_exam_ban")
    recesses = term_dates.get("midterm_recess") or []
    no_class_days = term_dates.get("no_class_days") or []

    exam_period_violations = 0
    recess_violations = 0
    ban_violations = 0
    out_of_term_violations = 0
    in_ban_compliant: list[tuple[int, dict, date]] = []

    for idx, assessment, due in dated_assessments:
        name = assessment.get("name") or f"Assessment {idx + 1}"
        weight = assessment.get("weight_percent")
        weight_val = float(weight) if isinstance(weight, (int, float)) else 0.0
        is_final = _is_final_exam(assessment)

        # 1. Final exam period check (UCMP §12b)
        if not is_final and _in_range(due, final_exams):
            exam_period_violations += 1
            checks.append(
                _make_check(
                    f"date-exam-period-{idx}",
                    "dates",
                    f"Term work due during Final Examinations: {name}",
                    "fail" if has_final else "warning",
                    f"{name} is due on {due.isoformat()}, which falls inside the "
                    f"{term_name} Final Examination period "
                    f"({final_exams['start']} to {final_exams['end']}).",
                    rule_reference="UCMP §12b (Term work due on/before classes end)",
                    source_page=assessment.get("source_page"),
                    source_text=assessment.get("source_text"),
                    field_path=f"assessments[{idx}].date",
                    marker=due.isoformat(),
                )
            )

        # 2. Within term bounds
        term_end = _parse_iso(final_exams.get("end")) if final_exams else classes_end
        if classes_begin and due < classes_begin:
            out_of_term_violations += 1
            checks.append(
                _make_check(
                    f"date-before-term-{idx}",
                    "dates",
                    f"Due date before classes begin: {name}",
                    "fail",
                    f"{name} is due on {due.isoformat()}, before {term_name} classes "
                    f"begin ({classes_begin.isoformat()}).",
                    rule_reference=f"Sessional Dates ({term_name})",
                    source_page=assessment.get("source_page"),
                    source_text=assessment.get("source_text"),
                    field_path=f"assessments[{idx}].date",
                    marker=due.isoformat(),
                )
            )
        elif term_end and due > term_end:
            out_of_term_violations += 1
            checks.append(
                _make_check(
                    f"date-after-term-{idx}",
                    "dates",
                    f"Due date after term ends: {name}",
                    "fail",
                    f"{name} is due on {due.isoformat()}, after the {term_name} "
                    f"exam period ends ({term_end.isoformat()}).",
                    rule_reference=f"Sessional Dates ({term_name})",
                    source_page=assessment.get("source_page"),
                    source_text=assessment.get("source_text"),
                    field_path=f"assessments[{idx}].date",
                    marker=due.isoformat(),
                )
            )

        # 3. Mid-term recess & no-class holidays (UCMP §12d)
        for recess in recesses:
            if _in_range(due, recess):
                recess_violations += 1
                checks.append(
                    _make_check(
                        f"date-recess-{idx}",
                        "dates",
                        f"Due date during mid-term recess: {name}",
                        "fail",
                        f"{name} is due on {due.isoformat()} during mid-term recess "
                        f"({recess['start']} to {recess['end']}).",
                        rule_reference="UCMP §12d (No work during mid-term recess)",
                        source_page=assessment.get("source_page"),
                        source_text=assessment.get("source_text"),
                        field_path=f"assessments[{idx}].date",
                        marker=due.isoformat(),
                    )
                )
        for holiday in no_class_days:
            if _parse_iso(holiday.get("date")) == due:
                recess_violations += 1
                checks.append(
                    _make_check(
                        f"date-holiday-{idx}",
                        "dates",
                        f"Due date on no-class holiday: {name}",
                        "fail",
                        f"{name} is due on {due.isoformat()} ({holiday['name']}).",
                        rule_reference=f"Sessional Dates ({holiday['name']})",
                        source_page=assessment.get("source_page"),
                        source_text=assessment.get("source_text"),
                        field_path=f"assessments[{idx}].date",
                        marker=due.isoformat(),
                    )
                )

        # 4. Test & Examination Ban Period (UCMP §12e)
        if not is_final and _in_range(due, test_exam_ban):
            if weight_val > ban_limit:
                ban_violations += 1
                if _is_test_or_exam(assessment):
                    checks.append(
                        _make_check(
                            f"date-ban-test-{idx}",
                            "dates",
                            f"Test/exam >{ban_limit:g}% during Test & Exam Ban: {name}",
                            "fail",
                            f"{name} ({weight_val:g}%) is scheduled on "
                            f"{due.isoformat()} during the {term_name} Test & Exam Ban "
                            f"period ({test_exam_ban['start']} to "
                            f"{test_exam_ban['end']}).",
                            rule_reference=(
                                f"UCMP §12e.1 (No tests/exams >{ban_limit:g}% in ban)"
                            ),
                            source_page=assessment.get("source_page"),
                            source_text=assessment.get("source_text"),
                            field_path=f"assessments[{idx}].date",
                            marker=f"{weight_val:g}%",
                        )
                    )
                else:
                    checks.append(
                        _make_check(
                            f"date-ban-assignment-{idx}",
                            "dates",
                            f"Assignment >{ban_limit:g}% in Test & Exam Ban: {name}",
                            "warning",
                            f"{name} ({weight_val:g}%) is due {due.isoformat()} during "
                            f"the Test & Exam Ban ({test_exam_ban['start']} to "
                            f"{test_exam_ban['end']}). Allowed under UCMP §12e.2 only "
                            f"if assigned at term start with full details.",
                            rule_reference=(
                                f"UCMP §12e.2 (Assignments >{ban_limit:g}% in ban)"
                            ),
                            source_page=assessment.get("source_page"),
                            source_text=assessment.get("source_text"),
                            field_path=f"assessments[{idx}].date",
                            marker=f"{weight_val:g}%",
                        )
                    )
            else:
                in_ban_compliant.append((idx, assessment, due))

    if exam_period_violations == 0 and final_exams:
        checks.append(
            _make_check(
                "dates-no-exam-period",
                "dates",
                "No term work due during Final Examination period",
                "pass",
                f"All {len(dated_assessments)} dated non-final assessments are due "
                f"outside {term_name} final exams "
                f"({final_exams['start']} to {final_exams['end']}).",
                rule_reference="UCMP §12b",
                source_page=dated_page,
                source_quotes=all_dated_quotes,
            )
        )
    if out_of_term_violations == 0 and classes_begin and classes_end:
        checks.append(
            _make_check(
                "dates-within-term",
                "dates",
                f"All due dates fall within {term_name}",
                "pass",
                f"All {len(dated_assessments)} dated assessments fall within the "
                f"{term_name} calendar (classes start {classes_begin.isoformat()}).",
                rule_reference=f"Sessional Dates ({term_name})",
                source_page=dated_page,
                source_quotes=all_dated_quotes,
            )
        )
    if recess_violations == 0:
        checks.append(
            _make_check(
                "dates-no-recess-holiday",
                "dates",
                "No assessments due during mid-term recess or holidays",
                "pass",
                f"None of the {len(dated_assessments)} dated assessments conflict "
                f"with {term_name} recess or holidays.",
                rule_reference="UCMP §12d",
                source_page=dated_page,
                source_quotes=all_dated_quotes,
            )
        )
    if ban_violations == 0 and test_exam_ban:
        if in_ban_compliant:
            ban_page = in_ban_compliant[0][1].get("source_page") or dated_page
            ban_quotes = _quotes_on_page(in_ban_compliant, ban_page)
            items_desc = ", ".join(
                f"{a.get('name')} ({float(a.get('weight_percent') or 0):g}%)"
                for _, a, _ in in_ban_compliant
            )
            ban_msg = (
                f"Items due during the {term_name} Test & Exam Ban "
                f"({test_exam_ban['start']} to {test_exam_ban['end']}) stay within "
                f"the ≤{ban_limit:g}% limit: {items_desc}."
            )
        else:
            ban_page = dated_page
            ban_quotes = all_dated_quotes
            ban_msg = (
                f"No dated assessments fall within the {term_name} Test & Exam Ban "
                f"period ({test_exam_ban['start']} to {test_exam_ban['end']})."
            )
        checks.append(
            _make_check(
                "dates-ban-period-ok",
                "dates",
                f"No tests/exams >{ban_limit:g}% in Test & Exam Ban period",
                "pass",
                ban_msg,
                rule_reference="UCMP §12e",
                source_page=ban_page,
                source_quotes=ban_quotes,
            )
        )

    # 5. Early feedback before withdraw-without-failure deadline (UCMP §16–18)
    course_code = (outline.get("course_information") or {}).get("course_code")
    level = _course_level(course_code)
    if withdraw_date and dated_assessments:
        min_early = float(
            rules.get("early_feedback_level_1_2_percent", 20.0)
            if (level is not None and level <= 2)
            else rules.get("early_feedback_level_3_plus_percent", 10.0)
        )
        early_items = [
            (idx, a, due)
            for idx, a, due in dated_assessments
            if due < withdraw_date
            and isinstance(a.get("weight_percent"), (int, float))
        ]

        # Cap early-feedback contribution per best-K-of-N group at K items so
        # dropped assessments are not over-counted toward early feedback.
        group_cap_by_idx: dict[int, tuple[int, int]] = {}
        if drop_plan:
            for g_id, group in enumerate(drop_plan["groups"]):
                for member_idx in group["indices"]:
                    group_cap_by_idx[member_idx] = (g_id, group["keep"])

        counted_in_group: dict[int, int] = defaultdict(int)
        early_total = 0.0
        for idx, a, _ in early_items:
            if idx in group_cap_by_idx:
                g_id, keep = group_cap_by_idx[idx]
                if counted_in_group[g_id] >= keep:
                    continue
                counted_in_group[g_id] += 1
            early_total += float(a["weight_percent"])
        early_sum = round(early_total, 2)

        early_page = (
            early_items[0][1].get("source_page") if early_items else dated_page
        )
        early_quotes = (
            _quotes_on_page(early_items, early_page)
            if early_items
            else all_dated_quotes
        )
        level_label = f"Level {level}" if level else "Course"
        if early_sum >= min_early:
            checks.append(
                _make_check(
                    "early-feedback-ok",
                    "dates",
                    f"Early feedback meets {min_early:g}% minimum before withdrawal",
                    "pass",
                    f"{early_sum:g}% of graded work ({len(early_items)} assessments) "
                    f"is due before {withdraw_date.isoformat()} ({level_label} "
                    f"requires ≥{min_early:g}%).",
                    rule_reference="UCMP §16–18 (Early Feedback)",
                    source_page=early_page,
                    source_quotes=early_quotes,
                )
            )
        else:
            checks.append(
                _make_check(
                    "early-feedback-low",
                    "dates",
                    f"Early feedback below {min_early:g}% minimum before withdrawal",
                    "fail",
                    f"Only {early_sum:g}% of graded work is due before "
                    f"{withdraw_date.isoformat()} ({level_label} requires "
                    f"≥{min_early:g}%).",
                    rule_reference="UCMP §16–18 (Early Feedback)",
                    source_page=early_page,
                    source_quotes=early_quotes,
                    marker=f"{early_sum:g}%",
                )
            )

    return checks


def _check_required_components(
    outline: dict, pdf_text_by_page: dict[int, str] | None = None
) -> list[dict]:
    """Check Appendix A required sections & CEAB Graduate Attributes."""
    checks: list[dict] = []
    info = outline.get("course_information") or {}
    contacts = info.get("contact") or []
    materials = outline.get("materials") or {}
    outcomes = outline.get("learning_outcomes") or []
    gas = outline.get("graduate_attributes") or []
    policies = outline.get("policies") or {}

    # 1. Course header (code, title, term)
    missing_header = [
        name
        for name, val in (
            ("course code", info.get("course_code")),
            ("course title", info.get("course_title")),
            ("term", info.get("term")),
        )
        if not val
    ]
    if missing_header:
        checks.append(
            _make_check(
                "req-header",
                "components",
                "Course header details complete",
                "fail",
                f"Missing {', '.join(missing_header)} in course information.",
                rule_reference="UCMP Appendix A (Administrative Details)",
                source_page=1,
            )
        )
    else:
        header_quotes = _unique_quotes(
            [info.get("course_code"), info.get("course_title")]
        )
        checks.append(
            _make_check(
                "req-header",
                "components",
                "Course code, title, and term present",
                "pass",
                f"{info['course_code']} — {info['course_title']} "
                f"({', '.join(info['term'])}).",
                rule_reference="UCMP Appendix A (Administrative Details)",
                source_page=1,
                source_quotes=header_quotes,
            )
        )

    # 2. Instructor contact & email
    contacts_with_email = [c for c in contacts if c.get("email")]
    if contacts_with_email:
        c0 = contacts_with_email[0]
        c_page = c0.get("source_page")
        contact_quotes = _unique_quotes(
            [
                c.get("source_text")
                for c in contacts_with_email
                if c.get("source_page") == c_page
            ]
        )
        checks.append(
            _make_check(
                "req-contact",
                "components",
                "Instructor contact information present",
                "pass",
                f"Found {len(contacts_with_email)} instructor contact(s) with email.",
                rule_reference="UCMP Appendix A (Contact Information)",
                source_page=c_page,
                source_quotes=contact_quotes,
            )
        )
    else:
        checks.append(
            _make_check(
                "req-contact",
                "components",
                "Instructor contact information missing",
                "fail",
                "No instructor contact with an email address was found.",
                rule_reference="UCMP Appendix A (Contact Information)",
                source_page=1,
            )
        )

    # 3. Office hours
    office_hours_items = [
        c["office_hours"]
        for c in contacts
        if isinstance(c.get("office_hours"), dict)
        and (c["office_hours"].get("source_text") or "").strip()
    ]
    if office_hours_items:
        oh0 = office_hours_items[0]
        checks.append(
            _make_check(
                "req-office-hours",
                "components",
                "Office hours / availability specified",
                "pass",
                f'Found office hours statement: "{oh0["source_text"]}"',
                rule_reference="UCMP Appendix A (Office Hours)",
                source_page=oh0.get("source_page"),
                source_text=oh0.get("source_text"),
            )
        )
    else:
        checks.append(
            _make_check(
                "req-office-hours",
                "components",
                "Office hours / availability missing",
                "fail",
                "No office hours or availability statement was found.",
                rule_reference="UCMP Appendix A (Office Hours)",
                source_page=1,
            )
        )

    # 4. Materials & Fees (must state costs even if free)
    # Deliberately avoid matching the word "fees" inside the heading "Materials & Fees".
    cost_re = re.compile(
        r"\$\s*\d|\bfree\b|no\s+cost|no\s+fee|open\s+resource|\boer\b|"
        r"none\s+required|no\s+required|\bcost(?:s|ing)?\b|\bprice\b|\bpaid\b",
        re.IGNORECASE,
    )
    if materials.get("has_materials"):
        mat_text = materials.get("source_text") or ""
        mat_page = materials.get("source_page")
        mat_quotes = [mat_text] if mat_text else []

        # Also inspect the Materials & Fees paragraph on the PDF page when the
        # extracted quote is just the heading (e.g. "Materials & Fees").
        cost_confirmed = bool(cost_re.search(mat_text))
        if (
            not cost_confirmed
            and isinstance(mat_page, int)
            and pdf_text_by_page
            and mat_page in pdf_text_by_page
        ):
            page_lines = [
                re.sub(r"\s+", " ", ln).strip()
                for ln in pdf_text_by_page[mat_page].splitlines()
            ]
            for idx, ln in enumerate(page_lines):
                if "materials" in ln.lower():
                    window = page_lines[idx + 1 : idx + 6]
                    for w_line in window:
                        if cost_re.search(w_line):
                            cost_confirmed = True
                            mat_quotes.append(w_line)
                    break

        if cost_confirmed:
            checks.append(
                _make_check(
                    "req-materials",
                    "components",
                    "Materials & Fees (with cost / free info) present",
                    "pass",
                    "Required/optional materials and cost/free details are included.",
                    rule_reference="UCMP Appendix A (Materials & Fees)",
                    source_page=mat_page,
                    source_quotes=mat_quotes,
                )
            )
        else:
            checks.append(
                _make_check(
                    "req-materials",
                    "components",
                    "Materials & Fees section present — confirm costs/free stated",
                    "warning",
                    "Materials section was found, but verify that costs of required "
                    "and optional materials are explicitly stated (even if free).",
                    rule_reference="UCMP Appendix A (Materials & Fees)",
                    source_page=mat_page,
                    source_quotes=mat_quotes,
                    marker="Verify cost",
                )
            )
    else:
        checks.append(
            _make_check(
                "req-materials",
                "components",
                "Materials & Fees section missing",
                "fail",
                "Outline must state costs of required/optional materials "
                "(even if free).",
                rule_reference="UCMP Appendix A (Materials & Fees)",
            )
        )

    # 5. Learning outcomes
    if outcomes:
        lo_page = outcomes[0].get("source_page")
        lo_quotes = _unique_quotes(
            [o.get("text") for o in outcomes if o.get("source_page") == lo_page]
        )
        checks.append(
            _make_check(
                "req-outcomes",
                "components",
                f"Learning outcomes present ({len(outcomes)} found)",
                "pass",
                f"Extracted {len(outcomes)} course learning outcomes.",
                rule_reference="UCMP Appendix A (Course and Learning Objectives)",
                source_page=lo_page,
                source_quotes=lo_quotes,
            )
        )
    else:
        checks.append(
            _make_check(
                "req-outcomes",
                "components",
                "Learning outcomes missing",
                "fail",
                "No course learning objectives/outcomes were extracted.",
                rule_reference="UCMP Appendix A (Course and Learning Objectives)",
            )
        )

    # 6. Approved Advisory Statements (Appendix B)
    advisory = policies.get("advisory") or {}
    if advisory.get("has_advisory"):
        checks.append(
            _make_check(
                "req-advisory",
                "components",
                "Approved Advisory Statements included",
                "pass",
                "McMaster Approved Advisory Statements (Appendix B) are present.",
                rule_reference="UCMP §3 & Appendix B",
                source_page=advisory.get("source_page"),
                source_text=advisory.get("source_text"),
            )
        )
    else:
        checks.append(
            _make_check(
                "req-advisory",
                "components",
                "Approved Advisory Statements missing",
                "fail",
                "Instructors must include McMaster Approved Advisory Statements "
                "(Appendix B).",
                rule_reference="UCMP §3 & Appendix B",
            )
        )

    # 7. GenAI & Discrimination policies (informational / departmental)
    genai = policies.get("genai") or {}
    checks.append(
        _make_check(
            "req-genai",
            "components",
            "Generative AI policy statement"
            + (" present" if genai.get("has_genai") else " not found"),
            "pass" if genai.get("has_genai") else "warning",
            (
                "Generative AI usage expectations are documented."
                if genai.get("has_genai")
                else "No Generative AI policy statement was detected in the outline."
            ),
            rule_reference="CAS Course Outline Guidelines",
            source_page=genai.get("source_page") if genai.get("has_genai") else None,
            source_text=genai.get("source_text") if genai.get("has_genai") else None,
        )
    )

    discrimination = policies.get("discrimination") or {}
    has_disc = bool(discrimination.get("has_discrimination"))
    checks.append(
        _make_check(
            "req-discrimination",
            "components",
            "Equity / anti-discrimination statement"
            + (" present" if has_disc else " not found"),
            "pass" if has_disc else "warning",
            (
                "Discrimination / harassment / equity statement is included."
                if has_disc
                else "No equity / anti-discrimination statement was detected."
            ),
            rule_reference="McMaster Conduct & Equity Expectations",
            source_page=discrimination.get("source_page") if has_disc else None,
            source_text=discrimination.get("source_text") if has_disc else None,
        )
    )

    # 8. CEAB Graduate Attributes
    if gas:
        codes = ", ".join(g.get("code") or "?" for g in gas)
        ga_page = gas[0].get("source_page")
        ga_quotes = _unique_quotes(
            [g.get("source_text") for g in gas if g.get("source_page") == ga_page]
        )
        checks.append(
            _make_check(
                "ceab-ga-present",
                "ceab",
                f"CEAB Graduate Attributes present ({len(gas)} indicators)",
                "pass",
                f"Mapped CEAB indicators: {codes}.",
                rule_reference="CEAB Graduate Attribute Mapping",
                source_page=ga_page,
                source_quotes=ga_quotes,
            )
        )
    else:
        checks.append(
            _make_check(
                "ceab-ga-missing",
                "ceab",
                "CEAB Graduate Attributes section missing",
                "warning",
                "This outline has no CEAB graduate-attribute mapping to compare "
                "against the Master Course Sheet.",
                rule_reference="CEAB Graduate Attribute Mapping",
                source_page=2,
            )
        )

    return checks


def _check_location_security(outline: dict) -> list[dict]:
    """Ensure no room/location details are disclosed in lectures or tutorials.

    Per CAS faculty guidance, course outlines must omit room/location details
    for security reasons (`has_location == True` is a violation).
    """
    info = outline.get("course_information") or {}
    violations: list[dict] = []

    for s_idx, section in enumerate(info.get("sections") or []):
        sec_name = section.get("section") or f"Section {s_idx + 1}"
        for l_idx, lec in enumerate(section.get("lectures") or []):
            if lec.get("has_location") is True:
                violations.append(
                    _make_check(
                        f"loc-security-lec-{s_idx}-{l_idx}",
                        "security",
                        f"Room/location disclosed in lecture ({sec_name})",
                        "fail",
                        "Remove room/location information from the outline for "
                        f'security reasons: "{lec.get("source_text", "")}"',
                        rule_reference="CAS Security Policy (No location info)",
                        source_page=lec.get("source_page"),
                        source_text=lec.get("source_text"),
                        field_path=(
                            f"course_information.sections[{s_idx}].lectures[{l_idx}]"
                        ),
                        marker="Location",
                    )
                )
        for t_idx, tut in enumerate(section.get("tutorials") or []):
            tut_label = tut.get("section") or f"Tutorial {t_idx + 1}"
            if tut.get("has_location") is True:
                violations.append(
                    _make_check(
                        f"loc-security-tut-{s_idx}-{t_idx}",
                        "security",
                        f"Room/location disclosed in tutorial ({sec_name} {tut_label})",
                        "fail",
                        "Remove room/location information from the outline for "
                        f'security reasons: "{tut.get("source_text", "")}"',
                        rule_reference="CAS Security Policy (No location info)",
                        source_page=tut.get("source_page"),
                        source_text=tut.get("source_text"),
                        field_path=(
                            f"course_information.sections[{s_idx}].tutorials[{t_idx}]"
                        ),
                        marker="Location",
                    )
                )

    if not violations:
        return [
            _make_check(
                "loc-security-ok",
                "security",
                "No room/location information disclosed (security compliant)",
                "pass",
                "No lecture or tutorial room locations are listed in the outline.",
                rule_reference="CAS Security Policy (No location info)",
            )
        ]

    return violations


FILENAME_CODE_RE = re.compile(r"^[A-Z]{4,8}\d[A-Z0-9]{2,3}$")


def _check_filename_convention(outline: dict) -> list[dict]:
    """Check filename matches `<CourseCode>-<InstructorName>.pdf` (cross-listed A-Z)."""
    filename = outline.get("course_outline_filename") or ""
    if not filename:
        return [
            _make_check(
                "filename-missing",
                "components",
                "Outline filename missing",
                "warning",
                "No filename recorded. Use <CourseCode>-<InstructorName>.pdf "
                "(e.g. SFWRENG4G06-SpencerSmith.pdf).",
                rule_reference="CAS Outline Submission Naming Convention",
            )
        ]

    stem = re.sub(r"\.[^.]+$", "", filename)
    parts = stem.split("-")
    codes: list[str] = []
    idx = 0
    while idx < len(parts) and FILENAME_CODE_RE.match(parts[idx]):
        codes.append(parts[idx])
        idx += 1

    remainder = "-".join(parts[idx:]).strip()
    if not codes or not remainder or "_" in stem:
        return [
            _make_check(
                "filename-convention",
                "components",
                "Filename does not match <CourseCode>-<InstructorName> format",
                "warning",
                f'"{filename}" should use course code followed by a dash and '
                "instructor name (e.g. SFWRENG4G06-SpencerSmith.pdf).",
                rule_reference="CAS Outline Submission Naming Convention",
                marker="Filename",
            )
        ]

    if len(codes) > 1 and codes != sorted(codes):
        return [
            _make_check(
                "filename-crosslist-order",
                "components",
                "Cross-listed course codes in filename are not alphabetical",
                "warning",
                f'"{filename}" lists cross-listed codes as {"-".join(codes)}; '
                f'expected alphabetical order: {"-".join(sorted(codes))}.',
                rule_reference="CAS Outline Submission Naming Convention",
                marker="Filename",
            )
        ]

    return [
        _make_check(
            "filename-convention",
            "components",
            "Outline filename follows CAS naming convention",
            "pass",
            f'"{filename}" matches <CourseCode>-<InstructorName>.',
            rule_reference="CAS Outline Submission Naming Convention",
        )
    ]


def run_policy_checks(
    outline: dict,
    policy_reference: dict | None,
    sessional_dates: dict | None,
    pdf_text_by_page: dict[int, str] | None = None,
) -> dict:
    """Run all deterministic compliance checks on an extracted course outline JSON."""
    rules = (policy_reference or {}).get("rules") or {}
    info = outline.get("course_information") or {}
    outline_terms = info.get("term") or []
    term_name, term_dates = _resolve_term_dates(outline_terms, sessional_dates)

    checks: list[dict] = []
    checks.extend(_check_placeholders(outline, pdf_text_by_page=pdf_text_by_page))
    checks.extend(_check_location_security(outline))
    weight_checks, drop_plan = _check_weights(
        outline, rules, pdf_text_by_page=pdf_text_by_page
    )
    checks.extend(weight_checks)
    checks.extend(
        _check_dates(outline, rules, term_name, term_dates, drop_plan=drop_plan)
    )
    checks.extend(
        _check_required_components(outline, pdf_text_by_page=pdf_text_by_page)
    )
    checks.extend(_check_filename_convention(outline))

    passed = [c for c in checks if c["status"] == "pass"]
    failed = [c for c in checks if c["status"] == "fail"]
    warnings = [c for c in checks if c["status"] == "warning"]

    return {
        "course_code": info.get("course_code"),
        "course_title": info.get("course_title"),
        "term": outline_terms,
        "matched_sessional_term": term_name,
        "course_outline_filename": outline.get("course_outline_filename"),
        "summary": {
            "total": len(checks),
            "passed": len(passed),
            "failed": len(failed),
            "warnings": len(warnings),
        },
        "checks": checks,
        "policy_rules_used": rules,
        "term_dates_used": term_dates,
    }
