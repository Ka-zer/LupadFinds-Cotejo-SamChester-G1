from .models import Notification


def unread_count(request):
    """Unread notification count for the sidebar badge."""
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        return {"unread_notification_count": Notification.objects.filter(
            user=user, is_read=False).count()}
    return {}