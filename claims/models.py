from django.conf import settings
from django.db import models


def normalize_answer(value):
    """Compare answers ignoring case, punctuation-free spacing and stray spaces."""
    return " ".join((value or "").casefold().split())


class Claim(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending review"
        VERIFIED = "VERIFIED", "Verified"
        COMPLETED = "COMPLETED", "Completed"
        REJECTED = "REJECTED", "Rejected"

    item_report = models.ForeignKey(
        "items.ItemReport", on_delete=models.CASCADE, related_name="claims")
    claimant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="claims")
    status = models.CharField(max_length=10, choices=Status.choices,
                              default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    # Admin review (F-07)
    remarks = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="reviewed_claims")
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["item_report", "claimant"],
                name="unique_claim_per_item_and_user"),
        ]

    def __str__(self):
        return f"Claim #{self.pk}: {self.item_report.item_name} ({self.get_status_display()})"

    @property
    def is_open(self):
        return self.status in {self.Status.PENDING, self.Status.VERIFIED}

    # Status tracking (F-08)
    def record_status(self, changed_by=None, note=""):
        """Write the current status into the claim's tracking history."""
        return ClaimStatusLog.objects.create(
            claim=self, status=self.status, changed_by=changed_by, note=note)

    @property
    def progress_steps(self):
        """Steps for the tracker bar, e.g. Submitted > Under review > Approved > Collected."""
        S = self.Status
        states = {
            S.PENDING:   ["done", "current", "todo", "todo"],
            S.VERIFIED:  ["done", "done", "done", "current"],
            S.COMPLETED: ["done", "done", "done", "done"],
        }
        if self.status == S.REJECTED:
            return [{"label": "Submitted", "state": "done"},
                    {"label": "Under review", "state": "done"},
                    {"label": "Rejected", "state": "failed"}]
        labels = ["Submitted", "Under review", "Approved", "Collected"]
        return [{"label": label, "state": state}
                for label, state in zip(labels, states[self.status])]

    @property
    def next_step_message(self):
        return {
            self.Status.PENDING: (
                "Your answers need a manual check. The lost-and-found office "
                "will review your claim. You can still edit your answers or "
                "withdraw the claim."),
            self.Status.VERIFIED: (
                "Your claim is approved. Bring your school ID to the "
                "lost-and-found office to collect the item."),
            self.Status.COMPLETED: "Item collected. This claim is closed.",
            self.Status.REJECTED: (
                "This claim was not accepted. See the remarks below. The item "
                "may still be claimable by its rightful owner."),
        }[self.status]

    @property
    def all_answers_correct(self):
        answers = list(self.answers.all())
        return bool(answers) and all(answer.is_correct for answer in answers)


class ClaimAnswer(models.Model):
    claim = models.ForeignKey(Claim, on_delete=models.CASCADE,
                              related_name="answers")
    question = models.ForeignKey("items.VerificationQuestion",
                                 on_delete=models.CASCADE)
    answer_text = models.CharField(max_length=200)

    class Meta:
        ordering = ["question__position", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["claim", "question"],
                name="unique_answer_per_claim_question"),
        ]

    def __str__(self):
        return f"{self.question.question_text}: {self.answer_text}"

    @property
    def is_correct(self):
        return normalize_answer(self.answer_text) == normalize_answer(
            self.question.correct_answer)


class ClaimStatusLog(models.Model):
    """One row each time a claim's status changes (F-08 status tracking)."""

    claim = models.ForeignKey(Claim, on_delete=models.CASCADE,
                              related_name="history")
    status = models.CharField(max_length=10, choices=Claim.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="claim_status_changes")
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name_plural = "claim status history"

    def __str__(self):
        return f"Claim #{self.claim_id} -> {self.get_status_display()}"