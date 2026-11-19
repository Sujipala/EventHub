from django.contrib import admin

from .models import Category, Event, Favorite


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "icon", "is_active")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "city", "start_date", "organizer", "status", "is_featured", "capacity")
    list_filter = ("status", "category", "is_featured", "is_festival", "city")
    search_fields = ("title", "city", "venue", "organizer__username")
    date_hierarchy = "start_date"
    list_select_related = ("category", "organizer")
    actions = ["approve", "reject"]

    @admin.action(description="Approve selected events")
    def approve(self, request, queryset):
        queryset.update(status=Event.Status.APPROVED, rejection_reason="")

    @admin.action(description="Reject selected events")
    def reject(self, request, queryset):
        queryset.update(status=Event.Status.REJECTED)


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ("user", "event", "created_at")
