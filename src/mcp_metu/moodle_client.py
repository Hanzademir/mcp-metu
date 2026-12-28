"""ODTUClass Moodle Mobile Web Service API client."""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from bs4 import BeautifulSoup

from mcp_metu.config import Settings, get_settings
from mcp_metu.credentials import Credentials, load_credentials, save_token
from mcp_metu.file_reader import sanitize_filename
from mcp_metu.http_security import normalize_odtuclass_url, validate_metu_url

MOODLE_MOBILE_SERVICE = "moodle_mobile_app"
_INVALID_TOKEN_CODES = {
    "invalidtoken",
    "tokenexpired",
    "accessexception",
    "invalidrecord",
    "requireloginerror",
    "invalidlogin",
}

# Prevent httpx/httpcore from logging request URLs containing Moodle ?token=... query params.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


class ODTUClassError(RuntimeError):
    """Base error for ODTUClass API failures."""


class ODTUClassAuthError(ODTUClassError):
    """Authentication or token failure against ODTUClass."""


def html_to_text(raw: str | None) -> str:
    """Convert Moodle HTML snippets into clean plain text."""
    if not raw:
        return ""
    soup = BeautifulSoup(raw, "html.parser")
    return soup.get_text("\n", strip=True)


def format_timestamp(ts: int | float | None) -> str | None:
    """Format a Moodle Unix timestamp as an ISO-8601 UTC string."""
    if not ts or ts <= 0:
        return None
    return datetime.fromtimestamp(float(ts), tz=UTC).isoformat()


def _flatten_params(params: dict[str, Any]) -> dict[str, str]:
    """Encode nested dicts/lists into Moodle's PHP-style form parameter format."""
    flat: dict[str, str] = {}

    def _walk(prefix: str, value: Any) -> None:
        if value is None:
            return
        if isinstance(value, bool):
            flat[prefix] = "1" if value else "0"
        elif isinstance(value, list | tuple):
            for idx, item in enumerate(value):
                _walk(f"{prefix}[{idx}]", item)
        elif isinstance(value, dict):
            for k, v in value.items():
                _walk(f"{prefix}[{k}]", v)
        else:
            flat[prefix] = str(value)

    for key, val in params.items():
        _walk(key, val)
    return flat


class ODTUClassClient:
    """Authenticated client for ODTUClass via Moodle's official REST Web Service API."""

    def __init__(
        self,
        *,
        credentials: Credentials | None = None,
        settings: Settings | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._credentials = credentials or load_credentials()
        base_override = self._credentials.base_url
        self._settings = settings or get_settings(base_url_override=base_override)
        self.base_url = normalize_odtuclass_url(self._settings.odtuclass_url)
        self._token: str | None = self._credentials.token
        self._site_info: dict[str, Any] | None = None
        self._http = http_client or httpx.Client(
            timeout=self._settings.timeout_seconds,
            follow_redirects=False,
            headers={"User-Agent": "mcp-metu/0.1.0"},
        )

    def close(self) -> None:
        self._http.close()

    def _authenticate(self) -> str:
        """Obtain a Moodle Mobile web service token using username and password."""
        if not self._credentials.has_login:
            # Reload from OS keyring in case the user ran `metu-mcp setup` while the MCP server was running
            self._credentials = load_credentials()
        if not self._credentials.has_login:
            raise ODTUClassAuthError(
                "ODTUClass credentials are not configured. Run `metu-mcp setup` or set "
                "METU_USERNAME and METU_PASSWORD (or METU_ODTUCLASS_TOKEN)."
            )

        token_url = validate_metu_url(f"{self.base_url}/login/token.php")
        resp = self._http.post(
            token_url,
            data={
                "username": self._credentials.username,
                "password": self._credentials.password,
                "service": MOODLE_MOBILE_SERVICE,
            },
        )
        resp.raise_for_status()
        payload = resp.json()
        if "token" not in payload:
            err = payload.get("error") or payload.get("message") or "Unknown authentication error"
            raise ODTUClassAuthError(f"ODTUClass login failed: {err}")

        self._token = str(payload["token"])
        save_token(self._token)
        return self._token

    def ensure_token(self) -> str:
        if not self._token:
            return self._authenticate()
        return self._token

    def call(self, wsfunction: str, **params: Any) -> Any:
        """Call a Moodle REST web service function with automatic token refresh on expiry."""
        token = self.ensure_token()
        endpoint = validate_metu_url(f"{self.base_url}/webservice/rest/server.php")

        for attempt in range(2):
            form_data = _flatten_params(
                {
                    "wstoken": token,
                    "wsfunction": wsfunction,
                    "moodlewsrestformat": "json",
                    **params,
                }
            )
            resp = self._http.post(endpoint, data=form_data)
            if resp.status_code in {401, 403} and attempt == 0 and self._credentials.has_login:
                token = self._authenticate()
                continue
            resp.raise_for_status()
            data = resp.json()

            if isinstance(data, dict) and data.get("exception"):
                errorcode = str(data.get("errorcode") or "")
                message = str(data.get("message") or data.get("exception"))
                if (
                    attempt == 0
                    and errorcode in _INVALID_TOKEN_CODES
                    and self._credentials.has_login
                ):
                    token = self._authenticate()
                    continue
                if errorcode in _INVALID_TOKEN_CODES:
                    raise ODTUClassAuthError(f"{wsfunction}: {message} ({errorcode})")
                raise ODTUClassError(f"{wsfunction}: {message} ({errorcode})")

            return data

        raise ODTUClassAuthError("Failed to authenticate after token refresh.")

    def get_public_config(self) -> dict[str, Any]:
        """Fetch unauthenticated public Moodle config (useful for health checks)."""
        endpoint = validate_metu_url(f"{self.base_url}/lib/ajax/service-nologin.php")
        resp = self._http.post(
            endpoint,
            json=[{"index": 0, "methodname": "tool_mobile_get_public_config", "args": {}}],
        )
        resp.raise_for_status()
        payload = resp.json()
        if isinstance(payload, list) and payload and not payload[0].get("error"):
            return dict(payload[0].get("data") or {})
        raise ODTUClassError("Could not read ODTUClass public configuration.")

    def get_site_info(self, *, force_refresh: bool = False) -> dict[str, Any]:
        if self._site_info is None or force_refresh:
            info = self.call("core_webservice_get_site_info")
            self._site_info = info
        return self._site_info

    @property
    def user_id(self) -> int:
        return int(self.get_site_info()["userid"])

    def get_courses(self) -> list[dict[str, Any]]:
        raw_courses = self.call("core_enrol_get_users_courses", userid=self.user_id)
        courses: list[dict[str, Any]] = []
        for c in raw_courses:
            courses.append(
                {
                    "id": c["id"],
                    "shortname": c.get("shortname", ""),
                    "fullname": c.get("fullname", ""),
                    "displayname": c.get("displayname") or c.get("fullname", ""),
                    "startdate": format_timestamp(c.get("startdate")),
                    "enddate": format_timestamp(c.get("enddate")),
                    "progress": c.get("progress"),
                    "completed": c.get("completed"),
                    "hidden": c.get("hidden", False),
                }
            )
        return courses

    def resolve_course(self, query: str | int) -> dict[str, Any]:
        """Resolve a course by numeric ID, shortname, or substring of fullname."""
        courses = self.get_courses()
        q = str(query).strip()
        if q.isdigit():
            cid = int(q)
            for c in courses:
                if c["id"] == cid:
                    return c
            raise ODTUClassError(f"Course ID {cid} not found in your enrolled courses.")

        q_lower = q.lower()
        exact = [
            c
            for c in courses
            if c["shortname"].lower() == q_lower or c["fullname"].lower() == q_lower
        ]
        if len(exact) == 1:
            return exact[0]

        matches = [
            c
            for c in courses
            if q_lower in c["shortname"].lower() or q_lower in c["fullname"].lower()
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            options = ", ".join(
                f"{c['id']}: {c['shortname']} ({c['fullname']})" for c in matches[:6]
            )
            raise ODTUClassError(f"Multiple courses match {q!r}: {options}. Specify a course ID.")
        raise ODTUClassError(f"No enrolled course matches {q!r}.")

    def get_course_contents(self, course_id: int) -> list[dict[str, Any]]:
        raw_sections = self.call("core_course_get_contents", courseid=course_id)
        sections: list[dict[str, Any]] = []
        for sec in raw_sections:
            modules: list[dict[str, Any]] = []
            for mod in sec.get("modules", []):
                files: list[dict[str, Any]] = []
                for content in mod.get("contents", []) or []:
                    if content.get("type") == "file":
                        files.append(
                            {
                                "filename": content.get("filename"),
                                "filesize": content.get("filesize"),
                                "mimetype": content.get("mimetype"),
                                "fileurl": content.get("fileurl"),
                                "timemodified": format_timestamp(content.get("timemodified")),
                            }
                        )
                modules.append(
                    {
                        "id": mod.get("id"),
                        "instance": mod.get("instance"),
                        "name": mod.get("name"),
                        "modname": mod.get("modname"),
                        "url": mod.get("url"),
                        "description": html_to_text(mod.get("description")),
                        "files": files,
                    }
                )
            sections.append(
                {
                    "id": sec.get("id"),
                    "section": sec.get("section"),
                    "name": sec.get("name"),
                    "summary": html_to_text(sec.get("summary")),
                    "modules": modules,
                }
            )
        return sections

    def get_assignments(self, course_ids: list[int] | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if course_ids:
            params["courseids"] = course_ids
        data = self.call("mod_assign_get_assignments", **params)
        results: list[dict[str, Any]] = []
        for course in data.get("courses", []):
            cid = course.get("id")
            cname = course.get("fullname") or course.get("shortname")
            for a in course.get("assignments", []):
                attachments = [
                    {
                        "filename": f.get("filename"),
                        "filesize": f.get("filesize"),
                        "mimetype": f.get("mimetype"),
                        "fileurl": f.get("fileurl"),
                    }
                    for f in (a.get("introattachments") or [])
                ]
                results.append(
                    {
                        "id": a.get("id"),
                        "cmid": a.get("cmid"),
                        "course_id": cid,
                        "course_name": cname,
                        "name": a.get("name"),
                        "intro": html_to_text(a.get("intro")),
                        "duedate_ts": a.get("duedate") or 0,
                        "duedate": format_timestamp(a.get("duedate")),
                        "cutoffdate": format_timestamp(a.get("cutoffdate")),
                        "allowsubmissionsfromdate": format_timestamp(
                            a.get("allowsubmissionsfromdate")
                        ),
                        "grade": a.get("grade"),
                        "attachments": attachments,
                    }
                )
        results.sort(key=lambda item: (item["duedate_ts"] == 0, item["duedate_ts"]))
        return results

    def get_assignment_submission_status(self, assign_id: int) -> dict[str, Any]:
        data = self.call("mod_assign_get_submission_status", assignid=assign_id)
        last_attempt = data.get("lastattempt") or {}
        submission = last_attempt.get("submission") or {}
        feedback = data.get("feedback") or {}
        grade_info = feedback.get("grade") or {}

        feedback_comments: list[str] = []
        for plugin in feedback.get("plugins") or []:
            if plugin.get("type") == "comments":
                for field in plugin.get("editorfields") or []:
                    text = html_to_text(field.get("text"))
                    if text:
                        feedback_comments.append(text)

        return {
            "assign_id": assign_id,
            "submission_status": submission.get("status") or "new",
            "grading_status": last_attempt.get("gradingstatus"),
            "locked": last_attempt.get("locked", False),
            "can_submit": last_attempt.get("cansubmit", False),
            "can_edit": last_attempt.get("canedit", False),
            "timemodified": format_timestamp(submission.get("timemodified")),
            "grade": feedback.get("gradefordisplay") or grade_info.get("grade"),
            "graded_date": format_timestamp(feedback.get("gradeddate")),
            "feedback_comments": feedback_comments,
        }

    def get_grades_overview(self) -> list[dict[str, Any]]:
        data = self.call("gradereport_overview_get_course_grades", userid=self.user_id)
        courses_by_id = {c["id"]: c for c in self.get_courses()}
        grades: list[dict[str, Any]] = []
        for g in data.get("grades", []):
            cid = g.get("courseid")
            cinfo = courses_by_id.get(cid, {})
            grades.append(
                {
                    "course_id": cid,
                    "course_shortname": cinfo.get("shortname", ""),
                    "course_fullname": cinfo.get("fullname", ""),
                    "grade": g.get("grade"),
                    "rawgrade": g.get("rawgrade"),
                    "rank": g.get("rank"),
                }
            )
        return grades

    def get_course_grades(self, course_id: int) -> list[dict[str, Any]]:
        data = self.call(
            "gradereport_user_get_grade_items",
            courseid=course_id,
            userid=self.user_id,
        )
        items: list[dict[str, Any]] = []
        for user_grade in data.get("usergrades", []):
            for item in user_grade.get("gradeitems", []):
                items.append(
                    {
                        "id": item.get("id"),
                        "itemname": item.get("itemname") or item.get("itemtype"),
                        "itemmodule": item.get("itemmodule"),
                        "graderaw": item.get("graderaw"),
                        "gradeformatted": html_to_text(item.get("gradeformatted")),
                        "grademin": item.get("grademin"),
                        "grademax": item.get("grademax"),
                        "percentageformatted": item.get("percentageformatted"),
                        "weightformatted": item.get("weightformatted"),
                        "feedback": html_to_text(item.get("feedback")),
                    }
                )
        return items

    def get_forums(self, course_ids: list[int] | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if course_ids:
            params["courseids"] = course_ids
        raw = self.call("mod_forum_get_forums_by_courses", **params)
        return [
            {
                "id": f.get("id"),
                "course_id": f.get("course"),
                "name": f.get("name"),
                "type": f.get("type"),
                "intro": html_to_text(f.get("intro")),
                "numdiscussions": f.get("numdiscussions"),
            }
            for f in raw
        ]

    def get_forum_discussions(self, forum_id: int, *, limit: int = 20) -> list[dict[str, Any]]:
        data = self.call(
            "mod_forum_get_forum_discussions",
            forumid=forum_id,
            page=0,
            perpage=max(1, min(limit, 50)),
        )
        discussions: list[dict[str, Any]] = []
        for d in data.get("discussions", []):
            discussions.append(
                {
                    "id": d.get("discussion") or d.get("id"),
                    "name": d.get("name") or d.get("subject"),
                    "author": d.get("userfullname"),
                    "created": format_timestamp(d.get("created")),
                    "timemodified": format_timestamp(d.get("timemodified")),
                    "timemodified_ts": d.get("timemodified") or 0,
                    "pinned": d.get("pinned", False),
                    "numreplies": d.get("numreplies", 0),
                    "message": html_to_text(d.get("message")),
                }
            )
        return discussions

    def get_discussion_posts(self, discussion_id: int) -> list[dict[str, Any]]:
        data = self.call("mod_forum_get_discussion_posts", discussionid=discussion_id)
        posts: list[dict[str, Any]] = []
        for p in data.get("posts", []):
            author = p.get("author") or {}
            posts.append(
                {
                    "id": p.get("id"),
                    "subject": p.get("subject"),
                    "author": author.get("fullname"),
                    "timecreated": format_timestamp(p.get("timecreated")),
                    "message": html_to_text(p.get("message")),
                    "attachments": [
                        {
                            "filename": a.get("filename"),
                            "fileurl": a.get("url") or a.get("fileurl"),
                        }
                        for a in (p.get("attachments") or [])
                    ],
                }
            )
        return posts

    def get_announcements(
        self,
        *,
        course_ids: list[int] | None = None,
        limit_per_course: int = 5,
    ) -> list[dict[str, Any]]:
        forums = self.get_forums(course_ids=course_ids)
        courses_by_id = {c["id"]: c for c in self.get_courses()}
        news_forums = [
            f
            for f in forums
            if f.get("type") == "news" or "announcement" in (f.get("name") or "").lower()
        ]
        announcements: list[dict[str, Any]] = []
        for forum in news_forums:
            cid = forum["course_id"]
            cinfo = courses_by_id.get(cid, {})
            for d in self.get_forum_discussions(forum["id"], limit=limit_per_course):
                announcements.append(
                    {
                        "course_id": cid,
                        "course_shortname": cinfo.get("shortname", ""),
                        "course_fullname": cinfo.get("fullname", ""),
                        "forum_id": forum["id"],
                        "discussion_id": d["id"],
                        "title": d["name"],
                        "author": d["author"],
                        "timemodified": d["timemodified"],
                        "timemodified_ts": d["timemodified_ts"],
                        "message": d["message"],
                    }
                )
        announcements.sort(key=lambda x: x["timemodified_ts"], reverse=True)
        return announcements

    def get_quizzes(self, course_ids: list[int] | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if course_ids:
            params["courseids"] = course_ids
        data = self.call("mod_quiz_get_quizzes_by_courses", **params)
        quizzes: list[dict[str, Any]] = []
        for q in data.get("quizzes", []):
            quizzes.append(
                {
                    "id": q.get("id"),
                    "course_id": q.get("course"),
                    "name": q.get("name"),
                    "intro": html_to_text(q.get("intro")),
                    "timeopen": format_timestamp(q.get("timeopen")),
                    "timeclose": format_timestamp(q.get("timeclose")),
                    "timeclose_ts": q.get("timeclose") or 0,
                    "timelimit_seconds": q.get("timelimit"),
                    "grade": q.get("grade"),
                }
            )
        quizzes.sort(key=lambda x: (x["timeclose_ts"] == 0, x["timeclose_ts"]))
        return quizzes

    def get_upcoming_events(self, *, days: int = 14) -> list[dict[str, Any]]:
        now = int(time.time())
        until = now + max(1, days) * 86400
        data = self.call(
            "core_calendar_get_action_events_by_timesort",
            timesortfrom=now,
            timesortto=until,
            limitnum=50,
        )
        events: list[dict[str, Any]] = []
        for ev in data.get("events", []):
            course = ev.get("course") or {}
            events.append(
                {
                    "id": ev.get("id"),
                    "name": ev.get("name"),
                    "description": html_to_text(ev.get("description")),
                    "modulename": ev.get("modulename"),
                    "instance": ev.get("instance"),
                    "course_id": course.get("id"),
                    "course_name": course.get("fullname") or course.get("shortname"),
                    "timestart": format_timestamp(ev.get("timestart")),
                    "timestart_ts": ev.get("timestart") or 0,
                    "url": ev.get("url"),
                }
            )
        events.sort(key=lambda x: x["timestart_ts"])
        return events

    def download_file(
        self,
        file_url: str,
        *,
        course_id: int | None = None,
        filename: str | None = None,
    ) -> Path:
        """Download an authenticated Moodle file into the local downloads directory."""
        validated = validate_metu_url(file_url)
        token = self.ensure_token()

        parsed = urlsplit(validated)
        query_pairs = dict(parse_qsl(parsed.query, keep_blank_values=True))
        query_pairs["token"] = token
        authed_url = urlunsplit(
            (parsed.scheme, parsed.netloc, parsed.path, urlencode(query_pairs), parsed.fragment)
        )

        target_name = sanitize_filename(filename or Path(parsed.path).name or "file.bin")
        subdir = self._settings.downloads_dir / (f"course_{course_id}" if course_id else "misc")
        subdir.mkdir(parents=True, exist_ok=True)
        dest = subdir / target_name

        total_bytes = 0
        exceeded = False
        with self._http.stream("GET", authed_url) as resp:
            resp.raise_for_status()
            content_length = resp.headers.get("content-length")
            if (
                content_length
                and content_length.isdigit()
                and int(content_length) > self._settings.max_download_bytes
            ):
                raise ODTUClassError(
                    f"File exceeds maximum download size ({self._settings.max_download_bytes} bytes)."
                )
            with dest.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=65536):
                    total_bytes += len(chunk)
                    if total_bytes > self._settings.max_download_bytes:
                        exceeded = True
                        break
                    fh.write(chunk)

        if exceeded:
            dest.unlink(missing_ok=True)
            raise ODTUClassError(
                f"File exceeds maximum download size ({self._settings.max_download_bytes} bytes)."
            )

        return dest

    def upload_draft_file(self, local_path: Path, *, item_id: int = 0) -> dict[str, Any]:
        """Upload a local file to the user's Moodle draft file area via /webservice/upload.php."""
        if not local_path.exists() or not local_path.is_file():
            raise ODTUClassError(f"Local file not found: {local_path}")
        if local_path.stat().st_size > self._settings.max_download_bytes:
            raise ODTUClassError(
                f"File exceeds maximum upload size ({self._settings.max_download_bytes} bytes)."
            )

        token = self.ensure_token()
        upload_url = validate_metu_url(f"{self.base_url}/webservice/upload.php")
        with local_path.open("rb") as fh:
            resp = self._http.post(
                upload_url,
                data={
                    "token": token,
                    "filearea": "draft",
                    "itemid": str(item_id),
                },
                files={"file_1": (local_path.name, fh, "application/octet-stream")},
            )
        resp.raise_for_status()
        payload = resp.json()
        if isinstance(payload, dict) and payload.get("error"):
            raise ODTUClassError(f"File upload failed: {payload.get('error')}")
        if not isinstance(payload, list) or not payload:
            raise ODTUClassError(f"Unexpected upload response from ODTUClass: {payload!r}")
        return dict(payload[0])

    def save_assignment_submission(
        self,
        assign_id: int,
        *,
        file_path: Path | None = None,
        online_text: str | None = None,
        submit_for_grading: bool = False,
    ) -> dict[str, Any]:
        """Upload a file and/or online text to an assignment (draft by default)."""
        if file_path is None and not online_text:
            raise ODTUClassError("Provide at least file_path or online_text.")

        plugindata: dict[str, Any] = {}
        uploaded: dict[str, Any] | None = None

        if file_path is not None:
            uploaded = self.upload_draft_file(file_path)
            plugindata["files_filemanager"] = int(uploaded["itemid"])

        if online_text is not None:
            plugindata["onlinetext_editor"] = {
                "text": online_text,
                "format": 1,
                "itemid": 0,
            }

        warnings = self.call(
            "mod_assign_save_submission",
            assignmentid=assign_id,
            plugindata=plugindata,
        )

        finalized = False
        if submit_for_grading:
            self.call(
                "mod_assign_submit_for_grading",
                assignmentid=assign_id,
                acceptsubmissionstatement=1,
            )
            finalized = True

        return {
            "assign_id": assign_id,
            "uploaded_file": uploaded.get("filename") if uploaded else None,
            "draft_itemid": uploaded.get("itemid") if uploaded else None,
            "submitted_for_grading": finalized,
            "warnings": warnings,
        }

    def reply_to_forum_post(self, post_id: int, subject: str, message: str) -> dict[str, Any]:
        """Reply to an existing forum post."""
        data = self.call(
            "mod_forum_add_discussion_post",
            postid=post_id,
            subject=subject,
            message=message,
        )
        return {
            "post_id": data.get("postid"),
            "warnings": data.get("warnings", []),
        }

    def create_forum_discussion(
        self,
        forum_id: int,
        subject: str,
        message: str,
    ) -> dict[str, Any]:
        """Create a new discussion thread in a forum."""
        data = self.call(
            "mod_forum_add_discussion",
            forumid=forum_id,
            subject=subject,
            message=message,
        )
        return {
            "discussion_id": data.get("discussionid"),
            "warnings": data.get("warnings", []),
        }

    def set_activity_completion(self, cmid: int, *, completed: bool = True) -> dict[str, Any]:
        """Toggle manual completion state for a course module (cmid)."""
        data = self.call(
            "core_completion_update_activity_completion_status_manually",
            cmid=cmid,
            completed=completed,
        )
        return {
            "cmid": cmid,
            "completed": completed,
            "status": data.get("status", True),
            "warnings": data.get("warnings", []),
        }
