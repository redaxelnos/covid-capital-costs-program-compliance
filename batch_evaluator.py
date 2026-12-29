"""
Batch evaluation, county aggregation, and audit report helpers for the
NY ESD COVID-19 Capital Costs Tax Credit compliance simulator.

This module wraps `validate_application` from `eligibility_validator.py`
without depending on Streamlit so it can be unit-tested independently.
"""

import datetime
import json
from typing import Any

import pandas as pd

from eligibility_validator import (
    MAX_FULL_TIME_EMPLOYEES,
    MAX_GROSS_RECEIPTS,
    MIN_QUALIFYING_EXPENSE,
    PROGRAM_END_DATE,
    PROGRAM_START_DATE,
    RuleConfig,
    _coerce_rules,
    _parse_iso_date,
    sanitize_csv_cell,
    validate_application,
)

REQUIRED_CSV_COLUMNS = [
    "business_name",
    "county",
    "nys_registered_business",
    "fte_count",
    "gross_receipts",
    "expense_description",
    "expense_amount",
    "expense_date",
]

STATUS_ORDER = ["Approved", "Manual Review", "Denied"]

NY_COUNTY_TO_REGION = {
    "New York": "New York City",
    "Kings": "New York City",
    "Queens": "New York City",
    "Bronx": "New York City",
    "Richmond": "New York City",
    "Nassau": "Long Island",
    "Suffolk": "Long Island",
    "Westchester": "Mid-Hudson",
    "Dutchess": "Mid-Hudson",
    "Ulster": "Mid-Hudson",
    "Orange": "Mid-Hudson",
    "Rockland": "Mid-Hudson",
    "Putnam": "Mid-Hudson",
    "Sullivan": "Mid-Hudson",
    "Albany": "Capital Region",
    "Saratoga": "Capital Region",
    "Rensselaer": "Capital Region",
    "Schenectady": "Capital Region",
    "Erie": "Western NY",
    "Niagara": "Western NY",
    "Chautauqua": "Western NY",
    "Monroe": "Finger Lakes",
    "Ontario": "Finger Lakes",
    "Onondaga": "Central NY",
    "Cayuga": "Central NY",
    "Oswego": "Central NY",
    "Tompkins": "Southern Tier",
    "Broome": "Southern Tier",
    "Chemung": "Southern Tier",
    "Oneida": "Mohawk Valley",
    "Herkimer": "Mohawk Valley",
    "St. Lawrence": "North Country",
    "Clinton": "North Country",
    "Jefferson": "North Country",
}


def parse_bool(value: Any) -> bool:
    """Convert CSV/pandas values into a strict Python boolean."""
    if isinstance(value, bool):
        return value
    if pd.isna(value):
        return False
    return str(value).strip().lower() in {"true", "1", "yes", "y"}


def resolve_region(county: str, raw_region: Any = None) -> str:
    """Return explicit region when provided, otherwise map from NY county."""
    if raw_region is not None and not pd.isna(raw_region):
        cleaned = str(raw_region).strip()
        if cleaned:
            return cleaned
    return NY_COUNTY_TO_REGION.get(str(county).strip(), "Other / Unspecified")


def validate_csv_columns(df: pd.DataFrame) -> None:
    """Raise ValueError if required batch CSV columns are missing."""
    missing = [col for col in REQUIRED_CSV_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError("CSV is missing required columns: " + ", ".join(missing))


def _group_applications(df: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    """Group CSV rows into individual applications by application_id or row."""
    working = df.copy()
    if "application_id" not in working.columns:
        working["application_id"] = [f"APP-{idx + 1:04d}" for idx in range(len(working))]
    else:
        working["application_id"] = working["application_id"].fillna("").astype(str).str.strip()
        empty_mask = working["application_id"] == ""
        if empty_mask.any():
            working.loc[empty_mask, "application_id"] = [
                f"APP-ROW-{idx + 1:04d}" for idx in working.index[empty_mask]
            ]

    grouped: list[tuple[str, pd.DataFrame]] = []
    for app_id, group in working.groupby("application_id", sort=False):
        grouped.append((str(app_id), group))
    return grouped


def evaluate_batch_dataframe(
    df: pd.DataFrame,
    rules: RuleConfig | dict[str, Any] | None = None,
) -> pd.DataFrame:
    """
    Evaluate a batch DataFrame of applicant expense rows via `validate_application`.

    Multiple rows sharing the same `application_id` are combined into a single
    application with multiple itemized expenses.
    """
    validate_csv_columns(df)
    if df.empty:
        return pd.DataFrame(
            columns=[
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
                "reasons_list",
            ]
        )

    active_rules = _coerce_rules(rules)
    records: list[dict[str, Any]] = []
    for app_id, group in _group_applications(df):
        first_row = group.iloc[0]
        expenses = []
        for raw_date, raw_desc, raw_amount in zip(
            group["expense_date"],
            group["expense_description"],
            group["expense_amount"],
            strict=True,
        ):
            exp_date_str = str(raw_date).strip()
            # Validate ISO date format up front for clearer error messages
            exp_date = _parse_iso_date(exp_date_str)
            if exp_date is None:
                raise ValueError(
                    f"Invalid expense_date '{exp_date_str}' for {app_id}. Expected YYYY-MM-DD."
                )
            expenses.append(
                {
                    "description": str(raw_desc).strip(),
                    "amount": float(raw_amount),
                    "date": exp_date,
                }
            )

        payload = {
            "business_name": str(first_row["business_name"]).strip(),
            "nys_registered_business": parse_bool(first_row["nys_registered_business"]),
            "fte_count": int(float(first_row["fte_count"])),
            "gross_receipts": float(first_row["gross_receipts"]),
            "expenses": expenses,
        }
        result = validate_application(payload, rules=active_rules)
        county = str(first_row["county"]).strip()
        region = resolve_region(county, first_row.get("region"))
        total_submitted = sum(item["amount"] for item in expenses)

        records.append(
            {
                "application_id": app_id,
                "business_name": payload["business_name"],
                "county": county,
                "region": region,
                "nys_registered_business": payload["nys_registered_business"],
                "fte_count": payload["fte_count"],
                "gross_receipts": payload["gross_receipts"],
                "expense_count": len(expenses),
                "total_submitted_expenses": total_submitted,
                "status": result["status"],
                "calculated_eligible_expenses": result["calculated_eligible_expenses"],
                "reason_codes": " | ".join(result["reasons"]),
                "reasons_list": result["reasons"],
            }
        )

    return pd.DataFrame(records)


def summarize_by_county(results_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate evaluated applications by NY county and compliance status."""
    if results_df.empty:
        return pd.DataFrame(
            columns=[
                "county",
                "region",
                "total_applications",
                "Approved",
                "Manual Review",
                "Denied",
                "approval_rate_pct",
                "total_eligible_expenses",
            ]
        )

    status_counts = results_df.pivot_table(
        index=["county", "region"],
        columns="status",
        values="application_id",
        aggfunc="count",
        fill_value=0,
    ).reset_index()
    for status in STATUS_ORDER:
        if status not in status_counts.columns:
            status_counts[status] = 0

    totals = results_df.groupby(["county", "region"], as_index=False).agg(
        total_applications=("application_id", "count"),
        total_eligible_expenses=("calculated_eligible_expenses", "sum"),
    )
    summary = totals.merge(status_counts, on=["county", "region"], how="left")
    summary["approval_rate_pct"] = (
        summary["Approved"] / summary["total_applications"] * 100.0
    ).round(1)

    return (
        summary[
            [
                "county",
                "region",
                "total_applications",
                "Approved",
                "Manual Review",
                "Denied",
                "approval_rate_pct",
                "total_eligible_expenses",
            ]
        ]
        .sort_values(by=["total_eligible_expenses", "total_applications"], ascending=False)
        .reset_index(drop=True)
    )


def summarize_by_region(results_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate evaluated applications by NY ESD economic development region."""
    if results_df.empty:
        return pd.DataFrame(
            columns=[
                "region",
                "total_applications",
                "Approved",
                "Manual Review",
                "Denied",
                "approval_rate_pct",
                "total_eligible_expenses",
            ]
        )

    status_counts = results_df.pivot_table(
        index="region",
        columns="status",
        values="application_id",
        aggfunc="count",
        fill_value=0,
    ).reset_index()
    for status in STATUS_ORDER:
        if status not in status_counts.columns:
            status_counts[status] = 0

    totals = results_df.groupby("region", as_index=False).agg(
        total_applications=("application_id", "count"),
        total_eligible_expenses=("calculated_eligible_expenses", "sum"),
    )
    summary = totals.merge(status_counts, on="region", how="left")
    summary["approval_rate_pct"] = (
        summary["Approved"] / summary["total_applications"] * 100.0
    ).round(1)

    return (
        summary[
            [
                "region",
                "total_applications",
                "Approved",
                "Manual Review",
                "Denied",
                "approval_rate_pct",
                "total_eligible_expenses",
            ]
        ]
        .sort_values(by=["total_eligible_expenses", "total_applications"], ascending=False)
        .reset_index(drop=True)
    )


def build_audit_report_csv(results_df: pd.DataFrame) -> str:
    """Serialize evaluated compliance results to a downloadable CSV string."""
    export_columns = [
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
    available = [col for col in export_columns if col in results_df.columns]
    export_df = results_df[available].copy()
    for col in export_df.columns:
        if pd.api.types.is_object_dtype(export_df[col]) or pd.api.types.is_string_dtype(
            export_df[col]
        ):
            export_df[col] = export_df[col].map(sanitize_csv_cell)
    # Quote embedded line-control characters consistently across pandas/Python
    # versions instead of relying on the platform CSV dialect.
    return export_df.to_csv(index=False, lineterminator="\r\n")


def build_audit_report_json(results_df: pd.DataFrame) -> str:
    """Serialize evaluated compliance results to a structured JSON audit report."""
    status_counts = results_df["status"].value_counts().to_dict() if not results_df.empty else {}
    total_eligible = (
        float(results_df["calculated_eligible_expenses"].sum()) if not results_df.empty else 0.0
    )

    applications: list[dict[str, Any]] = []
    for _, row in results_df.iterrows():
        applications.append(
            {
                "application_id": row["application_id"],
                "business_name": row["business_name"],
                "county": row["county"],
                "region": row["region"],
                "nys_registered_business": bool(row["nys_registered_business"]),
                "fte_count": int(row["fte_count"]),
                "gross_receipts": float(row["gross_receipts"]),
                "expense_count": int(row["expense_count"]),
                "total_submitted_expenses": float(row["total_submitted_expenses"]),
                "status": row["status"],
                "calculated_eligible_expenses": float(row["calculated_eligible_expenses"]),
                "reason_codes": list(row["reasons_list"]),
            }
        )
    applications: List[Dict[str, Any]] = []
    if not results_df.empty:
        for (
            application_id,
            business_name,
            county,
            region,
            nys_registered_business,
            fte_count,
            gross_receipts,
            expense_count,
            total_submitted_expenses,
            status,
            calculated_eligible_expenses,
            reasons_list,
        ) in zip(
            results_df["application_id"],
            results_df["business_name"],
            results_df["county"],
            results_df["region"],
            results_df["nys_registered_business"],
            results_df["fte_count"],
            results_df["gross_receipts"],
            results_df["expense_count"],
            results_df["total_submitted_expenses"],
            results_df["status"],
            results_df["calculated_eligible_expenses"],
            results_df["reasons_list"],
            strict=True,
        ):
            applications.append(
                {
                    "application_id": application_id,
                    "business_name": business_name,
                    "county": county,
                    "region": region,
                    "nys_registered_business": bool(nys_registered_business),
                    "fte_count": int(fte_count),
                    "gross_receipts": float(gross_receipts),
                    "expense_count": int(expense_count),
                    "total_submitted_expenses": float(total_submitted_expenses),
                    "status": status,
                    "calculated_eligible_expenses": float(calculated_eligible_expenses),
                    "reason_codes": list(reasons_list),
                }
            )

    payload = {
        "report_generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "program": "NY ESD COVID-19 Capital Costs Tax Credit Program",
        "statutory_parameters": {
            "program_start_date": PROGRAM_START_DATE.isoformat(),
            "program_end_date": PROGRAM_END_DATE.isoformat(),
            "max_full_time_employees": MAX_FULL_TIME_EMPLOYEES,
            "max_gross_receipts": MAX_GROSS_RECEIPTS,
            "min_qualifying_expense": MIN_QUALIFYING_EXPENSE,
        },
        "summary": {
            "total_applications": len(applications),
            "status_breakdown": status_counts,
            "total_eligible_expenses": round(total_eligible, 2),
        },
        "applications": applications,
    }
    return json.dumps(payload, indent=2)
