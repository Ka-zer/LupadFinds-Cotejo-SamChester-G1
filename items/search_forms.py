from django import forms
from django.utils import timezone

from .models import Category, ItemReport, Location


class ItemSearchForm(forms.Form):
    TYPE_CHOICES = [("", "All types")] + list(ItemReport.ReportType.choices)

    q = forms.CharField(
        required=False, max_length=100, label="Keyword",
        widget=forms.TextInput(attrs={"placeholder": "e.g. black wallet, ID, umbrella"}))
    report_type = forms.ChoiceField(required=False, choices=TYPE_CHOICES, label="Type")
    category = forms.ModelChoiceField(
        queryset=Category.objects.all(), required=False, empty_label="All categories")
    location = forms.ModelChoiceField(
        queryset=Location.objects.all(), required=False, empty_label="All locations")
    date_from = forms.DateField(
        required=False, label="From date", widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(
        required=False, label="To date", widget=forms.DateInput(attrs={"type": "date"}))

    def clean_q(self):
        return self.cleaned_data["q"].strip()

    def clean(self):
        cleaned = super().clean()
        today = timezone.localdate()
        for name in ("date_from", "date_to"):
            value = cleaned.get(name)
            if value and value > today:
                self.add_error(name, "The date cannot be in the future.")
        date_from, date_to = cleaned.get("date_from"), cleaned.get("date_to")
        if date_from and date_to and date_from > date_to:
            self.add_error("date_to", "The 'To' date must be on or after the 'From' date.")
        return cleaned