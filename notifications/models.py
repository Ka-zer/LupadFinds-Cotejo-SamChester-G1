from django.conf import settings
from django.db import models


class Notification(models.Model):
    """A message for one user, created automatically when something happens."""

    class Kind(models.TextChoices):
        NEW_CLAIM = "NEW_CLAIM", "New claim"
        REVIEW_NEEDED = "REVIEW_NEEDED", "Review needed"
        CLAIM_APPROVED = "CLAIM_APPROVED", "Claim approved"
        CLAIM_REJECTED = "CLAIM_REJECTED", "Claim rejected"
        CLAIM_COMPLETED = "CLAIM_COMPLETED", "Claim completed"
        ITEM_RETURNED = "ITEM_RETURNED", "Item returned"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="notifications")
    # Deleting a claim (withdrawn) also removes the notifications about it.
    claim = models.ForeignKey(
        "claims.Claim", null=True, blank=True, on_delete=models.CASCADE,
        related_name="notifications")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    title = models.CharField(max_length=120)
    message = models.CharField(max_length=300)
    link = models.CharField(max_length=200, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "is_read"])]

    def __str__(self):
        return f"{self.user}: {self.title}"