# metu-mcp

<p>
  <img alt="Version" src="https://img.shields.io/badge/version-0.7.0-111827">
  <img alt="Campuses" src="https://img.shields.io/badge/campus-Ankara%20%26%20NCC%20(Cyprus)-A3162D">
  <img alt="SAIS Firewall" src="https://img.shields.io/badge/SAIS-Read--Only%20Firewall-16a34a">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-2563eb">
  <a href="README.md"><img alt="Türkçe README" src="https://img.shields.io/badge/README-T%C3%BCrk%C3%A7e-0f172a"></a>
</p>

An unofficial, local-first Model Context Protocol (MCP) server for **METU (ODTÜ) Ankara** and **Northern Cyprus Campus (NCC)** students, faculty, and teaching assistants. Connect **Cursor**, **Claude (Desktop or Code)**, **Antigravity**, **Cherry Studio**, or any standard MCP client directly to METU systems.

> [!NOTE]
> Independent student project — not affiliated with, endorsed by, or supported by Middle East Technical University (METU / ODTÜ). Every public-data response cites its official source URL and last-checked timestamp.

![metu-mcp demo](docs/demo.gif)

[Full-resolution demo video (MP4)](docs/demo.mp4)

> [!TIP]
> **Want to build an MCP server for another university?** Check out our universal template & live auto-discovery kit for any university (Harvard, ITU, Stanford, etc.) with the same hard-coded SIS firewall: **[`university-mcp-kit`](https://github.com/Hanzademir/university-mcp-kit)**.

> [!IMPORTANT]
> **Hard-Coded SAIS Security Firewall (Read-Only Guarantee):** `metu-mcp` is strictly **read-only** for METU SAIS/OIBS. Registration freeze (leave of absence), registration cancellation (`Program 269`), course add/drop/withdraw (`Program 60`), transfer/double-major/scholarship petitions, and personal data edits are permanently blocked in code (`enforce_sais_firewall`) before any network request can leave your machine. No prompt or parameter can override this firewall.

## All Features (v0.7.0)

| Category | Capabilities |
| :--- | :--- |
| **Dual-Campus Profile (Ankara & NCC)** | `metu-mcp setup` asks your campus (`1: Ankara`, `2: NCC`). All campus tools route automatically unless overridden (`metu-mcp campus ankara\|ncc`). |
| **ODTUClass (Moodle REST)** | Courses, materials, PDF/DOCX/code extraction, assignments & submission status, grades, quizzes, forums, weekly overview, change digest, and confirmation-gated (`confirm=True`) write tools. |
| **METU Mail (IMAP & SMTP)** | List/search folders and emails, inspect attachments, send emails with local attachments (preview + explicit confirmation required). |
| **Read-Only SAIS + Firewall** | `Program 64` (207 Ankara & NCC departments, offered courses, sections, instructors, schedules) and `Program 178` (MUST / Elective categories). Critical mutations are permanently blocked. |
| **Conflict-Free Schedule Planner** | Computes conflict-free weekly section combinations from live SAIS Program 64 data with `free_days`, `earliest_start`, and `latest_end` constraints. |
| **METU NCC CET & Intranet** | Personal weekly timetable and midterm/final exam dates & classrooms matched to your enrolled courses, plus read-only `intranet.ncc.metu.edu.tr` services (Libcal, Phonebook, Dorms, IT/VPN FAQs, handbooks). |
| **Academic Calendar & Unified `.ics`** | Ankara (ÖİDB) & NCC academic calendars plus unified `.ics` export of ODTUClass assignments, quizzes, and CET exams. |
| **Campus Life (Live Sources)** | Ankara live GPS ring buses (`ring.metu.edu.tr`) / NCC shuttles & KİBHAŞ, Ankara live Mediko doctors on duty (`srm.metu.edu.tr`) / NCC Mediko hours, dining, Ankara vehicle sticker parking checker, announcements, and classroom/building finder (`MM-25`, `TZ-11`, `SFL-104`). |
| **Catalog, Curriculum, Library & GPA** | Live `catalog.metu.edu.tr` lookup, 8-semester curricula, recursive prerequisite trees & course eligibility checker, fielded OpenMETU search (`author`, `subject`, `year_from`–`year_to`), full OpenMETU record details (abstract + PDF + APA/IEEE/BibTeX citations), Koha library catalog & VPN guide, and regulation-compliant METU 4.00 GPA/CGPA calculator. |
| **For Faculty & Teaching Assistants** | CET exam proctoring schedule + `.ics` export, faculty/advisor academic calendar deadlines, AVESİS researcher search, ODTUClass course teaching overview, and unslopped A4 Student Worksheet + Solution Key PDF prompt. |
| **Unslop Minimal A4 PDF Template** | Print-ready white paper, 1px neutral hairlines, KaTeX math, dashed `ÇÖZÜM ALANI` work areas, bottom answer keys — zero gradients, glows, or emoji clutter. |
| **Polite Rate Limiting & 1-Command Setup** | Thread-safe request rate limiter (`METU_MCP_RATE_LIMIT`), 1-command `install` (Cursor/Claude/Antigravity) + `config` (Cherry Studio/Generic), and 1-command `update`. |

## Quick Setup (3 minutes)

1. **Install [`uv`](https://docs.astral.sh/uv/):**
   - **Windows (PowerShell):** `winget install astral-sh.uv`
   - **macOS / Linux:** `curl -LsSf https://astral.sh/uv/install.sh | sh`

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
   Press Enter for the default ODTUClass URL, type your `e` username, enter your password (hidden while typing), and choose `1` (Ankara) or `2` (Northern Cyprus Campus / NCC).

4. **Auto-install into your AI client (creates a backup automatically):**
   ```bash
   uv run metu-mcp install cursor
   uv run metu-mcp install claude
   uv run metu-mcp install antigravity
   ```
   *(For Cherry Studio or other MCP clients, run `uv run metu-mcp config cherry` or `uv run metu-mcp config generic`.)*

## Updating (No Re-Setup Needed)

Your credentials (OS keyring) and campus profile (`~/.mcp-metu/profile.json`) live outside the repository. To pull new features anytime:
```bash
uv run metu-mcp update
```
Then restart Cursor, Claude, or Antigravity.

## Security & Privacy

- **100% local:** No intermediary servers; zero telemetry.
- **OS Keyring:** Credentials and Moodle tokens are stored in Windows Credential Manager, macOS Keychain, or Linux Secret Service.
- **Domain lock:** Credentials are restricted in code to HTTPS/SSL `*.metu.edu.tr` hosts (`http_security.py`).
- **SAIS Firewall:** All destructive SAIS/Intranet operations are permanently blocked in code (`sais_client.py`, `ncc_intranet.py`).
- **One-command wipe:** Run `uv run metu-mcp logout` anytime to remove all stored credentials.

## License

MIT — see [LICENSE](LICENSE).
