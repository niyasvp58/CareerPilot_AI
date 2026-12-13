from django.shortcuts import redirect, render
from django.utils import timezone


def home(request):
    if request.user.is_authenticated:
        return redirect("applications:dashboard")
    return render(request, "core/home.html")


def ping(request):
    return render(request, "core/_ping_result.html", {"now": timezone.now()})
