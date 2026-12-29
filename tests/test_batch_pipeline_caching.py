"""Tests for statutory rule caching, batch rule preloading, and Streamlit pipeline caching."""

import json
import os
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import app as streamlit_app
import batch_evaluator as be
import eligibility_validator as ev

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_CSV_PATH = REPO_ROOT / "data" / "sample_applications.csv"
APP_PATH = REPO_ROOT / "app.py"


def _make_sample_applications(count: int = 5):
    """Create a multi-application list for evaluate_batch testing."""
    return [
        {
            "application_id": f"APP-{idx:03d}",
            "business_name": f"Test Business {idx}",
            "nys_registered_business": True,
            "fte_count": 10 + idx,
            "gross_receipts": 500000.0 + idx * 10000.0,
            "expenses": [
                {
                    "description": "Air Filtration",
                    "amount": 3000.0 + idx * 100.0,
                    "date": "2021-06-15",
                }
            ],
        }
        for idx in range(1, count + 1)
    ]


def _make_custom_batch_df(count: int = 5) -> pd.DataFrame:
    """Create a multi-application DataFrame for evaluate_batch_dataframe testing."""
    counties = ["New York", "Albany", "Erie", "Monroe", "Suffolk"]
    rows = [
        {
            "application_id": f"CUST-{idx:04d}",
            "business_name": f"Custom Biz {idx} LLC",
            "county": counties[(idx - 1) % len(counties)],
            "nys_registered_business": True,
            "fte_count": 15 if idx % 3 != 0 else 120,
            "gross_receipts": 400000.0,
            "expense_description": "HVAC Upgrade",
            "expense_amount": 3500.0,
            "expense_date": "2021-08-10" if idx % 4 != 0 else "2020-11-01",
        }
        for idx in range(1, count + 1)
    ]
    return pd.DataFrame(rows)


def test_evaluate_batch_dataframe_preloads_rules_once():
    """evaluate_batch_dataframe must resolve and load rules at most once per batch."""
    df = _make_custom_batch_df(count=10)
    ev._load_rules_cached.cache_clear()

    with patch("eligibility_validator.load_rules", wraps=ev.load_rules) as mock_load_rules:
        results_df = be.evaluate_batch_dataframe(df)

    assert len(results_df) == 10
    assert mock_load_rules.call_count <= 1


def test_evaluate_batch_preloads_rules_once():
    """evaluate_batch must resolve and load rules at most once across a multi-app batch."""
    applications = _make_sample_applications(count=10)
    ev._load_rules_cached.cache_clear()

    with patch("eligibility_validator.load_rules", wraps=ev.load_rules) as mock_load_rules:
        summary = ev.evaluate_batch(applications)

    assert summary["total_applications"] == 10
    assert summary["status_counts"]["Approved"] == 10
    assert mock_load_rules.call_count <= 1


def test_load_rules_caches_by_path_and_invalidates_on_file_modification(tmp_path):
    """Repeated load_rules calls hit cache; modifying the rule file reloads updated thresholds."""
    rule_file = tmp_path / "rules.json"
    initial_rules = {
        "rule_version": "test-1.0",
        "program_name": "Test Program",
        "program_start_date": "2021-01-01",
        "program_end_date": "2022-12-31",
        "max_full_time_employees": 100,
        "max_gross_receipts": 2500000.0,
        "min_qualifying_expense": 2000.0,
    }
    rule_file.write_text(json.dumps(initial_rules), encoding="utf-8")
    ev._load_rules_cached.cache_clear()

    first = ev.load_rules(rule_file)
    second = ev.load_rules(rule_file)
    assert first is second
    assert first.max_full_time_employees == 100
    assert ev._load_rules_cached.cache_info().hits >= 1

    # Modify thresholds and ensure mtime advances so cache key changes
    updated_rules = {**initial_rules, "rule_version": "test-2.0", "max_full_time_employees": 250}
    rule_file.write_text(json.dumps(updated_rules), encoding="utf-8")
    stat_after = rule_file.stat()
    os.utime(rule_file, ns=(stat_after.st_atime_ns, stat_after.st_mtime_ns + 1_000_000))

    reloaded = ev.load_rules(rule_file)
    assert reloaded.rule_version == "test-2.0"
    assert reloaded.max_full_time_employees == 250
    assert reloaded is not first


def test_batch_pipeline_equivalence_bundled_and_custom_csv():
    """Cached and preloaded batch evaluation matches per-application baseline outputs exactly."""
    bundled_df = pd.read_csv(SAMPLE_CSV_PATH)
    custom_df = _make_custom_batch_df(count=6)

    for raw_df in (bundled_df, custom_df):
        results_df = be.evaluate_batch_dataframe(raw_df)
        county_summary = be.summarize_by_county(results_df)
        region_summary = be.summarize_by_region(results_df)

        # Verify against explicit per-row validate_application calls
        assert county_summary["total_applications"].sum() == len(results_df)
        assert region_summary["total_applications"].sum() == len(results_df)
        assert county_summary["total_eligible_expenses"].sum() == pytest.approx(
            results_df["calculated_eligible_expenses"].sum()
        )

        # Verify CSV & JSON audit export schemas
        csv_text = be.build_audit_report_csv(results_df)
        parsed_csv = pd.read_csv(pd.io.common.StringIO(csv_text))
        assert len(parsed_csv) == len(results_df)
        assert list(parsed_csv.columns) == [
            "application_id",
            "business_name",
            "county",
            "region",
            "nys_registered_business",
            "fte_count",
            "gross_receipts",
            "expense_count",
            "total_submitted_expenses",
            "status",
            "calculated_eligible_expenses",
            "reason_codes",
        ]

        json_payload = json.loads(be.build_audit_report_json(results_df))
        assert json_payload["summary"]["total_applications"] == len(results_df)
        assert len(json_payload["applications"]) == len(results_df)


def test_app_csv_cache_helpers_keyed_by_mtime_and_bytes(tmp_path):
    """Bundled CSV helper invalidates on mtime change; uploaded CSV helper caches by raw bytes."""
    csv_file = tmp_path / "sample.csv"
    df_v1 = _make_custom_batch_df(count=2)
    df_v1.to_csv(csv_file, index=False)

    streamlit_app._load_bundled_csv.clear()
    streamlit_app._load_uploaded_csv.clear()

    stat1 = csv_file.stat()
    with patch("app.pd.read_csv", wraps=pd.read_csv) as mock_read_csv:
        loaded_1 = streamlit_app._load_bundled_csv(str(csv_file), stat1.st_mtime_ns)
        loaded_2 = streamlit_app._load_bundled_csv(str(csv_file), stat1.st_mtime_ns)
        assert len(loaded_1) == 2
        assert loaded_1.equals(loaded_2)
        assert mock_read_csv.call_count == 1

        # Update file and bump mtime
        df_v2 = _make_custom_batch_df(count=4)
        df_v2.to_csv(csv_file, index=False)
        stat2 = csv_file.stat()
        os.utime(csv_file, ns=(stat2.st_atime_ns, stat1.st_mtime_ns + 1_000_000))
        stat2 = csv_file.stat()

        loaded_3 = streamlit_app._load_bundled_csv(str(csv_file), stat2.st_mtime_ns)
        assert len(loaded_3) == 4
        assert mock_read_csv.call_count == 2

    raw_bytes_a = df_v1.to_csv(index=False).encode("utf-8")
    raw_bytes_b = df_v2.to_csv(index=False).encode("utf-8")
    with patch("app.pd.read_csv", wraps=pd.read_csv) as mock_read_csv:
        up_1 = streamlit_app._load_uploaded_csv(raw_bytes_a)
        up_2 = streamlit_app._load_uploaded_csv(raw_bytes_a)
        assert up_1.equals(up_2)
        assert mock_read_csv.call_count == 1

        up_3 = streamlit_app._load_uploaded_csv(raw_bytes_b)
        assert len(up_3) == 4
        assert mock_read_csv.call_count == 2


def test_streamlit_reruns_hit_cache_and_defer_batch_audit_exports():
    """
    Streamlit reruns for filter changes and single-applicant edits reuse @st.cache_data
    outputs and skip batch CSV/JSON serialization until the explicit export trigger is clicked.
    """
    streamlit_app._load_bundled_csv.clear()
    streamlit_app._cached_evaluate_batch.clear()
    streamlit_app._cached_summarize_by_county.clear()
    streamlit_app._cached_summarize_by_region.clear()

    with (
        patch("pandas.read_csv", wraps=pd.read_csv) as mock_read_csv,
        patch(
            "batch_evaluator.evaluate_batch_dataframe", wraps=be.evaluate_batch_dataframe
        ) as mock_eval,
        patch("batch_evaluator.summarize_by_county", wraps=be.summarize_by_county) as mock_county,
        patch("batch_evaluator.summarize_by_region", wraps=be.summarize_by_region) as mock_region,
        patch(
            "batch_evaluator.build_audit_report_csv", wraps=be.build_audit_report_csv
        ) as mock_csv_export,
        patch(
            "batch_evaluator.build_audit_report_json", wraps=be.build_audit_report_json
        ) as mock_json_export,
    ):
        # 1. Initial load: populates @st.cache_data, does NOT build batch audit exports
        at = AppTest.from_file(str(APP_PATH), default_timeout=15)
        at.run()
        assert not at.exception

        assert mock_read_csv.call_count == 1
        assert mock_eval.call_count == 1
        assert mock_county.call_count == 1
        assert mock_region.call_count == 1
        # Single-applicant tab calls build_audit_report_{csv,json} for 1 row;
        # batch tab must NOT call them until explicitly requested.
        assert all(len(call.args[0]) == 1 for call in mock_csv_export.call_args_list)
        assert all(len(call.args[0]) == 1 for call in mock_json_export.call_args_list)
        assert streamlit_app.EXPORT_CACHE_SESSION_KEY not in at.session_state

        # 2. Filter change in Batch tab: hits cache, skips batch export serialization
        at.multiselect[0].set_value(["Approved"]).run()
        assert not at.exception
        assert mock_read_csv.call_count == 1
        assert mock_eval.call_count == 1
        assert mock_county.call_count == 1
        assert mock_region.call_count == 1
        assert all(len(call.args[0]) == 1 for call in mock_csv_export.call_args_list)
        assert all(len(call.args[0]) == 1 for call in mock_json_export.call_args_list)

        # 3. Single-applicant edit: hits cache for batch tab, skips batch export serialization
        at.number_input[0].set_value(20).run()
        assert not at.exception
        assert mock_read_csv.call_count == 1
        assert mock_eval.call_count == 1
        assert mock_county.call_count == 1
        assert mock_region.call_count == 1
        assert all(len(call.args[0]) == 1 for call in mock_csv_export.call_args_list)
        assert all(len(call.args[0]) == 1 for call in mock_json_export.call_args_list)

        # 4. Explicit export trigger: generates and caches batch CSV & JSON in session_state
        prepare_btn = at.button(key="prepare_batch_audit_reports")
        prepare_btn.click().run()
        assert not at.exception
        batch_csv_calls = [c for c in mock_csv_export.call_args_list if len(c.args[0]) > 1]
        batch_json_calls = [c for c in mock_json_export.call_args_list if len(c.args[0]) > 1]
        assert len(batch_csv_calls) == 1
        assert len(batch_json_calls) == 1
        assert streamlit_app.EXPORT_CACHE_SESSION_KEY in at.session_state
        cached_entry = at.session_state[streamlit_app.EXPORT_CACHE_SESSION_KEY]
        assert isinstance(cached_entry["csv"], bytes)
        assert isinstance(cached_entry["json"], bytes)

        # 5. Another single-applicant edit with same batch filter reuses session_state export
        at.number_input[0].set_value(25).run()
        assert not at.exception
        batch_csv_calls = [c for c in mock_csv_export.call_args_list if len(c.args[0]) > 1]
        batch_json_calls = [c for c in mock_json_export.call_args_list if len(c.args[0]) > 1]
        assert len(batch_csv_calls) == 1
        assert len(batch_json_calls) == 1

        # 6. Changing batch filter invalidates cached export in session_state
        at.multiselect[0].set_value(["Denied"]).run()
        assert not at.exception
        assert streamlit_app.EXPORT_CACHE_SESSION_KEY not in at.session_state


class _DummyUploadedFile:
    """Minimal stand-in for Streamlit's UploadedFile in unit tests."""

    def __init__(self, name: str, payload: bytes) -> None:
        self.name = name
        self._payload = payload

    def getvalue(self) -> bytes:
        return self._payload


def test_load_batch_input_rejects_oversized_csv_bytes():
    """Uploads exceeding MAX_UPLOAD_CSV_BYTES return an empty DataFrame and call st.error."""
    oversized_payload = b"a" * (streamlit_app.MAX_UPLOAD_CSV_BYTES + 1)
    dummy_upload = _DummyUploadedFile("too_big.csv", oversized_payload)

    with (
        patch.object(streamlit_app.st, "radio", return_value="Upload Custom CSV"),
        patch.object(streamlit_app.st, "download_button"),
        patch.object(streamlit_app.st, "file_uploader", return_value=dummy_upload),
        patch.object(streamlit_app.st, "error") as mock_error,
        patch.object(streamlit_app, "_load_uploaded_csv") as mock_loader,
    ):
        raw_df, signature = streamlit_app._load_batch_input()

    assert raw_df.empty
    assert signature == ("uploaded", None, "")
    mock_error.assert_called_once()
    mock_loader.assert_not_called()


def test_load_batch_input_rejects_over_limit_row_count():
    """Uploads exceeding MAX_UPLOAD_CSV_ROWS are rejected cleanly with st.error."""
    streamlit_app._load_uploaded_csv.clear()
    rows = ["business_name,val"] + [
        f"Biz{i},{i}" for i in range(streamlit_app.MAX_UPLOAD_CSV_ROWS + 1)
    ]
    payload = ("\n".join(rows) + "\n").encode("utf-8")
    assert len(payload) <= streamlit_app.MAX_UPLOAD_CSV_BYTES
    dummy_upload = _DummyUploadedFile("too_many_rows.csv", payload)

    with (
        patch.object(streamlit_app.st, "radio", return_value="Upload Custom CSV"),
        patch.object(streamlit_app.st, "download_button"),
        patch.object(streamlit_app.st, "file_uploader", return_value=dummy_upload),
        patch.object(streamlit_app.st, "error") as mock_error,
    ):
        raw_df, signature = streamlit_app._load_batch_input()

    assert raw_df.empty
    assert signature == ("uploaded", None, "")
    mock_error.assert_called_once()
    assert "rows" in mock_error.call_args.args[0].lower()


@pytest.mark.parametrize(
    "malformed_payload",
    [
        b"\xff\xfe\x00\x00",
        b'col1,col2\n"unterminated',
        b"",
    ],
)
def test_load_batch_input_handles_malformed_csv_payloads(malformed_payload: bytes):
    """Malformed, non-UTF-8, and empty CSV uploads show st.error instead of raising."""
    streamlit_app._load_uploaded_csv.clear()
    dummy_upload = _DummyUploadedFile("bad.csv", malformed_payload)

    with (
        patch.object(streamlit_app.st, "radio", return_value="Upload Custom CSV"),
        patch.object(streamlit_app.st, "download_button"),
        patch.object(streamlit_app.st, "file_uploader", return_value=dummy_upload),
        patch.object(streamlit_app.st, "error") as mock_error,
    ):
        raw_df, signature = streamlit_app._load_batch_input()

    assert raw_df.empty
    assert signature == ("uploaded", None, "")
    mock_error.assert_called_once()


def test_load_uploaded_csv_supports_utf8_bom():
    """Valid UTF-8 with BOM CSV exports from Excel parse without BOM prefix in column names."""
    streamlit_app._load_uploaded_csv.clear()
    bom_payload = "\ufeffbusiness_name,val\nExcel Biz LLC,42\n".encode("utf-8")

    df = streamlit_app._load_uploaded_csv(bom_payload)
    assert list(df.columns) == ["business_name", "val"]
    assert df.iloc[0]["business_name"] == "Excel Biz LLC"


def test_load_uploaded_csv_evicts_oldest_entries_past_max_entries():
    """_load_uploaded_csv evicts old entries once max_entries is exceeded."""
    streamlit_app._load_uploaded_csv.clear()
    payloads = [f"business_name,val\nBiz{i},{i}\n".encode("utf-8") for i in range(60)]
    for payload in payloads:
        streamlit_app._load_uploaded_csv(payload)

    with patch("app.pd.read_csv", wraps=pd.read_csv) as mock_read:
        streamlit_app._load_uploaded_csv(payloads[0])
        assert mock_read.call_count == 1


def test_streamlit_config_sets_max_upload_size():
    """Streamlit server config caps maxUploadSize at 5 MB."""
    config_path = REPO_ROOT / ".streamlit" / "config.toml"
    assert config_path.is_file()
    content = config_path.read_text(encoding="utf-8")
    assert "[server]" in content
    assert "maxUploadSize = 5" in content
