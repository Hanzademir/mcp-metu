---
name: metu-study-guide
description: Generate unslopped, A4 print/tablet-ready METU course study workbooks (HTML + PDF) from ODTUClass materials using mcp-metu.
---

# METU Study Workbook Generator

When the user asks for lecture summaries, exam prep, or a study PDF for any METU course:

1. **Gather real course data via `mcp-metu`:**
   - Call `get_course_contents(course)` and `list_announcements(course)`.
   - Read the syllabus and suggested problems pages with `download_and_read_file`.
   - Check `cet_get_exam_schedule(course=...)` if the student is at METU NCC.
2. **Follow the unslopped workbook layout:**
   - **Page 1 (`BÖLÜM 0: Sıfırdan Konu Anlatımı`):** 2-column grid of 6–8 dense concept cards with category pills (`TEMEL`, `YÖNTEM`, `DÖNÜŞÜM`, `SINIR`, `SERİ`, `SİSTEM`), intuitive Turkish explanations, and key formulas.
   - **Pages 2..N (`BÖLÜM 1: Karışık Çalışma Kitabı`):** 6 shuffled problems per A4 page in a 2×3 grid. Each card includes `Soru N`, an amber `Mantık & İpucu` box, exact `Orijinal` statement, concise `TR` summary, and a dashed writable `ÇÖZÜM ALANI`.
   - **Every page footer:** Compact 2-column `BU SAYFANIN CEVAPLARI` answer key with section tags and verified final answers.
3. **Visual craft (unslop rules):**
   - Quiet neutral paper palette (`#ffffff`, `#fafbfd`, `#d5dde7` hairlines), one primary accent (`#1d3557` slate-navy), semantic amber (`#d97706`) for hints only.
   - Zero gradients, zero glows, zero emojis, 4px spacing scale, `tabular-nums`, KaTeX for all math (HTML-escape `<` as `&lt;` before letters inside `$...$`).
4. **Render & verify:**
   - Render HTML to A4 PDF via headless Chrome/Edge (`--no-pdf-header-footer`) and inspect at least Page 1 and Page 2 before delivering.
