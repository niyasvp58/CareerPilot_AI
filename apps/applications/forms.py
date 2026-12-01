from django import forms

from .models import Application


class ApplicationForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = ["company", "job_title", "job_description", "application_date", "status"]
        widgets = {
            "job_description": forms.Textarea(attrs={"rows": 6}),
            "application_date": forms.DateInput(attrs={"type": "date"}),
        }
