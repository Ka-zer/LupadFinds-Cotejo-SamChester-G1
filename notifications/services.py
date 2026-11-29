"""Creates notifications for claim events. Called from the claims views."""
from django.urls import reverse

from accounts.models import CustomUser
from .models import Notification

Kind = Notification.Kind


def notify(user, kind, title, message, link="", claim=None):
    return Notification.objects.create(
        user=user, kind=kind, title=title, message=message[:300],
        link=link, claim=claim)


def notify_claim_submitted(claim):
    """Tell the finder about the new claim, and admins when it needs review."""
    item = claim.item_report
    claimant = claim.claimant.get_full_name() or claim.claimant.username

    if item.user_id != claim.claimant_id:
        notify(
            item.user, Kind.NEW_CLAIM, "New claim on your found item",
            f"{claimant} filed a claim for \"{item.item_name}\".",
            link=item.get_absolute_url(), claim=claim)

    if claim.status == claim.Status.PENDING:
        admins = CustomUser.objects.filter(
            role=CustomUser.Role.ADMIN, is_active=True
        ).exclude(pk=claim.claimant_id)
        for admin in admins:
            notify(
                admin, Kind.REVIEW_NEEDED, "Claim needs review",
                f"{claimant}'s answers for \"{item.item_name}\" need a manual check.",
                link=reverse("claim_review", args=[claim.pk]), claim=claim)


def notify_claim_decision(claim, decided_by):
    """Tell the claimant (and, when completed, the finder) about a decision."""
    item = claim.item_report
    status = claim.status
    link = reverse("claim_detail", args=[claim.pk])

    if claim.claimant_id != decided_by.pk:
        if status == claim.Status.VERIFIED:
            notify(
                claim.claimant, Kind.CLAIM_APPROVED, "Your claim was approved",
                f"Bring your school ID to the lost-and-found office to collect "
                f"\"{item.item_name}\"."
                + (f" Note: {claim.remarks}" if claim.remarks else ""),
                link=link, claim=claim)
        elif status == claim.Status.REJECTED:
            reason = claim.remarks or "No reason was given."
            notify(
                claim.claimant, Kind.CLAIM_REJECTED, "Your claim was rejected",
                f"Claim for \"{item.item_name}\": {reason}",
                link=link, claim=claim)
        elif status == claim.Status.COMPLETED:
            notify(
                claim.claimant, Kind.CLAIM_COMPLETED, "Claim completed",
                f"\"{item.item_name}\" was handed over to you. This claim is closed.",
                link=link, claim=claim)

    if status == claim.Status.COMPLETED and item.user_id != decided_by.pk:
        notify(
            item.user, Kind.ITEM_RETURNED, "Your found item was returned",
            f"\"{item.item_name}\" went back to its owner. Thank you for reporting it.",
            link=item.get_absolute_url(), claim=claim)