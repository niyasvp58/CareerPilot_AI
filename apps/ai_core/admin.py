from django.contrib import admin

from .models import AIInteraction


@admin.register(AIInteraction)
class AIInteractionAdmin(admin.ModelAdmin):
    list_display = ["feature", "status", "user", "prompt_tokens", "completion_tokens", "created_at"]
    list_filter = ["feature", "status"]
    search_fields = ["user__email"]
    readonly_fields = [f.name for f in AIInteraction._meta.get_fields() if f.concrete]
