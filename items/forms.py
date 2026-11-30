from django import forms
from django.db.models import Max
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils import timezone

from .models import ItemReport, VerificationQuestion


class LostReportForm(forms.ModelForm):
    report_type = ItemReport.ReportType.LOST
    date_error = "The date lost cannot be in the future."

    class Meta:
        model = ItemReport
        fields = ("item_name", "category", "location", "item_date", "description")
        labels = {
            "item_name": "Item name",
            "location": "Last known location",
            "item_date": "Date lost",
        }
        widgets = {
            "item_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "description": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Color, brand, size, marks, contents..."}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["category"].empty_label = "-- Select a category --"
        self.fields["location"].empty_label = "-- Select a location --"
        self.fields["item_date"].widget.attrs["max"] = timezone.localdate().isoformat()

    def clean_item_name(self):
        name = self.cleaned_data["item_name"].strip()
        if len(name) < 3:
            raise forms.ValidationError("Item name must be at least 3 characters.")
        return name

    def clean_item_date(self):                       # BR-07
        date = self.cleaned_data["item_date"]
        if date > timezone.localdate():
            raise forms.ValidationError(self.date_error)
        return date

    def clean(self):
        """Stop double submissions: same user, type, name and date, still open."""
        cleaned = super().clean()
        name = cleaned.get("item_name")
        date = cleaned.get("item_date")
        # An admin editing someone else's report must check against the owner.
        owner = self.instance.user if self.instance.pk else self.user
        if owner is not None and name and date:
            duplicates = ItemReport.objects.filter(
                user=owner, report_type=self.report_type,
                item_name__iexact=name, item_date=date,
                status=ItemReport.Status.OPEN)
            if self.instance.pk:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                raise forms.ValidationError(
                    "You already have an open report for this item and date.")
        return cleaned

    def clean_description(self):                     # BR-06
        text = self.cleaned_data["description"].strip()
        if len(text) < 10:
            raise forms.ValidationError(
                "Please describe the item in at least 10 characters.")
        return text


# ---------------------------------------------------------------------------
# FOUND ITEM REPORTS (SDD F-04)
# ---------------------------------------------------------------------------

class FoundReportForm(LostReportForm):
    """Same fields and rules as the lost form, with found-item wording."""
    report_type = ItemReport.ReportType.FOUND
    date_error = "The date found cannot be in the future."

    class Meta(LostReportForm.Meta):
        labels = {
            "item_name": "Item name",
            "location": "Location found",
            "item_date": "Date found",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["description"].help_text = (
            "Describe the item in general terms. Keep secret details (marks, "
            "stickers, contents) for the verification questions below.")


class VerificationQuestionForm(forms.ModelForm):
    class Meta:
        model = VerificationQuestion
        fields = ("question_text", "correct_answer")
        labels = {
            "question_text": "Question",
            "correct_answer": "Right answer",
        }
        widgets = {
            "question_text": forms.TextInput(attrs={
                "placeholder": "e.g. What sticker is on the back?"}),
            "correct_answer": forms.TextInput(attrs={
                "placeholder": "Only you and the admin can see this"}),
        }

    def clean_question_text(self):
        text = self.cleaned_data["question_text"].strip()
        if len(text) < 5:
            raise forms.ValidationError("The question must be at least 5 characters.")
        return text

    def clean_correct_answer(self):
        answer = self.cleaned_data["correct_answer"].strip()
        if len(answer) < 2:
            raise forms.ValidationError("The right answer must be at least 2 characters.")
        return answer


class BaseQuestionFormSet(BaseInlineFormSet):
    def clean(self):                                 # BR-11
        super().clean()
        if any(self.errors):
            return
        kept = [f for f in self.forms
                if f.cleaned_data and not f.cleaned_data.get("DELETE")]
        if not kept:
            raise forms.ValidationError(
                "A found item needs at least one verification question "
                "with its right answer.")

    def save_new(self, form, commit=True):
        """New questions go after the existing ones, in the order typed."""
        last = (self.instance.verification_questions
                .aggregate(last=Max("position"))["last"] or 0)
        form.instance.position = last + 1
        return super().save_new(form, commit=commit)


QuestionFormSet = inlineformset_factory(
    ItemReport, VerificationQuestion,
    form=VerificationQuestionForm,
    formset=BaseQuestionFormSet,
    fk_name="item_report",
    extra=2, min_num=1, validate_min=False, max_num=5,
    can_delete=True, can_delete_extra=False,
)