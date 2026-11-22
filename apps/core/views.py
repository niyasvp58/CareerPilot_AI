from django.shortcuts import render
from django.utils import timezone


def home(request):
    return render(request, "core/home.html")


def ping(request):
    return render(request, "core/_ping_result.html", {"now": timezone.now()})
