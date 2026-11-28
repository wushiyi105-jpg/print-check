from pathlib import Path

import pytest
from pypdf import PdfWriter

from print_check.adapters.pdf import PdfError, read_pdf

SAMPLE = Path(__file__).resolve().parents[1] / "static" / "samples" / "print-sample.pdf"


def test_real_sample_boxes_and_embedded_fonts():
    raw = read_pdf(SAMPLE)
    assert raw["page_count"] == 5
    assert raw["pages"][0]["bleed_mm"] == 3.0
    assert raw["pages"][1]["bleed_mm"] == 0.0
    assert raw["pages"][2]["width_mm"] == 297.0
    assert raw["pages"][2]["height_mm"] == 210.0
    assert raw["pages"][0]["fonts"][0]["embedded"] is True
    assert raw["pages"][3]["fonts"][0]["embedded"] is False
    assert raw["pages"][0]["trim_source"] == "TrimBox"


def test_pdf_without_trimbox_falls_back_to_mediabox(tmp_path):
    path = tmp_path / "no-trim.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    with path.open("wb") as fh:
        writer.write(fh)
    raw = read_pdf(path)
    assert raw["pages"][0]["trim_source"] in {"MediaBox", "CropBox"}
    assert raw["pages"][0]["fonts"] == []


def test_encrypted_pdf_is_rejected(tmp_path):
    path = tmp_path / "locked.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.encrypt("secret")
    with path.open("wb") as fh:
        writer.write(fh)
    with pytest.raises(PdfError, match="加密"):
        read_pdf(path)


def test_non_pdf_and_broken_files_are_rejected(tmp_path):
    txt = tmp_path / "notes.txt"
    txt.write_text("not a pdf", encoding="utf-8")
    with pytest.raises(PdfError, match="只接受"):
        read_pdf(txt)
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.7\nnot really")
    with pytest.raises(PdfError, match="无法打开"):
        read_pdf(broken)


def test_more_than_100_pages_is_rejected(tmp_path):
    path = tmp_path / "long.pdf"
    writer = PdfWriter()
    for _ in range(101):
        writer.add_blank_page(width=595, height=842)
    with path.open("wb") as fh:
        writer.write(fh)
    with pytest.raises(PdfError, match="100"):
        read_pdf(path)
