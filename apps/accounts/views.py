from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth import login as auth_login
from django.contrib.auth.views import LoginView, PasswordResetView
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from .forms import (
    EmailLoginForm,
    OTPVerifyForm,
    PasswordResetDeliveryError,
    RegistrationForm,
    SafePasswordResetForm,
)
from .otp_service import (
    OTPEmailDeliveryError,
    ResendCooldownError,
    ResendLimitExceeded,
    resend_registration_otp,
    send_registration_otp,
    verify_registration_otp,
)

User = get_user_model()

# Session key holding the id of the user who just registered but hasn't
# verified their email yet. Only this session (the one that just submitted
# the registration form) can reach the verify page for that user - there is
# no URL parameter carrying the user id, so it can't be guessed or shared.
PENDING_VERIFICATION_SESSION_KEY = "pending_verification_user_id"


def register(request):
    if request.user.is_authenticated:
        return redirect("applications:dashboard")

    error = None
    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_active = False  # blocked from logging in until OTP-verified
            user.save()
            try:
                send_registration_otp(user)
            except OTPEmailDeliveryError as exc:
                # Nothing was delivered, so don't leave a half-registered
                # account sitting around with no way to ever receive a code -
                # roll back and let the user try again cleanly, with a clear
                # (not falsely-successful) message.
                user.delete()
                error = str(exc)
            else:
                request.session[PENDING_VERIFICATION_SESSION_KEY] = user.pk
                return redirect("accounts:verify_otp")
    else:
        form = RegistrationForm()
    return render(request, "accounts/register.html", {"form": form, "error": error})


def verify_otp(request):
    user_id = request.session.get(PENDING_VERIFICATION_SESSION_KEY)
    if not user_id:
        # No pending registration in *this* session - nothing to verify.
        # Directly visiting this URL without having just registered lands
        # here, not on a working form.
        return redirect("accounts:register")

    try:
        user = User.objects.get(pk=user_id, is_active=False)
    except User.DoesNotExist:
        # Already verified (e.g. back button after success) or deleted.
        del request.session[PENDING_VERIFICATION_SESSION_KEY]
        return redirect("accounts:login")

    error = None
    if request.method == "POST":
        form = OTPVerifyForm(request.POST)
        if form.is_valid():
            if verify_registration_otp(user, form.cleaned_data["code"]):
                del request.session[PENDING_VERIFICATION_SESSION_KEY]
                # Now that two AUTHENTICATION_BACKENDS exist (ours + allauth's
                # social one), Django's login() needs to be told which one
                # this session is authenticated via - this is a normal email/
                # password account, so it's always our own ModelBackend.
                auth_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
                return redirect("applications:dashboard")
            error = "That code is incorrect, expired, or has already been used."
    else:
        form = OTPVerifyForm()

    return render(
        request, "accounts/verify_otp.html",
        {"form": form, "error": error, "email": user.email},
    )


def resend_otp(request):
    if request.method != "POST":
        return redirect("accounts:verify_otp")

    user_id = request.session.get(PENDING_VERIFICATION_SESSION_KEY)
    if not user_id:
        return redirect("accounts:register")

    try:
        user = User.objects.get(pk=user_id, is_active=False)
    except User.DoesNotExist:
        return redirect("accounts:login")

    try:
        resend_registration_otp(user)
        message = "A new code has been sent to your email."
    except (ResendCooldownError, ResendLimitExceeded, OTPEmailDeliveryError) as exc:
        message = str(exc)

    return render(
        request, "accounts/verify_otp.html",
        {"form": OTPVerifyForm(), "error": None, "message": message, "email": user.email},
    )


class EmailLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailLoginForm
    redirect_authenticated_user = True

    def get_success_url(self):
        return reverse_lazy("applications:dashboard")


class EmailPasswordResetView(PasswordResetView):
    """
    Same as Django's built-in PasswordResetView, except for two changes:

    1. A non-user-specific delivery failure (see SafePasswordResetForm)
       re-renders this same form with a clear error instead of redirecting
       to the "check your email" page - which would otherwise falsely claim
       something was sent.
    2. The reset link's domain is read directly from settings.SITE_DOMAIN
       (via domain_override), instead of letting Django's default
       PasswordResetForm.save() call get_current_site() and read the
       Sites-framework database row. That row is only ever set by a
       one-time data migration (accounts/migrations/0003_set_site_domain.py)
       - if that migration ever ran before SITE_DOMAIN was set correctly in
       the environment (or a database was recreated at a moment the
       environment wasn't yet configured as expected), the row is stuck
       with the wrong domain forever, since migrations don't re-run. Using
       settings.SITE_DOMAIN directly here reads the *current* environment
       value on every single request, so it can never go stale - and it
       already defaults to "localhost:8000" for local development
       (config/settings/base.py), so local behaviour is unchanged.
    """

    form_class = SafePasswordResetForm

    def form_valid(self, form):
        opts = {
            "use_https": self.request.is_secure(),
            "token_generator": self.token_generator,
            "from_email": self.from_email,
            "email_template_name": self.email_template_name,
            "subject_template_name": self.subject_template_name,
            "request": self.request,
            "html_email_template_name": self.html_email_template_name,
            "extra_email_context": self.extra_email_context,
            "domain_override": settings.SITE_DOMAIN,
        }
        try:
            form.save(**opts)
        except PasswordResetDeliveryError as exc:
            return self.render_to_response(
                self.get_context_data(form=form, error=str(exc))
            )
        return HttpResponseRedirect(self.get_success_url())
