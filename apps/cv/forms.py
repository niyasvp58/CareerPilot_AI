from django import forms

MAX_UPLOAD_SIZE = 5 * 1024 * 1024  # 5 MB
PDF_MAGIC_BYTES = b"%PDF-"


class CVUploadForm(forms.Form):
    file = forms.FileField(
        label="PDF file (max 5 MB)",
        widget=forms.ClearableFileInput(attrs={
            "accept": "application/pdf",
            "data-filename-preview": "cv-selected-filename",
            "aria-describedby": "cv-selected-filename",
        }),
    )

    def clean_file(self):
        uploaded_file = self.cleaned_data["file"]

        if uploaded_file.size > MAX_UPLOAD_SIZE:
            raise forms.ValidationError("File is too large. Maximum size is 5 MB.")

        if not uploaded_file.name.lower().endswith(".pdf"):
            raise forms.ValidationError("Only PDF files are accepted.")

        # Check the actual file content, not just the extension/content-type header
        # the browser sent (both are trivially spoofable).
        header = uploaded_file.read(len(PDF_MAGIC_BYTES))
        uploaded_file.seek(0)  # reset so the rest of the code can still read the file
        if header != PDF_MAGIC_BYTES:
            raise forms.ValidationError("This file does not look like a valid PDF.")

        return uploaded_file
