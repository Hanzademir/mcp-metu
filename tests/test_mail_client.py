from email.message import EmailMessage

import pytest

from mcp_metu import server
from mcp_metu.credentials import Credentials
from mcp_metu.http_security import SecurityError
from mcp_metu.mail_client import (
    FOOTER_EN,
    FOOTER_TR,
    MetuMailClient,
    MetuMailError,
    build_outgoing_email,
    decode_mime_header,
    extract_email_body_and_attachments,
    resolve_mail_footer,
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
        assert res["preview"]["footer"] == FOOTER_EN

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


def test_mail_footer_localization_and_html(tmp_path):
    assert resolve_mail_footer("Deneme", "Merhaba hocam") == FOOTER_TR
    assert resolve_mail_footer("Office hours", "Hello professor") == FOOTER_EN
    assert resolve_mail_footer("Test", "Hi", lang="tr") == FOOTER_TR
    assert resolve_mail_footer("Deneme", "Merhaba", lang="en") == FOOTER_EN

    pdf = tmp_path / "schedule.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")

    msg, footer = build_outgoing_email(
        sender="e123456@metu.edu.tr",
        to=["e123456@metu.edu.tr"],
        subject="deneme",
        body="Merhaba",
        attachments=[pdf],
    )
    assert footer == FOOTER_TR
    html_part = msg.get_body(preferencelist=("html",))
    assert html_part is not None
    html_content = html_part.get_content()
    assert "font-size:11px" in html_content
    assert FOOTER_TR in html_content
    att_names = [a.get_filename() for a in msg.iter_attachments()]
    assert att_names == ["schedule.pdf"]
