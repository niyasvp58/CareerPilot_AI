import logging

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, UserCreationForm

User = get_user_model()
logger = logging.getLogger(__name__)


class PasswordResetDeliveryError(Exception):
    """
    Raised when something prevents the password-reset process from even
    attempting to send mail (e.g. a site/domain configuration problem) -
    NOT raised for an ordinary per-recipient SMTP failure, which Django's
    own PasswordResetForm already catches and logs internally without
    raising (see docstring on SafePasswordResetForm.save() below). That
    existing behavior is deliberately left untouched: it's what keeps
    "this email isn't registered" and "this email is registered but
    delivery failed" indistinguishable to an attacker.
    """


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


class SafePasswordResetForm(PasswordResetForm):
    """
    Django's own PasswordResetForm.send_mail() already wraps the actual
    per-recipient send in try/except and only logs on failure - it never
    raises and never tells the view whether delivery succeeded. That's
    deliberate and correct for security (see PasswordResetDeliveryError's
    docstring) and is NOT changed here.

    What IS fixed here: PasswordResetForm.save() calls get_current_site()
    *before* that per-recipient loop, to build the reset link's domain -
    and that call is not wrapped in anything. If it fails (e.g. no Site row
    matches settings.SITE_ID), the exception propagates straight up,
    uncaught, as a 500 - for every submission, regardless of whether the
    submitted email matches an account. Catching it here and converting it
    to our own exception lets the view show a clear, honest error instead -
    safely, since this failure happens identically for every request and
    so reveals nothing about which emails are registered.
    """

    def save(self, *args, **kwargs):
        try:
            return super().save(*args, **kwargs)
        except Exception as exc:
            logger.error(
                "Password reset could not proceed (a site/config issue, not "
                "a per-recipient email failure - see docstring): %s: %s",
                type(exc).__name__, exc,
            )
            raise PasswordResetDeliveryError(
                "We're having trouble processing this request right now. "
                "Please try again shortly."
            ) from exc
