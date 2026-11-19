import io

import qrcode
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import organizer_required
from events.models import Event

from .models import Registration
from .services import RegistrationError, cancel_registration, register_user


@login_required
@require_POST
def register(request, slug):
    event = get_object_or_404(Event, slug=slug)
    try:
        reg = register_user(request.user, event.pk)
    except RegistrationError as exc:
        messages.error(request, str(exc))
        return redirect(event.get_absolute_url())
    messages.success(request, "You're in! Your ticket is below.")
    return redirect("registrations:ticket", code=reg.ticket_code)


@login_required
@require_POST
def cancel(request, slug):
    event = get_object_or_404(Event, slug=slug)
    try:
        cancel_registration(request.user, event.pk)
        messages.info(request, "Your registration has been cancelled.")
    except RegistrationError as exc:
        messages.error(request, str(exc))
    return redirect(request.POST.get("next") if request.POST.get("next", "") in {"/registrations/"} else event.get_absolute_url())


@login_required
def my_registrations(request):
    tab = request.GET.get("tab", "upcoming")
    today = timezone.localdate()
    qs = Registration.objects.filter(user=request.user).select_related("event", "event__category", "event__organizer")
    if tab == "past":
        qs = qs.filter(status="confirmed", event__end_date__lt=today).order_by("-event__start_date")
    elif tab == "cancelled":
        qs = qs.filter(status="cancelled").order_by("-cancelled_at")
    else:
        tab = "upcoming"
        qs = qs.filter(status="confirmed", event__end_date__gte=today).order_by("event__start_date", "event__start_time")
    counts = {
        "upcoming": Registration.objects.filter(user=request.user, status="confirmed", event__end_date__gte=today).count(),
        "past": Registration.objects.filter(user=request.user, status="confirmed", event__end_date__lt=today).count(),
        "cancelled": Registration.objects.filter(user=request.user, status="cancelled").count(),
    }
    return render(request, "registrations/my_registrations.html", {"registrations": qs, "tab": tab, "counts": counts})


def _ticket_for(request, code):
    reg = get_object_or_404(Registration.objects.select_related("event", "user", "event__category"), ticket_code=code)
    allowed = request.user == reg.user or reg.event.can_be_managed_by(request.user)
    if not allowed:
        raise PermissionDenied
    return reg


@login_required
def ticket(request, code):
    reg = _ticket_for(request, code)
    return render(request, "registrations/ticket.html", {"reg": reg, "event": reg.event})


@login_required
def ticket_qr(request, code):
    reg = _ticket_for(request, code)
    url = request.build_absolute_uri(reverse("registrations:checkin", kwargs={"code": reg.ticket_code}))
    img = qrcode.make(url, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return HttpResponse(buf.getvalue(), content_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@organizer_required
def checkin(request, code):
    """Opened by scanning a ticket's QR code. Only the event's organizer/admin may mark attendance."""
    reg = get_object_or_404(Registration.objects.select_related("event", "user"), ticket_code=code)
    if not reg.event.can_be_managed_by(request.user):
        raise PermissionDenied
    if request.method == "POST":
        if not reg.is_confirmed:
            messages.error(request, "This ticket belongs to a cancelled registration.")
        elif reg.attended:
            messages.warning(request, "Already checked in.")
        else:
            reg.attended, reg.attended_at = True, timezone.now()
            reg.save(update_fields=["attended", "attended_at"])
            messages.success(request, f"{reg.user.display_name} checked in successfully.")
        return redirect("registrations:checkin", code=reg.ticket_code)
    return render(request, "registrations/checkin.html", {"reg": reg, "event": reg.event})
