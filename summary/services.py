"""Builds the numbers for the admin summary report from item reports."""
import csv

from django.db.models import Count, F, Q
from django.db.models.functions import TruncMonth

from items.models import ItemReport

LOST = ItemReport.ReportType.LOST
FOUND = ItemReport.ReportType.FOUND
RETURNED = ItemReport.Status.RETURNED

COUNTS = {
    "lost": Count("id", filter=Q(report_type=LOST)),
    "found": Count("id", filter=Q(report_type=FOUND)),
    "returned": Count("id", filter=Q(status=RETURNED)),
    "total": Count("id"),
}


def filtered_reports(cleaned):
    """Item reports that match the filter form's cleaned data."""
    reports = ItemReport.objects.all()
    if cleaned.get("date_from"):
        reports = reports.filter(item_date__gte=cleaned["date_from"])
    if cleaned.get("date_to"):
        reports = reports.filter(item_date__lte=cleaned["date_to"])
    if cleaned.get("category"):
        reports = reports.filter(category=cleaned["category"])
    if cleaned.get("location"):
        reports = reports.filter(location=cleaned["location"])
    return reports


def _with_bars(rows):
    """Add a 0-100 bar width to each row, relative to the biggest total."""
    biggest = max((row["total"] for row in rows), default=0)
    for row in rows:
        row["pct"] = round(row["total"] * 100 / biggest) if biggest else 0
    return rows


def build_report(cleaned):
    reports = filtered_reports(cleaned)
    group = cleaned.get("group") or "month"

    by_category = _with_bars(list(
        reports.values(label=F("category__name"))
        .annotate(**COUNTS).order_by("label")))
    by_location = _with_bars(list(
        reports.values(label=F("location__name"))
        .annotate(**COUNTS).order_by("label")))

    if group == "day":
        by_date = list(
            reports.values(label=F("item_date"))
            .annotate(**COUNTS).order_by("label"))
    else:
        by_date = list(
            reports.annotate(period=TruncMonth("item_date"))
            .values(label=F("period"))
            .annotate(**COUNTS).order_by("label"))
    by_date = _with_bars(by_date)

    totals = reports.aggregate(**COUNTS)
    return {
        "totals": totals,
        "by_category": by_category,
        "by_location": by_location,
        "by_date": by_date,
        "group": group,
        "date_format": "M d, Y" if group == "day" else "F Y",
    }


def _safe_cell(value):
    """Stop spreadsheet programs treating a text cell as a formula."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def write_csv(response, table, report):
    """Write one of the report tables to a CSV response."""
    rows = report[f"by_{table}"]
    heading = {"category": "Category", "location": "Place",
               "date": "Month" if report["group"] == "month" else "Date"}[table]
    writer = csv.writer(response)
    writer.writerow([heading, "Lost", "Found", "Returned", "Total"])
    for row in rows:
        label = row["label"]
        if table == "date":
            label = label.strftime("%Y-%m" if report["group"] == "month" else "%Y-%m-%d")
        writer.writerow([_safe_cell(label), row["lost"], row["found"],
                         row["returned"], row["total"]])
    totals = report["totals"]
    writer.writerow(["Total", totals["lost"], totals["found"],
                     totals["returned"], totals["total"]])
    return response