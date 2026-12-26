"""METU (ODTÜ) Webmail client over IMAP (993/SSL) and SMTP (465/SSL)."""

from __future__ import annotations

import email
import html as html_lib
import imaplib
import mimetypes
import os
import re
import smtplib
import ssl
from email.header import decode_header
from email.message import EmailMessage, Message
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from mcp_metu.credentials import Credentials, load_credentials
from mcp_metu.http_security import SecurityError

DEFAULT_IMAP_HOST = "imap.metu.edu.tr"
DEFAULT_IMAP_PORT = 993
DEFAULT_SMTP_HOST = "smtp.metu.edu.tr"
DEFAULT_SMTP_PORT = 465
MAX_BODY_CHARS = 25_000

_FOLDER_RE = re.compile(r'"(?P<name>[^"]+)"\s*$')
_TR_CHAR_RE = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
_TR_WORD_RE = re.compile(
    r"\b(?:merhaba|selam|hocam|saygilarimla|tesekkur|tesekkurler|iyi|gunler|calismalar|deneme|ders|odev|sinav|icin|ile|ve|bir)\b",
    re.IGNORECASE,
)

FOOTER_TR = "metu-mcp ile gönderildi"
FOOTER_EN = "sent with metu-mcp"


def resolve_mail_footer(subject: str, body: str, *, lang: str | None = None) -> str:
    """Choose Turkish or English footer based on explicit lang or message text."""
    if lang:
        norm = lang.strip().lower()
        if norm.startswith("tr"):
            return FOOTER_TR
        if norm.startswith("en"):
            return FOOTER_EN
    combined = f"{subject} {body}"
    if _TR_CHAR_RE.search(combined) or _TR_WORD_RE.search(combined):
        return FOOTER_TR
    return FOOTER_EN


def build_outgoing_email(
    *,
    sender: str,
    to: list[str],
    subject: str,
    body: str,
    cc: list[str] | None = None,
    attachments: list[str | Path] | None = None,
    lang: str | None = None,
) -> tuple[EmailMessage, str]:
    """Build a multipart/alternative EmailMessage with a tiny localized metu-mcp footer and optional attachments."""
    footer = resolve_mail_footer(subject, body, lang=lang)
    body_clean = body.rstrip()

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg["Subject"] = subject

    plain_full = f"{body_clean}\n\n--\n{footer}\n"
    msg.set_content(plain_full)

    escaped_body = html_lib.escape(body_clean).replace("\n", "<br>\n")
    html_full = (
        "<!DOCTYPE html><html><body>"
        f'<div style="font-family:sans-serif;font-size:14px;line-height:1.5;">{escaped_body}</div>'
        f'<p style="margin-top:16px;font-size:11px;color:#888888;">{html_lib.escape(footer)}</p>'
        "</body></html>"
    )
    msg.add_alternative(html_full, subtype="html")

    for raw_path in attachments or []:
        path = Path(raw_path).expanduser()
        if not path.is_file():
            raise MetuMailError(f"Attachment file not found: {path}")
        ctype, _ = mimetypes.guess_type(str(path))
        maintype, subtype = ctype.split("/", 1) if ctype else ("application", "octet-stream")
        msg.add_attachment(
            path.read_bytes(),
            maintype=maintype,
            subtype=subtype,
            filename=path.name,
        )

    return msg, footer


class MetuMailError(RuntimeError):
    """Base error for METU Mail IMAP/SMTP failures."""


def _validate_mail_host(host: str) -> str:
    cleaned = host.strip().lower()
    if not cleaned or (cleaned != "metu.edu.tr" and not cleaned.endswith(".metu.edu.tr")):
        raise SecurityError(f"Refusing to send METU mail credentials to non-METU host: {host!r}")
    return cleaned


def decode_mime_header(value: str | None) -> str:
    """Decode RFC 2047 MIME-encoded email headers safely."""
    if not value:
        return ""
    parts: list[str] = []
    for chunk, charset in decode_header(value):
        if isinstance(chunk, bytes):
            enc = charset or "utf-8"
            try:
                parts.append(chunk.decode(enc, errors="replace"))
            except LookupError:
                parts.append(chunk.decode("utf-8", errors="replace"))
        else:
            parts.append(str(chunk))
    return "".join(parts).strip()


def extract_email_body_and_attachments(msg: Message) -> tuple[str, list[dict[str, Any]]]:
    """Extract plain text body (falling back to HTML) and attachment metadata."""
    plain_parts: list[str] = []
    html_parts: list[str] = []
    attachments: list[dict[str, Any]] = []

    for part in msg.walk():
        if part.is_multipart():
            continue
        disposition = str(part.get("Content-Disposition") or "").lower()
        filename = part.get_filename()
        ctype = (part.get_content_type() or "").lower()

        if filename or "attachment" in disposition:
            payload = part.get_payload(decode=True) or b""
            attachments.append(
                {
                    "filename": decode_mime_header(filename) if filename else "attachment",
                    "content_type": ctype,
                    "size_bytes": len(payload),
                }
            )
            continue

        payload = part.get_payload(decode=True)
        if payload is None:
            continue
        charset = part.get_content_charset() or "utf-8"
        try:
            text = payload.decode(charset, errors="replace")
        except LookupError:
            text = payload.decode("utf-8", errors="replace")

        if ctype == "text/plain":
            plain_parts.append(text.strip())
        elif ctype == "text/html":
            html_parts.append(text.strip())

    if plain_parts:
        body = "\n\n".join(p for p in plain_parts if p)
    elif html_parts:
        soup = BeautifulSoup("\n".join(html_parts), "html.parser")
        body = soup.get_text("\n", strip=True)
    else:
        body = ""

    if len(body) > MAX_BODY_CHARS:
        body = body[:MAX_BODY_CHARS] + "\n\n[... truncated ...]"

    return body, attachments


class MetuMailClient:
    """IMAP/SMTP client scoped strictly to *.metu.edu.tr."""

    def __init__(
        self,
        *,
        credentials: Credentials | None = None,
        imap_host: str | None = None,
        imap_port: int = DEFAULT_IMAP_PORT,
        smtp_host: str | None = None,
        smtp_port: int = DEFAULT_SMTP_PORT,
        timeout: float = 20.0,
    ) -> None:
        self._credentials = credentials or load_credentials()
        self.imap_host = _validate_mail_host(
            imap_host or os.environ.get("METU_IMAP_HOST") or DEFAULT_IMAP_HOST
        )
        self.imap_port = imap_port
        self.smtp_host = _validate_mail_host(
            smtp_host or os.environ.get("METU_SMTP_HOST") or DEFAULT_SMTP_HOST
        )
        self.smtp_port = smtp_port
        self.timeout = timeout

    def _require_login(self) -> tuple[str, str]:
        if not self._credentials.has_login:
            raise MetuMailError(
                "METU credentials are not configured. Run `mcp-metu setup` or set "
                "METU_USERNAME and METU_PASSWORD."
            )
        return str(self._credentials.username), str(self._credentials.password)

    @property
    def sender_address(self) -> str:
        username, _ = self._require_login()
        return f"{username}@metu.edu.tr"

    def _connect_imap(self) -> imaplib.IMAP4_SSL:
        username, password = self._require_login()
        ctx = ssl.create_default_context()
        conn = imaplib.IMAP4_SSL(
            self.imap_host,
            self.imap_port,
            ssl_context=ctx,
            timeout=self.timeout,
        )
        try:
            conn.login(username, password)
        except imaplib.IMAP4.error as exc:
            conn.logout()
            raise MetuMailError(f"METU IMAP login failed: {exc}") from exc
        return conn

    def list_folders(self) -> list[str]:
        """List available IMAP mailbox folders."""
        conn = self._connect_imap()
        try:
            status, raw_list = conn.list()
            if status != "OK" or not raw_list:
                return []
            folders: list[str] = []
            for item in raw_list:
                if not isinstance(item, bytes):
                    continue
                line = item.decode("utf-8", errors="replace")
                m = _FOLDER_RE.search(line)
                if m:
                    folders.append(m.group("name"))
                else:
                    parts = line.rsplit(" ", 1)
                    if parts:
                        folders.append(parts[-1].strip('"'))
            return folders
        finally:
            conn.logout()

    def list_messages(
        self,
        *,
        folder: str = "INBOX",
        limit: int = 20,
        unread_only: bool = False,
        query: str | None = None,
    ) -> list[dict[str, Any]]:
        """List recent emails in a folder, optionally filtered by unread status or search text."""
        conn = self._connect_imap()
        try:
            status, _ = conn.select(f'"{folder}"', readonly=True)
            if status != "OK":
                raise MetuMailError(f"Could not open folder {folder!r}.")

            criteria: list[str] = []
            if unread_only:
                criteria.append("UNSEEN")
            if query and query.strip():
                safe_q = query.strip().replace('"', "")
                criteria.append(f'TEXT "{safe_q}"')
            search_expr = " ".join(criteria) if criteria else "ALL"

            status, data = conn.uid("search", None, search_expr)
            if status != "OK" or not data or not data[0]:
                return []

            all_uids = data[0].split()
            selected_uids = list(reversed(all_uids[-max(1, min(limit, 50)) :]))

            messages: list[dict[str, Any]] = []
            for uid_bytes in selected_uids:
                uid = uid_bytes.decode("ascii", errors="ignore")
                st, fetched = conn.uid(
                    "fetch",
                    uid,
                    "(FLAGS BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE)])",
                )
                if st != "OK" or not fetched:
                    continue
                header_bytes = b""
                flags_text = ""
                for part in fetched:
                    if isinstance(part, tuple):
                        flags_text = part[0].decode("utf-8", errors="replace")
                        header_bytes = part[1]
                        break
                parsed = email.message_from_bytes(header_bytes)
                messages.append(
                    {
                        "uid": uid,
                        "folder": folder,
                        "subject": decode_mime_header(parsed.get("Subject")),
                        "from": decode_mime_header(parsed.get("From")),
                        "to": decode_mime_header(parsed.get("To")),
                        "date": decode_mime_header(parsed.get("Date")),
                        "seen": "\\Seen" in flags_text,
                    }
                )
            return messages
        finally:
            conn.logout()

    def read_message(self, uid: str, *, folder: str = "INBOX") -> dict[str, Any]:
        """Read full headers, plain text body, and attachment list for an email UID."""
        conn = self._connect_imap()
        try:
            status, _ = conn.select(f'"{folder}"', readonly=True)
            if status != "OK":
                raise MetuMailError(f"Could not open folder {folder!r}.")

            st, fetched = conn.uid("fetch", str(uid).strip(), "(BODY.PEEK[])")
            if st != "OK" or not fetched:
                raise MetuMailError(f"Message UID {uid!r} not found in {folder!r}.")

            raw_bytes = b""
            for part in fetched:
                if isinstance(part, tuple):
                    raw_bytes = part[1]
                    break
            if not raw_bytes:
                raise MetuMailError(f"Empty response for message UID {uid!r}.")

            parsed = email.message_from_bytes(raw_bytes)
            body, attachments = extract_email_body_and_attachments(parsed)
            return {
                "uid": str(uid).strip(),
                "folder": folder,
                "subject": decode_mime_header(parsed.get("Subject")),
                "from": decode_mime_header(parsed.get("From")),
                "to": decode_mime_header(parsed.get("To")),
                "cc": decode_mime_header(parsed.get("Cc")),
                "date": decode_mime_header(parsed.get("Date")),
                "body": body,
                "attachments": attachments,
            }
        finally:
            conn.logout()

    def send_email(
        self,
        *,
        to: list[str],
        subject: str,
        body: str,
        cc: list[str] | None = None,
        attachments: list[str | Path] | None = None,
        lang: str | None = None,
    ) -> dict[str, Any]:
        """Send an email via METU SMTP (465/SSL) with a tiny localized metu-mcp footer."""
        username, password = self._require_login()
        recipients = [addr.strip() for addr in to if addr.strip()]
        cc_list = [addr.strip() for addr in (cc or []) if addr.strip()]
        if not recipients:
            raise MetuMailError("At least one recipient email address is required.")

        msg, footer = build_outgoing_email(
            sender=self.sender_address,
            to=recipients,
            subject=subject,
            body=body,
            cc=cc_list,
            attachments=attachments,
            lang=lang,
        )

        ctx = ssl.create_default_context()
        with smtplib.SMTP_SSL(
            self.smtp_host,
            self.smtp_port,
            context=ctx,
            timeout=self.timeout,
        ) as smtp:
            smtp.login(username, password)
            smtp.send_message(msg, to_addrs=recipients + cc_list)

        return {
            "sent": True,
            "from": self.sender_address,
            "to": recipients,
            "cc": cc_list,
            "subject": subject,
            "attachments": [Path(p).name for p in (attachments or [])],
            "footer": footer,
        }
