from django import forms


class ClaimAnswerForm(forms.Form):
    """One text field per verification question set on the item."""

    def __init__(self, *args, questions, **kwargs):
        super().__init__(*args, **kwargs)
        self.questions = list(questions)
        for question in self.questions:
            self.fields[f"question_{question.pk}"] = forms.CharField(
                label=question.question_text,
                min_length=2,
                max_length=200,
                strip=True,
                widget=forms.TextInput(attrs={"placeholder": "Your answer"}),
                help_text="Be specific - vague answers will be rejected.",
            )

    def answers(self):
        """Yield (question, answer) pairs from the cleaned data."""
        for question in self.questions:
            yield question, self.cleaned_data[f"question_{question.pk}"]

class ClaimReviewForm(forms.Form):
    """Admin decision on a claim. The allowed decisions depend on its status."""

    APPROVE = "approve"
    REJECT = "reject"
    COMPLETE = "complete"
    DECISION_LABELS = {
        APPROVE: "Approve (ownership confirmed)",
        REJECT: "Reject",
        COMPLETE: "Mark as completed (item handed over)",
    }

    decision = forms.ChoiceField(widget=forms.RadioSelect)
    remarks = forms.CharField(
        required=False, max_length=500, strip=True,
        widget=forms.Textarea(attrs={
            "rows": 4,
            "placeholder": "Notes for the claimant and the office record..."}),
        help_text="Required when rejecting. The claimant can read these remarks.")

    def __init__(self, *args, claim, **kwargs):
        super().__init__(*args, **kwargs)
        from .models import Claim  # local import avoids a circular import
        if claim.status == Claim.Status.PENDING:
            allowed = [self.APPROVE, self.REJECT]
        elif claim.status == Claim.Status.VERIFIED:
            allowed = [self.COMPLETE, self.REJECT]
        else:
            allowed = []
        self.fields["decision"].choices = [
            (key, self.DECISION_LABELS[key]) for key in allowed]

    def clean(self):
        cleaned = super().clean()
        decision = cleaned.get("decision")
        remarks = cleaned.get("remarks", "")
        if decision == self.REJECT and len(remarks) < 5:
            self.add_error(
                "remarks", "Give a reason (at least 5 characters) when rejecting a claim.")
        return cleaned
