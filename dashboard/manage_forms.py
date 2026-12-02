from django import forms

from accounts.models import CustomUser
from items.models import Category, Location

Role = CustomUser.Role


class UserManageForm(forms.ModelForm):
    """Admin edits a user's role and active status (nothing else)."""

    class Meta:
        model = CustomUser
        fields = ["role", "is_active"]
        labels = {"is_active": "Account is active"}

    def __init__(self, *args, acting_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.acting_user = acting_user

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get("role")
        active = cleaned.get("is_active")
        target = self.instance
        if role is None:
            return cleaned
        # An admin must not lock themselves out.
        if self.acting_user and target.pk == self.acting_user.pk:
            if role != Role.ADMIN:
                self.add_error("role", "You cannot remove your own admin role.")
            if not active:
                self.add_error("is_active", "You cannot deactivate your own account.")
        # Superusers are always ADMIN (CustomUser.save enforces it too).
        if target.is_superuser:
            if role != Role.ADMIN:
                self.add_error("role", "A superuser must stay an Administrator.")
            if not active:
                self.add_error("is_active", "A superuser cannot be deactivated here.")
        return cleaned


class CatalogForm(forms.ModelForm):
    """Used for both Category and Location (the model is set per view)."""

    class Meta:
        model = Category
        fields = ["name"]

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if len(name) < 2:
            raise forms.ValidationError("Enter at least 2 characters.")
        clash = self._meta.model.objects.filter(name__iexact=name)
        if self.instance.pk:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError("That name already exists.")
        return name


def catalog_form_for(model):
    """Return a CatalogForm bound to Category or Location."""
    return type("CatalogModelForm", (CatalogForm,), {
        "Meta": type("Meta", (), {"model": model, "fields": ["name"]}),
    })


CATALOG_MODELS = {"category": Category, "location": Location}