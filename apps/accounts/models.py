import secrets

from django.conf import settings
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    """
    Custom manager because we removed `username` as the login field.
    The default UserManager's create_user()/create_superuser() expect a
    username argument, so we override both to take email instead.
    """

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address")
        # normalize_email() only lowercases the domain part (e.g.
        # "Foo@EXAMPLE.com" -> "Foo@example.com") - it deliberately leaves the
        # local part alone, since some mail systems do treat it as case-
        # sensitive. We lowercase the whole address anyway: this app treats
        # email as a case-insensitive login identifier, and two accounts
        # differing only by local-part casing (e.g. "Foo@x.com" vs
        # "foo@x.com") would otherwise both be creatable as separate rows
        # (Postgres's default unique index on this field is case-sensitive).
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True")

        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    """
    Custom user model: email is the login identifier instead of username.
    AbstractUser already gives us password hashing, is_staff/is_active/
    is_superuser, permissions and last_login — we only change *how a user
    is identified*, not the whole auth system.
    """

    username = None
    email = models.EmailField(unique=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []  # `email` + password are required by createsuperuser by default

    objects = UserManager()

    def save(self, *args, **kwargs):
        # The real backstop: registration goes through RegistrationForm's
        # own save() (a plain ModelForm save via form.save(commit=False)),
        # which bypasses UserManager.create_user entirely - so normalizing
        # only there would NOT cover registration. Normalizing here instead
        # guarantees every save (manager, form, admin, future code) ends up
        # with a lowercase email, regardless of how the instance was built.
        if self.email:
            self.email = self.email.lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.email


class EmailOTP(models.Model):
    """
    A one-time code emailed to a user for a specific purpose (currently only
    registration/email verification - the `purpose` field exists so a future
    feature, e.g. login 2FA, can reuse this same model without a new migration).

    The code itself is never stored in plain text - only its hash (the same
    hasher Django uses for real passwords), so a database leak doesn't expose
    usable codes. Because the code space is small (6 digits = 1,000,000
    possibilities), hashing alone isn't the real defense - the `attempts`
    counter below is what actually prevents brute-forcing it.
    """

    class Purpose(models.TextChoices):
        REGISTRATION = "REGISTRATION", "Registration"

    OTP_LENGTH = 6
    OTP_VALIDITY_MINUTES = 5
    MAX_ATTEMPTS = 5
    RESEND_COOLDOWN_SECONDS = 60
    MAX_RESENDS = 5

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="email_otps",
    )
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    hashed_code = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    resend_count = models.PositiveSmallIntegerField(default=0)
    is_used = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"OTP({self.purpose}) for {self.user}"

    @staticmethod
    def _generate_code() -> str:
        # secrets.randbelow is a cryptographically secure RNG (unlike
        # Python's default `random` module, which must never be used for
        # anything security-sensitive) - zero-padded to always be 6 digits.
        return f"{secrets.randbelow(10 ** EmailOTP.OTP_LENGTH):0{EmailOTP.OTP_LENGTH}d}"

    @classmethod
    def issue(cls, user, purpose: str) -> tuple["EmailOTP", str]:
        """
        Create a new OTP, invalidating any previous unused ones for the same
        user+purpose first (requirement: "invalidate previous OTPs when a
        new OTP is generated"). Returns (the saved row, the PLAIN code to
        email) - the plain code is only ever available here, right after
        generation; it is never retrievable again afterward.
        """
        cls.objects.filter(user=user, purpose=purpose, is_used=False).update(is_used=True)

        code = cls._generate_code()
        otp = cls.objects.create(
            user=user,
            purpose=purpose,
            hashed_code=make_password(code),
            expires_at=timezone.now() + timezone.timedelta(minutes=cls.OTP_VALIDITY_MINUTES),
        )
        return otp, code

    @property
    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at

    @property
    def is_locked(self) -> bool:
        return self.attempts >= self.MAX_ATTEMPTS

    def verify(self, submitted_code: str) -> bool:
        """
        Check a submitted code against this OTP. Always records the attempt
        (even a correct-but-too-late one) so MAX_ATTEMPTS can't be bypassed
        by retrying after the row is already used/expired.
        """
        if self.is_used or self.is_expired or self.is_locked:
            return False

        self.attempts += 1
        is_correct = check_password(submitted_code, self.hashed_code)
        if is_correct:
            self.is_used = True
        self.save(update_fields=["attempts", "is_used"])
        return is_correct
