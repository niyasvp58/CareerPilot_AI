from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from apps.applications.models import Application
from apps.cv.models import CV

from .forms import RunAnalysisForm
from .models import CVAnalysis
from .services import AnalysisError, get_or_create_analysis


@login_required
def analysis_list(request):
    analyses = CVAnalysis.objects.filter(user=request.user)
    return render(request, "analysis/list.html", {"analyses": analyses})


@login_required
def analysis_run(request):
    # Scoped existence checks only, for the template's precondition empty
    # states - the view still re-fetches/validates both objects below
    # regardless of what's shown here; this never replaces that check.
    has_cv = CV.objects.filter(user=request.user).exists()
    has_application = Application.objects.filter(user=request.user).exists()

    error = None
    if request.method == "POST":
        form = RunAnalysisForm(request.POST, user=request.user)
        if form.is_valid():
            # Never trust the submitted IDs directly: re-fetch both objects
            # scoped to request.user, regardless of what the form's queryset
            # already restricted to - this is the real security boundary.
            cv = get_object_or_404(CV, pk=form.cleaned_data["cv"].pk, user=request.user)
            application = get_object_or_404(
                Application, pk=form.cleaned_data["application"].pk, user=request.user
            )
            try:
                analysis = get_or_create_analysis(request.user, cv, application)
            except AnalysisError as exc:
                error = str(exc)
            else:
                return redirect("analysis:detail", pk=analysis.pk)
    else:
        form = RunAnalysisForm(user=request.user)
    return render(
        request, "analysis/run.html",
        {"form": form, "error": error, "has_cv": has_cv, "has_application": has_application},
    )


@login_required
def analysis_detail(request, pk):
    analysis = get_object_or_404(CVAnalysis, pk=pk, user=request.user)
    return render(request, "analysis/detail.html", {"analysis": analysis})
