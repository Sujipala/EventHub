from django.conf import settings


def site(request):
    return {"SITE_NAME": "EventHub", "DEBUG": settings.DEBUG}
