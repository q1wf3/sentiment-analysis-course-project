import pytest

from app.files import read_csv, spreadsheet_text
from app.text import normalize_text


def test_normalization_preserves_negation_and_replaces_markers():
    assert normalize_text(" ЁЖ не рад! @example https://example.com  ") == "еж не рад! упоминание ссылка"


def test_utf8_bom_and_multiline_csv():
    payload = '\ufeffid;text\r\n1;"Хорошо;\nочень"\r\n2;"Мне ""нравится"""'
    assert read_csv(payload.encode()) == ["Хорошо;\nочень", 'Мне "нравится"']


def test_skips_blank_rows_before_header():
    payload = "\ufeff\r\n  \r\n;\r\nid;text\r\n1;Всё хорошо\r\n"
    assert read_csv(payload.encode()) == ["Всё хорошо"]


def test_single_column():
    assert read_csv('text\n"Отлично, спасибо"\n'.encode()) == ["Отлично, спасибо"]


@pytest.mark.parametrize(
    "payload",
    [
        b"body\na",
        b"text,text\na,b",
        b'text\n"open',
        b"text\n ",
        b"text\n\xff",
        b"text\na\x00b",
        b"text\n" + b"a\n" * 501,
        b"text\n" + b"a" * 3001,
        b"id,text\nmissing",
    ],
)
def test_bad_files_are_rejected(payload):
    with pytest.raises(ValueError):
        read_csv(payload)


@pytest.mark.parametrize("text", ["=1+1", "+123", "-42", "@метка", " ＝1+1", "\n=1"])
def test_export_protects_formula_prefix(text):
    assert spreadsheet_text(text) == "'" + text
