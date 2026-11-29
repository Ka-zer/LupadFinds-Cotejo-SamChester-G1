from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.generic import ListView, View

from .models import Notification


class OwnNotificationsMixin(LoginRequiredMixin):
    """Every query is limited to the logged-in user's own notifications."""

    def own(self):
        return Notification.objects.filter(user=self.request.user)

    def get_notification(self, pk):
        return get_object_or_404(self.own(), pk=pk)


class NotificationListView(OwnNotificationsMixin, ListView):
    template_name = "notifications/notification_list.html"
    context_object_name = "notifications"
    paginate_by = 15

    def get_queryset(self):
        notifications = self.own()
        if self.request.GET.get("filter") == "unread":
            notifications = notifications.filter(is_read=False)
        return notifications

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        own = self.own()
        context["unread_total"] = own.filter(is_read=False).count()
        context["read_total"] = own.filter(is_read=True).count()
        context["current_filter"] = (
            "unread" if self.request.GET.get("filter") == "unread" else "all")
        return context


class NotificationOpenView(OwnNotificationsMixin, View):
    """Mark as read, then go to what the notification is about."""

    def get(self, request, pk):
        notification = self.get_notification(pk)
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=["is_read"])
        return redirect(notification.link or "notification_list")


class NotificationToggleView(OwnNotificationsMixin, View):
    """Mark one notification as read or unread."""
    http_method_names = ["post"]

    def post(self, request, pk):
        notification = self.get_notification(pk)
        notification.is_read = not notification.is_read
        notification.save(update_fields=["is_read"])
        return _back(request)


class NotificationDeleteView(OwnNotificationsMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        self.get_notification(pk).delete()
        messages.info(request, "Notification deleted.")
        return _back(request)


class MarkAllReadView(OwnNotificationsMixin, View):
    http_method_names = ["post"]

    def post(self, request):
        updated = self.own().filter(is_read=False).update(is_read=True)
        if updated:
            messages.success(request, f"Marked {updated} notification(s) as read.")
        else:
            messages.info(request, "You have no unread notifications.")
        return redirect("notification_list")


class ClearReadView(OwnNotificationsMixin, View):
    http_method_names = ["post"]

    def post(self, request):
        deleted, _ = self.own().filter(is_read=True).delete()
        if deleted:
            messages.success(request, f"Cleared {deleted} read notification(s).")
        else:
            messages.info(request, "There are no read notifications to clear.")
        return redirect("notification_list")


def _back(request):
    """Return to the page the form was on (only if it is on this site)."""
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(
            target, allowed_hosts={request.get_host()}):
        return HttpResponseRedirect(target)
    return redirect(reverse("notification_list"))