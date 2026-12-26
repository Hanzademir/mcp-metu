from email.message import EmailMessage

import pytest

from mcp_metu import server
from mcp_metu.credentials import Credentials
from mcp_metu.http_security import SecurityError
from mcp_metu.mail_client import (
    MetuMailClient,
    MetuMailError,
    decode_mime_header,
    extract_email_body_and_attachments,
)


def test_mail_client_rejects_non_metu_host():
    with pytest.raises(SecurityError):
        MetuMailClient(
            credentials=Credentials(username="e123456", password="pw"),
            imap_host="imap.evil.com",
        )


def test_decode_mime_header_and_extract_body():
    msg = EmailMessage()
    msg["Subject"] = "=?UTF-8?B?T0RUw5wgRHV5dXJ1?="
    msg.set_content("Merhaba ODTÜ öğrencisi.")
    msg.add_attachment(b"PDFDATA", maintype="application", subtype="pdf", filename="syllabus.pdf")

    assert decode_mime_header(msg["Subject"]) == "ODTÜ Duyuru"
    body, attachments = extract_email_body_and_attachments(msg)
    assert "Merhaba ODTÜ öğrencisi." in body
    assert len(attachments) == 1
    assert attachments[0]["filename"] == "syllabus.pdf"
    assert attachments[0]["size_bytes"] == 7


def test_mail_send_dry_run_and_kill_switch(monkeypatch):
    client = MetuMailClient(credentials=Credentials(username="e123456", password="pw"))
    server.set_mail_client(client)
    try:
        res = server.mail_send_email(
            to=["prof@metu.edu.tr"],
            subject="Office hours",
            body="Hello professor.",
            confirm=False,
        )
        assert res["dry_run"] is True
        assert res["preview"]["from"] == "e123456@metu.edu.tr"

        monkeypatch.setenv("MCP_METU_MAIL_WRITES", "0")
        with pytest.raises(MetuMailError, match="disabled"):
            server.mail_send_email(
                to=["prof@metu.edu.tr"],
                subject="Office hours",
                body="Hello professor.",
                confirm=False,
            )
    finally:
        server.set_mail_client(None)
