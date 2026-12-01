from django.contrib import admin

from .models import CVAnalysis


@admin.register(CVAnalysis)
class CVAnalysisAdmin(admin.ModelAdmin):
    list_display = ["user", "cv", "application", "match_score", "created_at"]
    list_filter = ["match_score"]
    search_fields = ["user__email", "cv__original_filename", "application__job_title"]
