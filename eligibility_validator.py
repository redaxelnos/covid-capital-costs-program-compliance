"""
COVID-19 Capital Costs Tax Credit - Eligibility Validation Engine (Simulated)
Author: Alexander Morrison

Description:
This script simulates the compliance logic used on the SaaS backend to screen
initial applications based on statutory requirements (e.g., NY ESD guidelines).
It validates business size, revenue caps, and qualifying expense dates.
"""

import argparse
import datetime
import json
from pathlib import Path

# --- Program Statutory Parameters (Configurable based on legislative changes) ---
PROGRAM_START_DATE = datetime.date(2021, 1, 1)
PROGRAM_END_DATE = datetime.date(2022, 12, 31)
MAX_FULL_TIME_EMPLOYEES = 100
MAX_GROSS_RECEIPTS = 2500000.00  # $2.5 Million
MIN_QUALIFYING_EXPENSE = 2000.00

DEFAULT_SAMPLE_INPUT = Path(__file__).resolve().parent / "data" / "sample_applications.json"
STATUS_ORDER = ("Approved", "Manual Review", "Denied")


def validate_application(applicant_data):
    """
    Evaluates applicant data against program compliance rules.

    Args:
        applicant_data (dict): JSON payload from the SaaS application intake form.

    Returns:
        dict: Status ('Approved', 'Denied', 'Manual Review') and reason codes.
    """
    reasons = []
    status = "Approved"

    # 1. Check Business Size (Employee Count)
    if applicant_data.get("fte_count", 0) > MAX_FULL_TIME_EMPLOYEES:
        status = "Denied"
        reasons.append(f"Exceeds maximum FTE limit of {MAX_FULL_TIME_EMPLOYEES}.")

    # 2. Check Gross Receipts Limit
    if applicant_data.get("gross_receipts", 0.0) > MAX_GROSS_RECEIPTS:
        status = "Denied"
        reasons.append(f"Exceeds gross receipts limit of ${MAX_GROSS_RECEIPTS:,.2f}.")

    # 3. Check Qualifying Expenses
    total_expenses = sum(item["amount"] for item in applicant_data.get("expenses", []))
    if total_expenses < MIN_QUALIFYING_EXPENSE:
        status = "Denied"
        reasons.append(
            f"Total qualifying expenses (${total_expenses:,.2f}) are below the "
            f"${MIN_QUALIFYING_EXPENSE:,.2f} minimum."
        )

    # 4. Check Expense Date Range Compliance
    for expense in applicant_data.get("expenses", []):
        exp_date = datetime.datetime.strptime(expense["date"], "%Y-%m-%d").date()
        if not (PROGRAM_START_DATE <= exp_date <= PROGRAM_END_DATE):
            status = "Manual Review"
            reasons.append(
                f"Expense '{expense['description']}' dated {exp_date} is outside the statutory timeframe."
            )

    # 5. Require NYS Business Registration (State Compliance)
    if not applicant_data.get("nys_registered_business", False):
        status = "Denied"
        reasons.append("Applicant must be a registered business operating in New York State.")

    return {
        "status": status,
        "reasons": reasons,
        "calculated_eligible_expenses": total_expenses if status != "Denied" else 0.0,
    }


def load_applications(input_path):
    """Load one or more applicant records from a JSON file."""
    path = Path(input_path)
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    if isinstance(payload, dict):
        return [payload]
    if isinstance(payload, list) and all(isinstance(item, dict) for item in payload):
        return payload
    raise ValueError("Input JSON must be an applicant object or a list of applicant objects.")


def evaluate_batch(applications):
    """Evaluate a sequence of applicant payloads and aggregate summary metrics."""
    status_counts = dict.fromkeys(STATUS_ORDER, 0)
    results = []
    total_eligible_expenses = 0.0

    for index, applicant in enumerate(applications, start=1):
        evaluation = validate_application(applicant)
        status = evaluation["status"]
        status_counts[status] = status_counts.get(status, 0) + 1
        total_eligible_expenses += evaluation["calculated_eligible_expenses"]

        results.append(
            {
                "application_id": applicant.get("application_id", f"APP-{index:03d}"),
                "business_name": applicant.get("business_name", "Unnamed Applicant"),
                "status": status,
                "calculated_eligible_expenses": evaluation["calculated_eligible_expenses"],
                "reasons": evaluation["reasons"],
            }
        )

    return {
        "total_applications": len(results),
        "status_counts": status_counts,
        "total_eligible_expenses": total_eligible_expenses,
        "results": results,
    }


def _format_reasons(reasons):
    """Format a list of reason strings for single-line table or text display."""
    if not reasons:
        return "None"
    return "; ".join(reason.replace("|", "\\|") for reason in reasons)


def format_report_text(batch_summary):
    """Format a batch compliance summary as readable plain text."""
    lines = [
        "COVID-19 Capital Costs Tax Credit - Batch Compliance Summary",
        "=" * 60,
        f"Total Applications Evaluated: {batch_summary['total_applications']}",
    ]
    lines.extend(
        f"  {status}: {batch_summary['status_counts'].get(status, 0)}" for status in STATUS_ORDER
    )
    lines.append(f"Total Eligible Capital Costs: ${batch_summary['total_eligible_expenses']:,.2f}")
    lines.append("")
    lines.append("Application Results:")
    lines.append("-" * 60)

    for item in batch_summary["results"]:
        lines.append(f"[{item['application_id']}] {item['business_name']}")
        lines.append(f"  Compliance Status: {item['status']}")
        lines.append(f"  Eligible Capital Costs: ${item['calculated_eligible_expenses']:,.2f}")
        if item["reasons"]:
            lines.append("  Notices:")
            lines.extend(f"   - {reason}" for reason in item["reasons"])
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def format_report_markdown(batch_summary):
    """Format a batch compliance summary as deterministic Markdown."""
    counts = batch_summary["status_counts"]
    lines = [
        "# COVID-19 Capital Costs Tax Credit - Batch Compliance Summary",
        "",
        "## Summary Metrics",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Total Applications Evaluated | {batch_summary['total_applications']} |",
        f"| Approved | {counts.get('Approved', 0)} |",
        f"| Manual Review | {counts.get('Manual Review', 0)} |",
        f"| Denied | {counts.get('Denied', 0)} |",
        f"| Total Eligible Capital Costs | ${batch_summary['total_eligible_expenses']:,.2f} |",
        "",
        "## Application Results",
        "",
        "| Application ID | Business Name | Status | Eligible Capital Costs | Notices |",
        "| --- | --- | --- | ---: | --- |",
    ]

    for item in batch_summary["results"]:
        business_name = item["business_name"].replace("|", "\\|")
        eligible_str = f"${item['calculated_eligible_expenses']:,.2f}"
        reasons_str = _format_reasons(item["reasons"])
        lines.append(
            f"| {item['application_id']} | {business_name} | {item['status']} | "
            f"{eligible_str} | {reasons_str} |"
        )

    return "\n".join(lines) + "\n"


def format_report(batch_summary, output_format="text"):
    """Format a batch compliance summary in the requested output format."""
    if output_format == "text":
        return format_report_text(batch_summary)
    if output_format == "markdown":
        return format_report_markdown(batch_summary)
    if output_format == "json":
        return json.dumps(batch_summary, indent=2) + "\n"
    raise ValueError(f"Unsupported output format: {output_format}")


def build_parser():
    """Construct the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate synthetic COVID-19 Capital Costs Tax Credit applications "
            "against NY ESD statutory eligibility rules."
        )
    )
    parser.add_argument(
        "--input",
        default=str(DEFAULT_SAMPLE_INPUT),
        help="Path to JSON file containing applicant records (default: data/sample_applications.json).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "markdown", "json"),
        default="text",
        help="Output report format (default: text).",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional file path to write the generated compliance report.",
    )
    return parser


def main(argv=None):
    """CLI entry point for batch compliance evaluation."""
    parser = build_parser()
    args = parser.parse_args(argv)

    applications = load_applications(args.input)
    batch_summary = evaluate_batch(applications)
    report = format_report(batch_summary, output_format=args.format)

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report, encoding="utf-8")
    else:
        print(report, end="")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
