import datetime

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.views.generic import View

from accounts.models import CustomUser
from dashboard.mixins import RoleRequiredMixin
from .forms import ReportFilterForm
from .services import build_report, write_csv

TABLES = ("category", "location", "date")


class AdminOnlyMixin(RoleRequiredMixin):
    """Only administrators may see summary reports. Others get a 403 page."""
    allowed_roles = [CustomUser.Role.ADMIN]


class SummaryReportView(AdminOnlyMixin, View):
    template_name = "summary/summary_report.html"

    def get(self, request):
        form = ReportFilterForm(request.GET or None)
        report = None
        if not form.is_bound or form.is_valid():
            cleaned = form.cleaned_data if form.is_bound else {"group": "month"}
            report = build_report(cleaned)
        filtered = form.is_bound and any(
            request.GET.get(key) for key in
            ("date_from", "date_to", "category", "location"))
        return render(request, self.template_name, {
            "form": form,
            "report": report,
            "is_filtered": filtered,
            "query_string": request.GET.urlencode(),
        })


class SummaryExportView(AdminOnlyMixin, View):
    """Download one report table as a CSV file, using the same filters."""

    def get(self, request, table):
        if table not in TABLES:
            raise Http404("Unknown report table.")
        form = ReportFilterForm(request.GET or None)
        if form.is_bound and not form.is_valid():
            messages.error(request, "Fix the filter errors before exporting.")
            return redirect("summary_report")
        cleaned = form.cleaned_data if form.is_bound else {"group": "month"}
        report = build_report(cleaned)

        filename = f"lupadfinds-summary-{table}-{datetime.date.today():%Y%m%d}.csv"
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return write_csv(response, table, report)