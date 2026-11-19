from django.http import HttpResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.views.decorators.cache import cache_control, never_cache
from django.views.decorators.http import require_GET
import json


@require_GET
@cache_control(max_age=3600)
def manifest(request):
    """Web App Manifest -> makes the site installable (PWA)."""
    data = {
        "name": "EventHub - Local Events & Festivals",
        "short_name": "EventHub",
        "description": "Discover local events, festivals and workshops near you.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": "#5b4bdb",
        "icons": [
            {"src": static("img/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("img/icon-512.png"), "sizes": "512x512", "type": "image/png"},
            {"src": static("img/icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    return HttpResponse(json.dumps(data), content_type="application/manifest+json")


@require_GET
@never_cache
def service_worker(request):
    """Served from the site root so its scope covers the whole app."""
    with open(__import__("django.conf").conf.settings.BASE_DIR / "static" / "js" / "sw.js", encoding="utf-8") as fh:
        body = fh.read()
    return HttpResponse(body, content_type="application/javascript")


def offline(request):
    return render(request, "offline.html")


def error_404(request, exception=None):
    return render(request, "404.html", status=404)


def error_403(request, exception=None):
    return render(request, "403.html", status=403)


def error_500(request):
    return render(request, "500.html", status=500)
