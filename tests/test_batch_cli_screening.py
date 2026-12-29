"""Automated unit tests for eligibility_validator batch CLI and library API."""

import csv
import datetime
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import eligibility_validator as ev  # noqa: E402


def _valid_application(**overrides):
    """Build a valid baseline application dictionary with optional field overrides."""
    base = {
        "applicant_id": "APP-001",
        "business_name": "Main Street Cafe LLC",
        "nys_registered_business": True,
        "fte_count": 12,
        "gross_receipts": 850000.00,
        "expenses": [
            {
                "description": "HVAC Air Purifier Installation",
                "amount": 3500.00,
                "date": "2021-08-15",
            },
            {
                "description": "Outdoor Dining Structural Setup",
                "amount": 5000.00,
                "date": "2021-04-10",
            },
        ],
    }
    base.update(overrides)
    return base


class RuleConfigTests(unittest.TestCase):
    """Tests for loading and validating externalized JSON rule configurations."""

    def test_load_default_rules_file(self):
        rules = ev.load_rules()
        self.assertEqual(rules.rule_version, "ny-esd-1.0.0")
        self.assertEqual(rules.program_start_date, datetime.date(2021, 1, 1))
        self.assertEqual(rules.program_end_date, datetime.date(2022, 12, 31))
        self.assertEqual(rules.max_full_time_employees, 100)
        self.assertEqual(rules.max_gross_receipts, 2500000.0)
        self.assertEqual(rules.min_qualifying_expense, 2000.0)

    def test_custom_rules_override_thresholds(self):
        custom_rules = {
            "rule_version": "ny-esd-2024.2",
            "program_start_date": "2023-01-01",
            "program_end_date": "2024-12-31",
            "max_full_time_employees": 250,
            "max_gross_receipts": 5000000.0,
            "min_qualifying_expense": 5000.0,
        }
        app = _valid_application(
            fte_count=180,
            gross_receipts=3500000.0,
            expenses=[{"description": "Filtration", "amount": 6000.0, "date": "2024-03-15"}],
        )
        # Fails under default NY ESD rules
        default_result = ev.validate_application(app)
        self.assertEqual(default_result["status"], ev.STATUS_DENIED)

        # Passes under custom rules
        custom_result = ev.validate_application(app, rules=custom_rules)
        self.assertEqual(custom_result["status"], ev.STATUS_APPROVED)
        self.assertEqual(custom_result["rule_version"], "ny-esd-2024.2")
        self.assertEqual(custom_result["calculated_eligible_expenses"], 6000.0)

    def test_invalid_rule_configs_raise_rule_config_error(self):
        base = {
            "rule_version": "v1",
            "program_start_date": "2021-01-01",
            "program_end_date": "2022-12-31",
            "max_full_time_employees": 100,
            "max_gross_receipts": 2500000.0,
            "min_qualifying_expense": 2000.0,
        }
        invalid_variants = [
            {k: v for k, v in base.items() if k != "max_full_time_employees"},
            {**base, "rule_version": ""},
            {**base, "program_start_date": "2021-13-45"},
            {**base, "program_start_date": "2023-01-01", "program_end_date": "2022-12-31"},
            {**base, "max_full_time_employees": -5},
            {**base, "max_full_time_employees": True},
            {**base, "max_gross_receipts": -100.0},
            {**base, "min_qualifying_expense": "2000"},
        ]
        for variant in invalid_variants:
            with self.assertRaises(ev.RuleConfigError):
                ev.parse_rules_dict(variant)

    def test_load_rules_missing_and_malformed_json_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            missing_path = Path(tmpdir) / "does_not_exist.json"
            with self.assertRaises(ev.RuleConfigError):
                ev.load_rules(missing_path)

            bad_json = Path(tmpdir) / "bad.json"
            bad_json.write_text("{not valid json", encoding="utf-8")
            with self.assertRaises(ev.RuleConfigError):
                ev.load_rules(bad_json)


class ValidateApplicationTests(unittest.TestCase):
    """Tests for validate_application library behavior, error handling, and precedence."""

    def test_valid_application_approved_with_audit_fields(self):
        fixed_time = datetime.datetime(2026, 12, 28, 18, 0, 0, tzinfo=datetime.timezone.utc)
        result = ev.validate_application(_valid_application(), evaluated_at=fixed_time)

        self.assertEqual(result["applicant_id"], "APP-001")
        self.assertEqual(result["business_name"], "Main Street Cafe LLC")
        self.assertEqual(result["status"], ev.STATUS_APPROVED)
        self.assertEqual(result["calculated_eligible_expenses"], 8500.0)
        self.assertEqual(result["reasons"], [])
        self.assertEqual(result["rule_version"], "ny-esd-1.0.0")
        self.assertEqual(result["evaluated_at_utc"], "2026-12-28T18:00:00Z")
        self.assertEqual(
            result["rule_results"],
            {
                "fte_limit": "pass",
                "gross_receipts_limit": "pass",
                "min_qualifying_expense": "pass",
                "expense_date_range": "pass",
                "nys_registration": "pass",
            },
        )

    def test_backwards_compatible_call_without_applicant_id(self):
        legacy_payload = _valid_application()
        del legacy_payload["applicant_id"]
        result = ev.validate_application(legacy_payload)
        self.assertEqual(result["status"], ev.STATUS_APPROVED)
        self.assertEqual(result["applicant_id"], "UNASSIGNED")
        self.assertEqual(result["calculated_eligible_expenses"], 8500.0)

    def test_malformed_date_fails_closed_without_crashing(self):
        app = _valid_application(
            expenses=[{"description": "Air Purifier", "amount": 3000.0, "date": "2021-13-45"}]
        )
        result = ev.validate_application(app)
        self.assertEqual(result["status"], ev.STATUS_DENIED)
        self.assertEqual(result["rule_results"]["expense_date_range"], "fail")
        self.assertEqual(result["calculated_eligible_expenses"], 0.0)
        self.assertTrue(any("2021-13-45" in reason for reason in result["reasons"]))

    def test_missing_and_invalid_fields_fail_closed_as_denied(self):
        app = {
            "applicant_id": "APP-BAD",
            "business_name": "",
            "fte_count": "twelve",
            "gross_receipts": -50,
            "nys_registered_business": "maybe",
            "expenses": [{"description": "Barriers", "amount": "abc", "date": "2021-05-01"}],
        }
        result = ev.validate_application(app)
        self.assertEqual(result["status"], ev.STATUS_DENIED)
        self.assertEqual(result["calculated_eligible_expenses"], 0.0)
        self.assertEqual(result["business_name"], "Unknown Business")
        self.assertEqual(result["rule_results"]["fte_limit"], "fail")
        self.assertEqual(result["rule_results"]["gross_receipts_limit"], "fail")
        self.assertEqual(result["rule_results"]["min_qualifying_expense"], "fail")
        self.assertEqual(result["rule_results"]["nys_registration"], "fail")
        self.assertGreaterEqual(len(result["reasons"]), 5)

    def test_non_dict_application_handled_safely(self):
        result = ev.validate_application("not-a-dict")
        self.assertEqual(result["status"], ev.STATUS_DENIED)
        self.assertEqual(result["calculated_eligible_expenses"], 0.0)

    def test_denied_precedence_not_overwritten_by_manual_review_date_flag(self):
        # Exceeds FTE limit (Denied) AND has an out-of-range date + malformed date
        app = _valid_application(
            fte_count=150,
            expenses=[
                {"description": "Early Expense", "amount": 3000.0, "date": "2020-05-01"},
                {"description": "Malformed Date", "amount": 2500.0, "date": "2021-13-45"},
            ],
        )
        result = ev.validate_application(app)
        self.assertEqual(result["status"], ev.STATUS_DENIED)
        self.assertEqual(result["calculated_eligible_expenses"], 0.0)
        self.assertEqual(result["rule_results"]["fte_limit"], "fail")
        self.assertEqual(result["rule_results"]["expense_date_range"], "fail")
        self.assertTrue(any("FTE" in r for r in result["reasons"]))
        self.assertTrue(any("2021-13-45" in r for r in result["reasons"]))

    def test_denied_for_low_expenses_and_non_nys_registration(self):
        app = _valid_application(
            nys_registered_business=False,
            expenses=[{"description": "Signs", "amount": 500.0, "date": "2021-06-01"}],
        )
        result = ev.validate_application(app)
        self.assertEqual(result["status"], ev.STATUS_DENIED)
        self.assertEqual(result["calculated_eligible_expenses"], 0.0)
        self.assertEqual(result["rule_results"]["min_qualifying_expense"], "fail")
        self.assertEqual(result["rule_results"]["nys_registration"], "fail")


class BatchAndCliTests(unittest.TestCase):
    """Tests for JSON/CSV batch ingestion, audit exports, PII safety, and CLI execution."""

    def test_cli_json_batch_exports_csv_and_json_without_pii_on_stdout(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_root = Path(__file__).resolve().parent.parent
            sample_json = repo_root / "samples" / "sample_batch.json"
            out_dir = Path(tmpdir) / "exports"

            stdout_buf = io.StringIO()
            with patch("sys.stdout", stdout_buf):
                exit_code = ev.main(["--input", str(sample_json), "--output-dir", str(out_dir)])

            self.assertEqual(exit_code, 0)
            stdout_text = stdout_buf.getvalue()
            self.assertIn("Total Screened: 4", stdout_text)
            self.assertIn("Approved:      1", stdout_text)
            self.assertIn("Denied:        3", stdout_text)
            self.assertIn("Manual Review: 0", stdout_text)
            # Ensure raw tax IDs from sample_batch.json are never printed to stdout
            self.assertNotIn("12-3456789", stdout_text)
            self.assertNotIn("98-7654321", stdout_text)

            csv_files = list(out_dir.glob("screening_audit_*.csv"))
            json_files = list(out_dir.glob("screening_audit_*.json"))
            self.assertEqual(len(csv_files), 1)
            self.assertEqual(len(json_files), 1)

            # Verify JSON audit schema and content
            audit_json = json.loads(json_files[0].read_text(encoding="utf-8"))
            self.assertEqual(audit_json["metadata"]["rule_version"], "ny-esd-1.0.0")
            self.assertEqual(audit_json["metadata"]["total_records"], 4)
            self.assertEqual(
                audit_json["metadata"]["summary"],
                {"Approved": 1, "Denied": 3, "Manual Review": 0},
            )
            self.assertEqual(len(audit_json["decisions"]), 4)
            # Confirm no tax_id leaked into JSON audit export
            self.assertNotIn("12-3456789", json_files[0].read_text(encoding="utf-8"))

            # Verify CSV audit columns and rows
            with csv_files[0].open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 4)
            self.assertEqual(list(rows[0].keys()), ev.AUDIT_CSV_COLUMNS)
            by_id = {row["applicant_id"]: row for row in rows}
            self.assertEqual(by_id["APP-1001"]["status"], "Approved")
            self.assertEqual(by_id["APP-1001"]["calculated_eligible_expenses"], "8500.00")
            # APP-1002 has FTE=145 (Denied) + date 2020-11-01 (Manual Review) -> stays Denied
            self.assertEqual(by_id["APP-1002"]["status"], "Denied")
            self.assertEqual(by_id["APP-1002"]["rule_fte_limit"], "fail")
            self.assertEqual(by_id["APP-1002"]["rule_expense_date_range"], "manual_review")
            # APP-1003 has malformed date 2021-13-45 -> fail-closed Denied
            self.assertEqual(by_id["APP-1003"]["status"], "Denied")
            self.assertIn("2021-13-45", by_id["APP-1003"]["reasons"])
            # APP-1004 has only out-of-window expense ($0 in-window) -> Denied
            self.assertEqual(by_id["APP-1004"]["status"], "Denied")

    def test_cli_csv_batch_groups_multi_row_expenses_and_handles_bad_rows(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_root = Path(__file__).resolve().parent.parent
            sample_csv = repo_root / "samples" / "sample_batch.csv"
            out_dir = Path(tmpdir) / "csv_exports"

            stdout_buf = io.StringIO()
            with patch("sys.stdout", stdout_buf):
                exit_code = ev.main(["--input", str(sample_csv), "--output-dir", str(out_dir)])

            self.assertEqual(exit_code, 0)
            stdout_text = stdout_buf.getvalue()
            self.assertNotIn("11-2233445", stdout_text)

            json_file = next(out_dir.glob("screening_audit_*.json"))
            audit_json = json.loads(json_file.read_text(encoding="utf-8"))
            self.assertEqual(audit_json["metadata"]["total_records"], 4)
            by_id = {d["applicant_id"]: d for d in audit_json["decisions"]}
            # CSV-2001 spans two expense rows totaling 8500.00
            self.assertEqual(by_id["CSV-2001"]["status"], "Approved")
            self.assertEqual(by_id["CSV-2001"]["calculated_eligible_expenses"], 8500.0)
            self.assertEqual(by_id["CSV-2002"]["status"], "Denied")
            # CSV-2003 has invalid amount ("not-a-number") and CSV-2004 has invalid date -> Denied
            self.assertEqual(by_id["CSV-2003"]["status"], "Denied")
            self.assertEqual(by_id["CSV-2004"]["status"], "Denied")

    def test_cli_custom_rule_file_and_invalid_rule_file_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_root = Path(__file__).resolve().parent.parent
            sample_json = repo_root / "samples" / "sample_batch.json"

            custom_rule_path = Path(tmpdir) / "custom_rules.json"
            custom_rule_path.write_text(
                json.dumps(
                    {
                        "rule_version": "custom-2025.1",
                        "program_start_date": "2020-01-01",
                        "program_end_date": "2023-12-31",
                        "max_full_time_employees": 200,
                        "max_gross_receipts": 3000000.0,
                        "min_qualifying_expense": 1000.0,
                    }
                ),
                encoding="utf-8",
            )
            out_dir = Path(tmpdir) / "custom_out"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(repo_root / "eligibility_validator.py"),
                    "--input",
                    str(sample_json),
                    "--rules",
                    str(custom_rule_path),
                    "--output-dir",
                    str(out_dir),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertIn("Rule Version: custom-2025.1", proc.stdout)
            # Under expanded rules, APP-1001, APP-1002, and APP-1004 are Approved; APP-1003 is Denied (bad date)
            self.assertIn("Approved:      3", proc.stdout)
            self.assertIn("Denied:        1", proc.stdout)
            self.assertIn("Manual Review: 0", proc.stdout)

            # Invalid rule config exits non-zero with clear stderr error
            invalid_rule_path = Path(tmpdir) / "invalid_rules.json"
            invalid_rule_path.write_text(json.dumps({"rule_version": "broken"}), encoding="utf-8")
            bad_proc = subprocess.run(
                [
                    sys.executable,
                    str(repo_root / "eligibility_validator.py"),
                    "--input",
                    str(sample_json),
                    "--rules",
                    str(invalid_rule_path),
                    "--output-dir",
                    str(out_dir),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad_proc.returncode, 0)
            self.assertIn("missing required key", bad_proc.stderr)


if __name__ == "__main__":
    unittest.main()
