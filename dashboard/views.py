from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count
from django.shortcuts import redirect
from django.urls import reverse
from django.views.generic import RedirectView, TemplateView

from accounts.models import CustomUser
from claims.models import Claim
from items.models import ItemReport
from notifications.models import Notification
from .mixins import RoleRequiredMixin

Role = CustomUser.Role
LOST = ItemReport.ReportType.LOST
FOUND = ItemReport.ReportType.FOUND

ROLE_HOME = {
    Role.STUDENT: "student_dashboard",
    Role.STAFF: "staff_dashboard",
    Role.ADMIN: "admin_dashboard",
}


class LandingView(TemplateView):
    """Public landing page. Logged-in users go straight to their dashboard."""
    template_name = "landing.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard")
        return super().dispatch(request, *args, **kwargs)


class DashboardRedirectView(LoginRequiredMixin, RedirectView):
    """Sends each logged-in user to the dashboard for their role."""
    permanent = False

    def get_redirect_url(self, *args, **kwargs):
        return reverse(ROLE_HOME[self.request.user.role])


class MemberDashboardView(RoleRequiredMixin, TemplateView):
    """Shared by Student and Staff: shows the user's OWN lost and found reports."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        mine = ItemReport.objects.filter(user=self.request.user)
        context["my_lost_count"] = mine.filter(report_type=LOST).count()
        context["my_found_count"] = mine.filter(report_type=FOUND).count()
        context["my_open_count"] = mine.filter(status=ItemReport.Status.OPEN).count()
        context["recent_reports"] = mine.select_related("category", "location")[:5]
        my_claims = Claim.objects.filter(claimant=self.request.user)
        context["my_claims_count"] = my_claims.count()
        context["my_open_claims"] = my_claims.filter(
            status__in=[Claim.Status.PENDING, Claim.Status.VERIFIED]).count()
        counts = dict(my_claims.order_by().values_list("status").annotate(n=Count("id")))
        context["my_claim_cards"] = [
            {"value": value, "label": label, "count": counts.get(value, 0)}
            for value, label in Claim.Status.choices]
        context["my_recent_claims"] = my_claims.select_related("item_report")[:5]
        context["recent_notifications"] = Notification.objects.filter(
            user=self.request.user)[:5]
        return context


class StudentDashboardView(MemberDashboardView):
    template_name = "dashboard/student.html"
    allowed_roles = [Role.STUDENT]


class StaffDashboardView(MemberDashboardView):
    template_name = "dashboard/staff.html"
    allowed_roles = [Role.STAFF]


class AdminDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/admin.html"
    allowed_roles = [Role.ADMIN]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        users = CustomUser.objects
        reports = ItemReport.objects
        lost = reports.filter(report_type=LOST)
        found = reports.filter(report_type=FOUND)
        context["total_users"] = users.count()
        context["student_count"] = users.filter(role=Role.STUDENT).count()
        context["staff_count"] = users.filter(role=Role.STAFF).count()
        context["total_lost"] = lost.count()
        context["open_lost"] = lost.filter(status=ItemReport.Status.OPEN).count()
        context["total_found"] = found.count()
        context["open_found"] = found.filter(status=ItemReport.Status.OPEN).count()
        context["total_returned"] = reports.filter(
            status=ItemReport.Status.RETURNED).count()
        context["recent_reports"] = reports.select_related("category", "location", "user")[:5]
        claims = Claim.objects.all()
        context["total_claims"] = claims.count()
        context["pending_review"] = claims.filter(
            status=Claim.Status.PENDING).count()
        context["open_claims"] = claims.filter(
            status__in=[Claim.Status.PENDING, Claim.Status.VERIFIED]).count()
        context["recent_notifications"] = Notification.objects.filter(
            user=self.request.user)[:5]
        return context