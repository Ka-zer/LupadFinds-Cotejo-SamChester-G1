from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import models
from django.views.generic import DetailView, ListView

from accounts.models import CustomUser
from claims.models import Claim
from .models import ItemReport
from .search_forms import ItemSearchForm

Role = CustomUser.Role


class ItemSearchView(LoginRequiredMixin, ListView):
    """Search and filter OPEN reports from every user."""
    template_name = "items/search.html"
    context_object_name = "reports"
    paginate_by = 10

    def get_queryset(self):
        reports = (ItemReport.objects
                   .filter(status=ItemReport.Status.OPEN)
                   .select_related("category", "location", "user"))
        self.form = ItemSearchForm(self.request.GET)
        if not self.form.is_valid():
            return reports.none()                       # invalid filters: show errors only

        data = self.form.cleaned_data
        if data["q"]:
            reports = reports.filter(
                models.Q(item_name__icontains=data["q"]) |
                models.Q(description__icontains=data["q"]))
        if data["report_type"]:
            reports = reports.filter(report_type=data["report_type"])
        if data["category"]:
            reports = reports.filter(category=data["category"])
        if data["location"]:
            reports = reports.filter(location=data["location"])
        if data["date_from"]:
            reports = reports.filter(item_date__gte=data["date_from"])
        if data["date_to"]:
            reports = reports.filter(item_date__lte=data["date_to"])
        return reports

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        context["form"] = self.form
        context["querystring"] = params.urlencode()      # keeps filters when paging
        context["has_filters"] = any(params.values())
        return context


class ItemDetailView(LoginRequiredMixin, DetailView):
    """View-only page for any open report. Never shows questions or right answers."""
    template_name = "items/item_detail.html"
    context_object_name = "report"

    def get_queryset(self):
        reports = ItemReport.objects.select_related("category", "location", "user")
        if self.request.user.role == Role.ADMIN:
            return reports
        # Others see open reports, plus the user's own reports in any status
        return reports.filter(
            models.Q(status=ItemReport.Status.OPEN) | models.Q(user=self.request.user))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        report = self.object
        user = self.request.user
        is_lost = report.report_type == ItemReport.ReportType.LOST
        context["can_manage_lost"] = is_lost and (
            report.user_id == user.id or user.role == Role.ADMIN)
        if not is_lost:
            existing = Claim.objects.filter(
                item_report=report, claimant=user).first()
            context["existing_claim"] = existing
            context["can_claim"] = (
                report.status == ItemReport.Status.OPEN
                and report.user_id != user.id
                and existing is None
                and report.verification_questions.exists())
        return context