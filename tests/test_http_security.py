import pytest

from mcp_metu.http_security import SecurityError, normalize_odtuclass_url, validate_metu_url


def test_validate_metu_url_accepts_odtuclass():
    url = "https://odtuclass2026f.metu.edu.tr/webservice/rest/server.php"
    assert validate_metu_url(url) == url


def test_validate_metu_url_rejects_http():
    with pytest.raises(SecurityError):
        validate_metu_url("http://odtuclass2026f.metu.edu.tr/")


def test_validate_metu_url_rejects_non_metu_host():
    with pytest.raises(SecurityError):
        validate_metu_url("https://evil.example.com/odtuclass2026f.metu.edu.tr")


def test_normalize_odtuclass_url_strips_path():
    assert (
        normalize_odtuclass_url("https://odtuclass2026f.metu.edu.tr/login/index.php")
        == "https://odtuclass2026f.metu.edu.tr"
    )
