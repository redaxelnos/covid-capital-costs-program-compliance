"""Verify bundled data files and statutory rule configuration against data_manifest.json."""

import argparse
import csv
import datetime
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

DEFAULT_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST_REL_PATH = Path("data/data_manifest.json")
REQUIRED_TRACKED_FILES = (
    "data/sample_applications.csv",
    "data/sample_applications.json",
    "config/ny_esd_rules.json",
)


def compute_sha256(file_path: Path) -> str:
    """Return the lowercase hexadecimal SHA-256 digest of a file."""
    return hashlib.sha256(file_path.read_bytes()).hexdigest()


def _validate_utc_timestamp(value: Any, label: str, errors: list[str]) -> None:
    """Verify an ISO-8601 UTC timestamp ending in 'Z'."""
    if not isinstance(value, str) or not value.endswith("Z"):
        errors.append(f"{label} must be an ISO-8601 UTC timestamp ending with 'Z'.")
        return
    try:
        datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        errors.append(f"{label} has invalid UTC timestamp format: {value!r}.")


def _validate_csv_dataset(file_path: Path, metadata: dict[str, Any], errors: list[str]) -> None:
    """Validate CSV headers, row counts, and unique application counts."""
    with file_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        rows = list(reader)

    required_columns = metadata.get("required_columns", [])
    missing_cols = [col for col in required_columns if col not in fieldnames]
    if missing_cols:
        errors.append(f"{file_path.name}: missing required CSV columns: {', '.join(missing_cols)}.")

    expected_rows = metadata.get("row_count")
    if len(rows) != expected_rows:
        errors.append(f"{file_path.name}: expected {expected_rows} CSV rows, found {len(rows)}.")

    expected_apps = metadata.get("unique_application_count")
    if expected_apps is not None and "application_id" in fieldnames:
        unique_apps = len({row["application_id"].strip() for row in rows})
        if unique_apps != expected_apps:
            errors.append(
                f"{file_path.name}: expected {expected_apps} unique applications, "
                f"found {unique_apps}."
            )


def _validate_json_dataset(file_path: Path, metadata: dict[str, Any], errors: list[str]) -> None:
    """Validate JSON sample applications structure, count, and required keys."""
    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"{file_path.name}: invalid JSON ({exc}).")
        return

    if not isinstance(payload, list):
        errors.append(f"{file_path.name}: expected a JSON list of applications.")
        return

    expected_count = metadata.get("entry_count")
    if len(payload) != expected_count:
        errors.append(f"{file_path.name}: expected {expected_count} entries, found {len(payload)}.")

    required_fields = metadata.get("required_fields", [])
    required_expense_fields = metadata.get("required_expense_fields", [])
    for idx, entry in enumerate(payload):
        _validate_application_entry(
            file_path.name, idx, entry, required_fields, required_expense_fields, errors
        )


def _validate_application_entry(
    filename: str,
    idx: int,
    entry: Any,
    required_fields: list[str],
    required_expense_fields: list[str],
    errors: list[str],
) -> None:
    """Validate a single JSON application entry and its expenses list."""
    if not isinstance(entry, dict):
        errors.append(f"{filename}: entry {idx} must be a JSON object.")
        return

    missing = [field for field in required_fields if field not in entry]
    if missing:
        errors.append(f"{filename}: entry {idx} missing required fields: {', '.join(missing)}.")

    expenses = entry.get("expenses")
    if not isinstance(expenses, list) or not expenses:
        errors.append(f"{filename}: entry {idx} must contain a non-empty 'expenses' list.")
        return

    for exp_idx, expense in enumerate(expenses):
        if not isinstance(expense, dict):
            errors.append(f"{filename}: entry {idx} expense {exp_idx} must be a JSON object.")
            continue
        missing_exp = [field for field in required_expense_fields if field not in expense]
        if missing_exp:
            errors.append(
                f"{filename}: entry {idx} expense {exp_idx} missing fields: "
                f"{', '.join(missing_exp)}."
            )


def _validate_rules_config(
    file_path: Path,
    metadata: dict[str, Any],
    manifest_rule_version: str,
    errors: list[str],
) -> None:
    """Validate NY ESD statutory rules JSON keys, version, and numeric/date bounds."""
    try:
        rules = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"{file_path.name}: invalid JSON ({exc}).")
        return

    if not isinstance(rules, dict):
        errors.append(f"{file_path.name}: expected a JSON object.")
        return

    expected_count = metadata.get("entry_count")
    if len(rules) != expected_count:
        errors.append(f"{file_path.name}: expected {expected_count} keys, found {len(rules)}.")

    missing = [field for field in metadata.get("required_fields", []) if field not in rules]
    if missing:
        errors.append(f"{file_path.name}: missing required rule fields: {', '.join(missing)}.")

    if rules.get("rule_version") != manifest_rule_version:
        errors.append(
            f"{file_path.name}: rule_version {rules.get('rule_version')!r} does not match "
            f"manifest rule_version {manifest_rule_version!r}."
        )

    _validate_rule_bounds(file_path.name, rules, metadata.get("expected_bounds", {}), errors)


def _validate_rule_bounds(
    filename: str,
    rules: dict[str, Any],
    expected_bounds: dict[str, Any],
    errors: list[str],
) -> None:
    """Validate statutory rule thresholds and date ordering."""
    for key, expected_value in expected_bounds.items():
        if rules.get(key) != expected_value:
            errors.append(
                f"{filename}: rule bound {key!r} is {rules.get(key)!r}, "
                f"expected {expected_value!r}."
            )

    start_raw = rules.get("program_start_date")
    end_raw = rules.get("program_end_date")
    if isinstance(start_raw, str) and isinstance(end_raw, str):
        try:
            start_date = datetime.date.fromisoformat(start_raw)
            end_date = datetime.date.fromisoformat(end_raw)
            if start_date > end_date:
                errors.append(f"{filename}: program_start_date must not be after program_end_date.")
        except ValueError:
            errors.append(f"{filename}: program_start_date and program_end_date must be ISO dates.")

    for numeric_key in ("max_full_time_employees", "max_gross_receipts", "min_qualifying_expense"):
        value = rules.get(numeric_key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            errors.append(f"{filename}: {numeric_key} must be a positive number.")


def _validate_tracked_file(
    repo_root: Path,
    rel_path: str,
    metadata: dict[str, Any],
    manifest_rule_version: str,
    errors: list[str],
) -> None:
    """Validate checksum, timestamp, and format-specific constraints for one tracked file."""
    file_path = repo_root / rel_path
    if not file_path.is_file():
        errors.append(f"Tracked file does not exist: {rel_path}.")
        return

    _validate_utc_timestamp(metadata.get("last_verified_utc"), f"{rel_path} timestamp", errors)

    expected_sha256 = metadata.get("sha256")
    actual_sha256 = compute_sha256(file_path)
    if actual_sha256 != expected_sha256:
        errors.append(
            f"{rel_path}: SHA-256 mismatch (expected {expected_sha256}, got {actual_sha256})."
        )

    file_format = metadata.get("format")
    if file_format == "csv":
        _validate_csv_dataset(file_path, metadata, errors)
    elif file_format == "json":
        _validate_json_dataset(file_path, metadata, errors)
    elif file_format == "json_rules":
        _validate_rules_config(file_path, metadata, manifest_rule_version, errors)
    else:
        errors.append(f"{rel_path}: unsupported manifest format {file_format!r}.")


def verify_manifest(
    repo_root: Path = DEFAULT_REPO_ROOT,
    manifest_path: Path | None = None,
) -> list[str]:
    """Validate all bundled data and config files against the manifest and return error strings."""
    resolved_manifest = manifest_path or (repo_root / DEFAULT_MANIFEST_REL_PATH)
    errors: list[str] = []

    if not resolved_manifest.is_file():
        return [f"Manifest file not found: {resolved_manifest}."]

    try:
        manifest = json.loads(resolved_manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"Manifest JSON is invalid: {exc}."]

    if not isinstance(manifest, dict):
        return ["Manifest root must be a JSON object."]

    manifest_rule_version = manifest.get("rule_version", "")
    if not isinstance(manifest_rule_version, str) or not manifest_rule_version.strip():
        errors.append("Manifest must specify a non-empty 'rule_version'.")

    _validate_utc_timestamp(manifest.get("last_verified_utc"), "Manifest last_verified_utc", errors)

    sources = manifest.get("statutory_sources")
    if not isinstance(sources, list) or not sources:
        errors.append("Manifest must include at least one entry in 'statutory_sources'.")

    files = manifest.get("files")
    if not isinstance(files, dict):
        errors.append("Manifest must include a 'files' mapping.")
        return errors

    errors.extend(
        f"Manifest is missing required tracked file: {required_file}."
        for required_file in REQUIRED_TRACKED_FILES
        if required_file not in files
    )

    for rel_path, metadata in files.items():
        if not isinstance(metadata, dict):
            errors.append(f"Manifest entry for {rel_path} must be a JSON object.")
            continue
        _validate_tracked_file(repo_root, rel_path, metadata, manifest_rule_version, errors)

    return errors


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for verifying data provenance and integrity."""
    parser = argparse.ArgumentParser(
        description="Verify bundled data files and NY ESD rules against data/data_manifest.json."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_REPO_ROOT,
        help="Repository root directory (defaults to repo root).",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Path to data_manifest.json (defaults to <root>/data/data_manifest.json).",
    )
    args = parser.parse_args(argv)

    errors = verify_manifest(repo_root=args.root, manifest_path=args.manifest)
    if errors:
        print("Data manifest verification FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("Data manifest verification PASSED for all tracked files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
