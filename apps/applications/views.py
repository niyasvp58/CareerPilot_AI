from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render

from .forms import ApplicationForm
from .models import Application


@login_required
def dashboard(request):
    applications = Application.objects.filter(user=request.user)

    # One query: group by status and count, instead of 5 separate .count() calls.
    counts_by_status = {
        row["status"]: row["count"]
        for row in applications.values("status").annotate(count=Count("id"))
    }
    stats = {
        "total": sum(counts_by_status.values()),
        "saved": counts_by_status.get(Application.Status.SAVED, 0),
        "applied": counts_by_status.get(Application.Status.APPLIED, 0),
        "interview": counts_by_status.get(Application.Status.INTERVIEW, 0),
        "offer": counts_by_status.get(Application.Status.OFFER, 0),
        "rejected": counts_by_status.get(Application.Status.REJECTED, 0),
    }

    # Meta.ordering = ["-created_at"] already sorts newest-first; just slice it.
    recent_applications = applications[:5]

    return render(
        request,
        "applications/dashboard.html",
        {"stats": stats, "recent_applications": recent_applications},
    )


@login_required
def application_list(request):
    applications = Application.objects.filter(user=request.user)
    return render(request, "applications/list.html", {"applications": applications})


@login_required
def application_create(request):
    if request.method == "POST":
        form = ApplicationForm(request.POST)
        if form.is_valid():
            application = form.save(commit=False)
            application.user = request.user
            application.save()
            return redirect("applications:detail", pk=application.pk)
    else:
        form = ApplicationForm()
    return render(request, "applications/form.html", {"form": form, "mode": "create"})


@login_required
def application_detail(request, pk):
    application = get_object_or_404(Application, pk=pk, user=request.user)
    return render(request, "applications/detail.html", {"application": application})


@login_required
def application_update(request, pk):
    application = get_object_or_404(Application, pk=pk, user=request.user)
    if request.method == "POST":
        form = ApplicationForm(request.POST, instance=application)
        if form.is_valid():
            form.save()
            return redirect("applications:detail", pk=application.pk)
    else:
        form = ApplicationForm(instance=application)
    return render(
        request,
        "applications/form.html",
        {"form": form, "mode": "edit", "application": application},
    )


@login_required
def application_delete(request, pk):
    application = get_object_or_404(Application, pk=pk, user=request.user)
    if request.method == "POST":
        application.delete()
        return redirect("applications:list")
    return render(request, "applications/confirm_delete.html", {"application": application})


@login_required
def application_status_update(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    application = get_object_or_404(Application, pk=pk, user=request.user)
    new_status = request.POST.get("status")
    valid_statuses = {choice.value for choice in Application.Status}
    if new_status in valid_statuses:
        application.status = new_status
        application.save(update_fields=["status", "updated_at"])
    return render(request, "applications/_status_badge.html", {"application": application})
