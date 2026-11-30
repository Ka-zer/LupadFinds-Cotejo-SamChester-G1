from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db import transaction
from django.db.models import Count
from django.shortcuts import redirect
from django.urls import reverse
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from accounts.models import CustomUser
from dashboard.mixins import RoleRequiredMixin
from .forms import FoundReportForm, LostReportForm, QuestionFormSet
from .models import ItemReport

Role = CustomUser.Role
LOST = ItemReport.ReportType.LOST
FOUND = ItemReport.ReportType.FOUND


class UserFormKwargsMixin:
    """Gives the form the current user so it can reject duplicate reports."""

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs


class OpenReportOnlyMixin:
    """A RETURNED report is a closed record: it can be viewed but not edited."""

    def _closed(self):
        report = self.get_object()
        if report.status != ItemReport.Status.OPEN:
            messages.error(
                self.request, "This report is already closed and can't be edited.")
            return redirect(report.get_absolute_url())
        return None

    def get(self, request, *args, **kwargs):
        return self._closed() or super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        return self._closed() or super().post(request, *args, **kwargs)


class LostReportQuerysetMixin(LoginRequiredMixin):
    """Admins see every lost report; other users only see their own."""

    def get_queryset(self):
        reports = ItemReport.objects.filter(report_type=LOST)
        if self.request.user.role != Role.ADMIN:
            reports = reports.filter(user=self.request.user)
        return reports.select_related("category", "location", "user")


class LostReportListView(LostReportQuerysetMixin, ListView):
    template_name = "items/lost_list.html"
    context_object_name = "reports"


class LostReportDetailView(LostReportQuerysetMixin, DetailView):
    template_name = "items/lost_detail.html"
    context_object_name = "report"


class LostReportCreateView(RoleRequiredMixin, UserFormKwargsMixin,
                           SuccessMessageMixin, CreateView):
    """Students and staff report lost items. Admins get a 403 (BR-09)."""
    allowed_roles = [Role.STUDENT, Role.STAFF]
    model = ItemReport
    form_class = LostReportForm
    template_name = "items/lost_forms.html"
    success_message = "Lost item reported successfully."

    def form_valid(self, form):
        form.instance.user = self.request.user
        form.instance.report_type = LOST
        return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(self.request, "Please fix the errors below.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse("lost_detail", args=[self.object.pk])


class LostReportUpdateView(LostReportQuerysetMixin, OpenReportOnlyMixin,
                           UserFormKwargsMixin, SuccessMessageMixin, UpdateView):
    model = ItemReport
    form_class = LostReportForm
    template_name = "items/lost_forms.html"
    success_message = "Lost report updated successfully."

    def form_invalid(self, form):
        messages.error(self.request, "Please fix the errors below.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse("lost_detail", args=[self.object.pk])


class LostReportDeleteView(LostReportQuerysetMixin, DeleteView):
    model = ItemReport
    template_name = "items/lost_confirm_delete.html"
    context_object_name = "report"

    def get_success_url(self):
        return reverse("lost_list")

    def form_valid(self, form):
        messages.success(self.request, "Lost report deleted.")
        return super().form_valid(form)


# ---------------------------------------------------------------------------
# FOUND ITEM REPORTS (SDD F-04)
# ---------------------------------------------------------------------------

class FoundReportQuerysetMixin(LoginRequiredMixin):
    """Admins see every found report; other users only see their own.
    This keeps the right answers private to the poster and admins (BR-12)."""

    def get_queryset(self):
        reports = ItemReport.objects.filter(report_type=FOUND)
        if self.request.user.role != Role.ADMIN:
            reports = reports.filter(user=self.request.user)
        return (reports
                .select_related("category", "location", "user")
                .prefetch_related("verification_questions")
                .annotate(claim_count=Count("claims", distinct=True)))


class FoundReportListView(FoundReportQuerysetMixin, ListView):        # READ (list)
    template_name = "items/found_list.html"
    context_object_name = "reports"


class FoundReportDetailView(FoundReportQuerysetMixin, DetailView):    # READ (one)
    template_name = "items/found_detail.html"
    context_object_name = "report"


class FoundFormMixin(UserFormKwargsMixin):
    """Saves the report and its verification questions together (BR-11)."""
    model = ItemReport
    form_class = FoundReportForm
    template_name = "items/found_forms.html"
    success_message = ""

    def questions_locked(self):
        # Once someone has claimed the item, its questions must not change,
        # because claim answers are stored against them.
        return self.object is not None and self.object.claims.exists()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["questions_locked"] = self.questions_locked()
        if not context["questions_locked"]:
            context["formset"] = QuestionFormSet(
                self.request.POST or None, instance=self.object)
        return context

    def form_valid(self, form):
        formset = None
        if not self.questions_locked():
            formset = QuestionFormSet(self.request.POST, instance=form.instance)
            if not formset.is_valid():
                messages.error(self.request, "Please fix the errors below.")
                return self.render_to_response(self.get_context_data(form=form))
        with transaction.atomic():
            self.object = form.save()
            if formset is not None:
                formset.instance = self.object
                formset.save()
        messages.success(self.request, self.success_message)
        return redirect(self.get_success_url())

    def form_invalid(self, form):
        messages.error(self.request, "Please fix the errors below.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse("found_detail", args=[self.object.pk])


class FoundReportCreateView(RoleRequiredMixin, FoundFormMixin, CreateView):    # CREATE
    """Students and staff post found items. Admins get a 403."""
    allowed_roles = [Role.STUDENT, Role.STAFF]
    success_message = "Found item reported successfully."

    def form_valid(self, form):
        form.instance.user = self.request.user
        form.instance.report_type = FOUND
        return super().form_valid(form)


class FoundReportUpdateView(FoundReportQuerysetMixin, OpenReportOnlyMixin,
                            FoundFormMixin, UpdateView):  # UPDATE
    success_message = "Found report updated successfully."


class FoundReportDeleteView(FoundReportQuerysetMixin, DeleteView):    # DELETE
    template_name = "items/found_confirm_delete.html"
    context_object_name = "report"

    def get_success_url(self):
        return reverse("found_list")

    def _blocked(self, request):                         # BR-10
        report = self.get_object()
        if report.claims.exists():
            messages.error(
                request, "This report already has claims, so it cannot be deleted.")
            return redirect("found_detail", pk=report.pk)
        return None

    def get(self, request, *args, **kwargs):
        return self._blocked(request) or super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        return self._blocked(request) or super().post(request, *args, **kwargs)

    def form_valid(self, form):
        messages.success(self.request, "Found report deleted.")
        return super().form_valid(form)