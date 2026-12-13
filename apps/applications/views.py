from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.db.models.functions import TruncMonth
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render

from apps.analysis.models import CVAnalysis
from apps.cv.models import CV

from .forms import ApplicationForm
from .models import Application

# Status → chart colour, kept here (not in the template) so the chart's
# colour key stays in one place and matches the existing stat-tile colours
# (offer=green, rejected=red) used elsewhere on the dashboard.
_STATUS_CHART_COLORS = {
    Application.Status.SAVED: "var(--color-text-secondary)",
    Application.Status.APPLIED: "var(--color-brand-blue)",
    Application.Status.INTERVIEW: "var(--color-brand-violet)",
    Application.Status.OFFER: "#059669",
    Application.Status.REJECTED: "#dc2626",
}


@login_required
def dashboard(request):
    applications = Application.objects.filter(user=request.user)

    # One query: group by status and count, instead of 5 separate .count() calls.
    counts_by_status = {
        row["status"]: row["count"]
        for row in applications.values("status").annotate(count=Count("id"))
    }
    # Kept exactly as before (same 6 keys) - existing tests assert this
    # dict's exact shape, and other dashboard data is passed separately.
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

    # Status breakdown for the chart - percentages computed here (not in the
    # template, which can't do division) and only for statuses that actually
    # have at least one application, so the chart never implies a status
    # exists with 0% of a segment.
    status_breakdown = []
    if stats["total"]:
        for status, label in Application.Status.choices:
            count = counts_by_status.get(status, 0)
            if count:
                status_breakdown.append({
                    "label": label,
                    "count": count,
                    "percent": round(count / stats["total"] * 100, 1),
                    "color": _STATUS_CHART_COLORS[status],
                })

    user_cvs = CV.objects.filter(user=request.user)
    cv_stats = {
        "count": user_cvs.count(),
        # CV.Meta.ordering = ["-uploaded_at"], so .first() is the most recent.
        "latest": user_cvs.first(),
    }

    analyses = (
        CVAnalysis.objects.filter(user=request.user)
        .select_related("cv", "application")
    )
    analysis_stats = {
        "count": analyses.count(),
        # CVAnalysis.Meta.ordering = ["-created_at"]; slicing avoids a 2nd count query.
        "recent": list(analyses[:3]),
    }

    # "Applications over time" is only meaningful once there's more than one
    # month of activity to compare - otherwise it's a single bar, which
    # doesn't show a trend and could read as a misleading/empty chart.
    months_with_applications = (
        applications.annotate(month=TruncMonth("created_at"))
        .values("month")
        .distinct()
        .count()
    )
    applications_by_month = None
    if months_with_applications >= 2:
        rows = (
            applications.annotate(month=TruncMonth("created_at"))
            .values("month")
            .annotate(count=Count("id"))
            .order_by("month")
        )
        max_count = max(row["count"] for row in rows)
        applications_by_month = [
            {
                "label": row["month"].strftime("%b %Y"),
                "count": row["count"],
                "percent": round(row["count"] / max_count * 100, 1),
            }
            for row in rows
        ]

    return render(
        request,
        "applications/dashboard.html",
        {
            "stats": stats,
            "recent_applications": recent_applications,
            "status_breakdown": status_breakdown,
            "cv_stats": cv_stats,
            "analysis_stats": analysis_stats,
            "applications_by_month": applications_by_month,
        },
    )


@login_required
def application_list(request):
    all_applications = Application.objects.filter(user=request.user)

    valid_statuses = {choice.value for choice in Application.Status}
    status_filter = request.GET.get("status")
    if status_filter not in valid_statuses:
        status_filter = ""

    applications = all_applications
    if status_filter:
        applications = applications.filter(status=status_filter)

    return render(
        request,
        "applications/list.html",
        {
            "applications": applications,
            "has_any_applications": all_applications.exists(),
            "status_filter": status_filter,
            "status_choices": Application.Status.choices,
        },
    )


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
