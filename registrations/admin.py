from django.contrib import admin

from .models import Registration


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ("user", "event", "status", "attended", "created_at")
    list_filter = ("status", "attended")
    search_fields = ("user__username", "event__title")
    list_select_related = ("user", "event")
    readonly_fields = ("ticket_code",)
