import io

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, StreamObject

from .models import CV
from .services import extract_text_from_pdf

User = get_user_model()


def build_pdf_bytes(text=None, encrypted_password=None):
    """Build a minimal, real, valid PDF in memory - optionally with a text
    layer and/or encryption - for testing without any fixture files on disk."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)

    if text:
        font = DictionaryObject()
        font.update({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        font_ref = writer._add_object(font)
        resources = DictionaryObject()
        font_dict = DictionaryObject()
        font_dict[NameObject("/F1")] = font_ref
        resources[NameObject("/Font")] = font_dict
        page[NameObject("/Resources")] = resources

        content_obj = StreamObject()
        content_obj.set_data(f"BT /F1 24 Tf 10 100 Td ({text}) Tj ET".encode())
        content_ref = writer._add_object(content_obj)
        page[NameObject("/Contents")] = content_ref

    if encrypted_password:
        writer.encrypt(user_password=encrypted_password)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def make_uploaded_pdf(name="resume.pdf", text="Hello World", encrypted_password=None, content=None):
    data = content if content is not None else build_pdf_bytes(text=text, encrypted_password=encrypted_password)
    return SimpleUploadedFile(name, data, content_type="application/pdf")


@pytest.fixture
def user(db):
    return User.objects.create_user(email="seeker@example.com", password="pass12345")


@pytest.fixture
def other_user(db):
    return User.objects.create_user(email="other@example.com", password="pass12345")


# --- services.extract_text_from_pdf (unit-level, no HTTP) ---

def test_extract_text_from_valid_pdf_with_text():
    pdf_bytes = build_pdf_bytes(text="Hello World")
    text, status = extract_text_from_pdf(io.BytesIO(pdf_bytes))
    assert status == CV.ExtractionStatus.SUCCESS
    assert "Hello World" in text


def test_extract_text_from_blank_pdf_is_empty_status():
    pdf_bytes = build_pdf_bytes(text=None)
    text, status = extract_text_from_pdf(io.BytesIO(pdf_bytes))
    assert status == CV.ExtractionStatus.EMPTY
    assert text == ""


def test_extract_text_from_encrypted_pdf():
    pdf_bytes = build_pdf_bytes(text="Secret", encrypted_password="secret123")
    text, status = extract_text_from_pdf(io.BytesIO(pdf_bytes))
    assert status == CV.ExtractionStatus.ENCRYPTED
    assert text == ""


def test_extract_text_from_corrupt_pdf():
    garbage = b"%PDF-1.4\nnot a real pdf body at all"
    text, status = extract_text_from_pdf(io.BytesIO(garbage))
    assert status == CV.ExtractionStatus.ERROR
    assert text == ""


# --- Upload view ---

@pytest.mark.django_db
def test_upload_requires_login(client):
    response = client.get("/cv/upload/")
    assert response.status_code == 302
    assert "/accounts/login/" in response.url


@pytest.mark.django_db
def test_successful_pdf_upload_extracts_and_stores_text(client, user):
    client.force_login(user)
    uploaded = make_uploaded_pdf(name="my resume.pdf", text="Experienced Django Developer")

    response = client.post("/cv/upload/", {"file": uploaded})
    assert response.status_code == 302

    cv = CV.objects.get(user=user)
    assert cv.original_filename == "my resume.pdf"
    assert cv.extraction_status == CV.ExtractionStatus.SUCCESS
    assert "Experienced Django Developer" in cv.extracted_text
    assert cv.file_size > 0
    # the stored filename must never be the original name (security requirement)
    assert "my resume" not in cv.file.name
    assert cv.file.name.endswith(".pdf")


@pytest.mark.django_db
def test_upload_rejects_non_pdf_file(client, user):
    client.force_login(user)
    fake = SimpleUploadedFile("resume.pdf", b"this is plain text, not a pdf", content_type="application/pdf")

    response = client.post("/cv/upload/", {"file": fake})
    assert response.status_code == 200  # redisplays form with errors
    assert not CV.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_upload_rejects_non_pdf_extension(client, user):
    client.force_login(user)
    fake = SimpleUploadedFile("resume.txt", build_pdf_bytes(text="x"), content_type="text/plain")

    response = client.post("/cv/upload/", {"file": fake})
    assert response.status_code == 200
    assert not CV.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_upload_rejects_oversized_file(client, user):
    client.force_login(user)
    oversized_content = b"%PDF-1.4\n" + b"0" * (5 * 1024 * 1024 + 1)
    oversized = SimpleUploadedFile("big.pdf", oversized_content, content_type="application/pdf")

    response = client.post("/cv/upload/", {"file": oversized})
    assert response.status_code == 200
    assert not CV.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_upload_handles_encrypted_pdf_gracefully(client, user):
    client.force_login(user)
    uploaded = make_uploaded_pdf(text="Secret", encrypted_password="secret123")

    response = client.post("/cv/upload/", {"file": uploaded})
    assert response.status_code == 302  # upload itself still succeeds

    cv = CV.objects.get(user=user)
    assert cv.extraction_status == CV.ExtractionStatus.ENCRYPTED
    assert cv.extracted_text == ""


@pytest.mark.django_db
def test_multiple_cvs_per_user(client, user):
    client.force_login(user)
    client.post("/cv/upload/", {"file": make_uploaded_pdf(name="a.pdf", text="A")})
    client.post("/cv/upload/", {"file": make_uploaded_pdf(name="b.pdf", text="B")})

    assert CV.objects.filter(user=user).count() == 2


# --- List / ownership ---

@pytest.mark.django_db
def test_list_view_only_shows_own_cvs(client, user, other_user):
    CV.objects.create(user=user, file=make_uploaded_pdf(name="mine.pdf"),
                       original_filename="mine.pdf", file_size=100)
    CV.objects.create(user=other_user, file=make_uploaded_pdf(name="theirs.pdf"),
                       original_filename="theirs.pdf", file_size=100)

    client.force_login(user)
    response = client.get("/cv/")
    assert b"mine.pdf" in response.content
    assert b"theirs.pdf" not in response.content


@pytest.mark.django_db
def test_download_blocks_other_users_cv(client, user, other_user):
    cv = CV.objects.create(user=other_user, file=make_uploaded_pdf(name="theirs.pdf"),
                            original_filename="theirs.pdf", file_size=100)
    client.force_login(user)
    response = client.get(f"/cv/{cv.pk}/download/")
    assert response.status_code == 404


@pytest.mark.django_db
def test_download_own_cv_succeeds(client, user):
    cv = CV.objects.create(user=user, file=make_uploaded_pdf(name="mine.pdf"),
                            original_filename="mine.pdf", file_size=100)
    client.force_login(user)
    response = client.get(f"/cv/{cv.pk}/download/")
    assert response.status_code == 200
    assert response["Content-Disposition"].endswith('"mine.pdf"')


@pytest.mark.django_db
def test_download_returns_404_when_underlying_file_is_missing(client, user):
    cv = CV.objects.create(user=user, file=make_uploaded_pdf(name="mine.pdf"),
                            original_filename="mine.pdf", file_size=100)
    cv.file.storage.delete(cv.file.name)  # simulate the file disappearing (e.g. ephemeral host restart)
    client.force_login(user)

    response = client.get(f"/cv/{cv.pk}/download/")

    assert response.status_code == 404
    from django.conf import settings
    assert str(settings.MEDIA_ROOT).encode() not in response.content


@pytest.mark.django_db
def test_other_user_cannot_download_cv_with_missing_file(client, user, other_user):
    cv = CV.objects.create(user=other_user, file=make_uploaded_pdf(name="theirs.pdf"),
                            original_filename="theirs.pdf", file_size=100)
    cv.file.storage.delete(cv.file.name)
    client.force_login(user)

    response = client.get(f"/cv/{cv.pk}/download/")

    assert response.status_code == 404


@pytest.mark.django_db
def test_missing_file_download_does_not_delete_cv_record(client, user):
    cv = CV.objects.create(user=user, file=make_uploaded_pdf(name="mine.pdf"),
                            original_filename="mine.pdf", file_size=100)
    cv.file.storage.delete(cv.file.name)
    client.force_login(user)

    client.get(f"/cv/{cv.pk}/download/")

    assert CV.objects.filter(pk=cv.pk).exists()


@pytest.mark.django_db
def test_delete_blocks_other_users_cv(client, user, other_user):
    cv = CV.objects.create(user=other_user, file=make_uploaded_pdf(name="theirs.pdf"),
                            original_filename="theirs.pdf", file_size=100)
    client.force_login(user)
    response = client.post(f"/cv/{cv.pk}/delete/")
    assert response.status_code == 404
    assert CV.objects.filter(pk=cv.pk).exists()


@pytest.mark.django_db
def test_delete_requires_post_confirmation(client, user):
    cv = CV.objects.create(user=user, file=make_uploaded_pdf(name="mine.pdf"),
                            original_filename="mine.pdf", file_size=100)
    client.force_login(user)

    get_response = client.get(f"/cv/{cv.pk}/delete/")
    assert get_response.status_code == 200
    assert CV.objects.filter(pk=cv.pk).exists()

    post_response = client.post(f"/cv/{cv.pk}/delete/")
    assert post_response.status_code == 302
    assert not CV.objects.filter(pk=cv.pk).exists()


@pytest.mark.django_db
def test_delete_removes_the_underlying_file_from_storage(client, user):
    cv = CV.objects.create(user=user, file=make_uploaded_pdf(name="mine.pdf"),
                            original_filename="mine.pdf", file_size=100)
    file_name = cv.file.name
    storage = cv.file.storage
    client.force_login(user)

    client.post(f"/cv/{cv.pk}/delete/")

    assert not storage.exists(file_name)


@pytest.mark.django_db
def test_delete_succeeds_even_when_underlying_file_is_already_missing(client, user):
    cv = CV.objects.create(user=user, file=make_uploaded_pdf(name="mine.pdf"),
                            original_filename="mine.pdf", file_size=100)
    cv.file.storage.delete(cv.file.name)  # simulate the file already being gone
    client.force_login(user)

    response = client.post(f"/cv/{cv.pk}/delete/")

    assert response.status_code == 302
    assert not CV.objects.filter(pk=cv.pk).exists()


@pytest.mark.django_db
def test_delete_shows_confirmation_warning_when_cv_has_analyses(client, user):
    from apps.analysis.services import get_or_create_analysis
    from apps.applications.models import Application

    cv = CV.objects.create(user=user, file=make_uploaded_pdf(name="mine.pdf"),
                            original_filename="mine.pdf", file_size=100,
                            extracted_text="Django developer.",
                            extraction_status=CV.ExtractionStatus.SUCCESS)
    application = Application.objects.create(
        user=user, company="Acme", job_title="Backend Engineer",
        job_description="Looking for a backend engineer with Django experience.",
    )
    get_or_create_analysis(user, cv, application)
    client.force_login(user)

    response = client.get(f"/cv/{cv.pk}/delete/")

    assert response.status_code == 200
    assert b"1 saved analysis result" in response.content


@pytest.mark.django_db
def test_delete_cascades_only_this_cvs_own_analyses_not_others(client, user, other_user):
    from apps.analysis.models import CVAnalysis
    from apps.analysis.services import get_or_create_analysis
    from apps.applications.models import Application

    cv = CV.objects.create(user=user, file=make_uploaded_pdf(name="mine.pdf"),
                            original_filename="mine.pdf", file_size=100,
                            extracted_text="Django developer.",
                            extraction_status=CV.ExtractionStatus.SUCCESS)
    application = Application.objects.create(
        user=user, company="Acme", job_title="Backend Engineer",
        job_description="Looking for a backend engineer with Django experience.",
    )
    this_analysis = get_or_create_analysis(user, cv, application)

    other_cv = CV.objects.create(user=other_user, file=make_uploaded_pdf(name="theirs.pdf"),
                                  original_filename="theirs.pdf", file_size=100,
                                  extracted_text="Other developer.",
                                  extraction_status=CV.ExtractionStatus.SUCCESS)
    other_application = Application.objects.create(
        user=other_user, company="Globex", job_title="Frontend Engineer",
        job_description="Looking for a frontend engineer.",
    )
    other_analysis = get_or_create_analysis(other_user, other_cv, other_application)

    client.force_login(user)
    response = client.post(f"/cv/{cv.pk}/delete/")

    assert response.status_code == 302
    assert not CVAnalysis.objects.filter(pk=this_analysis.pk).exists()
    assert CVAnalysis.objects.filter(pk=other_analysis.pk).exists()
    assert Application.objects.filter(pk=application.pk).exists()
    assert Application.objects.filter(pk=other_application.pk).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("status,expected_badge", [
    (CV.ExtractionStatus.SUCCESS, b"Text extracted"),
    (CV.ExtractionStatus.EMPTY, b"No extractable text"),
    (CV.ExtractionStatus.ENCRYPTED, b"No extractable text"),
    (CV.ExtractionStatus.ERROR, b"Could not read PDF"),
])
def test_list_view_shows_correct_badge_per_extraction_status(client, user, status, expected_badge):
    CV.objects.create(
        user=user, file=make_uploaded_pdf(name="mine.pdf"),
        original_filename="mine.pdf", file_size=100, extraction_status=status,
    )
    client.force_login(user)
    response = client.get("/cv/")
    assert expected_badge in response.content
