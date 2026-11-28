from .models import Claim


def review_counts(request):
    """Pending-claim count for the admin sidebar badge."""
    user = getattr(request, "user", None)
    if user and user.is_authenticated and user.role == "ADMIN":
        return {"pending_review_count": Claim.objects.filter(
            status=Claim.Status.PENDING).count()}
    return {}