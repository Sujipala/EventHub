from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class EventHubUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "city", "is_active", "date_joined")
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("username", "email", "first_name", "last_name", "city")
    fieldsets = UserAdmin.fieldsets + (
        ("EventHub profile", {"fields": ("role", "phone", "city", "state", "bio", "avatar", "organization_name")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + ((None, {"fields": ("email", "role")}),)
