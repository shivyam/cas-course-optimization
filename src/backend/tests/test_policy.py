"""Tests for reference PDF parsing, persistence, and deterministic policy checks."""

from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from app.main import app
from app.policy.checker import run_policy_checks
from app.policy.reference_parser import parse_policy_pdf, parse_sessional_dates_pdf

REPO_ROOT = Path(__file__).resolve().parents[3]
PUBLIC_DIR = REPO_ROOT / "src" / "public"
POLICY_PDF = PUBLIC_DIR / "Undergraduate Course Management Policy.pdf"
SESSIONAL_PDF = PUBLIC_DIR / "Sessional Dates 2026-2027 - McMaster University.pdf"

client = TestClient(app)


def _make_pdf_bytes(text: str) -> bytes:
    """Create a minimal single-page PDF containing `text` for CI-safe tests."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((36, 48), text, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def _policy_pdf_bytes() -> tuple[str, bytes]:
    if POLICY_PDF.is_file():
        return POLICY_PDF.name, POLICY_PDF.read_bytes()
    sample_text = (
        "Undergraduate Course Management Policy\n"
        "No single assessment may exceed 75% of the final grade.\n"
        "Test and Examination Ban Period: during the last five (5) class days "
        "of term, no test or examination worth more than 10% may be scheduled.\n"
        "Early Feedback: at least 20% of the final grade in Level 1 and 2 courses "
        "and at least 10% in Level 3 and 4 courses must be returned prior to the "
        "withdrawal deadline.\n"
        "Course outlines must be available at least 2 weeks prior to classes.\n"
    )
    return "Undergraduate Course Management Policy.pdf", _make_pdf_bytes(sample_text)


def _sessional_pdf_bytes() -> tuple[str, bytes]:
    if SESSIONAL_PDF.is_file():
        return SESSIONAL_PDF.name, SESSIONAL_PDF.read_bytes()
    sample_text = (
        "Sessional Dates 2026-2027\n"
        "2026 Fall Term\n"
        "Classes begin\nTuesday, September 8\n"
        "Last day for enrolment and course changes (drop/add)\n"
        "Wednesday, September 16\n"
        "National Day for Truth and Reconciliation: No classes or tests\n"
        "Wednesday, September 30\n"
        "Mid-term recess\nMonday, October 12 to Sunday, October 18\n"
        "Last day for withdrawing from courses without failure by default\n"
        "Friday, November 27\n"
        "Test and Examination Restriction\n"
        "Friday, December 4 to Thursday, December 10\n"
        "Classes End\nThursday, December 10\n"
        "Final Examinations\nFriday, December 11 to Wednesday, December 23\n"
        "Deferred Examinations\nTuesday, February 16 to Friday, February 19\n"
        "2027 Winter Term\n"
        "Classes begin\nMonday, January 4\n"
        "Mid-term recess\nMonday, February 15 to Sunday, February 21\n"
        "Final Examinations\nFriday, April 9 to Thursday, April 22\n"
        "2026-2027 Multi-Term Courses\n"
        "Item Date(s)\n"
        "Classes begin\nTuesday, September 8\n"
        "Mid-term recesses\nMonday, October 12 to Sunday, October 18; "
        "Monday, February 15 to Sunday, February 21\n"
    )
    return (
        "Sessional Dates 2026-2027 - McMaster University.pdf",
        _make_pdf_bytes(sample_text),
    )


def _policy_and_sessional() -> tuple[dict, dict]:
    p_name, p_bytes = _policy_pdf_bytes()
    s_name, s_bytes = _sessional_pdf_bytes()
    return (
        parse_policy_pdf(p_bytes, p_name),
        parse_sessional_dates_pdf(s_bytes, s_name),
    )


def _valid_outline() -> dict:
    return {
        "course_outline_filename": "COMPSCI2C03-JaneDoe.pdf",
        "course_information": {
            "term": ["Fall 2026"],
            "course_code": "COMPSCI 2C03",
            "course_title": "Data Structures and Algorithms",
            "website": {
                "link": "https://avenue.mcmaster.ca",
                "source_text": "https://avenue.mcmaster.ca",
                "source_page": 1,
            },
            "contact": [
                {
                    "instructor": "Jane Doe",
                    "email": "jdoe@mcmaster.ca",
                    "source_text": "Jane Doe (jdoe@mcmaster.ca)",
                    "source_page": 1,
                    "office_hours": {
                        "source_text": "Tuesday 2:00PM-3:00PM",
                        "source_page": 1,
                    },
                }
            ],
            "sections": [
                {
                    "section": "C01",
                    "lectures": [
                        {
                            "has_location": False,
                            "source_text": "Tue 3:30PM-4:20PM",
                            "source_page": 1,
                        }
                    ],
                    "tutorials": [
                        {
                            "section": "T01",
                            "has_location": False,
                            "source_text": "Thu 11:30AM-12:20PM",
                            "source_page": 1,
                        }
                    ],
                    "teaching_assistants": [
                        {
                            "has_ta_info": True,
                            "source_text": "Alex Smith (asmith@mcmaster.ca)",
                            "source_page": 1,
                        }
                    ],
                }
            ],
        },
        "assessments": [
            {
                "id": "1",
                "name": "Assignment 1",
                "type": "assignment",
                "source_text": "Assignment 1 due Oct 2 (25%)",
                "date": "2026-10-02",
                "weight_percent": 25,
                "source_page": 3,
            },
            {
                "id": "2",
                "name": "Midterm",
                "type": "midterm",
                "source_text": "Midterm Oct 28 (25%)",
                "date": "2026-10-28",
                "weight_percent": 25,
                "source_page": 3,
            },
            {
                "id": "3",
                "name": "Final Exam",
                "type": "final_exam",
                "source_text": "Final Exam (50%)",
                "date": None,
                "weight_percent": 50,
                "source_page": 3,
            },
        ],
        "materials": {
            "has_materials": True,
            "source_text": "Materials & Fees: None required.",
            "source_page": 2,
        },
        "learning_outcomes": [
            {"id": "LO1", "text": "Analyze algorithm complexity.", "source_page": 2}
        ],
        "graduate_attributes": [
            {
                "code": "1.1",
                "name": "Knowledge Base",
                "level": "Applied",
                "source_text": "1.1 Knowledge Base",
                "source_page": 2,
            }
        ],
        "policies": {
            "genai": {
                "has_genai": True,
                "source_text": "GenAI policy",
                "source_page": 5,
            },
            "advisory": {
                "has_advisory": True,
                "source_text": "Approved Advisory Statements",
                "source_page": 6,
            },
            "discrimination": {
                "has_discrimination": True,
                "source_text": "Conduct Expectations",
                "source_page": 6,
            },
        },
    }


def test_parse_real_policy_pdf():
    name, data = _policy_pdf_bytes()
    parsed = parse_policy_pdf(data, name)
    rules = parsed["rules"]
    assert parsed["policy_title"] == "Undergraduate Course Management Policy"
    assert rules["max_single_weight_percent"] == 75.0
    assert rules["ban_class_days"] == 5
    assert rules["ban_weight_limit_percent"] == 10.0
    assert rules["early_feedback_level_1_2_percent"] == 20.0
    assert rules["early_feedback_level_3_plus_percent"] == 10.0
    assert rules["outline_lead_time_weeks"] == 2


def test_parse_real_sessional_dates_pdf():
    name, data = _sessional_pdf_bytes()
    parsed = parse_sessional_dates_pdf(data, name)
    assert parsed["academic_year"] == "2026-2027"
    fall = parsed["terms"]["Fall 2026"]
    assert fall["classes_begin"] == "2026-09-08"
    assert fall["classes_end"] == "2026-12-10"
    assert fall["withdraw_without_failure"] == "2026-11-27"
    assert fall["test_exam_ban"] == {"start": "2026-12-04", "end": "2026-12-10"}
    assert fall["final_exams"] == {"start": "2026-12-11", "end": "2026-12-23"}
    assert fall["midterm_recess"] == [{"start": "2026-10-12", "end": "2026-10-18"}]

    winter = parsed["terms"]["Winter 2027"]
    assert winter["classes_begin"] == "2027-01-04"
    assert winter["final_exams"] == {"start": "2027-04-09", "end": "2027-04-22"}

    multi = parsed["terms"]["Multi-Term 2026-2027"]
    assert multi["classes_begin"] == "2026-09-08"
    assert len(multi["midterm_recess"]) == 2


def test_checker_passes_clean_outline():
    policy_ref, sessional_ref = _policy_and_sessional()
    result = run_policy_checks(_valid_outline(), policy_ref, sessional_ref)
    assert result["summary"]["failed"] == 0
    assert result["summary"]["warnings"] == 0
    assert result["summary"]["passed"] >= 14


def test_checker_flags_tbd_weights_exam_period_ban_and_max_weight():
    policy_ref, sessional_ref = _policy_and_sessional()
    outline = _valid_outline()
    outline["course_outline_filename"] = "SFWRENG2C03-COMPSCI2C03-JaneDoe.pdf"
    outline["course_information"]["sections"][0]["lectures"][0]["has_location"] = True
    outline["course_information"]["sections"][0]["lectures"][0]["source_text"] = (
        "Tue 3:30PM (ITB 137)"
    )
    outline["course_information"]["sections"][0]["tutorials"][0]["has_location"] = False
    outline["course_information"]["sections"][0]["tutorials"][0]["source_text"] = (
        "T05: Monday 11:30AM at ?"
    )
    outline["assessments"] = [
        {
            "id": "1",
            "name": "Huge Exam",
            "type": "test",
            "source_text": "Huge Exam Dec 8 (80%)",
            "date": "2026-12-08",  # in Test & Exam Ban AND > 75%
            "weight_percent": 80,
            "source_page": 3,
        },
        {
            "id": "2",
            "name": "Late Assignment",
            "type": "assignment",
            "source_text": "Late Assignment Dec 15 (10%)",
            "date": "2026-12-15",  # in Final Examination period
            "weight_percent": 10,
            "source_page": 3,
        },
        {
            "id": "3",
            "name": "Final Exam",
            "type": "final_exam",
            "source_text": "Final Exam",
            "date": None,
            "weight_percent": 5,  # total = 95% != 100%
            "source_page": 3,
        },
    ]

    result = run_policy_checks(outline, policy_ref, sessional_ref)
    failed_ids = {c["id"] for c in result["checks"] if c["status"] == "fail"}
    warning_ids = {c["id"] for c in result["checks"] if c["status"] == "warning"}

    assert "placeholder-tut-0-0" in failed_ids
    assert "loc-security-lec-0-0" in failed_ids
    assert "weights-total" in failed_ids
    assert "weight-max-0" in failed_ids
    assert "date-ban-test-0" in failed_ids
    assert "date-exam-period-1" in failed_ids
    assert "early-feedback-low" in failed_ids
    assert "filename-crosslist-order" in warning_ids


def test_policy_api_upload_and_check_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("POLICY_DATA_DIR", str(tmp_path))
    p_name, p_bytes = _policy_pdf_bytes()
    s_name, s_bytes = _sessional_pdf_bytes()

    res_policy = client.post(
        "/api/policy/references/policy-pdf",
        files={"file": (p_name, p_bytes, "application/pdf")},
    )
    assert res_policy.status_code == 200
    assert res_policy.json()["rules"]["max_single_weight_percent"] == 75.0

    res_dates = client.post(
        "/api/policy/references/sessional-dates-pdf",
        files={"file": (s_name, s_bytes, "application/pdf")},
    )
    assert res_dates.status_code == 200
    assert "Fall 2026" in res_dates.json()["terms"]

    res_refs = client.get("/api/policy/references")
    assert res_refs.status_code == 200
    assert res_refs.json()["policy"]["rules"]["ban_class_days"] == 5

    res_samples = client.get("/api/policy/sample-outlines")
    assert res_samples.status_code == 200
    samples = res_samples.json()["outlines"]
    assert len(samples) >= 1

    res_check = client.post("/api/policy/check", json={"sample_id": samples[0]["id"]})
    assert res_check.status_code == 200
    body = res_check.json()
    assert body["summary"]["total"] == len(body["checks"])
    assert body["summary"]["passed"] > 0


def test_best_k_of_n_confirmed_and_inferred_weights():
    policy_ref, sessional_ref = _policy_and_sessional()

    # 1. Explicit "best 4/5 assignments" in source_text -> PASS
    outline = _valid_outline()
    outline["assessments"] = [
        {
            "id": str(i),
            "name": f"Assignment {i}",
            "type": "assignment",
            "source_text": f"Assignment {i} (best 4/5 assignments, 10% each)",
            "date": f"2026-10-0{i}",
            "weight_percent": 10,
            "source_page": 3,
        }
        for i in range(1, 6)
    ] + [
        {
            "id": "6",
            "name": "Final Exam",
            "type": "final_exam",
            "source_text": "Final Exam 60%",
            "date": None,
            "weight_percent": 60,
            "source_page": 3,
        }
    ]
    res_confirmed = run_policy_checks(outline, policy_ref, sessional_ref)
    checks_by_id = {c["id"]: c for c in res_confirmed["checks"]}
    assert checks_by_id["weights-total"]["status"] == "pass"
    assert "best 4 of 5 assignments" in checks_by_id["weights-total"]["title"].lower()
    # Early feedback must cap the 5 assignments at 4 * 10% = 40%, not 50%.
    assert "40%" in checks_by_id["early-feedback-ok"]["message"]

    # 2. Same weights WITHOUT explicit wording -> WARNING to confirm best 4 of 5
    for item in outline["assessments"][:5]:
        item["source_text"] = f"{item['name']} (10%)"
    res_inferred = run_policy_checks(outline, policy_ref, sessional_ref)
    inferred_weight = {c["id"]: c for c in res_inferred["checks"]}["weights-total"]
    assert inferred_weight["status"] == "warning"
    assert "best 4 of 5 assignments" in inferred_weight["title"].lower()

    # 3. Genuinely mismatched weights (5*10% + 55% = 105%) -> FAIL
    outline["assessments"][-1]["weight_percent"] = 55
    res_bad = run_policy_checks(outline, policy_ref, sessional_ref)
    bad_weight = {c["id"]: c for c in res_bad["checks"]}["weights-total"]
    assert bad_weight["status"] == "fail"


def test_passed_check_highlights_target_relevant_sections():
    res_samples = client.get("/api/policy/sample-outlines")
    assert res_samples.status_code == 200
    compsci = next(
        s for s in res_samples.json()["outlines"] if "COMPSCI2C" in s["id"].upper()
    )

    res = client.post("/api/policy/check", json={"sample_id": compsci["id"]})
    assert res.status_code == 200
    checks = {c["id"]: c for c in res.json()["checks"]}

    # Best 7 of 8 assignments confirmed from COMPSCI 2C03 PDF text.
    assert checks["weights-total"]["status"] == "pass"
    assert "best 7 of 8 assignments" in checks["weights-total"]["title"].lower()
    assert len(checks["weights-total"]["highlights"]) >= 2

    # Max weight check must highlight Final Exam (49.25%), NOT "September 25".
    assert checks["weight-max-ok"]["status"] == "pass"
    assert "Final Exam" in (checks["weight-max-ok"]["source_text"] or "")
    assert "September 25" not in (checks["weight-max-ok"]["source_text"] or "")
    assert len(checks["weight-max-ok"]["highlights"]) == 1

    # All 5 TBD/? placeholders on pages 1-2 of the COMPSCI 2C03 PDF are caught,
    # each with a single targeted highlight box on its exact line.
    placeholder_fails = [
        c
        for c in checks.values()
        if c["category"] == "placeholders" and c["status"] == "fail"
    ]
    assert len(placeholder_fails) == 5
    assert "placeholders-none" not in checks
    assert all(len(c["highlights"]) == 1 for c in placeholder_fails)

    # Office hours ligature ("ff") should merge into a single clean highlight box.
    assert len(checks["req-office-hours"]["highlights"]) == 1

    # Learning outcomes should highlight all 6 outcomes on page 3.
    assert len(checks["req-outcomes"]["highlights"]) == 6

    # Whole-document absence check on a clean outline has no arbitrary Page 1 highlight.
    policy_ref, sessional_ref = _policy_and_sessional()
    clean_res = run_policy_checks(_valid_outline(), policy_ref, sessional_ref)
    clean_checks = {c["id"]: c for c in clean_res["checks"]}
    assert clean_checks["placeholders-none"]["status"] == "pass"
    assert clean_checks["placeholders-none"]["source_page"] is None
