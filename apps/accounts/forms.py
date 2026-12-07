from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

User = get_user_model()


class RegistrationForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("email",)

    def clean_email(self):
        # Normalize here too (not just in User.save()) so the duplicate-email
        # check below compares like-for-like, and so a clean validation error
        # is shown on this form instead of a raw database IntegrityError if
        # the submitted address only differs from an existing one by case -
        # Django's default ModelForm uniqueness check does an exact-match
        # query and would NOT catch e.g. "Foo@x.com" vs. an existing
        # "foo@x.com" on its own, since our column's unique index is
        # case-sensitive.
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class OTPVerifyForm(forms.Form):
    code = forms.CharField(
        label="Verification code",
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={
            "inputmode": "numeric",
            "autocomplete": "one-time-code",
            "autofocus": True,
        }),
    )

    def clean_code(self):
        code = self.cleaned_data["code"]
        if not code.isdigit():
            raise forms.ValidationError("Enter the 6-digit code exactly as emailed to you.")
        return code


class EmailLoginForm(AuthenticationForm):
    username = AuthenticationForm.base_fields["username"]
    username.label = "Email"
    username.widget.attrs.update({"autofocus": True})
