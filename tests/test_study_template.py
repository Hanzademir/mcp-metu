from mcp_metu import server
from mcp_metu.study_template import STUDY_WORKBOOK_STYLE_GUIDE, build_study_workbook_prompt


def test_study_workbook_resource_and_prompt():
    style = server.study_workbook_style_resource()
    assert style == STUDY_WORKBOOK_STYLE_GUIDE
    assert "BÖLÜM 0" in style
    assert "ÇÖZÜM ALANI" in style
    assert "BU SAYFANIN CEVAPLARI" in style

    prompt = server.course_study_workbook(course="MAT 219", scope="Midterm 2 sonrası")
    assert "MAT 219" in prompt
    assert "Midterm 2 sonrası" in prompt
    assert "get_course_contents" in prompt
    assert "cet_get_exam_schedule" in prompt
    assert build_study_workbook_prompt("MAT 219", "Midterm 2 sonrası") == prompt
