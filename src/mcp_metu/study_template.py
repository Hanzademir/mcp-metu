"""Reusable unslopped academic study workbook design specification for MCP prompts and resources."""

from __future__ import annotations

STUDY_WORKBOOK_STYLE_GUIDE = """# METU Course Study Workbook Design Specification (Unslop Edition)

Use this layout and visual system whenever generating a study guide, exam prep sheet,
or mixed problem workbook (HTML -> A4 PDF) from ODTUClass course materials.

## 1. Visual Direction
- World: University exam paper and ink (A4 printable & tablet/iPad writable).
- Palette:
  - Background: `#ffffff`
  - Subtle card surface: `#fafbfd` / `#f8fafc`
  - Hairline borders: `#d5dde7` / `#cfd8e3`
  - Primary text: `#182230`, secondary: `#475569`, muted: `#64748b`
  - Primary accent: deep slate-navy `#1d3557` (headers, section banners, answer-box top rule)
  - Hint semantic accent: warm amber `#d97706` border on `#fffbeb` fill (`#78350f` text)
- Anti-slop rules:
  - No gradients, no glows, no colored shadows, no emojis, no decorative blobs.
  - 4px spacing scale, `font-variant-numeric: tabular-nums`, sentence case headings, weights 400–600.
  - All math rendered with KaTeX (`$...$` inline, `$$...$$` display). Always HTML-escape `<` inside math (`&lt;`) when followed by a letter (e.g. `$t &lt; c$`).

## 2. Document Structure
- **Page 1 — `BÖLÜM 0: Sıfırdan Konu Anlatımı ("Bu Terim Ne Demek, Neden Yapıyoruz?")`**
  - Top header with course code, exam scope, problem count, and page map.
  - 2-column grid of 6 to 8 compact concept cards (`.concept-card`).
  - Each card has a short category pill (`TEMEL`, `YÖNTEM`, `DÖNÜŞÜM`, `SINIR`, `SERİ`, `SİSTEM`), intuitive Turkish explanation, key formulas, and at most one micro-tag (`FORMÜL`, `SINAV`, `YAPILACAK`, `HAYAT`).
- **Pages 2..N — `BÖLÜM 1: Karışık Çalışma Kitabı (Sayfa X/Y)`**
  - Fixed A4 sheet (`height: 277mm; display: flex; flex-direction: column; page-break-before: always;`).
  - 2-column x 3-row grid = **6 shuffled problems per page** (mix chapters/methods on every page so the student practices recognizing which method applies).
  - Each `.q-card` contains:
    1. `Soru N`
    2. Amber `Mantık & İpucu:` box (strategy hint without giving away the full derivation)
    3. `Orijinal:` exact statement from textbook/past exam
    4. `TR:` concise 1-line Turkish summary
    5. Dashed `ÇÖZÜM ALANI` (`flex: 1; min-height: 24mm`) for tablet/pen solving
  - Bottom of EVERY page: compact 2-column `BU SAYFANIN CEVAPLARI (S1–S6)` box listing section tag + final answer so the student checks immediately without flipping pages.

## 3. Workflow with `mcp-metu` Tools
1. Call `get_course_contents(course)` and `list_announcements(course)` to locate the syllabus, lecture notes, suggested problem pages, and past exams.
2. Call `download_and_read_file(...)` on the syllabus and suggested-problem pages to determine exact exam scope.
3. Call `cet_get_exam_schedule(course=...)` (for METU NCC) to include the exact exam date, time, and classrooms in the header.
4. Extract exact problem statements from the textbook/exam PDFs, shuffle them into 6-per-page sheets, verify every final answer, render to A4 PDF via headless Chrome/Edge (`--no-pdf-header-footer`), and visually inspect the rendered pages.
"""


def build_study_workbook_prompt(course: str, scope: str = "final") -> str:
    """Build a structured MCP prompt instructing the assistant to create an unslopped workbook."""
    return (
        f"Prepare a complete, print-ready A4 mixed study workbook (HTML + PDF) for METU course "
        f"`{course}` covering `{scope}`.\n\n"
        "Steps:\n"
        f"1. Use `get_course_contents('{course}')`, `list_announcements('{course}')`, and "
        "`download_and_read_file(...)` to read the syllabus, suggested problems, and textbook/exam PDFs.\n"
        f"2. If available, call `cet_get_exam_schedule(course='{course}')` to include the exam date and classrooms.\n"
        "3. Follow the exact design specification below (Page 1: BÖLÜM 0 zero-to-hero concept cards; "
        "Pages 2..N: 2x3 shuffled problem cards with Mantık & İpucu, Orijinal, TR, dashed ÇÖZÜM ALANI, "
        "and bottom-of-page BU SAYFANIN CEVAPLARI; KaTeX math; quiet slate-navy + amber palette; zero AI slop).\n\n"
        f"{STUDY_WORKBOOK_STYLE_GUIDE}"
    )
