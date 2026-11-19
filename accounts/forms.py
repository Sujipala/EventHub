from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from core.utils import process_image

from .models import User


class StyledFormMixin:
    """Adds Bootstrap classes to every widget."""

    def _style(self):
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = "form-check-input"
            elif isinstance(widget, forms.Select):
                widget.attrs["class"] = "form-select"
            elif isinstance(widget, forms.FileInput):
                widget.attrs["class"] = "form-control"
            else:
                widget.attrs["class"] = "form-control"


class LoginForm(StyledFormMixin, AuthenticationForm):
    username = forms.CharField(label="Username or email", widget=forms.TextInput(attrs={"autofocus": True}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()


class SignUpForm(StyledFormMixin, UserCreationForm):
    ACCOUNT_CHOICES = [
        (User.Role.USER, "Attendee - discover & register for events"),
        (User.Role.ORGANIZER, "Organizer - publish & manage events"),
    ]
    account_type = forms.ChoiceField(choices=ACCOUNT_CHOICES, initial=User.Role.USER, widget=forms.RadioSelect)
    organization_name = forms.CharField(max_length=150, required=False, help_text="Optional. Club, college or company name.")

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "city", "state")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].required = True
        self.fields["first_name"].required = True
        self._style()
        self.fields["account_type"].widget.attrs["class"] = "form-check-input"

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        # Only the two self-service roles are accepted; admin can never be self-assigned.
        user.role = self.cleaned_data["account_type"]
        user.organization_name = self.cleaned_data.get("organization_name", "")
        if commit:
            user.save()
        return user


class ProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone", "city", "state", "bio", "organization_name", "avatar")
        widgets = {"bio": forms.Textarea(attrs={"rows": 3}), "avatar": forms.FileInput(attrs={"accept": "image/*"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()
        if not (self.instance.is_organizer or self.instance.is_admin_role):
            del self.fields["organization_name"]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This email is used by another account.")
        return email

    def clean_avatar(self):
        avatar = self.cleaned_data.get("avatar")
        if avatar and hasattr(avatar, "content_type"):  # a fresh upload, not the stored value
            return process_image(avatar, max_side=512)
        return avatar
