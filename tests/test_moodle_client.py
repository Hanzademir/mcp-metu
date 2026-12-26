from pathlib import Path

import httpx
import pytest

from mcp_metu.config import Settings
from mcp_metu.credentials import Credentials
from mcp_metu.moodle_client import ODTUClassAuthError, ODTUClassClient, ODTUClassError


def _make_settings(tmp_path: Path) -> Settings:
    return Settings(
        odtuclass_url="https://odtuclass2026f.metu.edu.tr",
        data_dir=tmp_path,
        downloads_dir=tmp_path / "downloads",
        state_file=tmp_path / "state.json",
    )


def test_authenticate_and_get_courses(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login/token.php":
            return httpx.Response(200, json={"token": "tok_abc123"})
        if request.url.path == "/webservice/rest/server.php":
            body = request.content.decode("utf-8")
            if "wsfunction=core_webservice_get_site_info" in body:
                return httpx.Response(
                    200,
                    json={
                        "userid": 42,
                        "username": "e123456",
                        "fullname": "Test Student",
                        "sitename": "ODTUCLASS 2026-2027 FALL",
                    },
                )
            if "wsfunction=core_enrol_get_users_courses" in body:
                return httpx.Response(
                    200,
                    json=[
                        {
                            "id": 101,
                            "shortname": "EEE201-2026F",
                            "fullname": "EEE201 Circuit Theory I",
                        },
                        {
                            "id": 102,
                            "shortname": "MATH219-2026F",
                            "fullname": "MATH219 Introduction to Differential Equations",
                        },
                    ],
                )
        return httpx.Response(404)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = ODTUClassClient(
        credentials=Credentials(username="e123456", password="secret"),
        settings=_make_settings(tmp_path),
        http_client=http,
    )

    courses = client.get_courses()
    assert len(courses) == 2
    assert client.resolve_course("EEE201")["id"] == 101
    assert client.resolve_course("102")["shortname"] == "MATH219-2026F"

    with pytest.raises(ODTUClassError):
        client.resolve_course("NONEXISTENT")


def test_token_auto_refresh_on_invalidtoken(tmp_path: Path):
    calls = {"site_info": 0, "login": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login/token.php":
            calls["login"] += 1
            return httpx.Response(200, json={"token": "fresh_token"})
        if request.url.path == "/webservice/rest/server.php":
            calls["site_info"] += 1
            if calls["site_info"] == 1:
                return httpx.Response(
                    200,
                    json={
                        "exception": "moodle_exception",
                        "errorcode": "invalidtoken",
                        "message": "Invalid token",
                    },
                )
            return httpx.Response(200, json={"userid": 7, "fullname": "Refreshed User"})
        return httpx.Response(404)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = ODTUClassClient(
        credentials=Credentials(username="e123456", password="secret", token="stale_token"),
        settings=_make_settings(tmp_path),
        http_client=http,
    )

    info = client.get_site_info()
    assert info["fullname"] == "Refreshed User"
    assert calls["login"] == 1
    assert calls["site_info"] == 2


def test_missing_credentials_raises_auth_error(tmp_path: Path):
    client = ODTUClassClient(
        credentials=Credentials(),
        settings=_make_settings(tmp_path),
        http_client=httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200))),
    )
    with pytest.raises(ODTUClassAuthError):
        client.get_site_info()


def test_download_file_injects_token(tmp_path: Path):
    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(200, content=b"Lecture notes content")

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = ODTUClassClient(
        credentials=Credentials(token="tok_dl"),
        settings=_make_settings(tmp_path),
        http_client=http,
    )

    dest = client.download_file(
        "https://odtuclass2026f.metu.edu.tr/webservice/pluginfile.php/12/mod_resource/content/1/syllabus.txt",
        course_id=101,
    )
    assert dest.exists()
    assert dest.read_text(encoding="utf-8") == "Lecture notes content"
    assert "token=tok_dl" in seen_urls[0]


def test_download_file_oversize_cleans_up_on_windows(tmp_path: Path):
    settings = Settings(
        odtuclass_url="https://odtuclass2026f.metu.edu.tr",
        data_dir=tmp_path,
        downloads_dir=tmp_path / "downloads",
        state_file=tmp_path / "state.json",
        max_download_bytes=10,
    )
    http = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=b"x" * 100))
    )
    client = ODTUClassClient(
        credentials=Credentials(token="tok_dl"),
        settings=settings,
        http_client=http,
    )

    with pytest.raises(ODTUClassError, match="maximum download size"):
        client.download_file(
            "https://odtuclass2026f.metu.edu.tr/webservice/pluginfile.php/1/big.pdf",
            course_id=101,
        )
    assert not (tmp_path / "downloads" / "course_101" / "big.pdf").exists()
