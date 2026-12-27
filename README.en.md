# metu-mcp

[Türkçe README](README.md)

An unofficial, local-first Model Context Protocol (MCP) server for **METU (ODTÜ) Ankara** and **Northern Cyprus Campus (NCC)** students. Connect Cursor, Claude (Desktop or Code), and Antigravity directly to ODTUClass, METU Mail, NCC CET exam schedules, read-only SAIS/OIBS course sections, academic calendars (`.ics`), dining, live ring buses, Mediko, OpenMETU theses, campus buildings, and a regulation-compliant GPA calculator.

> [!NOTE]
> Independent student project — not affiliated with, endorsed by, or supported by Middle East Technical University (METU / ODTÜ). Every public-data answer includes its official source URL and last-checked timestamp.

> [!IMPORTANT]
> **Hard-Coded SAIS Security Firewall (Read-Only Guarantee):** `metu-mcp` is strictly **read-only** for METU SAIS/OIBS. Registration freeze (leave of absence), registration cancellation (`Program 269`), course add/drop/withdraw (`Program 60`), transfer/double-major/scholarship petitions, and personal data edits are permanently blocked in code (`enforce_sais_firewall`) before any network request can leave your machine. No prompt or parameter can override this firewall.

## Quick Setup (3 minutes)

1. **Install [`uv`](https://docs.astral.sh/uv/):**
   - Windows (PowerShell): `winget install astral-sh.uv`
   - macOS / Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`

2. **Clone and install:**
   ```bash
   git clone https://github.com/Hanzademir/mcp-metu.git
   cd mcp-metu
   uv sync
   ```

3. **Connect your METU account & choose your campus (Ankara or NCC):**
   ```bash
   uv run metu-mcp setup
   ```
   Press Enter for the default ODTUClass URL, enter your `e` username, enter your password (hidden while typing), and pick `1` (Ankara) or `2` (Northern Cyprus Campus / NCC).

4. **Auto-install into your AI client (creates a backup automatically):**
   ```bash
   uv run metu-mcp install cursor
   uv run metu-mcp install claude
   uv run metu-mcp install antigravity
   ```
   Restart your client and you're ready!

## Updating (No Re-Setup Needed)

Your credentials (OS keyring) and campus profile are stored outside the repo. To pull new features anytime, just run:
```bash
uv run metu-mcp update
```
Then restart Cursor, Claude, or Antigravity.

## Key Capabilities

- **METU NCC Intranet (Read-Only):** Access `intranet.ncc.metu.edu.tr` services, handbooks, dorm info, IT/VPN FAQs, Libcal room booking, and campus directory via METU CAS (`ncc_intranet_list_services`, `ncc_intranet_get_page`).

- **ODTUClass (Moodle REST):** Courses, materials, PDF/DOCX reading, assignments, grades, quizzes, weekly overview, change digest, and confirmation-gated write actions.
- **METU Mail (IMAP/SMTP):** Read/search emails and send emails with attachments (preview + confirmation required).
- **METU NCC CET:** Personal weekly timetable and midterm/final exam dates & classrooms matched to your enrolled courses.
- **Read-Only SAIS + Schedule Planner:** Browse offered courses & sections (Program 64), student course categories (Program 178), and generate **conflict-free schedules** with free-day and time constraints.
- **Dual-Campus Life (Ankara & NCC):** Academic calendar + `.ics` export, unified deadlines/exams `.ics`, cafeteria/dining, Ankara live GPS ring buses / NCC shuttles, Ankara live Mediko doctors on duty / NCC Mediko hours, announcements, parking rules, classroom/building finder (`MM-25`, `TZ-11`, `SFL 104`), OpenMETU thesis search, and METU Library catalog.
- **Academics, Catalog & Library:** Live `catalog.metu.edu.tr` lookup, 8-semester program curricula (`get_program_curriculum`), recursive prerequisite trees & eligibility checks (`get_prerequisite_tree`, `check_course_eligibility`), OpenMETU thesis search with APA/IEEE/BibTeX citations (`format_academic_citation`), Ankara & NCC library hours/VPN guide (`get_library_info`), METU 4.00 GPA/CGPA calculator, and an unslopped minimal A4 study PDF template.
- **For Faculty & Teaching Assistants:** CET exam proctoring schedule lookup + `.ics` export (`faculty_get_proctoring_schedule`), faculty/advisor academic calendar deadlines (`faculty_get_calendar_deadlines`), AVESİS researcher search (`faculty_search_avesis`), ODTUClass course teaching overview (`faculty_course_teaching_overview`), and unslopped A4 Student Worksheet + Solution Key prompt (`faculty_worksheet_draft`).

## Security & Privacy

- Runs 100% locally — no intermediary servers.
- Credentials are stored in your OS keyring (Windows Credential Manager, macOS Keychain, Linux Secret Service) and locked strictly to HTTPS/SSL `*.metu.edu.tr` hosts.
- Your AI assistant never sees your password or token.
- Run `uv run metu-mcp logout` anytime to wipe all saved credentials.

## License

MIT — see [LICENSE](LICENSE).
