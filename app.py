"""
NY ESD COVID-19 Capital Costs Tax Credit Program - Interactive Compliance Simulator.

Run locally with:
    streamlit run app.py
"""

import datetime
import hashlib
import io
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd
import plotly.express as px
import streamlit as st

from batch_evaluator import (
    NY_COUNTY_TO_REGION,
    STATUS_ORDER,
    build_audit_report_csv,
    build_audit_report_json,
    evaluate_batch_dataframe,
    resolve_region,
    summarize_by_county,
    summarize_by_region,
)
from eligibility_validator import (
    MAX_FULL_TIME_EMPLOYEES,
    MAX_GROSS_RECEIPTS,
    MIN_QUALIFYING_EXPENSE,
    PROGRAM_END_DATE,
    PROGRAM_START_DATE,
    validate_application,
)

SAMPLE_DATA_PATH = Path(__file__).resolve().parent / "data" / "sample_applications.csv"
EXPORT_CACHE_SESSION_KEY = "batch_audit_export_cache"
EXPENSE_ROWS_SESSION_KEY = "single_expense_rows"
EXPENSE_NEXT_ID_SESSION_KEY = "single_expense_next_id"
MAX_UPLOAD_CSV_BYTES = 5 * 1024 * 1024  # 5 MiB
MAX_UPLOAD_CSV_ROWS = 10_000
BATCH_CACHE_MAX_ENTRIES = 16
BATCH_CACHE_TTL_SECONDS = 600

STATUS_COLORS = {
    "Approved": "#2E7D32",
    "Manual Review": "#C45100",
    "Denied": "#D32F2F",
}

STATUS_PATTERN_SEQUENCE = ["", "/", "x"]
STATUS_PATTERNS = {
    "Approved": "",
    "Manual Review": "/",
    "Denied": "x",
}

REGIONAL_APPROVAL_COLOR_SCALE = [
    "#267D88",
    "#1E687B",
    "#17546D",
    "#10405E",
    "#0A2D4D",
]


def configure_page() -> None:
    """Configure Streamlit page metadata and sidebar statutory reference."""
    st.set_page_config(
        page_title="NY ESD COVID-19 Capital Costs Compliance Simulator",
        page_icon="🏛️",
        layout="wide",
    )
    st.title("NY ESD COVID-19 Capital Costs Tax Credit Simulator")
    st.caption(
        "Interactive statutory eligibility validator, NY county distribution analytics, "
        "and audit report generator (synthetic demonstration data)."
    )

    with st.sidebar:
        st.header("Statutory Parameters")
        st.markdown(
            f"- **Program Window:** `{PROGRAM_START_DATE.isoformat()}` to "
            f"`{PROGRAM_END_DATE.isoformat()}`\n"
            f"- **Max Full-Time Employees:** `{MAX_FULL_TIME_EMPLOYEES}` FTE\n"
            f"- **Max Gross Receipts:** `${MAX_GROSS_RECEIPTS:,.2f}`\n"
            f"- **Min Qualifying Expenses:** `${MIN_QUALIFYING_EXPENSE:,.2f}`\n"
            "- **State Registration:** Required (NYS)"
        )
        st.divider()
        st.info(
            "All bundled data is synthetic and anonymized for portfolio demonstration. "
            "No proprietary client records or real applicant PII are included."
        )


def _default_expenses_df() -> pd.DataFrame:
    """Return initial sample itemized expenses for the single-applicant form."""
    return pd.DataFrame(
        [
            {
                "description": "HVAC Air Purifier Installation",
                "amount": 3500.00,
                "date": datetime.date(2021, 8, 15),
            },
            {
                "description": "Outdoor Dining Structural Setup",
                "amount": 5000.00,
                "date": datetime.date(2021, 4, 10),
            },
        ]
    )


def _ensure_expense_rows_state() -> List[Dict[str, Any]]:
    """Initialize and return session-state expense rows with stable monotonic IDs."""
    if EXPENSE_ROWS_SESSION_KEY not in st.session_state:
        default_records = _default_expenses_df().to_dict(orient="records")
        st.session_state[EXPENSE_ROWS_SESSION_KEY] = [
            {
                "id": idx + 1,
                "description": str(record["description"]),
                "amount": float(record["amount"]),
                "date": record["date"],
            }
            for idx, record in enumerate(default_records)
        ]
        st.session_state[EXPENSE_NEXT_ID_SESSION_KEY] = len(default_records) + 1
    elif EXPENSE_NEXT_ID_SESSION_KEY not in st.session_state:
        existing_rows = st.session_state[EXPENSE_ROWS_SESSION_KEY]
        st.session_state[EXPENSE_NEXT_ID_SESSION_KEY] = (
            max((int(row["id"]) for row in existing_rows), default=0) + 1
        )
    return st.session_state[EXPENSE_ROWS_SESSION_KEY]


def _add_expense_row() -> None:
    """Append a new blank expense row with the next monotonic integer ID."""
    rows = _ensure_expense_rows_state()
    next_id = int(st.session_state[EXPENSE_NEXT_ID_SESSION_KEY])
    st.session_state[EXPENSE_NEXT_ID_SESSION_KEY] = next_id + 1
    rows.append(
        {
            "id": next_id,
            "description": "",
            "amount": None,
            "date": PROGRAM_START_DATE,
        }
    )


def _remove_expense_row(row_id: int) -> None:
    """Remove the expense row matching row_id and clean up its widget keys."""
    rows = _ensure_expense_rows_state()
    st.session_state[EXPENSE_ROWS_SESSION_KEY] = [row for row in rows if row["id"] != row_id]
    for prefix in ("expense_description_", "expense_amount_", "expense_date_"):
        st.session_state.pop(f"{prefix}{row_id}", None)


def _render_expense_rows_editor() -> pd.DataFrame:
    """Render keyboard-operable native expense inputs and return a DataFrame of rows."""
    st.subheader("Itemized Qualifying Capital Expenses")
    st.markdown(
        f"Amount and date are required for each expense. Enter dates in `YYYY-MM-DD` format "
        f"within the qualifying window (`{PROGRAM_START_DATE.isoformat()}` to "
        f"`{PROGRAM_END_DATE.isoformat()}`). Total qualifying expenses must be at least "
        f"`${MIN_QUALIFYING_EXPENSE:,.2f}`."
    )

    rows = _ensure_expense_rows_state()
    collected_rows: List[Dict[str, Any]] = []

    if not rows:
        st.info("No itemized expenses added. Use 'Add expense' below to add a row.")

    for position, row in enumerate(rows, start=1):
        row_id = row["id"]
        desc_col, amt_col, date_col, action_col = st.columns([3, 2, 2, 1.5])
        description = desc_col.text_input(
            f"Expense {position} description",
            value=row["description"],
            key=f"expense_description_{row_id}",
            placeholder="e.g., HVAC Air Purifier Installation",
        )
        amount = amt_col.number_input(
            f"Expense {position} amount ($)",
            min_value=0.0,
            value=row["amount"],
            step=100.0,
            format="%.2f",
            key=f"expense_amount_{row_id}",
            placeholder="0.00",
        )
        expense_date = date_col.date_input(
            f"Expense {position} date (YYYY-MM-DD)",
            value=row["date"],
            format="YYYY-MM-DD",
            key=f"expense_date_{row_id}",
        )
        action_col.button(
            f"Remove expense {position}",
            key=f"remove_expense_{row_id}",
            on_click=_remove_expense_row,
            args=(row_id,),
            use_container_width=True,
        )

        row["description"] = description
        row["amount"] = amount
        row["date"] = expense_date
        collected_rows.append(
            {
                "description": description,
                "amount": amount,
                "date": expense_date,
            }
        )

    st.button("Add expense", key="add_expense_row", on_click=_add_expense_row)
    return pd.DataFrame(collected_rows, columns=["description", "amount", "date"])


def _extract_valid_expenses(edited_df: pd.DataFrame) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Convert editable expense table rows into validator payloads and warnings."""
    expenses: List[Dict[str, Any]] = []
    warnings: List[str] = []

    for idx, row in edited_df.iterrows():
        raw_desc = row.get("description")
        raw_amt = row.get("amount")
        raw_date = row.get("date")

        if pd.isna(raw_desc) and pd.isna(raw_amt) and pd.isna(raw_date):
            continue
        if pd.isna(raw_amt) or pd.isna(raw_date):
            warnings.append(
                f"Row {idx + 1} is incomplete and was skipped (amount and date are required)."
            )
            continue

        description = str(raw_desc).strip() if not pd.isna(raw_desc) else f"Expense #{idx + 1}"
        if isinstance(raw_date, (datetime.date, datetime.datetime, pd.Timestamp)):
            date_str = raw_date.strftime("%Y-%m-%d")
        else:
            date_str = str(raw_date).strip()

        try:
            datetime.datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            warnings.append(
                f"Row {idx + 1} has an invalid date '{date_str}' (expected YYYY-MM-DD)."
            )
            continue

        expenses.append(
            {
                "description": description or f"Expense #{idx + 1}",
                "amount": float(raw_amt),
                "date": date_str,
            }
        )

    return expenses, warnings


def _render_status_banner(status: str) -> None:
    """Display a semantic Streamlit alert banner for the compliance status."""
    if status == "Approved":
        st.success("Compliance Determination: **APPROVED** — Meets all statutory criteria.")
    elif status == "Manual Review":
        st.warning(
            "Compliance Determination: **MANUAL REVIEW** — Requires statutory exception review."
        )
    else:
        st.error("Compliance Determination: **DENIED** — Fails one or more statutory thresholds.")


def render_single_applicant_tab() -> None:
    """Render the interactive single-applicant eligibility check experience."""
    st.header("Single Applicant Eligibility Check")
    st.write(
        "Adjust business profile fields and itemized COVID-19 capital expenses below to "
        "evaluate NY ESD compliance rules in real time."
    )

    col_left, col_right = st.columns([1, 1])
    with col_left:
        business_name = st.text_input("Business Name", value="Main Street Cafe LLC")
        county = st.selectbox(
            "New York County",
            options=sorted(NY_COUNTY_TO_REGION.keys()),
            index=sorted(NY_COUNTY_TO_REGION.keys()).index("New York"),
        )
        nys_registered = st.checkbox("Registered Business Operating in New York State", value=True)
    with col_right:
        fte_count = st.number_input(
            "Full-Time Equivalent (FTE) Employees",
            min_value=0,
            max_value=500,
            value=12,
            step=1,
        )
        gross_receipts = st.number_input(
            "Annual Gross Receipts ($)",
            min_value=0.0,
            max_value=10000000.0,
            value=850000.0,
            step=25000.0,
            format="%.2f",
        )

    edited_expenses = _render_expense_rows_editor()

    expenses, parse_warnings = _extract_valid_expenses(edited_expenses)
    for warning_msg in parse_warnings:
        st.warning(warning_msg)

    payload = {
        "business_name": business_name.strip() or "Unnamed Applicant",
        "nys_registered_business": nys_registered,
        "fte_count": int(fte_count),
        "gross_receipts": float(gross_receipts),
        "expenses": expenses,
    }
    result = validate_application(payload)
    submitted_total = sum(item["amount"] for item in expenses)

    st.divider()
    _render_status_banner(result["status"])

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Compliance Status", result["status"])
    m2.metric("Eligible Capital Costs", f"${result['calculated_eligible_expenses']:,.2f}")
    m3.metric("Submitted Expenses", f"${submitted_total:,.2f}")
    m4.metric("Statutory Notices", len(result["reasons"]))

    st.subheader("Statutory Reason Codes / Notices")
    if result["reasons"]:
        for reason in result["reasons"]:
            st.markdown(f"- {reason}")
    else:
        st.write("None — all checks passed.")

    single_results_df = pd.DataFrame(
        [
            {
                "application_id": "SINGLE-0001",
                "business_name": payload["business_name"],
                "county": county,
                "region": resolve_region(county),
                "nys_registered_business": payload["nys_registered_business"],
                "fte_count": payload["fte_count"],
                "gross_receipts": payload["gross_receipts"],
                "expense_count": len(expenses),
                "total_submitted_expenses": submitted_total,
                "status": result["status"],
                "calculated_eligible_expenses": result["calculated_eligible_expenses"],
                "reason_codes": " | ".join(result["reasons"]),
                "reasons_list": result["reasons"],
            }
        ]
    )
    dl_col1, dl_col2 = st.columns(2)
    dl_col1.download_button(
        label="Download Single Audit Report (CSV)",
        data=build_audit_report_csv(single_results_df),
        file_name="single_applicant_audit_report.csv",
        mime="text/csv",
        use_container_width=True,
    )
    dl_col2.download_button(
        label="Download Single Audit Report (JSON)",
        data=build_audit_report_json(single_results_df),
        file_name="single_applicant_audit_report.json",
        mime="application/json",
        use_container_width=True,
    )


@st.cache_data
def _load_bundled_csv(file_path_str: str, mtime_ns: int) -> pd.DataFrame:
    """Load and cache the bundled CSV dataset keyed by file path and modification timestamp."""
    _ = mtime_ns
    return pd.read_csv(file_path_str)


@st.cache_data
def _read_file_bytes(file_path_str: str, mtime_ns: int) -> bytes:
    """Read and cache raw file bytes keyed by file path and modification timestamp."""
    _ = mtime_ns
    return Path(file_path_str).read_bytes()


@st.cache_data(max_entries=BATCH_CACHE_MAX_ENTRIES, ttl=BATCH_CACHE_TTL_SECONDS)
def _load_uploaded_csv(raw_bytes: bytes) -> pd.DataFrame:
    """Parse and cache an uploaded CSV file keyed by its raw bytes."""
    if len(raw_bytes) > MAX_UPLOAD_CSV_BYTES:
        max_mb = MAX_UPLOAD_CSV_BYTES // (1024 * 1024)
        raise ValueError(f"Uploaded CSV exceeds the {max_mb} MiB size limit.")
    df = pd.read_csv(
        io.BytesIO(raw_bytes),
        nrows=MAX_UPLOAD_CSV_ROWS + 1,
        encoding="utf-8-sig",
    )
    if len(df) > MAX_UPLOAD_CSV_ROWS:
        raise ValueError(f"Uploaded CSV exceeds the maximum allowed {MAX_UPLOAD_CSV_ROWS:,} rows.")
    return df


@st.cache_data(max_entries=BATCH_CACHE_MAX_ENTRIES, ttl=BATCH_CACHE_TTL_SECONDS)
def _cached_evaluate_batch(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Evaluate a batch DataFrame and cache the results for unchanged inputs."""
    return evaluate_batch_dataframe(raw_df)


@st.cache_data(max_entries=BATCH_CACHE_MAX_ENTRIES, ttl=BATCH_CACHE_TTL_SECONDS)
def _cached_summarize_by_county(results_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate evaluated batch results by NY county with caching."""
    return summarize_by_county(results_df)


@st.cache_data(max_entries=BATCH_CACHE_MAX_ENTRIES, ttl=BATCH_CACHE_TTL_SECONDS)
def _cached_summarize_by_region(results_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate evaluated batch results by NY ESD region with caching."""
    return summarize_by_region(results_df)


def _load_batch_input() -> Tuple[pd.DataFrame, Tuple[Any, ...]]:
    """Load either the bundled synthetic dataset or a user-uploaded CSV file."""
    data_source = st.radio(
        "Dataset Source",
        options=["Bundled Synthetic NY Dataset", "Upload Custom CSV"],
        horizontal=True,
        key="batch_data_source",
    )

    resolved_sample = SAMPLE_DATA_PATH.resolve()
    sample_mtime_ns = resolved_sample.stat().st_mtime_ns

    if data_source == "Bundled Synthetic NY Dataset":
        st.caption(
            f"Loaded bundled anonymized dataset from `{SAMPLE_DATA_PATH.name}` "
            "covering synthetic small businesses across all 10 NY ESD regions."
        )
        raw_df = _load_bundled_csv(str(resolved_sample), sample_mtime_ns)
        return raw_df, ("bundled", str(resolved_sample), sample_mtime_ns)

    sample_csv_bytes = _read_file_bytes(str(resolved_sample), sample_mtime_ns)
    st.download_button(
        label="Download Sample CSV Template",
        data=sample_csv_bytes,
        file_name="sample_applications_template.csv",
        mime="text/csv",
    )
    uploaded_file = st.file_uploader(
        "Upload applicant expenses CSV",
        type=["csv"],
        help=(
            "Required columns: business_name, county, nys_registered_business, "
            "fte_count, gross_receipts, expense_description, expense_amount, expense_date. "
            f"Max file size: {MAX_UPLOAD_CSV_BYTES // (1024 * 1024)} MiB; "
            f"max rows: {MAX_UPLOAD_CSV_ROWS:,}."
        ),
    )
    if uploaded_file is None:
        return pd.DataFrame(), ("uploaded", None, "")
    raw_bytes = uploaded_file.getvalue()
    if len(raw_bytes) > MAX_UPLOAD_CSV_BYTES:
        max_mb = MAX_UPLOAD_CSV_BYTES // (1024 * 1024)
        st.error(
            f"Uploaded CSV is too large ({len(raw_bytes) / (1024 * 1024):.1f} MiB). "
            f"Please upload a file smaller than {max_mb} MiB."
        )
        return pd.DataFrame(), ("uploaded", None, "")
    try:
        raw_df = _load_uploaded_csv(raw_bytes)
    except (
        pd.errors.ParserError,
        pd.errors.EmptyDataError,
        UnicodeDecodeError,
        ValueError,
    ) as exc:
        st.error(f"Could not read uploaded CSV: {exc}")
        return pd.DataFrame(), ("uploaded", None, "")
    digest = hashlib.sha256(raw_bytes).hexdigest()
    return raw_df, ("uploaded", uploaded_file.name, digest)


def _build_status_chart_summary(results_df: pd.DataFrame, county_summary: pd.DataFrame) -> str:
    """Build a concise text alternative summarizing applications by status and county."""
    if results_df.empty or county_summary.empty:
        return "Summary: No applications available to chart by county and compliance status."

    status_counts = results_df["status"].value_counts().to_dict()
    status_parts = [f"{status}: {int(status_counts.get(status, 0))}" for status in STATUS_ORDER]
    top_counties = county_summary.sort_values(
        by=["total_applications", "total_eligible_expenses", "county"],
        ascending=[False, False, True],
    ).head(3)
    top_county_text = ", ".join(
        f"{row['county']} ({int(row['total_applications'])})" for _, row in top_counties.iterrows()
    )
    return (
        f"Chart summary ({len(results_df)} applications across {len(county_summary)} counties): "
        f"{', '.join(status_parts)}. Top counties by volume: {top_county_text}."
    )


def _build_eligible_chart_summary(county_summary: pd.DataFrame) -> str:
    """Build a concise text alternative summarizing eligible capital costs by county."""
    if county_summary.empty:
        return "Summary: No eligible capital costs available to chart by county."

    total_eligible = float(county_summary["total_eligible_expenses"].sum())
    top_counties = county_summary.sort_values(
        by=["total_eligible_expenses", "total_applications", "county"],
        ascending=[False, False, True],
    ).head(3)
    top_text = ", ".join(
        f"{row['county']} ({row['region']}: ${float(row['total_eligible_expenses']):,.0f})"
        for _, row in top_counties.iterrows()
    )
    return (
        f"Chart summary: ${total_eligible:,.2f} total eligible capital costs across "
        f"{len(county_summary)} counties. Top counties: {top_text}."
    )


def _build_region_chart_summary(region_summary: pd.DataFrame) -> str:
    """Build a concise text alternative summarizing regional eligible costs and approval rates."""
    if region_summary.empty:
        return "Summary: No regional compliance data available to chart."

    top_region = region_summary.iloc[0]
    min_rate = float(region_summary["approval_rate_pct"].min())
    max_rate = float(region_summary["approval_rate_pct"].max())

    if len(region_summary) == 1 or min_rate == max_rate:
        rate_summary = f"Approval rate is {max_rate:.1f}% across all represented regions."
    else:
        highest_regions = region_summary.loc[
            region_summary["approval_rate_pct"] == max_rate, "region"
        ].tolist()
        lowest_regions = region_summary.loc[
            region_summary["approval_rate_pct"] == min_rate, "region"
        ].tolist()
        rate_summary = (
            f"Approval rates range from {min_rate:.1f}% ({', '.join(lowest_regions)}) "
            f"to {max_rate:.1f}% ({', '.join(highest_regions)})."
        )

    return (
        f"Chart summary ({len(region_summary)} NY ESD regions): Highest eligible capital costs in "
        f"{top_region['region']} (${float(top_region['total_eligible_expenses']):,.0f}, "
        f"{int(top_region['total_applications'])} apps, {float(top_region['approval_rate_pct']):.1f}% "
        f"approved). {rate_summary}"
    )


def _format_regional_summary_table(region_summary: pd.DataFrame) -> pd.DataFrame:
    """Format regional compliance metrics for rendering in a semantic HTML table."""
    display_df = pd.DataFrame(
        {
            "NY ESD Region": region_summary["region"],
            "Applications": region_summary["total_applications"].astype(int),
            "Approved": region_summary["Approved"].astype(int),
            "Manual Review": region_summary["Manual Review"].astype(int),
            "Denied": region_summary["Denied"].astype(int),
            "Approval Rate (%)": region_summary["approval_rate_pct"].map(lambda val: f"{val:.1f}%"),
            "Eligible Capital Costs": region_summary["total_eligible_expenses"].map(
                lambda val: f"${val:,.2f}"
            ),
        }
    )
    return display_df.set_index("NY ESD Region")


def _build_batch_figures(
    results_df: pd.DataFrame, county_summary: pd.DataFrame, region_summary: pd.DataFrame
) -> Tuple[Any, Any, Any]:
    """Construct accessible Plotly figures for county and regional compliance summaries."""
    status_by_county = (
        results_df.groupby(["county", "status"], as_index=False)
        .size()
        .rename(columns={"size": "applications"})
    )
    fig_status = px.bar(
        status_by_county,
        x="county",
        y="applications",
        color="status",
        pattern_shape="status",
        pattern_shape_sequence=STATUS_PATTERN_SEQUENCE,
        pattern_shape_map=STATUS_PATTERNS,
        text="applications",
        title="Applications by Compliance Status per NY County",
        labels={"county": "NY County", "applications": "Applications", "status": "Status"},
        category_orders={"status": STATUS_ORDER},
        color_discrete_map=STATUS_COLORS,
        barmode="stack",
    )
    fig_status.update_traces(
        offsetgroup=0,
        marker_line_color="#FFFFFF",
        marker_line_width=2,
        textposition="auto",
    )
    fig_status.update_layout(
        xaxis_tickangle=-40,
        yaxis_dtick=1,
        bargap=0.25,
        legend_title_text="Status",
        uniformtext_minsize=8,
        uniformtext_mode="hide",
        height=420,
    )

    fig_eligible = px.bar(
        county_summary,
        x="county",
        y="total_eligible_expenses",
        color="region",
        title="Total Eligible Capital Costs by NY County ($)",
        labels={
            "county": "NY County",
            "total_eligible_expenses": "Eligible Capital Costs ($)",
            "region": "NY ESD Region",
        },
        barmode="stack",
    )
    fig_eligible.update_traces(offsetgroup=0)
    fig_eligible.update_layout(
        xaxis_tickangle=-40,
        yaxis_tickprefix="$",
        yaxis_tickformat=",.0f",
        bargap=0.25,
        height=420,
    )

    fig_region = px.bar(
        region_summary,
        x="region",
        y="total_eligible_expenses",
        text="total_applications",
        color="approval_rate_pct",
        custom_data=["approval_rate_pct"],
        color_continuous_scale=REGIONAL_APPROVAL_COLOR_SCALE,
        title="Regional Distribution of Eligible Capital Costs & Approval Rate Across NY ESD Regions",
        labels={
            "region": "NY ESD Region",
            "total_eligible_expenses": "Eligible Capital Costs ($)",
            "approval_rate_pct": "Approval Rate (%)",
        },
    )
    fig_region.update_traces(
        texttemplate="%{text} apps (%{customdata[0]:.1f}%)",
        textposition="outside",
        cliponaxis=False,
        marker_line_color="#0F172A",
        marker_line_width=1,
    )
    fig_region.update_layout(
        xaxis_tickangle=-25,
        yaxis_tickprefix="$",
        yaxis_tickformat=",.0f",
        uniformtext_minsize=8,
        uniformtext_mode="hide",
        margin={"t": 70},
    )
    return fig_status, fig_eligible, fig_region


def _render_batch_charts(
    results_df: pd.DataFrame, county_summary: pd.DataFrame, region_summary: pd.DataFrame
) -> None:
    """Render interactive county-level and regional compliance summary charts."""
    fig_status, fig_eligible, fig_region = _build_batch_figures(
        results_df, county_summary, region_summary
    )

    chart_col1, chart_col2 = st.columns(2)
    chart_col1.plotly_chart(fig_status, use_container_width=True)
    chart_col1.caption(_build_status_chart_summary(results_df, county_summary))
    chart_col2.plotly_chart(fig_eligible, use_container_width=True)
    chart_col2.caption(_build_eligible_chart_summary(county_summary))

    st.plotly_chart(fig_region, use_container_width=True)
    st.caption(_build_region_chart_summary(region_summary))


def _render_batch_audit_export(
    filtered_df: pd.DataFrame,
    export_signature: Tuple[Any, ...],
) -> None:
    """Generate and cache batch CSV/JSON audit reports only on explicit user request."""
    cached_export = st.session_state.get(EXPORT_CACHE_SESSION_KEY)
    if not isinstance(cached_export, dict) or cached_export.get("signature") != export_signature:
        st.session_state.pop(EXPORT_CACHE_SESSION_KEY, None)
        cached_export = None

    if cached_export is None and st.button(
        "Prepare Audit Reports (CSV & JSON)",
        key="prepare_batch_audit_reports",
        use_container_width=True,
    ):
        cached_export = {
            "signature": export_signature,
            "csv": build_audit_report_csv(filtered_df).encode("utf-8"),
            "json": build_audit_report_json(filtered_df).encode("utf-8"),
        }
        st.session_state[EXPORT_CACHE_SESSION_KEY] = cached_export

    if cached_export is not None:
        dl1, dl2 = st.columns(2)
        dl1.download_button(
            label="Download Audit Report (CSV)",
            data=cached_export["csv"],
            file_name="compliance_audit_report.csv",
            mime="text/csv",
            use_container_width=True,
        )
        dl2.download_button(
            label="Download Audit Report (JSON)",
            data=cached_export["json"],
            file_name="compliance_audit_report.json",
            mime="application/json",
            use_container_width=True,
        )


def render_batch_analysis_tab() -> None:
    """Render batch CSV evaluation, county analytics, and audit report export."""
    st.header("Batch CSV Evaluation & NY County Analytics")

    raw_df, dataset_signature = _load_batch_input()
    if raw_df.empty:
        st.session_state.pop(EXPORT_CACHE_SESSION_KEY, None)
        st.info(
            "Upload a CSV file above or switch to the bundled synthetic dataset to view batch analytics."
        )
        return

    try:
        results_df = _cached_evaluate_batch(raw_df)
    except (ValueError, KeyError) as exc:
        st.error(f"Could not evaluate batch CSV: {exc}")
        return

    summary_input_df = results_df.drop(columns=["reasons_list"], errors="ignore")
    county_summary = _cached_summarize_by_county(summary_input_df)
    region_summary = _cached_summarize_by_region(summary_input_df)

    total_apps = len(results_df)
    approved_count = int((results_df["status"] == "Approved").sum())
    manual_count = int((results_df["status"] == "Manual Review").sum())
    denied_count = int((results_df["status"] == "Denied").sum())
    approval_rate = (approved_count / total_apps * 100.0) if total_apps else 0.0
    total_eligible = float(results_df["calculated_eligible_expenses"].sum())

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Total Applications", total_apps)
    k2.metric("Approved", approved_count, f"{approval_rate:.1f}%")
    k3.metric("Manual Review", manual_count)
    k4.metric("Denied", denied_count)
    k5.metric("Total Eligible Costs", f"${total_eligible:,.2f}")

    st.divider()
    _render_batch_charts(results_df, county_summary, region_summary)

    st.markdown("### Regional Compliance Summary")
    st.table(_format_regional_summary_table(region_summary))

    st.markdown("### County-Level Compliance Summary")
    st.subheader("County-Level Compliance Summary")
    st.dataframe(
        county_summary,
        use_container_width=True,
        hide_index=True,
        column_config={
            "county": "County",
            "region": "NY ESD Region",
            "total_applications": "Applications",
            "approval_rate_pct": st.column_config.NumberColumn(
                "Approval Rate (%)", format="%.1f%%"
            ),
            "total_eligible_expenses": st.column_config.NumberColumn(
                "Eligible Capital Costs", format="$%,.2f"
            ),
        },
    )

    st.subheader("Evaluated Applications & Audit Report Export")
    filter_col1, filter_col2 = st.columns(2)
    selected_statuses = filter_col1.multiselect(
        "Filter by Status", options=STATUS_ORDER, default=STATUS_ORDER
    )
    selected_counties = filter_col2.multiselect(
        "Filter by County",
        options=sorted(results_df["county"].unique().tolist()),
        default=[],
    )

    filtered_df = results_df[results_df["status"].isin(selected_statuses)]
    if selected_counties:
        filtered_df = filtered_df[filtered_df["county"].isin(selected_counties)]

    display_cols = [
        "application_id",
        "business_name",
        "county",
        "region",
        "fte_count",
        "gross_receipts",
        "total_submitted_expenses",
        "status",
        "calculated_eligible_expenses",
        "reason_codes",
    ]
    st.dataframe(
        filtered_df[display_cols],
        use_container_width=True,
        hide_index=True,
        column_config={
            "gross_receipts": st.column_config.NumberColumn("Gross Receipts", format="$%,.2f"),
            "total_submitted_expenses": st.column_config.NumberColumn(
                "Submitted Expenses", format="$%,.2f"
            ),
            "calculated_eligible_expenses": st.column_config.NumberColumn(
                "Eligible Costs", format="$%,.2f"
            ),
        },
    )

    export_signature = (
        dataset_signature,
        tuple(sorted(selected_statuses)),
        tuple(sorted(selected_counties)),
    )
    _render_batch_audit_export(filtered_df, export_signature)


def main() -> None:
    """Entry point for the Streamlit compliance simulator."""
    configure_page()
    tab_single, tab_batch = st.tabs(
        ["Single Applicant Evaluation", "Batch CSV Evaluation & County Analytics"]
    )
    with tab_single:
        render_single_applicant_tab()
    with tab_batch:
        render_batch_analysis_tab()


if __name__ == "__main__":
    main()
