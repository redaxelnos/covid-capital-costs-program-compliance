"""Unit tests for data provenance manifest verification."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

from scripts import verify_data_manifest as vdm

REPO_ROOT = Path(__file__).resolve().parent.parent


def _copy_tracked_files(tmp_path: Path) -> Path:
    """Create an isolated workspace copy of tracked data, config, and manifest files."""
    for rel_dir in ("data", "config"):
        shutil.copytree(REPO_ROOT / rel_dir, tmp_path / rel_dir)
    return tmp_path


def test_repository_manifest_passes():
    """Unmodified bundled data and rules pass manifest verification."""
    errors = vdm.verify_manifest(repo_root=REPO_ROOT)
    assert errors == []


def test_cli_exits_zero_for_repository_manifest():
    """Standalone CLI script exits 0 against unmodified repository files."""
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "verify_data_manifest.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "PASSED" in result.stdout


def test_checksum_drift_fails_verification(tmp_path: Path):
    """Modifying a tracked file without updating its checksum causes non-zero exit."""
    workspace = _copy_tracked_files(tmp_path)
    csv_path = workspace / "data" / "sample_applications.csv"
    csv_path.write_text(csv_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    errors = vdm.verify_manifest(repo_root=workspace)
    assert any("SHA-256 mismatch" in err for err in errors)
    assert vdm.main(["--root", str(workspace)]) == 1


def test_missing_csv_column_fails_verification(tmp_path: Path):
    """Removing a required CSV header fails verification even if checksum is updated."""
    workspace = _copy_tracked_files(tmp_path)
    csv_path = workspace / "data" / "sample_applications.csv"
    lines = csv_path.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0].replace(",county,", ",renamed_col,")
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    manifest_path = workspace / "data" / "data_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["data/sample_applications.csv"]["sha256"] = vdm.compute_sha256(csv_path)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    errors = vdm.verify_manifest(repo_root=workspace)
    assert any("missing required CSV columns" in err for err in errors)


def test_missing_json_required_field_fails_verification(tmp_path: Path):
    """Removing a required field from sample_applications.json fails verification."""
    workspace = _copy_tracked_files(tmp_path)
    json_path = workspace / "data" / "sample_applications.json"
    records = json.loads(json_path.read_text(encoding="utf-8"))
    del records[0]["business_name"]
    json_path.write_text(json.dumps(records, indent=2), encoding="utf-8")

    manifest_path = workspace / "data" / "data_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["data/sample_applications.json"]["sha256"] = vdm.compute_sha256(json_path)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    errors = vdm.verify_manifest(repo_root=workspace)
    assert any("missing required fields: business_name" in err for err in errors)


def test_rule_bound_mismatch_fails_verification(tmp_path: Path):
    """Changing a statutory rule bound in config/ny_esd_rules.json fails verification."""
    workspace = _copy_tracked_files(tmp_path)
    rules_path = workspace / "config" / "ny_esd_rules.json"
    rules = json.loads(rules_path.read_text(encoding="utf-8"))
    rules["max_full_time_employees"] = 250
    rules_path.write_text(json.dumps(rules, indent=2), encoding="utf-8")

    manifest_path = workspace / "data" / "data_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["config/ny_esd_rules.json"]["sha256"] = vdm.compute_sha256(rules_path)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    errors = vdm.verify_manifest(repo_root=workspace)
    assert any("rule bound 'max_full_time_employees'" in err for err in errors)
    assert vdm.main(["--root", str(workspace)]) == 1
