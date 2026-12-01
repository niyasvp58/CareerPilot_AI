import pytest


@pytest.fixture(autouse=True)
def _use_tmp_media_root(settings, tmp_path):
    """
    File uploads in tests write real files to disk - unlike DB writes, this
    isn't rolled back when a test's transaction rolls back. Without this,
    every test run that uploads a file (apps.cv, apps.analysis) leaves
    orphaned PDFs in the real media/ directory forever. Pointing MEDIA_ROOT
    at a pytest-managed tmp_path means every test run's files are written
    somewhere that gets cleaned up automatically, never touching real media/.
    """
    settings.MEDIA_ROOT = tmp_path
