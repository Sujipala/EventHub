from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from core import views as core_views
from events.api import CategoryViewSet, EventViewSet

router = DefaultRouter()
router.register("events", EventViewSet, basename="api-event")
router.register("categories", CategoryViewSet, basename="api-category")

urlpatterns = [
    path("django-admin/", admin.site.urls),  # built-in data admin (separate from the custom /manage/ panel)
    path("accounts/", include("accounts.urls")),
    path("registrations/", include("registrations.urls")),
    path("notifications/", include("notifications.urls")),
    path("manage/", include("dashboard.urls")),
    path("api/", include(router.urls)),
    # PWA
    path("manifest.webmanifest", core_views.manifest, name="manifest"),
    path("sw.js", core_views.service_worker, name="service_worker"),
    path("offline/", core_views.offline, name="offline"),
    path("", include("events.urls")),
]

if settings.DEBUG or settings.SERVE_MEDIA:
    from django.views.static import serve

    urlpatterns += [path("media/<path:path>", serve, {"document_root": settings.MEDIA_ROOT})]

handler404 = "core.views.error_404"
handler403 = "core.views.error_403"
handler500 = "core.views.error_500"
