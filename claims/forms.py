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
