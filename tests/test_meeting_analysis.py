from io import BytesIO

from meeting_analysis import read_uploaded_file, clean_meeting_text


class UploadedText(BytesIO):
    name = "meeting.txt"


def test_txt_reader_preserves_real_line_breaks():
    uploaded = UploadedText(b"First line\nSecond line")
    assert read_uploaded_file(uploaded) == "First line\nSecond line"


def test_clean_meeting_text_joins_lines_with_newlines():
    assert clean_meeting_text("First line\nSecond line") == "First line\nSecond line"
