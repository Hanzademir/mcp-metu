from pathlib import Path

import httpx
import pytest

from mcp_metu import server
from mcp_metu.config import Settings
from mcp_metu.credentials import Credentials
from mcp_metu.moodle_client import ODTUClassClient, ODTUClassError


def _make_client(tmp_path: Path, handler) -> ODTUClassClient:
    return ODTUClassClient(
        credentials=Credentials(token="tok_write"),
        settings=Settings(
            odtuclass_url="https://odtuclass2026f.metu.edu.tr",
            data_dir=tmp_path,
            downloads_dir=tmp_path / "downloads",
            state_file=tmp_path / "state.json",
        ),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_write_tools_dry_run_makes_no_http_calls(tmp_path: Path):
    called = False

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    hw = tmp_path / "hw1.pdf"
    hw.write_bytes(b"%PDF-1.4 test")

    server.set_client(_make_client(tmp_path, handler))
    try:
        r1 = server.submit_assignment(assign_id=10, file_path=str(hw))
        r2 = server.reply_to_forum_post(post_id=20, subject="Re: Q1", message="Thanks")
        r3 = server.create_forum_discussion(forum_id=30, subject="Question", message="Hello")
        r4 = server.set_activity_completion(cmid=40, completed=True)

        for res in (r1, r2, r3, r4):
            assert res["dry_run"] is True
        assert called is False
    finally:
        server.set_client(None)


def test_submit_assignment_confirmed_uploads_and_saves_draft(tmp_path: Path):
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path == "/webservice/upload.php":
            return httpx.Response(200, json=[{"itemid": 9991, "filename": "hw1.pdf"}])
        body = request.content.decode("utf-8")
        if "wsfunction=mod_assign_save_submission" in body:
            assert "plugindata%5Bfiles_filemanager%5D=9991" in body
            return httpx.Response(200, json=[])
        if "wsfunction=mod_assign_submit_for_grading" in body:
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    hw = tmp_path / "hw1.pdf"
    hw.write_bytes(b"%PDF-1.4 test")

    server.set_client(_make_client(tmp_path, handler))
    try:
        res = server.submit_assignment(
            assign_id=10,
            file_path=str(hw),
            submit_for_grading=True,
            confirm=True,
        )
        assert res["executed"] is True
        assert res["draft_itemid"] == 9991
        assert res["submitted_for_grading"] is True
        assert "/webservice/upload.php" in seen
    finally:
        server.set_client(None)


def test_forum_completion_and_message_confirmed(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode("utf-8")
        if "wsfunction=mod_forum_add_discussion_post" in body:
            return httpx.Response(200, json={"postid": 555, "warnings": []})
        if "wsfunction=mod_forum_add_discussion" in body:
            return httpx.Response(200, json={"discussionid": 666, "warnings": []})
        if "wsfunction=core_completion_update_activity_completion_status_manually" in body:
            return httpx.Response(200, json={"status": True, "warnings": []})
        return httpx.Response(404)

    server.set_client(_make_client(tmp_path, handler))
    try:
        assert server.reply_to_forum_post(1, "Re", "Body", confirm=True)["post_id"] == 555
        assert (
            server.create_forum_discussion(2, "Sub", "Body", confirm=True)["discussion_id"] == 666
        )
        assert server.set_activity_completion(3, completed=True, confirm=True)["status"] is True
    finally:
        server.set_client(None)


def test_writes_disabled_kill_switch(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MCP_METU_ODTUCLASS_WRITES", "0")
    server.set_client(_make_client(tmp_path, lambda _: httpx.Response(200)))
    try:
        with pytest.raises(ODTUClassError, match="disabled"):
            server.reply_to_forum_post(1, "Re", "Body", confirm=False)
    finally:
        server.set_client(None)
