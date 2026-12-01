from django.contrib import admin

from .models import Application


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ["job_title", "company", "status", "user", "application_date"]
    list_filter = ["status"]
    search_fields = ["job_title", "company", "user__email"]
