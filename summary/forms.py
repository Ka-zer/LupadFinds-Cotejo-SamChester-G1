from django import forms

from items.models import Category, Location


class ReportFilterForm(forms.Form):
    """Filters for the admin summary report. Every field is optional."""

    GROUP_CHOICES = [("month", "By month"), ("day", "By day")]

    date_from = forms.DateField(
        required=False, label="From",
        widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(
        required=False, label="To",
        widget=forms.DateInput(attrs={"type": "date"}))
    category = forms.ModelChoiceField(
        queryset=Category.objects.all(), required=False,
        empty_label="All categories")
    location = forms.ModelChoiceField(
        queryset=Location.objects.all(), required=False,
        empty_label="All places")
    group = forms.ChoiceField(
        choices=GROUP_CHOICES, required=False, label="Group dates")

    def clean(self):
        cleaned = super().clean()
        date_from = cleaned.get("date_from")
        date_to = cleaned.get("date_to")
        if date_from and date_to and date_from > date_to:
            self.add_error("date_to", "The end date cannot be before the start date.")
        cleaned["group"] = cleaned.get("group") or "month"
        return cleaned