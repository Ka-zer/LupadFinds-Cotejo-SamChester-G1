from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinLengthValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone


def validate_not_future(value):
    """Lost/found dates cannot be in the future (also enforced on the model)."""
    if value > timezone.localdate():
        raise ValidationError("The date cannot be in the future.")


class Category(models.Model):
    name = models.CharField(max_length=50, unique=True)          # BR-04

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Location(models.Model):
    name = models.CharField(max_length=100, unique=True)         # BR-04

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ItemReport(models.Model):
    class ReportType(models.TextChoices):
        LOST = "LOST", "Lost"
        FOUND = "FOUND", "Found"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        RETURNED = "RETURNED", "Returned"

    # PROTECT: deleting a user must not silently erase reports (and the claim
    # history attached to them). Reassign or remove the reports first.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                             related_name="item_reports")
    category = models.ForeignKey(Category, on_delete=models.PROTECT,
                                 related_name="reports")
    location = models.ForeignKey(Location, on_delete=models.PROTECT,
                                 related_name="reports")

    report_type = models.CharField(max_length=5, choices=ReportType.choices,
                                   default=ReportType.LOST)       # BR-05
    item_name = models.CharField(max_length=100,
                                 validators=[MinLengthValidator(3)])
    description = models.TextField(validators=[MinLengthValidator(10)])
    item_date = models.DateField(validators=[validate_not_future])
    status = models.CharField(max_length=10, choices=Status.choices,
                              default=Status.OPEN)                # BR-08
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(report_type__in=["LOST", "FOUND"]),
                name="report_type_valid"),
            models.CheckConstraint(
                condition=models.Q(status__in=["OPEN", "RETURNED"]),
                name="report_status_valid"),
        ]

    def __str__(self):
        return f"{self.get_report_type_display()}: {self.item_name}"

    def get_absolute_url(self):
        """The owner-side detail page for this report (lost or found)."""
        name = "found_detail" if self.report_type == self.ReportType.FOUND else "lost_detail"
        return reverse(name, args=[self.pk])


class VerificationQuestion(models.Model):
    item_report = models.ForeignKey(ItemReport, on_delete=models.CASCADE,
                                    related_name="verification_questions")
    question_text = models.CharField(max_length=200,
                                     validators=[MinLengthValidator(5)])
    correct_answer = models.CharField(max_length=200,   # never shown to claimants
                                      validators=[MinLengthValidator(2)])
    position = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"{self.item_report.item_name}: {self.question_text}"