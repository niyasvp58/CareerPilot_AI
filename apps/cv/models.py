import uuid

from django.conf import settings
from django.db import models


def cv_upload_path(instance, filename):
    # Never use the original filename for the stored path - generate our own.
    return f"cvs/user_{instance.user_id}/{uuid.uuid4().hex}.pdf"


class CV(models.Model):
    class ExtractionStatus(models.TextChoices):
        SUCCESS = "SUCCESS", "Success"
        EMPTY = "EMPTY", "No extractable text"
        ENCRYPTED = "ENCRYPTED", "Encrypted PDF"
        ERROR = "ERROR", "Could not read PDF"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cvs",
    )
    file = models.FileField(upload_to=cv_upload_path)
    original_filename = models.CharField(max_length=255)
    file_size = models.PositiveIntegerField()
    extracted_text = models.TextField(blank=True)
    extraction_status = models.CharField(
        max_length=20,
        choices=ExtractionStatus.choices,
        default=ExtractionStatus.EMPTY,
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return f"{self.original_filename} ({self.user})"
