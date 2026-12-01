from django.conf import settings
from django.db import models


class AIInteraction(models.Model):
    class Feature(models.TextChoices):
        CV_ANALYSIS = "CV_ANALYSIS", "CV Analysis"
        JOB_MATCH = "JOB_MATCH", "Job Match"
        INTERVIEW_PREP = "INTERVIEW_PREP", "Interview Prep"

    class Status(models.TextChoices):
        SUCCESS = "SUCCESS", "Success"
        ERROR = "ERROR", "Error"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_interactions",
    )
    feature = models.CharField(max_length=30, choices=Feature.choices)
    status = models.CharField(max_length=10, choices=Status.choices)
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.feature} - {self.status} ({self.user})"
