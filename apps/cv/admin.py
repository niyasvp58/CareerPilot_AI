from django.contrib import admin

from .models import CV


@admin.register(CV)
class CVAdmin(admin.ModelAdmin):
    list_display = ["original_filename", "user", "extraction_status", "file_size", "uploaded_at"]
    list_filter = ["extraction_status"]
    search_fields = ["original_filename", "user__email"]
