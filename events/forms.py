from django import forms
from django.utils import timezone

from accounts.forms import StyledFormMixin
from core.utils import process_image

from .models import Category, Event


class EventForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Event
        fields = (
            "title", "category", "is_festival", "description", "poster",
            "start_date", "end_date", "start_time", "end_time", "registration_deadline",
            "venue", "city", "state", "contact_email", "contact_phone",
            "capacity", "is_free", "ticket_price",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 6}),
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "end_time": forms.TimeInput(attrs={"type": "time"}),
            "registration_deadline": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "poster": forms.FileInput(attrs={"accept": "image/*"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()
        self.fields["category"].queryset = Category.objects.filter(is_active=True)
        self.fields["registration_deadline"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"]
        self.fields["end_date"].required = False  # defaults to start_date (single-day event)
        self.fields["capacity"].min_value = 1
        self.fields["capacity"].widget.attrs["min"] = 1

    def clean_poster(self):
        poster = self.cleaned_data.get("poster")
        if poster and hasattr(poster, "content_type"):
            return process_image(poster, max_side=1600)
        return poster

    def clean_capacity(self):
        capacity = self.cleaned_data["capacity"]
        if capacity < 1:
            raise forms.ValidationError("Capacity must be at least 1.")
        if self.instance.pk:
            taken = self.instance.registrations.filter(status="confirmed").count()
            if capacity < taken:
                raise forms.ValidationError(f"{taken} people have already registered - capacity cannot go below that.")
        return capacity

    def clean_start_date(self):
        start = self.cleaned_data["start_date"]
        creating = not self.instance.pk
        if (creating or "start_date" in self.changed_data) and start < timezone.localdate():
            raise forms.ValidationError("The start date cannot be in the past.")
        return start

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("end_date") and cleaned.get("start_date"):
            cleaned["end_date"] = cleaned["start_date"]
        return cleaned


class RejectForm(forms.Form):
    reason = forms.CharField(max_length=300, widget=forms.Textarea(attrs={"rows": 3, "class": "form-control", "placeholder": "Tell the organizer what needs to change"}))


class CategoryForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ("name", "icon", "description", "is_active")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()
