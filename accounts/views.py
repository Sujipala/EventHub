from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from notifications.services import notify

from .forms import ProfileForm, SignUpForm


def register(request):
    if request.user.is_authenticated:
        return redirect("events:home")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="accounts.backends.UsernameOrEmailBackend")
        notify(user, f"Welcome to EventHub, {user.first_name}! Start exploring events near you.", kind="info", link="/events/")
        messages.success(request, "Your account has been created. Welcome aboard!")
        return redirect("events:home")
    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile(request):
    from registrations.models import Registration
    from events.models import Favorite

    user = request.user
    context = {
        "registration_count": Registration.objects.filter(user=user, status=Registration.Status.CONFIRMED).count(),
        "favorite_count": Favorite.objects.filter(user=user).count(),
    }
    return render(request, "accounts/profile.html", context)


@login_required
def profile_edit(request):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile_edit.html", {"form": form})
