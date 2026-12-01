from django import forms

from apps.applications.models import Application
from apps.cv.models import CV


class RunAnalysisForm(forms.Form):
    cv = forms.ModelChoiceField(queryset=CV.objects.none(), label="CV")
    application = forms.ModelChoiceField(queryset=Application.objects.none(), label="Job application")

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Scoping these querysets to `user` is a UX nicety (you only see your own
        # CVs/applications in the dropdown) - it is NOT the security boundary.
        # The view re-fetches both objects with user=request.user before using
        # them, so a crafted POST with someone else's ID still can't get through.
        self.fields["cv"].queryset = CV.objects.filter(user=user)
        self.fields["application"].queryset = Application.objects.filter(user=user)
