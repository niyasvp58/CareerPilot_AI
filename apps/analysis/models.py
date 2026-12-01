from django.conf import settings
from django.db import models


class CVAnalysis(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cv_analyses",
    )
    cv = models.ForeignKey(
        "cv.CV",
        on_delete=models.CASCADE,
        related_name="analyses",
    )
    application = models.ForeignKey(
        "applications.Application",
        on_delete=models.CASCADE,
        related_name="analyses",
    )
    ai_interaction = models.ForeignKey(
        "ai_core.AIInteraction",
        on_delete=models.CASCADE,
        related_name="cv_analyses",
    )

    match_score = models.PositiveSmallIntegerField()
    strengths = models.JSONField(default=list)
    missing_skills = models.JSONField(default=list)
    relevant_experience = models.JSONField(default=list)
    suggestions = models.JSONField(default=list)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "cv", "application"],
                name="unique_analysis_per_cv_and_application",
            )
        ]

    def __str__(self):
        return f"Analysis: {self.cv.original_filename} vs {self.application.job_title}"
