from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from .forms import CVUploadForm
from .models import CV
from .services import extract_text_from_pdf


@login_required
def cv_list(request):
    cvs = CV.objects.filter(user=request.user)
    return render(request, "cv/list.html", {"cvs": cvs})


@login_required
def cv_upload(request):
    if request.method == "POST":
        form = CVUploadForm(request.POST, request.FILES)
        if form.is_valid():
            uploaded_file = form.cleaned_data["file"]

            cv = CV(
                user=request.user,
                file=uploaded_file,
                original_filename=uploaded_file.name[:255],
                file_size=uploaded_file.size,
            )
            cv.save()

            # Extract text after saving so cv.file points at the stored copy.
            cv.file.open("rb")
            try:
                text, status = extract_text_from_pdf(cv.file)
            finally:
                cv.file.close()
            cv.extracted_text = text
            cv.extraction_status = status
            cv.save(update_fields=["extracted_text", "extraction_status"])

            return redirect("cv:list")
    else:
        form = CVUploadForm()
    return render(request, "cv/upload.html", {"form": form})


@login_required
def cv_download(request, pk):
    cv = get_object_or_404(CV, pk=pk, user=request.user)
    if not cv.file.storage.exists(cv.file.name):
        # The database record is kept - only the underlying file on disk is
        # gone (e.g. an ephemeral host restarted). Report it as a clean 404
        # rather than letting FileNotFoundError surface as an unhandled 500.
        raise Http404("This CV's file is no longer available.")
    return FileResponse(
        cv.file.open("rb"),
        as_attachment=True,
        filename=cv.original_filename or "cv.pdf",
    )


@login_required
def cv_delete(request, pk):
    cv = get_object_or_404(CV, pk=pk, user=request.user)
    if request.method == "POST":
        cv.file.delete(save=False)  # remove the file from storage too, not just the row
        cv.delete()
        return redirect("cv:list")
    return render(request, "cv/confirm_delete.html", {
        "cv": cv,
        "analysis_count": cv.analyses.count(),
    })
