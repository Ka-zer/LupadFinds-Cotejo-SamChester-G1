from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count, ProtectedError
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import (CreateView, DeleteView, ListView,
                                  TemplateView, UpdateView)

from accounts.models import CustomUser
from .manage_forms import CATALOG_MODELS, UserManageForm, catalog_form_for
from .mixins import RoleRequiredMixin

Role = CustomUser.Role


class AdminOnlyMixin(RoleRequiredMixin):
    """Logged out -> login page. Student/Staff -> 403. Checked in the view."""
    allowed_roles = [Role.ADMIN]


# ---------------------------------------------------------------- users
class UserListView(AdminOnlyMixin, ListView):
    model = CustomUser
    template_name = "manage/user_list.html"
    context_object_name = "users"
    paginate_by = 15

    def get_queryset(self):
        return CustomUser.objects.order_by("username")


class UserUpdateView(AdminOnlyMixin, SuccessMessageMixin, UpdateView):
    model = CustomUser            # missing id -> 404 automatically
    form_class = UserManageForm
    template_name = "manage/user_form.html"
    success_url = reverse_lazy("manage_users")
    success_message = "User updated successfully."

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["acting_user"] = self.request.user
        return kwargs

    def form_invalid(self, form):
        messages.error(self.request, "Please fix the errors below.")
        return super().form_invalid(form)


class UserDeleteView(AdminOnlyMixin, DeleteView):
    """GET = confirmation page, POST = delete. Users with reports are protected."""
    model = CustomUser            # missing id -> 404 automatically
    template_name = "manage/user_confirm_delete.html"
    success_url = reverse_lazy("manage_users")

    def form_valid(self, form):
        user = self.object
        if user.pk == self.request.user.pk:
            messages.error(self.request, "You cannot delete your own account.")
            return redirect(self.success_url)
        if user.is_superuser:
            messages.error(self.request, "A superuser cannot be deleted here.")
            return redirect(self.success_url)
        try:
            user.delete()
        except ProtectedError:
            messages.error(
                self.request,
                f"{user.username} still has item reports, so the account cannot "
                "be deleted. Deactivate it instead.")
            return redirect(self.success_url)
        messages.success(self.request, f"User {user.username} deleted.")
        return redirect(self.success_url)


# -------------------------------------------------------------- catalog
class CatalogKindMixin(AdminOnlyMixin):
    """Resolves <kind> in the URL to Category or Location (else 404)."""

    def dispatch(self, request, *args, **kwargs):
        # Run the login/role check first so strangers never learn what exists.
        if not request.user.is_authenticated or \
                request.user.role not in self.allowed_roles:
            return super().dispatch(request, *args, **kwargs)
        self.kind = kwargs.get("kind")
        if self.kind not in CATALOG_MODELS:
            raise Http404("Unknown catalog type.")
        self.model = CATALOG_MODELS[self.kind]
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["kind"] = self.kind
        ctx["kind_label"] = self.model._meta.verbose_name.title()
        return ctx


class CatalogView(AdminOnlyMixin, TemplateView):
    template_name = "manage/catalog.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["categories"] = CATALOG_MODELS["category"].objects.annotate(
            n_reports=Count("reports"))
        ctx["locations"] = CATALOG_MODELS["location"].objects.annotate(
            n_reports=Count("reports"))
        return ctx


class CatalogCreateView(CatalogKindMixin, SuccessMessageMixin, CreateView):
    template_name = "manage/catalog_form.html"
    success_url = reverse_lazy("manage_catalog")

    def get_form_class(self):
        return catalog_form_for(self.model)

    def get_success_message(self, cleaned_data):
        return f"{self.model._meta.verbose_name.title()} added."

    def form_invalid(self, form):
        messages.error(self.request, "Please fix the errors below.")
        return super().form_invalid(form)


class CatalogUpdateView(CatalogKindMixin, SuccessMessageMixin, UpdateView):
    template_name = "manage/catalog_form.html"
    success_url = reverse_lazy("manage_catalog")

    def get_form_class(self):
        return catalog_form_for(self.model)

    def get_success_message(self, cleaned_data):
        return f"{self.model._meta.verbose_name.title()} updated."

    def form_invalid(self, form):
        messages.error(self.request, "Please fix the errors below.")
        return super().form_invalid(form)


class CatalogDeleteView(CatalogKindMixin, DeleteView):
    """GET = confirmation page, POST = delete. Items in use are protected."""
    template_name = "manage/catalog_confirm_delete.html"
    success_url = reverse_lazy("manage_catalog")

    def form_valid(self, form):
        label = self.model._meta.verbose_name.title()
        try:
            self.object.delete()
        except ProtectedError:
            messages.error(
                self.request,
                f"This {label.lower()} is used by existing reports, "
                "so it cannot be deleted.")
            return redirect(self.success_url)
        messages.success(self.request, f"{label} deleted.")
        return redirect(self.success_url)