from django.contrib.auth import get_user_model
from django.contrib.auth import login as auth_login
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from .forms import EmailLoginForm, OTPVerifyForm, RegistrationForm
from .otp_service import (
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

    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_active = False  # blocked from logging in until OTP-verified
            user.save()
            send_registration_otp(user)
            request.session[PENDING_VERIFICATION_SESSION_KEY] = user.pk
            return redirect("accounts:verify_otp")
    else:
        form = RegistrationForm()
    return render(request, "accounts/register.html", {"form": form})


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
    except (ResendCooldownError, ResendLimitExceeded) as exc:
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
