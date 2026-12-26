from pathlib import Path

from docx import Document

from mcp_metu.file_reader import extract_text_from_file, sanitize_filename


def test_sanitize_filename():
    assert sanitize_filename("../../Lecture 01 (Intro).pdf") == "Lecture_01_Intro_.pdf"
    assert sanitize_filename("   ") == "download.bin"


def test_extract_text_from_txt_and_truncation(tmp_path: Path):
    f = tmp_path / "notes.txt"
    f.write_text("Hello METU! " * 50, encoding="utf-8")
    res = extract_text_from_file(f, max_chars=40)
    assert res["supported"] is True
    assert res["truncated"] is True
    assert "Hello METU!" in res["text"]


def test_extract_text_from_docx(tmp_path: Path):
    f = tmp_path / "hw1.docx"
    doc = Document()
    doc.add_paragraph("EEE201 Circuit Theory Homework 1")
    doc.add_paragraph("Problem 1: Solve for V_th.")
    doc.save(str(f))

    res = extract_text_from_file(f)
    assert res["supported"] is True
    assert "EEE201 Circuit Theory Homework 1" in res["text"]
    assert "Problem 1" in res["text"]


def test_unsupported_binary(tmp_path: Path):
    f = tmp_path / "archive.zip"
    f.write_bytes(b"PK\x03\x04")
    res = extract_text_from_file(f)
    assert res["supported"] is False
