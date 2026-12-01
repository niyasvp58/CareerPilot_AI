from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .models import CV


def extract_text_from_pdf(file_obj):
    """
    Read a PDF file-like object and return (extracted_text, status).
    Never raises - any failure is reported via the status, not an exception,
    so a bad upload can't crash the request.
    """
    try:
        reader = PdfReader(file_obj)
    except (PdfReadError, ValueError):
        return "", CV.ExtractionStatus.ERROR

    if reader.is_encrypted:
        # Try the common case: encrypted with an empty/no real password.
        try:
            if reader.decrypt("") == 0:
                return "", CV.ExtractionStatus.ENCRYPTED
        except Exception:
            return "", CV.ExtractionStatus.ENCRYPTED

    try:
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception:
        return "", CV.ExtractionStatus.ERROR

    text = text.strip()
    if not text:
        return "", CV.ExtractionStatus.EMPTY
    return text, CV.ExtractionStatus.SUCCESS
