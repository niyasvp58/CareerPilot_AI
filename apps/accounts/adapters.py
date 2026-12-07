import logging

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.shortcuts import redirect

from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter

User = get_user_model()
logger = logging.getLogger(__name__)


def _reject_with_message(request, message):
    """Abort the Google login with a user-facing message, logged internally
    (never shown to the user) for debugging - never a raw traceback/500."""
    messages.error(request, message)
    raise ImmediateHttpResponse(redirect("accounts:login"))


class CustomSocialAccountAdapter(DefaultSocialAccountAdapter):
    """
    Controls what happens right after Google authenticates someone, before
    allauth creates/links any account. This is the one place account-linking
    decisions are made - the rest of the Google OAuth flow is standard
    allauth/Google behavior we don't customize.
    """

    def pre_social_login(self, request, sociallogin):
        if sociallogin.is_existing:
            # This Google account is already linked to one of our users from
            # a previous login - nothing to decide, let it proceed normally.
            return

        # Only ever trust an email Google itself marked as verified. Google
        # includes this per-email in the identity data it hands back; we
        # never trust the bare "email" claim alone for linking decisions,
        # since an unverified email is not reliable proof of ownership.
        verified_emails = {
            ea.email.lower() for ea in sociallogin.email_addresses if ea.verified
        }
        candidate_email = (sociallogin.user.email or "").lower()

        if not candidate_email or candidate_email not in verified_emails:
            _reject_with_message(
                request,
                "Google did not provide a verified email address, so we "
                "can't sign you in this way. Please use email/password login.",
            )

        try:
            existing_user = User.objects.get(email__iexact=candidate_email)
        except User.DoesNotExist:
            # No account with this email yet - let allauth create a brand
            # new one (it will have an unusable password, Google-only login).
            return
        except User.MultipleObjectsReturned:
            # Two (or more) existing accounts share this email, differing
            # only by case - a pre-existing data issue from before email
            # normalization was enforced (see User.save()), not something
            # this login attempt caused. We deliberately do NOT guess which
            # one to link to: silently picking one could hand Google-login
            # access to the wrong account. Log internally for a human to
            # resolve manually; the user only ever sees a generic message.
            logger.error(
                "Google login blocked: multiple User rows match email "
                "(case-insensitive) %r - needs manual review.",
                candidate_email,
            )
            _reject_with_message(
                request,
                "We couldn't sign you in with Google because of an account "
                "conflict. Please contact support, or log in with your "
                "password instead.",
            )
            return  # unreachable (the helper always raises) - for clarity

        # An account with this email already exists (created via our own
        # registration, or an earlier Google login that for some reason
        # wasn't linked yet). Connect this Google identity to THAT account
        # instead of letting allauth create a second, duplicate user with
        # the same email - this is the core "no duplicate accounts" rule.
        sociallogin.connect(request, existing_user)

        if not existing_user.is_active:
            # The account was created via our own registration but never
            # finished OTP email verification. Google has now independently
            # verified the same email address, which is at least as strong
            # a proof of ownership as our own OTP - safe to activate here.
            existing_user.is_active = True
            existing_user.save(update_fields=["is_active"])

    def save_user(self, request, sociallogin, form=None):
        """
        Handles the rare race where two simultaneous Google logins for the
        same brand-new email both pass pre_social_login's "no existing user"
        check before either has saved - the second one's user.save() then
        hits our email uniqueness constraint. Rather than letting that
        IntegrityError become a 500 page, we treat it exactly like the
        normal "existing account" case: link to the row the other request
        just created, instead of crashing or creating a duplicate. This is
        still safe without re-checking verification: pre_social_login already
        confirmed Google verified this exact email earlier in this same
        request.
        """
        try:
            # Wrapped in its own atomic block so that if the INSERT fails,
            # only this savepoint is rolled back - otherwise (on PostgreSQL)
            # the whole surrounding transaction would be left unusable,
            # breaking the lookup query in the except block below.
            with transaction.atomic():
                return super().save_user(request, sociallogin, form=form)
        except IntegrityError:
            email = (sociallogin.user.email or "").lower()
            try:
                existing_user = User.objects.get(email__iexact=email)
            except User.DoesNotExist:
                # Shouldn't happen (the IntegrityError implies a row with
                # this email now exists) - re-raise rather than guess.
                raise
            except User.MultipleObjectsReturned:
                logger.error(
                    "Google login race: multiple User rows match email "
                    "(case-insensitive) %r after an IntegrityError - needs "
                    "manual review.",
                    email,
                )
                _reject_with_message(
                    request,
                    "We couldn't sign you in with Google because of an "
                    "account conflict. Please contact support, or log in "
                    "with your password instead.",
                )
                return  # unreachable
            sociallogin.connect(request, existing_user)
            return existing_user
